import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest
import pandas as pd
from analytics.metrics import income_projection, print_income_table


def test_income_projection_length():
    df = income_projection(50_000, 0.20, years=3)
    assert len(df) == 36


def test_income_projection_grows_when_reinvesting():
    df = income_projection(50_000, 0.20, years=3, reinvest=True)
    assert df["capital"].iloc[-1] > 50_000
    assert df["monthly_income"].iloc[-1] > df["monthly_income"].iloc[0]


def test_income_projection_flat_when_not_reinvesting():
    df = income_projection(50_000, 0.20, years=3, reinvest=False)
    # capital should stay flat
    assert df["capital"].iloc[-1] == 50_000
    # monthly income should be constant
    assert df["monthly_income"].nunique() == 1


def test_income_projection_columns():
    df = income_projection(10_000, 0.15, years=1)
    for col in ["month", "year", "capital", "monthly_income", "annualized_income"]:
        assert col in df.columns


def test_print_income_table_runs(capsys):
    print_income_table(50_000)
    captured = capsys.readouterr()
    assert "50,000" in captured.out
    assert "Monthly" in captured.out
