"""
Black-Scholes option pricing + Greeks.

Nothing fancy here — standard BSM. The IV solver uses Brent's method
which is faster than Newton-Raphson for edge cases near zero intrinsic value.

Quick reference:
  Delta: sensitivity to underlying price (put delta is negative)
  Gamma: rate of change of delta
  Theta: time decay per day (this is our friend when selling premium)
  Vega:  sensitivity to IV — when IV drops after you sell, your position gains value
"""

from __future__ import annotations

import numpy as np
from scipy.stats import norm
from scipy.optimize import brentq
from dataclasses import dataclass
from typing import Literal


@dataclass
class OptionGreeks:
    price: float
    delta: float
    gamma: float
    theta: float   # per calendar day
    vega: float    # per 1% move in IV
    rho: float
    iv: float      # implied vol used


def _d1(S, K, T, r, sigma):
    return (np.log(S / K) + (r + 0.5 * sigma ** 2) * T) / (sigma * np.sqrt(T))


def _d2(S, K, T, r, sigma):
    return _d1(S, K, T, r, sigma) - sigma * np.sqrt(T)


def price(
    S: float,        # underlying price
    K: float,        # strike
    T: float,        # time to expiry in years
    r: float,        # risk-free rate (use 0.05 currently)
    sigma: float,    # implied vol (annualized)
    option_type: Literal["call", "put"] = "put",
) -> float:
    if T <= 0:
        intrinsic = max(K - S, 0) if option_type == "put" else max(S - K, 0)
        return intrinsic

    d1 = _d1(S, K, T, r, sigma)
    d2 = _d2(S, K, T, r, sigma)

    if option_type == "call":
        return S * norm.cdf(d1) - K * np.exp(-r * T) * norm.cdf(d2)
    else:
        return K * np.exp(-r * T) * norm.cdf(-d2) - S * norm.cdf(-d1)


def greeks(
    S: float,
    K: float,
    T: float,
    r: float,
    sigma: float,
    option_type: Literal["call", "put"] = "put",
) -> OptionGreeks:
    if T <= 1e-6:
        return OptionGreeks(price=price(S, K, T, r, sigma, option_type),
                            delta=0, gamma=0, theta=0, vega=0, rho=0, iv=sigma)

    d1 = _d1(S, K, T, r, sigma)
    d2 = _d2(S, K, T, r, sigma)
    pdf_d1 = norm.pdf(d1)
    opt_price = price(S, K, T, r, sigma, option_type)

    gamma = pdf_d1 / (S * sigma * np.sqrt(T))

    # theta: annualized, divide by 365 for per-calendar-day
    if option_type == "call":
        delta = norm.cdf(d1)
        theta_ann = (-(S * pdf_d1 * sigma) / (2 * np.sqrt(T))
                     - r * K * np.exp(-r * T) * norm.cdf(d2))
        rho = K * T * np.exp(-r * T) * norm.cdf(d2)
    else:
        delta = norm.cdf(d1) - 1
        theta_ann = (-(S * pdf_d1 * sigma) / (2 * np.sqrt(T))
                     + r * K * np.exp(-r * T) * norm.cdf(-d2))
        rho = -K * T * np.exp(-r * T) * norm.cdf(-d2)

    vega = S * pdf_d1 * np.sqrt(T) / 100   # per 1% change in vol

    return OptionGreeks(
        price=round(opt_price, 4),
        delta=round(delta, 4),
        gamma=round(gamma, 6),
        theta=round(theta_ann / 365, 4),
        vega=round(vega, 4),
        rho=round(rho, 4),
        iv=sigma,
    )


def implied_vol(
    market_price: float,
    S: float,
    K: float,
    T: float,
    r: float,
    option_type: Literal["call", "put"] = "put",
    tol: float = 1e-6,
) -> float:
    """
    Solve for implied vol given a market price.
    Returns NaN if no solution found (e.g. deep ITM options sometimes have no BSM solution).
    """
    if T <= 0 or market_price <= 0:
        return np.nan

    intrinsic = max(K - S, 0) if option_type == "put" else max(S - K, 0)
    if market_price < intrinsic:
        return np.nan

    def objective(sigma):
        return price(S, K, T, r, sigma, option_type) - market_price

    try:
        # vol is almost never below 1% or above 500% for liquid underlyings
        return brentq(objective, 0.001, 5.0, xtol=tol)
    except ValueError:
        return np.nan


def annualized_return_on_capital(
    premium_received: float,
    capital_required: float,  # for CSP: strike * 100; for CC: cost basis * 100
    days_to_expiry: int,
) -> float:
    """
    The most important number for wheel traders.
    What % annual return are you getting on the capital you're tying up?
    """
    if capital_required <= 0 or days_to_expiry <= 0:
        return 0.0
    return (premium_received / capital_required) * (365 / days_to_expiry)


def breakeven(
    S: float,
    K: float,
    premium: float,
    option_type: Literal["call", "put"] = "put",
) -> float:
    """Where the underlying needs to be at expiry for you to break even."""
    if option_type == "put":
        return K - premium   # you start losing if stock drops below this
    else:
        return K + premium   # you start losing if stock rises above this
