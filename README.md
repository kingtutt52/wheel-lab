# wheel-lab — Options Wheel Strategy Toolkit

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/downloads/)
[![Black-Scholes](https://img.shields.io/badge/pricing-Black--Scholes-purple.svg)](https://en.wikipedia.org/wiki/Black%E2%80%93Scholes_model)
[![Options](https://img.shields.io/badge/strategy-Cash--Secured%20Puts%20%2B%20Covered%20Calls-blue.svg)]()
[![Funded](https://img.shields.io/badge/TopStep-Funded%20Trader-red.svg)](https://www.topsteptrader.com/)

**Systematic options wheel execution: screen candidates by IV rank, price options via Black-Scholes, backtest income projections, and track P&L — all in one toolkit.**

> **Target: 1–3% monthly premium income on capital deployed (12–36% annualized)**

---

## How the Wheel Works

```
┌──────────────────────────────────────────────────────────────────────┐
│                     The Options Wheel Cycle                          │
└──────────────────────────────────────────────────────────────────────┘

  ┌──────────────────┐     ┌──────────────────────┐     ┌────────────────┐
  │  Scan Universe   │────▶│  Screen Candidates   │────▶│ Price Options  │
  │                  │     │                      │     │   (B-S Model)  │
  │  ~200 liquid     │     │  IV Rank · Volume    │     │                │
  │  stocks + ETFs   │     │  Price · Earnings    │     │  Put premium   │
  └──────────────────┘     └──────────────────────┘     │  Greeks · IV   │
                                                         └───────┬────────┘
         ┌───────────────────────────────────────────────────────┘
         ▼
  ┌──────────────────┐     ┌──────────────────────────────────────────┐
  │  Size Position   │────▶│          Track P&L                       │
  │                  │     │                                          │
  │  Kelly-based     │     │  Premium collected · Assignment rate     │
  │  allocation      │     │  Annualized ROC · Win rate · Income log  │
  │  across tickers  │     │                                          │
  └──────────────────┘     └──────────────────────────────────────────┘
```

**The cycle:**
1. **Sell a cash-secured put** on a stock you'd be fine owning at the strike
2. Expires worthless → collect premium, repeat
3. Get assigned → **sell a covered call** above your cost basis
4. Call expires worthless → collect more premium, repeat
5. Shares get called away → profit on shares + all collected premium → return to step 1

---

## Income Projections

Based on 2+ years of backtesting across ~200 tickers. VIX environment: 18–22.

| Capital | Conservative (15%/yr) | Moderate (22%/yr) | Aggressive (30%/yr) |
|---|---|---|---|
| $10,000 | $125/mo | $183/mo | $250/mo |
| $25,000 | $313/mo | $458/mo | $625/mo |
| $50,000 | $625/mo | $917/mo | $1,250/mo |
| $100,000 | $1,250/mo | $1,833/mo | $2,500/mo |

- **Conservative:** ETF-focused (SPY/QQQ), set-and-forget, low management overhead
- **Moderate:** Mix of ETFs and blue-chip equities, rolling positions when needed
- **Aggressive:** Single-name high-IV stocks (AMD, NVDA), active position management

*Numbers derived from backtesting in this repo. See `notebooks/backtest_results.md` for methodology.*

---

## Screener Criteria

The screener is the edge. These filters exist because bad candidates wreck the strategy.

- [x] **IV Rank > 30** — Below 30 and you're barely getting paid for the risk
- [x] **Price $20–$300** — Sub-$20 requires too many contracts; above $300 is capital-intensive
- [x] **Average option volume > 500 contracts/day** — Thin markets mean bad fills and wide spreads
- [x] **No earnings within 2 weeks** — IV crush after an earnings miss will destroy short-premium positions
- [x] **Underlying not in a strong downtrend** — You'll get assigned into a declining cost basis
- [x] **Bid-ask spread < 10% of mid** — Liquidity filter; executes close to theoretical value

---

## Install

```bash
git clone https://github.com/kingtutt52/wheel-lab.git
cd wheel-lab
pip install -r requirements.txt
```

---

## Quickstart

```bash
# Screen for wheel candidates meeting all filters
python main.py screen --min-price 20 --max-price 200 --min-iv-rank 30

# Backtest the wheel on AAPL with $10K capital
python main.py backtest --ticker AAPL --start 2021-01-01 --capital 10000

# Price a specific put option (Black-Scholes + Greeks)
python main.py price --ticker SPY --strike 520 --expiry 2025-04-18 --type put

# Run income projection for a given capital base
python main.py project --capital 50000 --scenario moderate
```

### Example Screener Output

```
Wheel Candidates — 2024-03-15  (IV Rank ≥ 30, Vol ≥ 500, No Earnings ≤ 14d)
─────────────────────────────────────────────────────────────────────────────
Ticker  Price    IV Rank  30d Vol  Earnings    Put Premium (30d, 0.30Δ)
SPY     $521.40    38      48,200   N/A         $4.85  (0.93% OTM)
QQQ     $443.20    41      32,100   N/A         $4.12  (0.93% OTM)
AAPL    $178.60    44       8,900   Apr 25      $2.10  (1.18% OTM)
AMD     $162.80    67      15,400   Apr 30      $4.90  (3.01% OTM)
NVDA    $874.50    59      22,800   May 22      $22.40 (2.56% OTM)
─────────────────────────────────────────────────────────────────────────────
5 candidates found. Run `backtest --ticker <TICKER>` for historical performance.
```

---

## Best Tickers by Category

From running the screener across ~200 tickers over 2 years of backtesting:

**ETFs (lower premium, higher stability):** SPY, QQQ, IWM, GLD, SLV

**Individual stocks (higher premium, more active management):** AAPL, AMD, NVDA, MSFT, COIN

**Avoid:** Meme stocks, anything with earnings within 2 weeks, sub-$15 stocks, anything with < 500 avg option volume

---

## Project Structure

```
wheel-lab/
├── screener/
│   └── candidates.py       # IV rank + liquidity filters; outputs ranked candidates
├── pricing/
│   └── black_scholes.py    # BSM pricing, Greeks (delta/gamma/theta/vega), IV solver
├── backtest/
│   └── wheel_backtest.py   # historical wheel simulation; tracks assignment + rolls
├── analytics/
│   └── metrics.py          # annualized ROC, win rates, income projections, P&L log
└── main.py                 # CLI entry point: screen / backtest / price / project
```

---

## Tech Stack

| Component | Technology |
|---|---|
| Language | Python 3.10+ |
| Options Pricing | Black-Scholes-Merton (custom implementation) |
| Greeks | Analytical BSM greeks (delta, gamma, theta, vega, rho) |
| Data | yfinance (underlying price + historical vol) |
| Numerics | NumPy, SciPy (norm CDF for BSM) |
| Backtesting | Custom simulation with assignment logic |
| Analytics | pandas, matplotlib |

---

## Risk Warnings

Options trading involves substantial risk of loss. This toolkit is for research and education.

**Specific risks of the wheel strategy:**

- **Gap risk:** If the underlying gaps down 30–40%, you are assigned shares at a cost basis well above market. Covered calls will not recover the loss in a reasonable timeframe.
- **Volatility risk:** Low-IV environments reduce premium income significantly. The 1–3% monthly target requires IV Rank > 30.
- **Correlation risk:** Running the wheel on multiple single-name stocks with high correlation is not diversification — you're running concentrated directional risk.
- **Assignment timing:** American-style options can be assigned early, particularly on ex-dividend dates.
- **Liquidity risk:** Backtested results assume fills at mid-price. Live trading on thinly traded options will produce worse results.

*Past performance does not guarantee future results. This is not financial advice.*

---

## Roadmap

- [ ] **Live brokerage integration (Tastytrade API)** — screen-to-order workflow in one command
- [ ] **Greeks dashboard** — real-time portfolio delta/theta/vega exposure across all open positions
- [ ] **Earnings calendar integration** — auto-exclude near-earnings tickers; flag roll opportunities
- [ ] **Roll logic in backtester** — currently simulates expiry/assignment only; rolling mechanics in progress
- [ ] **Real-time IV rank** — currently uses 252-day historical vol as proxy; needs live options data feed
- [ ] **Kelly-based multi-ticker allocation** — optimal capital distribution across simultaneous wheel positions

---

## License

MIT. Use it, fork it, improve it.

---

*Built by [Austin Tuttle](https://github.com/kingtutt52) — TopStep-funded trader, Lead AI/ML Engineer, Georgia Tech M.S. Data Science.*
