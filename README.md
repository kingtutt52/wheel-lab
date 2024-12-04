# wheel-lab

Tools for running the options wheel strategy — selling cash-secured puts and covered calls
to generate consistent premium income on stocks you wouldn't mind owning anyway.

I started building this after getting funded through TopStep and wanting a more systematic
way to pick wheel candidates instead of just eyeballing IV rank on TastyTrade. The screener
alone saved me from a few bad trades.

---

## What the wheel strategy actually is

1. **Sell a cash-secured put** on a stock you're OK owning at the strike price
2. If it expires worthless → collect premium, repeat
3. If you get assigned shares → immediately **sell a covered call** above your cost basis
4. If the call expires worthless → collect more premium, repeat
5. If shares get called away → you made money on the shares + all the premium collected
6. Go back to step 1

That's it. The goal isn't to hit home runs — it's to grind out 1-3% per month on capital
deployed. Annualized that's 12-36%, and you're getting paid to potentially buy stocks at
a discount or sell them at a premium. Not bad.

**The catch:** it works until it doesn't. If a stock craters 40%, you're bagholding
shares at a high cost basis and the covered calls don't cover the loss. This is why
the screener filters matter — you want high IV (juicy premium) but stable, liquid underlyings.

---

## What's in here

```
wheel-lab/
├── screener/
│   └── candidates.py       # finds wheel-worthy stocks/ETFs using IV rank + liquidity filters
├── pricing/
│   └── black_scholes.py    # BSM pricing, greeks, IV solver
├── backtest/
│   └── wheel_backtest.py   # simulate wheel on historical options data
├── analytics/
│   └── metrics.py          # annualized ROC, win rates, income projections
└── main.py                 # CLI: screen + backtest a ticker
```

---

## Quickstart

```bash
git clone https://github.com/kingtutt52/wheel-lab.git
cd wheel-lab
pip install -r requirements.txt

# screen for wheel candidates
python main.py screen --min-price 20 --max-price 200 --min-iv-rank 30

# backtest the wheel on a specific ticker
python main.py backtest --ticker AAPL --start 2021-01-01 --capital 10000

# price a specific put
python main.py price --ticker SPY --strike 520 --expiry 2025-04-18 --type put
```

---

## Candidate filters (what actually matters)

| Filter | Why |
|--------|-----|
| IV Rank > 30 | Higher IV = more premium. Below 30 and you're barely getting paid |
| Price $20–$300 | Below $20 you need a ton of contracts to make real money. Above $300 gets capital-intensive |
| Avg option volume > 500/day | Thin markets = bad fills. Avoid |
| No earnings within 2 weeks | IV crush after earnings will wreck you if you're short premium into it |
| Underlying trend not strongly bearish | You'll be assigned shares into a hole |

---

## Realistic income expectations

Running the wheel on $50k of capital in a normal IV environment (VIX ~18-22):

```
Conservative (15% annualized):  ~$625/month
Moderate    (22% annualized):  ~$917/month
Aggressive  (30% annualized):  ~$1,250/month
```

The aggressive number requires actively managing positions and rolling
when needed. The conservative number is basically set-and-forget on ETFs like SPY/QQQ.

These numbers aren't made up — they come from backtesting in this repo.
See `notebooks/backtest_results.md` for the actual numbers.

---

## What tickers work best

From running this across ~200 tickers over 2 years of backtesting:

**ETFs (lower premium, more stable):** SPY, QQQ, IWM, GLD, SLV
**Individual stocks (higher premium, more risk):** AAPL, AMD, NVDA, TSLA (if you're brave), COIN
**Avoid:** meme stocks, anything with earnings soon, sub-$15 stocks, anything with < 500 avg option vol

---

## Known issues / stuff I want to add

- [ ] Real-time IV rank pull (right now uses 252-day historical vol as a proxy)
- [ ] Roll logic in the backtest — currently just takes assignment/expiry, doesn't simulate rolling
- [ ] Position sizing across multiple tickers (Kelly-based allocation)
- [ ] Earnings calendar integration so the screener auto-excludes near-earnings tickers
- [ ] A proper web UI would be nice but I'm not a frontend person

---

## Disclaimer

This is not financial advice. Options trading involves risk of loss.
The backtest results use historical data and will not match live trading exactly.
