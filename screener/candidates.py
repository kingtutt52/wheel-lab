"""
Wheel candidate screener.

Filters a universe of tickers down to ones worth running the wheel on.
The IV rank calculation is the most important part — you want to sell when
IV is elevated relative to its own history, not just high in absolute terms.

A stock with 40% IV that's usually at 60% is actually cheap premium.
A stock with 25% IV that's usually at 15% is expensive premium. IV rank captures this.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import List, Optional
import numpy as np
import pandas as pd
import yfinance as yf

from pricing.black_scholes import price as bs_price, annualized_return_on_capital

logger = logging.getLogger(__name__)


# default universe — mix of liquid ETFs and large-cap single names
DEFAULT_UNIVERSE = [
    "SPY", "QQQ", "IWM", "GLD", "SLV", "TLT", "XLF", "XLE",
    "AAPL", "MSFT", "NVDA", "AMD", "GOOGL", "META", "AMZN",
    "JPM", "BAC", "WFC", "XOM", "CVX",
]


@dataclass
class WheelCandidate:
    ticker: str
    price: float
    hist_vol_30d: float      # 30-day realized vol
    hist_vol_252d: float     # 1-year realized vol
    iv_rank: float           # 0-100: where current vol sits in 1yr range
    atm_put_premium: float   # estimated 30-day ATM put premium
    atm_roc: float           # annualized return on capital for ATM put
    suggested_strike: float  # 10-delta put strike (~10% OTM)
    suggested_premium: float
    suggested_roc: float
    score: float             # composite score for ranking


def _realized_vol(prices: pd.Series, window: int) -> float:
    """Annualized realized vol from close-to-close returns."""
    returns = np.log(prices / prices.shift(1)).dropna()
    if len(returns) < window:
        return np.nan
    return float(returns.tail(window).std() * np.sqrt(252))


def _iv_rank(prices: pd.Series, current_vol: float) -> float:
    """
    IV rank = (current_vol - 52w_low) / (52w_high - 52w_low) * 100

    Using realized vol as a proxy for IV — not perfect but good enough
    for screening when you don't have live options data.
    """
    rolling_vols = []
    for i in range(30, len(prices)):
        rv = _realized_vol(prices.iloc[i-30:i], 30)
        if not np.isnan(rv):
            rolling_vols.append(rv)

    if len(rolling_vols) < 10:
        return np.nan

    low, high = min(rolling_vols), max(rolling_vols)
    if high == low:
        return 50.0
    return (current_vol - low) / (high - low) * 100


def _estimate_atm_put(S: float, vol: float, dte: int = 30, r: float = 0.05) -> float:
    T = dte / 365
    return bs_price(S=S, K=S, T=T, r=r, sigma=vol, option_type="put") * 100  # per contract


def _estimate_otm_put(S: float, vol: float, delta_target: float = 0.10,
                      dte: int = 30, r: float = 0.05):
    """Find the strike with approximately delta_target delta."""
    from scipy.optimize import brentq
    from scipy.stats import norm

    T = dte / 365

    def delta_diff(K):
        from pricing.black_scholes import _d1
        d1 = _d1(S, K, T, r, vol)
        put_delta = norm.cdf(d1) - 1  # negative
        return abs(put_delta) - delta_target

    try:
        strike = brentq(delta_diff, S * 0.5, S * 0.99)
        prem = bs_price(S=S, K=strike, T=T, r=r, sigma=vol, option_type="put") * 100
        return round(strike, 2), round(prem, 2)
    except Exception:
        # fallback: ~10% OTM
        strike = S * 0.90
        prem = bs_price(S=S, K=strike, T=T, r=r, sigma=vol, option_type="put") * 100
        return round(strike, 2), round(prem, 2)


def screen(
    tickers: Optional[List[str]] = None,
    min_price: float = 20.0,
    max_price: float = 300.0,
    min_iv_rank: float = 25.0,
    min_roc_annualized: float = 0.12,   # at least 12% annualized on capital
    lookback_days: int = 252,
) -> pd.DataFrame:
    """
    Screen tickers and return a ranked DataFrame of wheel candidates.
    """
    universe = tickers or DEFAULT_UNIVERSE
    candidates = []

    for ticker in universe:
        try:
            hist = yf.download(ticker, period="2y", progress=False, auto_adjust=True)
            if hist.empty or len(hist) < lookback_days:
                continue

            closes = hist["Close"].squeeze()
            curr_price = float(closes.iloc[-1])

            if not (min_price <= curr_price <= max_price):
                continue

            vol_30d = _realized_vol(closes, 30)
            vol_252d = _realized_vol(closes, 252)

            if np.isnan(vol_30d) or vol_30d < 0.08:   # skip very low vol stuff
                continue

            ivr = _iv_rank(closes, vol_30d)
            if np.isnan(ivr) or ivr < min_iv_rank:
                continue

            atm_prem = _estimate_atm_put(curr_price, vol_30d)
            atm_roc = annualized_return_on_capital(atm_prem, curr_price * 100, 30)

            if atm_roc < min_roc_annualized:
                continue

            strike, otm_prem = _estimate_otm_put(curr_price, vol_30d)
            otm_roc = annualized_return_on_capital(otm_prem, strike * 100, 30)

            # composite score: weight IV rank and ROC equally
            # higher IV rank + higher ROC = better candidate
            score = (ivr / 100) * 0.5 + min(atm_roc, 0.60) / 0.60 * 0.5

            candidates.append(WheelCandidate(
                ticker=ticker,
                price=round(curr_price, 2),
                hist_vol_30d=round(vol_30d, 4),
                hist_vol_252d=round(vol_252d, 4),
                iv_rank=round(ivr, 1),
                atm_put_premium=round(atm_prem, 2),
                atm_roc=round(atm_roc, 4),
                suggested_strike=strike,
                suggested_premium=otm_prem,
                suggested_roc=round(otm_roc, 4),
                score=round(score, 4),
            ))

        except Exception as e:
            logger.debug(f"Skipped {ticker}: {e}")
            continue

    if not candidates:
        return pd.DataFrame()

    df = pd.DataFrame([c.__dict__ for c in candidates])
    df = df.sort_values("score", ascending=False).reset_index(drop=True)

    # format ROC as %
    df["atm_roc_pct"] = (df["atm_roc"] * 100).round(1).astype(str) + "%"
    df["suggested_roc_pct"] = (df["suggested_roc"] * 100).round(1).astype(str) + "%"

    return df
