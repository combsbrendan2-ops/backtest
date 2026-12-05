# Research Terminal & Backtester

A personal Bloomberg-style research terminal and daily backtester, built around one rule:
**design a strategy on 2010–2024 data, freeze it, then test it once on 2025 onward.**
The goal is an honest result, even if the strategy loses to SPY.

- **Terminal:** watchlist, security pages with TradingView-style charts and indicators, compare-to-SPY, macro (FRED), data status
- **Backtest Lab:** run any strategy on the train window with costs, always next to SPY buy-and-hold
- **Research protocol:** train → robustness → freeze (code fingerprinted and committed) → one out-of-sample test
- **No lookahead, enforced by tests** that run automatically on every strategy

## Quick start

```bash
pip install -r requirements.txt
./start.sh
```

`start.sh` pulls the data (the first run downloads everything, which takes a few minutes; later runs use the cache), starts the API on
`localhost:8000`, and starts the terminal on **http://localhost:3000**. Press **⌘K** (or `/`) anywhere to jump to a ticker.
You need Python 3.11+ and Node 20+.

## Architecture

```mermaid
flowchart LR
  subgraph Sources
    Y[Yahoo Finance<br/>yfinance]
    F[FRED CSV]
    W[Wikipedia<br/>index lists]
  end
  subgraph "bt/ (Python library: all logic lives here)"
    D[data/<br/>download · cache · quality checks]
    E[engine/<br/>MarketData · backtest loop · metrics · lookahead check]
    S[strategies/<br/>your strategies]
    R[research.py<br/>robustness · freeze · verdict]
    A[analytics.py<br/>stats · compare]
  end
  P[(data/*.parquet<br/>cache)]
  API[api/main.py<br/>FastAPI, thin]
  WEB[web/<br/>Next.js + Lightweight Charts]
  RS[research/*.py<br/>train · robustness · freeze · test_oos]

  Y & F & W --> D --> P --> E
  S --> E --> R --> RS
  E & A --> API --> WEB
```

```
backtest/
  bt/config.py           every date, ticker list and data source in one place
  bt/data/               universe, prices (+ dividend adjustment), fred, fundamentals, quality checks, pipeline
  bt/engine/             data.py (MarketData), backtest.py (the engine), metrics.py, lookahead.py
  bt/strategies/         spy_buy_hold, momentum, trend_filter (add your own here)
  bt/research.py         sensitivity, cost stress, freeze, verify, verdict
  bt/analytics.py        stats shown in the terminal
  api/main.py            HTTP endpoints for the UI (no logic of its own)
  web/                   Next.js app (pages in web/app, charts in web/components)
  research/              the protocol scripts + candidate.json
  scripts/pull_data.py   one-command data pull
  tests/                 Python tests (offline); web/lib/*.test.ts for the indicators
```

## How the engine avoids lookahead

1. A strategy is a function `weights(data, params) -> DataFrame` (one row per day, one column per ticker).
   Row *t* may only use data up to day *t*.
2. The engine only trades at the **next day's open**: a signal from the close of day *t* is filled at
   the open of *t+1*. A price jump overnight is never captured by the signal that "saw" it.
3. `tests/test_no_lookahead.py` runs **every registered strategy** twice for 20 random days *t*:
   once with data cut off at *t*, and once with every row after *t* replaced by garbage. If the
   weights on day *t* change, the test fails. A deliberately cheating strategy (buys what goes up
   tomorrow) is in the suite to prove the check works.
4. Macro (FRED) values are lagged one day before strategies can see them. Monthly series (CPI, unemployment,
   Fed Funds) are dated by the month they describe, so they are first moved to an estimated release date
   (1 month + 20 days later): November's unemployment rate is not visible until late December.
5. A day with a missing price never erases a move: positions are valued at the last known close, so a
   stock that falls 50% across a gap in the data costs the portfolio that 50% when trading resumes.

Costs: 5 bps commission + 5 bps slippage per dollar traded (one way), 0.5%/yr borrow fee on shorts,
gross exposure capped at 200%. Everything is a parameter. Running 100% SPY through the engine with no
costs reproduces SPY buy-and-hold to machine precision (tested).

## Writing your own strategy

Create `bt/strategies/my_idea.py`:

```python
NAME = "my_idea"
DESCRIPTION = "One sentence for the UI."
PARAMS = {"lookback": 60}

def weights(data, params):
    p = {**PARAMS, **params}
    ...  # use data.close, data.open, data.volume, data.macro, only backward-looking (shift, rolling)
    return weights_dataframe  # rows = data.dates, columns = data.tickers
```

Add it to `REGISTRY` in `bt/strategies/__init__.py`. Run `pytest`, and the no-lookahead tests
automatically include it. It then appears in the Backtest Lab.

## The research protocol

| Step | Command | What it does |
|---|---|---|
| 1. Train | edit `research/candidate.json`, run `python research/train.py` (or use the Lab) | Metrics on 2010–2024 only. The Lab's API refuses any end date after 2024-12-31. |
| 2. Robustness | `python research/robustness.py` | Each parameter at 0.5×–1.5×; costs at 1×, 2×, 5×. Train window only. |
| 3. Freeze | `python research/freeze.py`, then commit `research/frozen/freeze.json` | Saves the parameters, train metrics, robustness results, the exact ticker list, and SHA-256 fingerprints of every file that can change a result (strategy, engine, config, data adjustment and quality rules, universe, protocol). Refuses to overwrite. |
| 4. Test once | `python research/test_oos.py` | Refuses unless the freeze and every fingerprinted file are committed and unchanged, and the universe is the same. Runs 2025-01-01 → latest, writes `research/results/oos.json` (the Results page), and logs every run to `research/frozen/run_log.csv`. A re-run never overwrites the first result; it is saved as `oos_rerun_<time>.json` and counted on the Results page. |

## Results

**Out of sample: not run yet.** No strategy has been frozen. This section will be filled in from
`research/results/oos.json` after step 4, whatever the result.

For context only, here are the example strategies on the **train window** (2010-01-01 to 2024-12-31,
default costs, monthly rebalance, data through 2026-12-04). These are in-sample numbers and prove nothing about the future:

| | CAGR | Volatility | Sharpe | Max drawdown | Turnover/yr |
|---|---:|---:|---:|---:|---:|
| SPY buy & hold | 13.7% | 17.0% | 0.77 | −33.7% | — |
| `trend_filter` (SPY above 200-day average, else cash) | 8.5% | 12.8% | 0.61 | −26.1% | 1.7× |
| `momentum` (top 20 by 12-1 month return) | 34.0% | 27.4% | 1.16 | −42.2% | 7.6× |

The momentum number is almost certainly inflated by **survivorship bias**: it picks winners from a list of
companies that are, by construction, today's survivors (see below).

## Data

| Data | Source | Notes |
|---|---|---|
| Universe | Wikipedia: S&P 500 and Nasdaq-100 constituents, plus SPY, QQQ and the 11 SPDR sector ETFs (531 tickers) | Current members only |
| Daily prices | Yahoo Finance via `yfinance`, from 2008-01-01 | Yahoo's prices are split-adjusted. We add the dividend (total-return) adjustment ourselves, and a test checks that our daily returns match Yahoo's adjusted close to about 0.0001%. |
| Macro | FRED public CSV (no key): 10Y, 2Y, 3M T-bill, Fed Funds, 10Y–2Y, CPI, unemployment, VIX, HY spread | Re-downloaded at most once a day |
| Fundamentals | Yahoo snapshot (sector, market cap, P/E, …) | Today's values only; display only |

`python scripts/pull_data.py` lists every failed download with its reason and runs the quality checks:
future dates, duplicate dates, missing values, missing trading days, OHLC consistency, unadjusted splits,
unexplained jumps above 40%, oversized dividends, short histories, and SPY's implied dividend yield.
Nothing is ever filled in or patched by hand. Tickers with an error-level issue are excluded from backtests,
and the **Data** page shows everything.

Findings from the first full pull (2026-12-05): 0 download failures. **EXPE** is excluded because Yahoo
recorded its 2011 TripAdvisor spin-off and reverse split without adjusting the earlier prices. **AES** and
**TECH** currently have only one day of data on Yahoo, so they are effectively absent.

## Limitations

- **Survivorship bias.** The universe is today's S&P 500 and Nasdaq-100 constituents, not a
  point-in-time list. Companies that were removed, went bankrupt, or were acquired before today are
  missing, so backtests suffer from survivorship bias and will tend to look better than reality.
- **Small test sample.** The out-of-sample period is under two years, which is too short to separate skill from luck.
- **Regime dependence.** 2010–2024 was mostly a strong bull market.
- **Yahoo data is unofficial.** It can break, rate-limit, or contain errors (see the findings above).
- **Fundamentals are a current snapshot**, never used in backtests (that would be lookahead).
- **FRED data is revised.** We use today's values, not what was known at the time. Release dates for monthly series are estimated (1 month + 20 days), not exact.
- **Costs are flat estimates.** Execution assumes fills at the next open with no market impact.
- **Quality exclusions use the full history**, a small form of hindsight.

## Tests

```bash
pytest                           # 100+ offline tests: data layer, engine math, no-lookahead, research, API
pytest -m live                   # also checks real Yahoo and Wikipedia data
cd web && npm test               # indicator math (SMA, EMA, RSI, MACD, Bollinger)
cd web && npm run typecheck
```

## What I would do next

1. **Point-in-time universe.** Use historical index membership, including delisted names, to remove survivorship bias.
2. **Walk-forward validation.** Re-fit on rolling windows instead of a single train/test split, for more out-of-sample evidence.
3. **Statistical tests.** Bootstrap confidence intervals on Sharpe, and the deflated Sharpe ratio to account for how many variants were tried.
4. **Better cost model.** Slippage that scales with volatility and trade size, and real borrow rates.
5. **Fundamentals with real history** (e.g. SEC EDGAR filings) to research value and quality factors without lookahead.
6. **Chart drawing tools** (trendlines, annotations) in the security view.
