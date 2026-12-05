# Phases 2–4: Engine, API, Terminal UI Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

**Goal:** A no-lookahead backtest engine with costs, a FastAPI layer, and a professional (Vercel/Geist-style) Next.js terminal.

**Architecture:** Strategies compute target weights for all dates at once (vectorized). The engine keeps the accounts with a simple day-by-day numpy loop, because weights drift between rebalances, which makes the accounting path-dependent. Signals at the close of day t fill at the open of t+1. FastAPI only wraps `bt/`. Next.js calls the API.

**Tech:** pandas/numpy, pytest, fastapi, uvicorn, Next.js 16 + React 19 + TypeScript, lightweight-charts 5. Plain CSS Modules (no Tailwind, so no unapproved dependency). Geist font via `next/font/google`.

**Spec:** `docs/superpowers/specs/2026-12-05-research-terminal-design.md` §6, §7

## Global Constraints
- Defaults: commission 5 bps + slippage 5 bps per dollar traded one-way; borrow 0.5%/yr on shorts; max gross 2.0; rebalance monthly; Sharpe risk-free = DTB3.
- No lookahead: signals use data ≤ t, trades at open t+1. Tests enforce this for every registered strategy.
- The API's `/backtest` refuses any end date after `TRAIN_END` (2024-12-31).
- Macro data is lagged one trading day before strategies see it.
- No fabricated numbers anywhere in the UI. Missing data shows "—".

## Review Focus
1. A ticker with no price on a trade day (IPO later, delisted) → weight forced to 0 and counted in `result.blocked_trades`.
2. A strategy returning weights for tickers or dates the data doesn't have → realigned, extra entries dropped.
3. Weights that are all NaN or all zero → the portfolio stays in cash, no crash.
4. A backtest window shorter than one rebalance period → still runs, metrics finite or NaN, never an exception.
5. API asked for an unknown ticker or strategy → 404 with a clear message.

---

### Task 1: MarketData (`bt/engine/data.py`, `tests/test_engine_data.py`)
- `MarketData(open, high, low, close, volume, macro)`: wide DataFrames (dates × tickers), adjusted prices; macro has dates × series columns, already lagged by 1 day.
- `MarketData.until(ts) -> MarketData` (rows ≤ ts) and `.tickers`, `.dates`.
- `load_market_data(tickers=None, start=PRICE_START, end=None) -> MarketData` from the cache (adj_* columns). Macro: FRED series forward-filled onto SPY's dates, then shifted 1 day.
- `synthetic_market_data(n_tickers=20, n_days=800, seed=0) -> MarketData` for tests (random walks, deterministic).
- Tests: `test_until_truncates_all_panels`, `test_macro_is_lagged_one_day`, `test_synthetic_is_deterministic`.

### Task 2: Strategy interface + examples (`bt/strategies/`, `tests/test_strategies.py`)
- A strategy is a module that defines `NAME: str`, `DESCRIPTION: str`, `PARAMS: dict` (defaults) and `weights(data: MarketData, params: dict) -> pd.DataFrame` (dates × tickers).
- `bt/strategies/__init__.py`: `REGISTRY: dict[str, module]`, `get(name)`.
- Examples: `spy_buy_hold` (100% SPY), `momentum` (12-1 month return, long top `top_n`, short bottom `bottom_n`, equal weight, `gross` param), `trend_filter` (SPY when close > `sma_days` SMA else cash).
- Tests: weights shapes, momentum longs the best performer, trend filter is in cash in a falling market.

### Task 3: Engine (`bt/engine/backtest.py`, `tests/test_backtest.py`)
- `@dataclass Costs(commission_bps=5.0, slippage_bps=5.0, borrow_annual=0.005)`.
- `rebalance_dates(dates, freq: Literal["D","W","M"]) -> DatetimeIndex` (last trading day of each period).
- `run_backtest(data, weights_fn, params, start, end, freq="M", costs=Costs(), max_gross=2.0) -> BacktestResult` with fields `returns: Series`, `equity: Series`, `weights: DataFrame` (held at close), `turnover: Series`, `costs: Series`, `blocked_trades: int`.
- Daily step for day d: overnight return on held weights → if d follows a signal day: trade to target (cost = turnover × (comm+slip)) → intraday return → borrow fee = short gross × borrow/252. Weights drift with prices.
- Tests (hand-computed): `test_single_asset_buy_hold_matches_price_return`, `test_costs_charged_on_turnover`, `test_trade_fills_next_open` (a jump between close t and open t+1 is NOT earned by a signal from t), `test_gross_capped`, `test_missing_price_blocks_trade`, `test_borrow_fee_on_shorts`, `test_all_zero_weights_is_cash`.

### Task 4: Metrics (`bt/engine/metrics.py`, `tests/test_metrics.py`)
- `compute_metrics(returns, rf_daily=None, turnover=None, costs=None) -> dict`: total_return, cagr, volatility, sharpe, max_drawdown, win_rate_days, win_rate_months, annual_turnover, total_costs.
- `drawdown(equity) -> Series`. `benchmark_returns(data, start, end) -> Series` (SPY total return).
- Tests with hand values (constant 0.1% a day; a known drawdown series).

### Task 5: No-lookahead tests (`tests/test_no_lookahead.py`)
- `assert_no_lookahead(strategy_module, data, n_checks=20)` in `bt/engine/lookahead.py`: for random t, weights at t from `data.until(t)` == weights at t from the full data; and with data after t poisoned (×1000 / NaN), the weights at t are unchanged.
- Parametrized over every strategy in REGISTRY. `test_cheating_strategy_is_caught` (uses tomorrow's return → must raise AssertionError).

### Task 6: API (`api/main.py`, `tests/test_api.py`), deps fastapi+uvicorn (approved)
- Data is loaded once at startup (cached in-process). Routes: `GET /api/universe`, `GET /api/prices/{ticker}?start=`, `GET /api/summary` (watchlist stats for all tickers), `GET /api/macro`, `GET /api/fundamentals/{ticker}`, `GET /api/strategies`, `POST /api/backtest`, `GET /api/results` (frozen OOS results, if they exist), `GET /api/health`.
- Tests use FastAPI TestClient with a synthetic data dir.

### Task 7: Web UI (`web/`)
- Layout: top nav (logo, page links, ⌘K ticker search), a dark Geist theme, 1px borders `#1f1f1f`, monospace tabular numbers, green/red only for P&L.
- Pages: `/` Watchlist (sortable table, sparklines, sector ETF heat strip), `/security/[ticker]` (candles + volume, indicator toggles SMA/EMA/BB/RSI/MACD, range buttons, log scale, stats + fundamentals cards), `/compare` (ticker vs SPY rebased, relative strength, rolling 63d beta/correlation), `/macro` (series grid), `/lab` (strategy picker, params, costs, freq, run → equity vs SPY, drawdown, metrics, turnover/costs), `/results` (frozen OOS report; empty state until it exists).
- `lib/indicators.ts` with unit-tested pure functions (sma, ema, rsi, macd, bollinger), using node's built-in test runner (`node --test`), no new dep.

### Task 8: start.sh + README update
