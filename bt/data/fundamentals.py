"""A snapshot of basic company facts (sector, market cap, P/E, ...).

IMPORTANT: Yahoo only gives TODAY's values, not history. This snapshot is for
display on the security page only and must never be used in a backtest:
using today's P/E to pick stocks in 2015 would be lookahead.
"""
from datetime import date
from typing import Callable

import pandas as pd

from bt.data import store

REFRESH_DAYS = 7  # fundamentals change slowly; re-download weekly

# Our column name -> Yahoo's field name.
FIELDS = {
    "name": "shortName",
    "sector": "sector",
    "industry": "industry",
    "market_cap": "marketCap",
    "trailing_pe": "trailingPE",
    "forward_pe": "forwardPE",
    "dividend_yield": "dividendYield",
    "beta": "beta",
    "high_52w": "fiftyTwoWeekHigh",
    "low_52w": "fiftyTwoWeekLow",
}


def yahoo_info(ticker: str) -> dict:
    """Fetch Yahoo's info dictionary for one ticker."""
    import yfinance as yf

    return yf.Ticker(ticker).info or {}


def is_fresh(tickers: list[str], today: date) -> bool:
    """True if a snapshot newer than REFRESH_DAYS exists and covers all tickers."""
    cached = store.load_frame("fundamentals")
    if cached is None or cached.empty:
        return False
    age_days = (today - date.fromisoformat(cached["asof"].iloc[0])).days
    return age_days < REFRESH_DAYS and set(tickers) <= set(cached["ticker"])


def snapshot(
    tickers: list[str],
    today: date,
    info_fn: Callable[[str], dict] = yahoo_info,
    refresh: bool = False,
) -> pd.DataFrame:
    """Return the fundamentals table, downloading it if the cache is stale.

    A failure on one ticker is recorded in the 'error' column, never fatal.
    Missing fields are left empty (NaN); nothing is guessed.
    """
    if not refresh and is_fresh(tickers, today):
        return store.load_frame("fundamentals")

    rows = []
    for ticker in tickers:
        row = {"ticker": ticker, "asof": today.isoformat(), "error": None}
        try:
            info = info_fn(ticker)
            for ours, yahoos in FIELDS.items():
                row[ours] = info.get(yahoos)
        except Exception as exc:
            row["error"] = f"{type(exc).__name__}: {exc}"
        rows.append(row)

    df = pd.DataFrame(rows, columns=["ticker", "asof", *FIELDS, "error"])
    store.save_frame(df, "fundamentals")
    return df


def load_fundamentals() -> pd.DataFrame | None:
    return store.load_frame("fundamentals")
