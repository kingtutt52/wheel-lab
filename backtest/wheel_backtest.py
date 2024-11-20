"""
Wheel strategy backtester.

Simulates selling 30-DTE ATM or slightly OTM puts repeatedly on a single ticker.
On assignment, immediately sells a covered call at/above cost basis.

This is a simplified simulation — real wheel trading involves rolling,
early assignment decisions, and adjustments that are hard to model cleanly.
Think of this as a lower-bound estimate: real results with active management
should be better, but also require more work.

Assumptions:
  - Uses historical realized vol as a proxy for IV (no historical options data)
  - Sells new contract the day after expiry or assignment
  - No early assignment modeled (European-style approximation)
  - Commission: $1/contract (pretty standard on most brokers today)
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from dataclasses import dataclass, field
from typing import List, Literal
import yfinance as yf

from pricing.black_scholes import price as bs_price, annualized_return_on_capital


COMMISSION_PER_CONTRACT = 1.00
CONTRACTS = 1  # 1 contract = 100 shares


@dataclass
class Trade:
    open_date: pd.Timestamp
    expiry_date: pd.Timestamp
    trade_type: Literal["csp", "cc"]  # cash-secured put or covered call
    strike: float
    premium_received: float
    outcome: str    # "expired", "assigned", "called_away"
    pnl: float
    stock_price_at_open: float
    stock_price_at_expiry: float


@dataclass
class WheelBacktestResult:
    ticker: str
    start_date: str
    end_date: str
    initial_capital: float
    final_capital: float
    trades: List[Trade]
    equity_curve: pd.Series

    @property
    def total_return(self):
        return (self.final_capital - self.initial_capital) / self.initial_capital

    @property
    def num_trades(self):
        return len(self.trades)

    @property
    def total_premium_collected(self):
        return sum(t.premium_received for t in self.trades)

    @property
    def win_rate(self):
        if not self.trades:
            return 0.0
        wins = sum(1 for t in self.trades if t.pnl >= 0)
        return wins / len(self.trades)

    @property
    def annualized_return(self):
        days = (pd.to_datetime(self.end_date) - pd.to_datetime(self.start_date)).days
        if days <= 0:
            return 0.0
        return (1 + self.total_return) ** (365 / days) - 1

    def summary(self) -> str:
        n_years = (pd.to_datetime(self.end_date) - pd.to_datetime(self.start_date)).days / 365
        monthly_income = self.total_premium_collected / (n_years * 12)
        lines = [
            f"Ticker:              {self.ticker}",
            f"Period:              {self.start_date} → {self.end_date}",
            f"Initial Capital:     ${self.initial_capital:,.0f}",
            f"Final Capital:       ${self.final_capital:,.0f}",
            f"Total Return:        {self.total_return*100:.1f}%",
            f"Annualized Return:   {self.annualized_return*100:.1f}%",
            f"Total Premium:       ${self.total_premium_collected:,.0f}",
            f"Avg Monthly Income:  ${monthly_income:,.0f}",
            f"Win Rate:            {self.win_rate*100:.1f}%",
            f"Total Trades:        {self.num_trades}",
        ]
        return "\n".join(lines)


def _vol_estimate(prices: pd.Series, window: int = 30) -> float:
    returns = np.log(prices / prices.shift(1)).dropna()
    if len(returns) < window:
        return 0.20  # fallback
    return float(returns.tail(window).std() * np.sqrt(252))


def run(
    ticker: str,
    start: str,
    end: str | None = None,
    initial_capital: float = 10_000.0,
    dte: int = 30,
    otm_pct: float = 0.00,   # 0 = ATM, 0.05 = 5% OTM
    r: float = 0.05,
) -> WheelBacktestResult:
    """
    Simulate the wheel strategy on a single ticker over a historical period.

    Args:
        ticker: Stock/ETF ticker
        start: Start date string
        end: End date (defaults to today)
        initial_capital: Cash to allocate (determines how many contracts)
        dte: Days to expiration for each contract
        otm_pct: How far OTM to sell (0 = ATM, 0.05 = 5% OTM)
        r: Risk-free rate assumption
    """
    hist = yf.download(ticker, start=start, end=end, auto_adjust=True, progress=False)
    if hist.empty:
        raise ValueError(f"No data for {ticker}")

    closes = hist["Close"].squeeze()
    dates = closes.index

    capital = initial_capital
    shares_held = 0
    cost_basis = 0.0
    trades = []
    equity_history = []
    i = 30  # start after warmup for vol estimate

    while i < len(dates):
        date = dates[i]
        S = float(closes.iloc[i])

        # how many contracts can we afford?
        if shares_held == 0:
            # sell cash-secured put
            strike = round(S * (1 - otm_pct), 0)
            n_contracts = max(1, int(capital / (strike * 100)))
            vol = _vol_estimate(closes.iloc[:i])
            T = dte / 365
            prem_per_share = bs_price(S=S, K=strike, T=T, r=r, sigma=vol, option_type="put")
            prem_total = prem_per_share * 100 * n_contracts - COMMISSION_PER_CONTRACT * n_contracts
            capital += prem_total  # receive premium upfront

            # find expiry
            expiry_i = min(i + dte, len(dates) - 1)
            expiry_date = dates[expiry_i]
            expiry_price = float(closes.iloc[expiry_i])

            if expiry_price < strike:
                # assigned — buy shares at strike
                shares_held = n_contracts * 100
                cost_basis = strike - prem_per_share  # net cost basis after premium
                capital -= strike * 100 * n_contracts
                outcome = "assigned"
                pnl = prem_total  # premium kept, but now holding shares
            else:
                outcome = "expired"
                pnl = prem_total  # full premium keep

            trades.append(Trade(
                open_date=date,
                expiry_date=expiry_date,
                trade_type="csp",
                strike=strike,
                premium_received=round(prem_total, 2),
                outcome=outcome,
                pnl=round(pnl, 2),
                stock_price_at_open=round(S, 2),
                stock_price_at_expiry=round(expiry_price, 2),
            ))
            i = expiry_i + 1

        else:
            # holding shares — sell covered call at or above cost basis
            n_contracts = shares_held // 100
            cc_strike = max(S * (1 + otm_pct), cost_basis * 1.01)  # at least 1% above cost basis
            cc_strike = round(cc_strike, 0)
            vol = _vol_estimate(closes.iloc[:i])
            T = dte / 365
            prem_per_share = bs_price(S=S, K=cc_strike, T=T, r=r, sigma=vol, option_type="call")
            prem_total = prem_per_share * 100 * n_contracts - COMMISSION_PER_CONTRACT * n_contracts
            capital += prem_total

            expiry_i = min(i + dte, len(dates) - 1)
            expiry_date = dates[expiry_i]
            expiry_price = float(closes.iloc[expiry_i])

            if expiry_price > cc_strike:
                # shares called away
                proceeds = cc_strike * 100 * n_contracts
                capital += proceeds
                stock_pnl = (cc_strike - cost_basis) * shares_held
                shares_held = 0
                cost_basis = 0.0
                outcome = "called_away"
                pnl = prem_total + stock_pnl
            else:
                outcome = "expired"
                pnl = prem_total

            trades.append(Trade(
                open_date=date,
                expiry_date=expiry_date,
                trade_type="cc",
                strike=cc_strike,
                premium_received=round(prem_total, 2),
                outcome=outcome,
                pnl=round(pnl, 2),
                stock_price_at_open=round(S, 2),
                stock_price_at_expiry=round(expiry_price, 2),
            ))
            i = expiry_i + 1

        # mark to market
        stock_value = shares_held * float(closes.iloc[min(i, len(closes)-1)])
        equity_history.append((date, capital + stock_value))

    eq = pd.Series(
        [v for _, v in equity_history],
        index=[d for d, _ in equity_history],
    )
    final = capital + shares_held * float(closes.iloc[-1])

    return WheelBacktestResult(
        ticker=ticker,
        start_date=start,
        end_date=str(closes.index[-1].date()),
        initial_capital=initial_capital,
        final_capital=round(final, 2),
        trades=trades,
        equity_curve=eq,
    )
