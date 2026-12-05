# Phase 1: Data Pipeline Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** One command (`python scripts/pull_data.py`) downloads and caches daily prices for the universe + SPY, FRED macro series, and a fundamentals snapshot, runs data-quality checks, and a second run uses the cache.

**Architecture:** A small Python package `bt/data/`. Every network call goes through an injectable downloader function so tests run offline with fakes. Raw Yahoo data is stored as Parquet in `data/`; total-return adjusted prices are computed on load, so a new dividend never leaves a stale adjusted series on disk.

**Tech Stack:** Python 3.13, pandas, numpy, pyarrow, yfinance, lxml, pytest. FRED via stdlib `urllib` (no API key).

**Spec:** `docs/superpowers/specs/2026-12-05-research-terminal-design.md` (sections 2, 5, 10, 13)

**Roadmap (separate plans, written when the previous phase ships):** Phase 2 engine + no-lookahead tests → Phase 3 FastAPI → Phase 4 Next.js UI → Phase 5 research protocol (train/freeze/OOS/results) → Phase 6 polish (README, start.sh).

## Global Constraints
- Price history starts `2008-01-01`. Train `2010-01-01`–`2024-12-31`. Test from `2025-01-01`.
- Universe = current S&P 500 + Nasdaq-100 + `XLK XLF XLE XLV XLY XLP XLI XLB XLU XLRE XLC` + `SPY` (+ `QQQ` for the default watchlist). De-duplicated.
- Only approved deps: pandas, numpy, pyarrow, yfinance, lxml, pytest (fastapi/uvicorn come in Phase 3).
- Never fabricate or fill data. Every failed download is recorded with its reason in `data/pull_report.csv` and printed.
- `data/` is gitignored. All file I/O goes through `bt/data/store.py`.
- Unit tests make no network calls. Live tests are marked `@pytest.mark.live` and skipped unless run with `-m live`.
- Every module starts with a docstring saying what it does and why; non-obvious lines get a comment. Readability beats cleverness.
- **Verified fact (2026-12-05):** yfinance `history(auto_adjust=False)` returns OHLC that is already **split-adjusted** but **not dividend-adjusted**; the index is tz-aware (America/New_York). Our adjustment therefore applies dividends only.

## Review Focus
1. Tickers with dots (Wikipedia `BRK.B`, `BF.B`) must become Yahoo's `BRK-B`, `BF-B`; otherwise the download silently fails → test in Task 2.
2. Pulling during market hours returns a partial bar for today. Rows dated today or later must be dropped, so only completed days are stored → test in Task 3.
3. A split that happens after a ticker was cached rescales Yahoo's whole history. The overlap check must detect the mismatch and refetch the full history instead of appending → test in Task 3.
4. A ticker that is delisted or renamed (empty or erroring download) must show up as `failed` in the report and must not crash the run → test in Task 5.
5. Tickers in both indexes (AAPL, MSFT) are stored once → test in Task 2.

---

### Task 1: Project skeleton, config, store

**Files:**
- Create: `requirements.txt`, `pytest.ini`, `bt/__init__.py`, `bt/config.py`, `bt/data/__init__.py`, `bt/data/store.py`
- Test: `tests/test_store.py`

**Interfaces:**
- Produces: `bt.config` constants `DATA_DIR: Path` (repo/`data`, overridable by env var `BT_DATA_DIR`), `PRICE_START="2008-01-01"`, `TRAIN_START`, `TRAIN_END`, `TEST_START`, `BENCHMARK="SPY"`, `SECTOR_ETFS: list[str]`, `EXTRA_TICKERS=["SPY","QQQ"]`, `FRED_SERIES: dict[str,str]` (id → label for DGS10, DGS2, DTB3, FEDFUNDS, T10Y2Y, CPIAUCSL, UNRATE, VIXCLS, BAMLH0A0HYM2).
- Produces: `store.save_frame(df, name: str) -> Path`, `store.load_frame(name: str) -> pd.DataFrame | None` (None if missing), `store.path_for(name) -> Path` (`DATA_DIR/<name>.parquet`; names may contain `/`, for example `prices/AAPL`).

- [ ] **Step 1:** `requirements.txt` pins nothing more than `pandas numpy pyarrow yfinance lxml pytest`. `pytest.ini` registers the `live` marker and sets `addopts = -m "not live"`.
- [ ] **Step 2: Failing tests** in `tests/test_store.py`: `test_roundtrip` (save, then load gives an equal frame, DatetimeIndex preserved), `test_missing_returns_none`, `test_nested_name_creates_dirs`. Use the `tmp_path` + `monkeypatch.setenv("BT_DATA_DIR", ...)` fixture; `store` must read `DATA_DIR` at call time, not import time.
- [ ] **Step 3:** Run `pytest tests/test_store.py -v` → FAIL (module missing).
- [ ] **Step 4:** Implement config + store.
- [ ] **Step 5:** Run again → PASS. Commit `feat(data): project skeleton, config and parquet store`.

### Task 2: Universe

**Files:** Create `bt/data/universe.py`; Test `tests/test_universe.py`

**Interfaces:**
- Produces: `normalize_ticker(t: str) -> str` (strip, upper, `.`→`-`); `parse_sp500(html: str) -> list[str]` (first table, `Symbol` column); `parse_ndx(html: str) -> list[str]` (the table that has a `Ticker` column); `build_universe(fetch_html: Callable[[str], str]) -> pd.DataFrame` with columns `ticker, in_sp500, in_ndx, is_etf`, sorted and unique, saved to store name `universe`. `load_universe() -> list[str]`.
- URLs: `https://en.wikipedia.org/wiki/List_of_S%26P_500_companies`, `https://en.wikipedia.org/wiki/Nasdaq-100`. The default `fetch_html` uses urllib with a descriptive User-Agent (Wikipedia blocks blank UAs).

- [ ] **Step 1: Failing tests** with tiny inline HTML tables: `test_normalize_dot_ticker` (`"BRK.B"`→`"BRK-B"`), `test_parse_sp500`, `test_parse_ndx_finds_ticker_table` (the HTML has an unrelated first table), `test_build_universe_dedupes_and_flags` (AAPL in both lists appears once with both flags True; SPY/QQQ/XLK present with `is_etf` True), `test_build_universe_raises_if_list_too_small` (fewer than 400 S&P names or 90 NDX names → `ValueError`, so a page-layout change fails loudly).
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement using `pd.read_html(io.StringIO(html))`. **Step 4:** Run → PASS.
- [ ] **Step 5:** Commit `feat(data): build universe from S&P 500, Nasdaq-100 and sector ETFs`.

### Task 3: Prices: download, cache, adjust

**Files:** Create `bt/data/prices.py`; Test `tests/test_prices.py`

**Interfaces:**
- Raw frame schema (stored at `prices/<TICKER>`): tz-naive `DatetimeIndex` named `date`, columns `open high low close volume dividends splits yahoo_adj_close` (float).
- `Downloader = Callable[[str, str, str], pd.DataFrame]` (ticker, start, end_exclusive) → raw schema. `yahoo_downloader` is the real one: `yf.Ticker(t).history(start, end, auto_adjust=False, actions=True)`, renames columns, converts the index to tz-naive dates, raises `DownloadError` if empty.
- `update_ticker(ticker, today: date, downloader=yahoo_downloader, refresh=False) -> tuple[pd.DataFrame, str]` returns (raw frame, status), where status ∈ `"cached" | "updated" | "full"`.
- `add_adjusted(raw) -> pd.DataFrame` adds `adj_open adj_high adj_low adj_close`.
- `load_prices(ticker) -> pd.DataFrame` = `add_adjusted(load_frame(...))`.
- `last_completed_day(today) -> date` = the previous weekday before `today`.

**Rules:**
- Cache is fresh if its last date ≥ `last_completed_day(today)`, in which case there is no download. Holidays cause at most one harmless extra fetch.
- Incremental: download from (last cached date − 5 days) through `today` (exclusive). If the overlapping `close` values differ by more than 1e-6 relative (a new split rescaled history), discard and do a full refetch from `PRICE_START`: status `"full"`.
- Always drop rows with date ≥ `today` (partial or future bars).
- Dividend adjustment (same method as CRSP/Yahoo): for each ex-dividend date d with prior close C, all rows before d are multiplied by `(1 - D/C)`. Cumulative factor = reverse cumulative product, applied to open, high, low and close.

- [ ] **Step 1: Failing tests** with a `FakeDownloader` that records calls:
  - `test_first_run_downloads_full_history` (start == `"2008-01-01"`, status `"full"`).
  - `test_second_run_uses_cache` (same `today`, so zero downloader calls, status `"cached"`). **This is the Phase 1 acceptance test.**
  - `test_incremental_appends_new_days`.
  - `test_overlap_mismatch_triggers_full_refetch` (fake returns history ÷2 on the second call).
  - `test_drops_today_and_future_rows`.
  - `test_dividend_adjustment_hand_example`: closes `[100,100,100]`, a $1 dividend on day 3, so `adj_close == [99, 99, 100]`, and adjusted total return day2→day3 equals `(100+1)/100 - 1`.
  - `test_adjusted_matches_yahoo_adj_close` (`@pytest.mark.live`: AAPL and SPY, max relative difference < 0.5% over 2010-2024).
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** `pytest tests/test_prices.py -v` → PASS; `pytest -m live tests/test_prices.py -v` → PASS (report the actual max diff).
- [ ] **Step 5:** Commit `feat(data): cached price download with dividend total-return adjustment`.

### Task 4: Data-quality checks

**Files:** Create `bt/data/quality.py`; Test `tests/test_quality.py`

**Interfaces:**
- `@dataclass Issue(ticker: str, level: Literal["error","warn"], check: str, message: str)`
- `check_prices(ticker, raw: pd.DataFrame, calendar: pd.DatetimeIndex, today: date) -> list[Issue]`, where `calendar` = SPY's dates.
- `check_all(tickers, today) -> pd.DataFrame` (all issues, saved to `quality_report`).

**Checks (check name → level):**
`future_dates` → error (any date ≥ today); `duplicate_dates` → error; `unsorted` → error; `nonpositive_price` → error; `ohlc_inconsistent` (high < max(open,close) or low > min(open,close), tolerance 1e-6) → warn; `missing_days` (SPY dates inside the ticker's own first–last range that are absent; message gives count) → warn if > 0; `split_jump` (|close/prev_close − 1| > 0.40 on a split date means Yahoo's split adjustment failed) → error; `unexplained_jump` (> 0.40 move on a non-split day) → warn, since real crashes happen and this is for human review; `dividend_sanity` (dividend > 25% of prior close) → warn.

- [ ] **Step 1: Failing tests:** one test per check using a 5-row synthetic frame that triggers exactly that check, plus `test_clean_frame_has_no_issues`.
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** Run → PASS.
- [ ] **Step 5:** Commit `feat(data): data-quality checks`.

### Task 5: FRED, fundamentals snapshot, and the one-command pull

**Files:** Create `bt/data/fred.py`, `bt/data/fundamentals.py`, `bt/data/pipeline.py`, `scripts/pull_data.py`; Test `tests/test_fred.py`, `tests/test_pipeline.py`

**Interfaces:**
- `fred.parse_fred_csv(text: str, series_id: str) -> pd.Series` (float, `"."` → NaN, DatetimeIndex). `fred.update_series(series_id, today, fetch_text=default, refresh=False) -> tuple[pd.Series, str]`, stored at `fred/<ID>`. Fresh if pulled today: store a `pulled_on` value alongside, since FRED dates lag by design. URL `https://fred.stlouisfed.org/graph/fredgraph.csv?id=<ID>`. **Do not send a browser User-Agent** (verified: FRED hangs on it).
- `fundamentals.snapshot(tickers, today, info_fn=default) -> pd.DataFrame`, columns `ticker asof name sector industry market_cap trailing_pe forward_pe dividend_yield beta high_52w low_52w`, stored at `fundamentals`. Refreshed if older than 7 days. Missing fields stay NaN; a failure on one ticker is recorded, never fatal.
- `pipeline.pull_all(today, refresh=False, tickers=None, downloader=..., fred_fetch=..., info_fn=..., html_fetch=...) -> pd.DataFrame` builds the report (`ticker status rows first_date last_date message`), writes `pull_report`, and runs `check_all`. SPY is pulled first; if SPY fails, raise, because everything depends on it.
- `scripts/pull_data.py` takes CLI flags `--refresh` and `--tickers AAPL,MSFT` (subset for quick runs) and prints counts of cached/updated/full/failed, the failed tickers with reasons, and the quality error/warn counts. Exit code 1 if SPY fails or any quality `error` exists.

- [ ] **Step 1: Failing tests:** `test_parse_fred_csv_handles_dots`; `test_fred_second_run_cached`; `test_pull_all_records_failed_ticker` (fake downloader raises for `ZZZZ`; the report shows `failed` with the message; other tickers are `full`); `test_pull_all_second_run_no_network` (fakes record zero calls on the second run with the same `today`); `test_spy_failure_raises`.
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** Run the full suite `pytest -v` → PASS.
- [ ] **Step 5: Live acceptance.** Run `python scripts/pull_data.py --tickers SPY,AAPL,BRK-B,XLK`, then run it again; the second run must print 4 `cached`. Then run `python scripts/pull_data.py` for the full universe and **report the real counts and every failure to the user, unedited**. Run it once more and confirm everything is `cached`.
- [ ] **Step 6:** Commit `feat(data): FRED, fundamentals snapshot and one-command pull`.

### Task 6: README stub with the limitations note

**Files:** Create `README.md`

- [ ] **Step 1:** Write the sections: what this is (2 lines), setup (`pip install -r requirements.txt`), `python scripts/pull_data.py`, the data sources, and a **Known limitations** section that states verbatim: *"The universe is today's S&P 500 and Nasdaq-100 constituents, not a point-in-time list. Companies that were removed, went bankrupt, or were acquired before today are missing, so backtests suffer from survivorship bias and will tend to look better than reality."* Also note that Yahoo data is unofficial and that fundamentals are a current snapshot only.
- [ ] **Step 2:** Commit `docs: README with setup and survivorship-bias note`.
