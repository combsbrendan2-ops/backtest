# Research Terminal & Backtester

A personal Bloomberg-style research terminal and a daily backtester, built around one
rule: **design a strategy on 2010–2024 data, freeze it, then test it once on 2025+.**
An honest result is the goal, even if the strategy loses to SPY.

> Status: Phase 1 (data pipeline) done. Engine, API, UI and research protocol come next.
> Design: [`docs/superpowers/specs/2026-12-05-research-terminal-design.md`](docs/superpowers/specs/2026-12-05-research-terminal-design.md)

## Setup

```bash
pip install -r requirements.txt
```

## Pull the data

```bash
python scripts/pull_data.py
```

The first run downloads everything (a few minutes). Later runs use the cache in `data/` and
only fetch days that are new. Useful flags: `--refresh` re-downloads everything, and
`--tickers AAPL,MSFT` pulls only a few tickers.
Each run prints a summary, lists **every failed download with its reason** (failed tickers
are left out, never filled in), and runs data-quality checks. Full reports are written to
`data/pull_report.csv` and `data/quality_report.parquet`.

## Tests

```bash
pytest            # offline unit tests (no network)
pytest -m live    # also checks our adjusted prices against Yahoo's (needs internet)
```

## Data sources

| Data | Source | Notes |
|---|---|---|
| Universe | Wikipedia: S&P 500 and Nasdaq-100 constituent tables, plus SPY, QQQ and the 11 SPDR sector ETFs | Current members only (see limitations) |
| Daily prices | Yahoo Finance via `yfinance`, from 2008-01-01 | Yahoo's prices come split-adjusted. We add the dividend (total-return) adjustment ourselves, and a test checks that our daily returns match Yahoo's adjusted close to about 0.0001%. |
| Macro | FRED public CSV (no API key): 10Y, 2Y, 3M T-bill, Fed Funds, 10Y–2Y, CPI, unemployment, VIX, high-yield spread | Re-downloaded at most once a day |
| Fundamentals | Yahoo snapshot (sector, market cap, P/E, ...) | Today's values only |

## Known limitations

- **Survivorship bias.** The universe is today's S&P 500 and Nasdaq-100 constituents, not a
  point-in-time list. Companies that were removed, went bankrupt, or were acquired before
  today are missing, so backtests suffer from survivorship bias and will tend to look better
  than reality.
- **Yahoo data is unofficial.** `yfinance` scrapes Yahoo Finance. It can break, rate-limit,
  or contain errors. The quality checks catch some problems but not all.
- **Fundamentals are a current snapshot**, not history. They are shown on the security page
  only and are never used in backtests (that would be lookahead).
- **FRED data is revised.** We use today's revised values, not what was known at the time.
