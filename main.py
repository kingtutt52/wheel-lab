"""
wheel-lab CLI

Usage:
    python main.py screen
    python main.py screen --min-price 50 --max-price 200 --min-iv-rank 35
    python main.py backtest --ticker AAPL --start 2021-01-01 --capital 15000
    python main.py price --strike 520 --ticker SPY --dte 30 --type put
    python main.py project --capital 50000 --roc 0.20 --years 5
"""

import argparse
import sys
import logging

logging.basicConfig(level=logging.WARNING, format="%(levelname)s: %(message)s")


def cmd_screen(args):
    from screener.candidates import screen
    print(f"\nScreening universe for wheel candidates...")
    print(f"Filters: price ${args.min_price}–${args.max_price}, IV rank ≥ {args.min_iv_rank}\n")

    df = screen(
        min_price=args.min_price,
        max_price=args.max_price,
        min_iv_rank=args.min_iv_rank,
    )

    if df.empty:
        print("No candidates found with current filters. Try relaxing IV rank or price range.")
        return

    cols = ["ticker", "price", "iv_rank", "hist_vol_30d", "atm_put_premium",
            "atm_roc_pct", "suggested_strike", "suggested_premium", "suggested_roc_pct", "score"]
    print(df[cols].to_string(index=False))
    print(f"\n{len(df)} candidates found. Sorted by composite score (IV rank + ROC).")


def cmd_backtest(args):
    from backtest.wheel_backtest import run
    from analytics.metrics import trade_log_summary, rolling_monthly_income

    print(f"\nRunning wheel backtest: {args.ticker} | {args.start} → {args.end or 'today'}")
    print(f"Capital: ${args.capital:,.0f} | DTE: {args.dte} | OTM: {args.otm_pct*100:.0f}%\n")

    result = run(
        ticker=args.ticker,
        start=args.start,
        end=args.end,
        initial_capital=args.capital,
        dte=args.dte,
        otm_pct=args.otm_pct,
    )

    print("=" * 50)
    print(result.summary())
    print("=" * 50)

    tl = trade_log_summary(result.trades)
    if not tl.empty:
        print("\nRecent trades:")
        print(tl.tail(10)[["date", "type", "strike", "premium", "outcome", "pnl"]].to_string(index=False))

    monthly = rolling_monthly_income(result.trades)
    if not monthly.empty:
        print(f"\nAvg monthly premium: ${monthly.mean():,.0f}")
        print(f"Best month:          ${monthly.max():,.0f}")
        print(f"Worst month:         ${monthly.min():,.0f}")

    if args.plot:
        _plot_backtest(result)


def cmd_price(args):
    import yfinance as yf
    from pricing.black_scholes import greeks, annualized_return_on_capital, breakeven

    hist = yf.download(args.ticker, period="5d", progress=False, auto_adjust=True)
    if hist.empty:
        print(f"Couldn't fetch price for {args.ticker}")
        return
    S = float(hist["Close"].iloc[-1])

    import datetime
    expiry_dt = datetime.datetime.strptime(args.expiry, "%Y-%m-%d")
    T = (expiry_dt - datetime.datetime.today()).days / 365
    if T <= 0:
        print("Expiry is in the past.")
        return

    iv = args.iv
    g = greeks(S=S, K=args.strike, T=T, r=0.05, sigma=iv, option_type=args.type)
    capital = args.strike * 100 if args.type == "put" else S * 100
    roc = annualized_return_on_capital(g.price * 100, capital, int(T * 365))
    be = breakeven(S, args.strike, g.price, args.type)

    print(f"\n{args.ticker} {args.type.upper()} ${args.strike} exp {args.expiry}")
    print(f"  Underlying price:    ${S:.2f}")
    print(f"  Option price:        ${g.price:.2f} (${g.price*100:.0f}/contract)")
    print(f"  Delta:               {g.delta:.3f}")
    print(f"  Theta (per day):     ${g.theta*100:.2f}/contract")
    print(f"  Vega (per 1% IV):    ${g.vega*100:.2f}/contract")
    print(f"  Breakeven:           ${be:.2f}")
    print(f"  Annualized ROC:      {roc*100:.1f}%")


def cmd_project(args):
    from analytics.metrics import income_projection, print_income_table

    print_income_table(args.capital)

    print(f"Compounding projection at {args.roc*100:.0f}% annualized ROC:\n")
    df = income_projection(args.capital, args.roc, years=args.years, reinvest=True)
    yearly = df[df["month"] % 12 == 0][["year", "capital", "monthly_income", "annualized_income"]]
    print(yearly.to_string(index=False))


def _plot_backtest(result):
    try:
        import plotly.graph_objects as go
        fig = go.Figure()
        fig.add_trace(go.Scatter(
            x=result.equity_curve.index,
            y=result.equity_curve.values,
            name="Wheel Strategy",
            line=dict(color="#00cc88", width=2),
        ))
        fig.update_layout(
            title=f"Wheel Strategy — {result.ticker}",
            template="plotly_dark",
            yaxis_title="Portfolio Value ($)",
            height=450,
        )
        fig.show()
    except ImportError:
        pass


def main():
    parser = argparse.ArgumentParser(prog="wheel-lab")
    sub = parser.add_subparsers(dest="command")

    # screen
    s = sub.add_parser("screen")
    s.add_argument("--min-price", type=float, default=20.0)
    s.add_argument("--max-price", type=float, default=300.0)
    s.add_argument("--min-iv-rank", type=float, default=30.0)

    # backtest
    b = sub.add_parser("backtest")
    b.add_argument("--ticker", required=True)
    b.add_argument("--start", default="2021-01-01")
    b.add_argument("--end", default=None)
    b.add_argument("--capital", type=float, default=10_000.0)
    b.add_argument("--dte", type=int, default=30)
    b.add_argument("--otm-pct", type=float, default=0.0)
    b.add_argument("--plot", action="store_true")

    # price
    p = sub.add_parser("price")
    p.add_argument("--ticker", required=True)
    p.add_argument("--strike", type=float, required=True)
    p.add_argument("--expiry", required=True, help="YYYY-MM-DD")
    p.add_argument("--type", choices=["put", "call"], default="put")
    p.add_argument("--iv", type=float, default=0.25)

    # project
    pr = sub.add_parser("project")
    pr.add_argument("--capital", type=float, default=50_000.0)
    pr.add_argument("--roc", type=float, default=0.20)
    pr.add_argument("--years", type=int, default=5)

    args = parser.parse_args()
    if not args.command:
        parser.print_help()
        sys.exit(0)

    dispatch = {
        "screen": cmd_screen,
        "backtest": cmd_backtest,
        "price": cmd_price,
        "project": cmd_project,
    }
    dispatch[args.command](args)


if __name__ == "__main__":
    main()
