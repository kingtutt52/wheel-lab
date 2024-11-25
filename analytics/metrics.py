"""
Analytics and reporting for wheel strategy results.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from typing import List


def income_projection(
    capital: float,
    annualized_roc: float,
    years: int = 5,
    reinvest: bool = True,
) -> pd.DataFrame:
    """
    Project monthly income over time.

    If reinvest=True, compounds the capital (premium gets added back).
    This is the "snowball" effect — most people underestimate how fast
    this compounds when you reinvest premiums.
    """
    records = []
    current_capital = capital

    for month in range(1, years * 12 + 1):
        monthly_rate = annualized_roc / 12
        monthly_income = current_capital * monthly_rate

        if reinvest:
            current_capital += monthly_income

        records.append({
            "month": month,
            "year": (month - 1) // 12 + 1,
            "capital": round(current_capital, 2),
            "monthly_income": round(monthly_income, 2),
            "annualized_income": round(monthly_income * 12, 2),
        })

    return pd.DataFrame(records)


def compare_to_buyhold(
    ticker_returns: pd.Series,
    wheel_equity: pd.Series,
    initial_capital: float,
) -> dict:
    """Compare wheel performance vs just buying and holding the underlying."""
    bh_final = initial_capital * (1 + ticker_returns.sum())  # rough approximation
    wheel_final = wheel_equity.iloc[-1]

    n_days = len(wheel_equity)
    n_years = n_days / 252

    bh_cagr = (bh_final / initial_capital) ** (1 / n_years) - 1
    wheel_cagr = (wheel_final / initial_capital) ** (1 / n_years) - 1

    return {
        "buyhold_final": round(bh_final, 2),
        "wheel_final": round(wheel_final, 2),
        "buyhold_cagr": round(bh_cagr, 4),
        "wheel_cagr": round(wheel_cagr, 4),
        "outperformance": round(wheel_cagr - bh_cagr, 4),
    }


def trade_log_summary(trades: list) -> pd.DataFrame:
    """Turn the list of Trade objects into a clean DataFrame."""
    if not trades:
        return pd.DataFrame()

    rows = []
    for t in trades:
        rows.append({
            "date": t.open_date,
            "expiry": t.expiry_date,
            "type": t.trade_type.upper(),
            "strike": t.strike,
            "premium": t.premium_received,
            "outcome": t.outcome,
            "pnl": t.pnl,
            "S_open": t.stock_price_at_open,
            "S_expiry": t.stock_price_at_expiry,
        })

    df = pd.DataFrame(rows)
    df["cumulative_pnl"] = df["pnl"].cumsum()
    return df


def rolling_monthly_income(trades: list, freq: str = "ME") -> pd.Series:
    """Aggregate premium collected by month."""
    if not trades:
        return pd.Series(dtype=float)

    df = pd.DataFrame([{
        "date": t.open_date,
        "premium": t.premium_received,
    } for t in trades])
    df["date"] = pd.to_datetime(df["date"])
    return df.set_index("date")["premium"].resample(freq).sum()


def print_income_table(capital: float, roc_scenarios: dict | None = None):
    """
    Print a quick income table for a given capital amount.
    roc_scenarios: dict of label -> annualized ROC (e.g. {"Conservative": 0.15})
    """
    scenarios = roc_scenarios or {
        "Conservative (15%)": 0.15,
        "Moderate (22%)":     0.22,
        "Aggressive (30%)":   0.30,
    }
    print(f"\nIncome Projection — ${capital:,.0f} Capital")
    print(f"{'Scenario':<25} {'Monthly':>12} {'Annual':>12}")
    print("-" * 50)
    for label, roc in scenarios.items():
        monthly = capital * roc / 12
        annual = capital * roc
        print(f"{label:<25} ${monthly:>10,.0f} ${annual:>10,.0f}")
    print()
