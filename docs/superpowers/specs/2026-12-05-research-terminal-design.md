# Research Terminal & Backtester: Design

Date: 2026-12-05 · Status: draft, awaiting approval

## 1. Intent
A personal Bloomberg-style research terminal plus a backtester, built by a first-year
UMich Ross + CS student, who must be able to explain every line in interviews.
**What matters most is the research process** (train, then freeze, then one honest
out-of-sample test), not a strategy that wins. An honest result, including
underperformance, counts as success.

### Goals
- Reproducible data pipeline with a cache: one command pulls data, a second run uses the cache.
- A generic engine where the user can write **any custom strategy**, simple or complex.
- No lookahead, enforced by tests that run automatically on every strategy.
- A fast, functional local web terminal with TradingView-style charts, where backtests can be rerun from the UI.
- An honest results page and README.

### Non-goals
- Live trading, intraday data, real-time quotes.
- Point-in-time constituent data (a known limitation, documented).
- Hosting or deployment; everything runs on the user's laptop.

### Anti-goals (a failure even if the code works)
- Any fabricated data or results; any silently swallowed download failure.
- Any claim of "beats the market" that the out-of-sample numbers don't support.
- Changing the strategy after it has been frozen.
- Code too clever to explain.

## 2. Decisions (made with the user)
| Topic | Decision |
|---|---|
| Train window | 2010-01-01 → 2024-12-31 |
| Test window (OOS) | 2025-01-01 → today, run once on the frozen strategy |
| Price history | from 2008-01-01 (lookback warm-up) |
| Universe | current S&P 500 + Nasdaq-100 + SPDR sector ETFs (XLK, XLF, XLE, XLV, XLY, XLP, XLI, XLB, XLU, XLRE, XLC), plus SPY. Not point-in-time, so survivorship bias is stated in the README. |
| Price source | yfinance (unofficial; failures are reported per ticker, never hidden) |
| Macro source | FRED public CSV endpoint (no key): DGS10, DGS2, DTB3, FEDFUNDS, T10Y2Y, CPIAUCSL (shown YoY), UNRATE, VIXCLS, BAMLH0A0HYM2 |
| Fundamentals | yfinance snapshot on the security page only, labeled "as of <pull date>, not historical"; never used in backtests |
| Storage | Parquet files in `data/` (gitignored) |
| Fills | signal at close of day t, trade at the **open of t+1** |
| Positions | long/short; gross exposure (sum of absolute weights) ≤ 200% by default; leftover is cash earning 0 |
| Borrow fee | 0.5%/yr on short notional, accrued daily (parameter) |
| Costs | 5 bps commission + 5 bps slippage, each per dollar traded one-way (parameters) |
| Rebalance | parameter: daily / weekly / monthly; default monthly; holdings drift between rebalances |
| Lookahead enforcement | vectorized engine + automatic truncation test |
| Sharpe risk-free | daily 3-month T-bill (DTB3) |
| Stress costs | 2x (20 bps) and 5x (50 bps) total, train window only |
| Freeze | SHA-256 of strategy code + params + commit; test refuses on mismatch; every run logged |
| UI | Next.js (TypeScript) with TradingView **Lightweight Charts** + our own indicator panel |
| Architecture | **Fully local**: FastAPI (Python) serves data and runs backtests; Next.js UI calls it. `start.sh` launches both. No hosting. |

## 3. Approaches considered
**Lookahead:** (A) a loop calling the strategy on `data.loc[:t]`, which can't peek but is slow;
(B) a vectorized engine plus a truncation test, **chosen** because it is fast and still
enforced by tests; (C) both, the strongest guarantee but the most code.

**UI and hosting:** Vercel was considered and then dropped by the user in favor of running
everything locally. Locally: Streamlit + a chart wrapper (pure Python but limited chart control) and
FastAPI + plain HTML (no Node, but hard to grow) were rejected; **Next.js + FastAPI** was chosen
for TradingView-grade charts and backtests you can rerun from the UI. Supabase was rejected (key, 500 MB limit).

**Charts:** TradingView Advanced Charts needs a license application, so it was rejected for now.
Lightweight Charts (Apache 2.0) plus custom indicators was **chosen**.

## 4. Architecture
```
  yfinance ─┐                        ┌─> data/*.parquet (cache)
  FRED CSV ─┼─> bt/data (pull + QC) ─┤
  Wikipedia ┘                        └─> bt/engine + bt/strategies ─> research/ (train, freeze, OOS)
                                                   │
                                     api/ (FastAPI, localhost:8000)
                                     GET prices, macro, watchlist, results
                                     POST /backtest  (train window only, see §8)
                                                   │
                                     web/ (Next.js, localhost:3000)
```
The API is a thin layer: it only calls functions in `bt/`; it has no logic of its own.

### Folder layout
```
backtest/
  README.md · requirements.txt · start.sh
  bt/                         Python library (all logic)
    config.py                 dates, universe, cost defaults
    data/universe.py          builds ticker list (Wikipedia tables + ETF list) → data/universe.csv
    data/prices.py            yfinance download + Parquet cache
    data/fred.py              FRED CSV download + cache
    data/quality.py           data-quality checks
    data/store.py             save/load helpers (only place that touches files)
    engine/strategy.py        Strategy interface
    engine/backtest.py        engine
    engine/metrics.py         metrics
    strategies/               user strategies; examples: spy_buy_hold, momentum_12_1, vol_filter
  research/
    train.py · robustness.py · freeze.py · test_oos.py
    frozen/                   committed freeze manifests + run log
    results/                  generated results (JSON)
  scripts/pull_data.py
  api/main.py                 FastAPI routes (thin wrappers around bt/)
  tests/                      data layer, engine math, no-lookahead
  web/                        Next.js app (calls the local API)
    app/watchlist · app/security/[ticker] · app/macro · app/compare · app/results
    components/Chart.tsx      Lightweight Charts wrapper, panes, indicators
    lib/indicators.ts         SMA, EMA, RSI, MACD, Bollinger (client-side)
```

## 5. Phase 1: Data pipeline
- `python scripts/pull_data.py` builds the universe, downloads daily OHLCV (unadjusted) plus
  dividends and splits for each ticker from 2008-01-01, computes **total-return adjusted**
  open/high/low/close itself (so the method is explainable), and pulls FRED.
- Cache: one Parquet file per dataset. A second run loads from the cache, fetching only dates
  after the last cached date (incremental). `--refresh` forces a full re-pull.
- Failures: a per-ticker status table (ok / failed + reason) is printed and saved to
  `data/pull_report.csv`. Failed tickers are excluded from that run, never filled in.
- Quality checks (`quality.py`, which fail loudly or warn):
  - no dates after today, no duplicate dates, dates sorted;
  - missing days vs the SPY trading calendar (warn and report count per ticker);
  - prices > 0, high ≥ max(open, close), low ≤ min(open, close);
  - split sanity: a one-day raw move > 40% that lines up with a split event is expected; one
    that doesn't is flagged;
  - adjusted series has no jumps on split dates;
  - SPY total-return check: adjusted SPY return vs price-only return differs by roughly the dividend yield.
- **Acceptance:** the first run downloads everything; the second run makes no network calls for
  existing history (verified by a test that monkeypatches the downloader).

## 6. Phase 2: Engine
- **Strategy interface:** `def weights(data: MarketData, params: dict) -> pd.DataFrame`
  returns target weights (dates × tickers) using only rows ≤ each date. `MarketData` exposes
  adjusted OHLCV panels plus macro series aligned to trading days, with each FRED value
  available only from its release date onward (macro data is forward-filled, never back-filled).
- **Engine:** pick rebalance dates; take the strategy weights on those dates; enforce gross ≤ cap
  (scale down proportionally); execute at the next day's open; holdings drift with prices
  between rebalances; daily PnL = position returns + borrow fee + trading costs on |Δweight|.
- **Outputs:** daily equity, returns, weights, turnover, cost breakdown.
- **Metrics:** total and annualized return, annualized volatility, Sharpe (excess over DTB3),
  max drawdown, win rate (% of positive days, plus % of positive months), annual turnover,
  total costs paid. Always shown next to **SPY buy-and-hold total return** over the same window.
- **No-lookahead tests:**
  1. truncation test: for ~20 random dates t, weights at t from `data[:t]` equal weights at t
     from the full data; runs over every strategy in `bt/strategies/`;
  2. poison test: replace all data after t with NaN or huge values; the weights at t must not change;
  3. engine test: a "cheating" strategy that uses tomorrow's return must *fail* test 1
     (proves the test works);
  4. execution test: the trade from the signal at t only earns returns from the t+1 open onward.
- Unit tests for the math with tiny hand-computed examples.

## 7. Phase 3: Local web terminal (FastAPI + Next.js)
- `api/main.py` routes: `/universe`, `/prices/{ticker}`, `/macro`, `/watchlist`,
  `/results/{run}`, `POST /backtest` (strategy name + params + cost settings, **hard-capped
  to the train window**, so the UI can never run the test period), and `/strategies` (list).
- Pages:
  - **Watchlist:** a sortable table (last price, 1D/1M/YTD/1Y return, 1Y volatility, distance from high), user list saved in localStorage.
  - **Security:** candlesticks + volume panes, indicator panel (SMA/EMA/Bollinger overlays;
    RSI/MACD panes), log/linear toggle, range buttons, return/volatility/drawdown stats, fundamentals snapshot.
  - **Macro:** FRED series charts.
  - **Compare:** any ticker vs SPY, rebased to 100, plus relative strength and rolling beta/correlation.
  - **Backtest lab:** pick a strategy, edit params and costs, run on the train window, see equity vs SPY.
  - **Results:** the frozen OOS run, with equity vs SPY, drawdown, metrics table, turnover/cost report, robustness tables, limitations text.
- Drawing tools (trendlines) are a later add-on, not v1.
- `start.sh`: pull data (uses the cache) → start uvicorn → start `npm run dev` → print URLs.

## 8. Phase 4: Research protocol
1. **Train** (`research/train.py`): design and tune on 2010–2024 only. The test window is cut out
   of the data object itself (`MarketData.until("2024-12-31")`), so tuning code can't see it.
2. **Robustness** (`research/robustness.py`, train window only): a sweep of each parameter around
   its chosen value (a table plus a heatmap of Sharpe), and cost stress at 20 and 50 bps total.
   Reported as-is.
3. **Freeze** (`research/freeze.py`): writes `research/frozen/<name>_<timestamp>.json` with the
   strategy module path, params, SHA-256 of the strategy file and the engine files, and the train
   metrics. The user commits it (small commit, clear message) before going on.
4. **Test** (`research/test_oos.py`): checks that the hashes match and that the manifest is
   committed in git, otherwise it refuses to run. Runs 2025-01-01 → latest data once, with
   default costs, vs SPY. Appends to `research/frozen/run_log.csv` (timestamp, commit, data end date).
5. **Report:** the results page and README tables come straight from the generated JSON; they are never typed by hand.

## 9. Phase 5: Polish
README (architecture diagram, setup, OOS table, limitations, next steps), data-layer and
no-lookahead tests, API tests, and `start.sh`.

## 10. Limitations to state (README + results page)
Survivorship bias (current constituents); about 2 years of OOS is a small sample; possible regime
dependence; yfinance adjustments and errors; fundamentals not point-in-time; costs are flat
estimates; borrow fee is a flat assumption (hard-to-borrow names cost more); FRED macro uses
revised data, not first-release vintages.

## 11. Environment
This cloud session uses a "backtest" environment that allows Yahoo, FRED and Wikipedia, so the
pipeline is tested here against real data. The user runs the app on their laptop.
Dependencies approved: yfinance, pyarrow, lxml, fastapi, uvicorn; Next.js, React, TypeScript,
lightweight-charts. Anything else needs approval first.

## 12. Left to the builder
Exact JSON schemas, component styling (dense, dark, function over decoration), example
strategies' exact params, test fixtures (small synthetic price panels).

## 13. Calls made by the builder (please check)
- Rebalance dates are the last trading day of each week or month; trades fill at the next open.
- A ticker with no price on a day (not yet listed, or a data gap) can't be held: its weight is
  forced to 0, and the engine reports how often that happened.
- Total-return adjustment is computed by us from raw prices + dividends + splits, not taken
  from yfinance's auto_adjust, so it can be explained and tested.
- FRED values are lagged by one trading day before strategies see them (a cheap guard against
  same-day release timing). We don't model true release-date vintages; this is listed as a limitation.
- Example strategies shipped: SPY buy-and-hold, 12-1 momentum (long top / short bottom decile),
  SPY with a 200-day trend filter. They exist to test the engine; the strategy you freeze is your own.
- Default watchlist: SPY, QQQ and the sector ETFs.
- Build order: data → engine + tests → API → UI → research protocol → polish.
