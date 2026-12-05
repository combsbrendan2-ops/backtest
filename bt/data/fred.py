"""Download macro series from FRED (Federal Reserve Economic Data).

Uses FRED's public CSV endpoint, which needs no API key. FRED revises past
values, so instead of appending we re-download the whole (small) series at
most once per day.
"""
import io
import urllib.request
from datetime import date
from typing import Callable

import pandas as pd

from bt.data import store

FRED_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={series_id}"


def fetch_text(series_id: str) -> str:
    """Download one series as CSV text.

    Note: we deliberately send urllib's default User-Agent. FRED was observed
    to hang on browser-like User-Agent strings.
    """
    with urllib.request.urlopen(FRED_URL.format(series_id=series_id), timeout=60) as resp:
        return resp.read().decode("utf-8")


def parse_fred_csv(text: str, series_id: str) -> pd.Series:
    """Parse FRED CSV (date column + value column). Missing values are '.'."""
    df = pd.read_csv(io.StringIO(text), na_values=".")
    series = pd.Series(
        df.iloc[:, 1].astype(float).values,
        index=pd.DatetimeIndex(pd.to_datetime(df.iloc[:, 0]), name="date"),
        name=series_id,
    )
    return series


def update_series(
    series_id: str,
    today: date,
    fetch_text: Callable[[str], str] = fetch_text,
    refresh: bool = False,
) -> tuple[pd.Series, str]:
    """Return the series, downloading it unless it was already pulled today.

    Stored as a frame with a 'value' column and a 'pulled_on' column (the
    date we downloaded it), which is how we know the cache is fresh.
    """
    name = f"fred/{series_id}"
    cached = None if refresh else store.load_frame(name)
    if cached is not None and not cached.empty and cached["pulled_on"].iloc[0] == today.isoformat():
        return cached["value"].rename(series_id), "cached"

    series = parse_fred_csv(fetch_text(series_id), series_id)
    store.save_frame(pd.DataFrame({"value": series, "pulled_on": today.isoformat()}), name)
    return series, "full"


def load_series(series_id: str) -> pd.Series | None:
    """Cached series, or None if never downloaded."""
    cached = store.load_frame(f"fred/{series_id}")
    return None if cached is None else cached["value"].rename(series_id)
