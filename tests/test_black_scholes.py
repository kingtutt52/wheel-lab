import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import numpy as np
import pytest
from pricing.black_scholes import (
    price, greeks, implied_vol, annualized_return_on_capital, breakeven
)


def test_put_call_parity():
    # C - P = S - K*e^(-rT)
    S, K, T, r, sigma = 100, 100, 0.25, 0.05, 0.20
    call = price(S, K, T, r, sigma, "call")
    put = price(S, K, T, r, sigma, "put")
    lhs = call - put
    rhs = S - K * np.exp(-r * T)
    assert abs(lhs - rhs) < 0.001


def test_atm_put_positive():
    p = price(S=150, K=150, T=30/365, r=0.05, sigma=0.25, option_type="put")
    assert p > 0


def test_deep_otm_put_near_zero():
    # 50% OTM put expiring in 30 days should be nearly worthless
    p = price(S=100, K=50, T=30/365, r=0.05, sigma=0.20, option_type="put")
    assert p < 0.01


def test_delta_put_negative():
    g = greeks(S=100, K=100, T=0.25, r=0.05, sigma=0.20, option_type="put")
    assert g.delta < 0


def test_delta_call_positive():
    g = greeks(S=100, K=100, T=0.25, r=0.05, sigma=0.20, option_type="call")
    assert g.delta > 0


def test_delta_bounds():
    g = greeks(S=100, K=100, T=0.25, r=0.05, sigma=0.20, option_type="put")
    assert -1.0 <= g.delta <= 0.0


def test_theta_negative_for_long_option():
    # theta should be negative (time decay hurts option buyer, helps seller)
    g = greeks(S=100, K=100, T=0.25, r=0.05, sigma=0.20, option_type="put")
    assert g.theta < 0


def test_iv_roundtrip():
    S, K, T, r, sigma = 100, 98, 30/365, 0.05, 0.22
    mkt_price = price(S, K, T, r, sigma, "put")
    solved_iv = implied_vol(mkt_price, S, K, T, r, "put")
    assert abs(solved_iv - sigma) < 1e-4


def test_iv_invalid_price():
    result = implied_vol(0.0, S=100, K=100, T=0.25, r=0.05)
    assert np.isnan(result)


def test_annualized_roc():
    # $2.50 premium on $100 strike (=$10,000 capital) for 30 DTE
    roc = annualized_return_on_capital(250, 10_000, 30)
    expected = (250 / 10_000) * (365 / 30)
    assert abs(roc - expected) < 1e-6


def test_breakeven_put():
    be = breakeven(S=100, K=100, premium=3.0, option_type="put")
    assert be == 97.0  # start losing below $97


def test_breakeven_call():
    be = breakeven(S=100, K=105, premium=2.0, option_type="call")
    assert be == 107.0
