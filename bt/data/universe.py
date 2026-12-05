"""Build the list of tickers we research.

Universe = today's S&P 500 + today's Nasdaq-100 (scraped from Wikipedia)
         + SPDR sector ETFs + SPY + QQQ.

IMPORTANT LIMITATION: these are *current* index members. Companies that were
removed, went bankrupt or were acquired in the past are missing, so any
backtest on this universe has survivorship bias (it looks better than reality).
"""
import io
import urllib.request
from typing import Callable

import pandas as pd

from bt.config import EXTRA_TICKERS, SECTOR_ETFS
from bt.data import store

SP500_URL = "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies"
NDX_URL = "https://en.wikipedia.org/wiki/List_of_NASDAQ-100_companies"

# If a page returns fewer names than this, its layout probably changed and we
# would rather fail loudly than silently research a tiny universe.
MIN_SP500 = 400
MIN_NDX = 90


def fetch_html(url: str) -> str:
    """Download a web page. Wikipedia rejects requests with no User-Agent."""
    req = urllib.request.Request(url, headers={"User-Agent": "bt-research-terminal/0.1 (personal research)"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read().decode("utf-8")


def normalize_ticker(ticker: str) -> str:
    """Convert Wikipedia style to Yahoo style, e.g. 'BRK.B' -> 'BRK-B'."""
    return ticker.strip().upper().replace(".", "-")


def _column_from_tables(html: str, column: str) -> list[str]:
    """Return the values of `column` from the first HTML table that has it."""
    for table in pd.read_html(io.StringIO(html)):
        if column in table.columns:
            return [normalize_ticker(str(t)) for t in table[column].dropna()]
    raise ValueError(f"No table with a '{column}' column found")


def parse_sp500(html: str) -> list[str]:
    return _column_from_tables(html, "Symbol")


def parse_ndx(html: str) -> list[str]:
    return _column_from_tables(html, "Ticker")


def build_universe(fetch_html: Callable[[str], str] = fetch_html) -> pd.DataFrame:
    """Download both index lists, merge with the ETFs, save and return the table.

    Columns: ticker, in_sp500, in_ndx, is_etf. One row per ticker, sorted.
    """
    sp500 = set(parse_sp500(fetch_html(SP500_URL)))
    ndx = set(parse_ndx(fetch_html(NDX_URL)))
    if len(sp500) < MIN_SP500 or len(ndx) < MIN_NDX:
        raise ValueError(
            f"Universe too small (S&P 500: {len(sp500)}, Nasdaq-100: {len(ndx)}); "
            "the Wikipedia page layout may have changed."
        )

    etfs = set(SECTOR_ETFS) | set(EXTRA_TICKERS)
    tickers = sorted(sp500 | ndx | etfs)  # a set removes duplicates like AAPL
    df = pd.DataFrame(
        {
            "ticker": tickers,
            "in_sp500": [t in sp500 for t in tickers],
            "in_ndx": [t in ndx for t in tickers],
            "is_etf": [t in etfs for t in tickers],
        }
    )
    store.save_frame(df, "universe")
    return df


def load_universe() -> list[str]:
    """Tickers from the last saved universe (empty list if never built)."""
    df = store.load_frame("universe")
    return [] if df is None else list(df["ticker"])
