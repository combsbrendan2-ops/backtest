"""Download, cache and adjust daily prices.

How the cache works
-------------------
* Raw Yahoo data for each ticker is stored at data/prices/<TICKER>.parquet.
* If the cache already contains the newest trading day, we do not touch the
  network at all ("cached"). The pipeline passes SPY's newest date as
  `fresh_through`, so market holidays don't trigger useless re-downloads.
* Otherwise we download only recent days ("updated"), re-downloading a few
  overlapping days as a check. If those overlapping prices changed, Yahoo has
  rescaled the history (usually a new stock split), so we refetch everything
  ("full").
* Rows dated today or later are always dropped: during market hours Yahoo
  returns a partial bar for today, and we only want completed days.

About adjustments
-----------------
Yahoo's OHLC is already adjusted for splits but NOT for dividends (verified on
AAPL's 2020 4-for-1 split). We compute total-return prices ourselves in
`add_adjusted`, on load, so a new dividend never leaves stale data on disk.
"""
from datetime import date, timedelta
from typing import Callable

import pandas as pd

from bt.config import PRICE_START
from bt.data import store

# (ticker, start "YYYY-MM-DD", end "YYYY-MM-DD" exclusive) -> raw price frame
Downloader = Callable[[str, str, str], pd.DataFrame]

RAW_COLUMNS = ["open", "high", "low", "close", "volume", "dividends", "splits", "yahoo_adj_close"]
OVERLAP_DAYS = 5  # how many calendar days to re-download as a consistency check
OVERLAP_TOLERANCE = 1e-6  # relative change in close that counts as "history changed"


class DownloadError(Exception):
    """Raised when a ticker's data could not be downloaded."""


def yahoo_downloader(ticker: str, start: str, end: str) -> pd.DataFrame:
    """Download raw daily data from Yahoo Finance via yfinance."""
    import yfinance as yf  # imported here so offline tests never need it

    try:
        hist = yf.Ticker(ticker).history(start=start, end=end, auto_adjust=False, actions=True)
    except Exception as exc:  # yfinance raises many different error types
        raise DownloadError(f"{type(exc).__name__}: {exc}") from exc
    if hist is None or hist.empty:
        raise DownloadError("Yahoo returned no rows (delisted or renamed ticker?)")

    df = hist.rename(
        columns={
            "Open": "open",
            "High": "high",
            "Low": "low",
            "Close": "close",
            "Volume": "volume",
            "Dividends": "dividends",
            "Stock Splits": "splits",
            "Adj Close": "yahoo_adj_close",
        }
    )
    # Yahoo timestamps are midnight New York time; keep just the calendar date.
    df.index = pd.DatetimeIndex(df.index.tz_localize(None).normalize(), name="date")
    return df[RAW_COLUMNS].astype(float)


def last_completed_day(today: date) -> date:
    """The most recent weekday strictly before `today`.

    Market holidays are not modelled; on the day after a holiday this just
    causes one extra (harmless) download.
    """
    day = today - timedelta(days=1)
    while day.weekday() >= 5:  # 5 = Saturday, 6 = Sunday
        day -= timedelta(days=1)
    return day


def _download(downloader: Downloader, ticker: str, start: str, today: date) -> pd.DataFrame:
    """Download [start, today) and drop any row dated today or later."""
    df = downloader(ticker, start, today.isoformat())
    df = df[df.index < pd.Timestamp(today)]
    return df[~df.index.duplicated(keep="last")].sort_index()


def update_ticker(
    ticker: str,
    today: date,
    downloader: Downloader = yahoo_downloader,
    refresh: bool = False,
    fresh_through: date | None = None,
) -> tuple[pd.DataFrame, str]:
    """Bring one ticker's cache up to date. Returns (raw frame, status).

    status is "cached" (no download), "updated" (new days appended),
    "no_new_data" (downloaded, nothing newer) or "full" (whole history).

    fresh_through: the newest trading day we expect data for. Defaults to the
    last weekday before today; the pipeline passes SPY's latest date instead,
    which correctly handles market holidays.
    """
    name = f"prices/{ticker}"
    cached = None if refresh else store.load_frame(name)
    if fresh_through is None:
        fresh_through = last_completed_day(today)

    if cached is not None and not cached.empty:
        if cached.index.max().date() >= fresh_through:
            return cached, "cached"

        start = (cached.index.max() - timedelta(days=OVERLAP_DAYS)).date().isoformat()
        new = _download(downloader, ticker, start, today)
        if new.empty:
            # Never overwrite good cached history with nothing.
            raise DownloadError("Update download returned no completed days")
        overlap = cached.index.intersection(new.index)
        old_close = cached.loc[overlap, "close"]
        new_close = new.loc[overlap, "close"]
        history_changed = ((new_close / old_close - 1).abs() > OVERLAP_TOLERANCE).any()

        if not history_changed:
            if new.index.max() <= cached.index.max():
                return cached, "no_new_data"  # Yahoo has nothing newer yet
            combined = pd.concat([cached[cached.index < new.index.min()], new])
            store.save_frame(combined, name)
            return combined, "updated"
        # Otherwise fall through to a full refetch below.

    full = _download(downloader, ticker, PRICE_START, today)
    if full.empty:
        raise DownloadError("No completed trading days returned")
    store.save_frame(full, name)
    return full, "full"


def add_adjusted(raw: pd.DataFrame) -> pd.DataFrame:
    """Add total-return adjusted columns adj_open/high/low/close.

    Method (same as CRSP and Yahoo): on each ex-dividend day d with dividend D
    and prior close C, every price *before* d is multiplied by (1 - D / C).
    Then the adjusted price series behaves as if dividends were reinvested.
    """
    df = raw.copy()
    # Last known close before each day (ffill skips over any missing closes,
    # so a gap right before an ex-date can't make us silently drop a dividend).
    prior_close = df["close"].ffill().shift(1)
    # Per-day ratio: 1 on normal days, (1 - D/C) on ex-dividend days.
    ratio = (1 - df["dividends"] / prior_close).fillna(1.0)
    # Factor for day i = product of ratios of all LATER days.
    # Reverse cumulative product, then shift so day i excludes its own ratio.
    factor = ratio[::-1].cumprod()[::-1].shift(-1).fillna(1.0)
    for col in ["open", "high", "low", "close"]:
        df[f"adj_{col}"] = df[col] * factor
    return df


def load_prices(ticker: str) -> pd.DataFrame | None:
    """Cached raw prices for a ticker plus adjusted columns (None if not cached)."""
    raw = store.load_frame(f"prices/{ticker}")
    return None if raw is None else add_adjusted(raw)
