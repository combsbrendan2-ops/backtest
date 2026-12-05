"""Data-quality checks on raw cached prices.

Levels:
    error -> the data is wrong and must not be used (e.g. dates in the future)
    warn  -> worth a human look, but could be real (e.g. a 45% one-day crash)
"""
from dataclasses import dataclass
from datetime import date
from typing import Literal

import pandas as pd

from bt.config import BENCHMARK
from bt.data import store
from bt.data.prices import add_adjusted

JUMP_THRESHOLD = 0.40  # a one-day move bigger than 40% gets flagged
MAX_DIVIDEND_FRACTION = 0.25  # a dividend above 25% of price is suspicious
# SPY's dividend yield has been roughly 1-2.5% a year since 2008.
MIN_BENCHMARK_YIELD = 0.005
MAX_BENCHMARK_YIELD = 0.04
TOLERANCE = 1e-6
MIN_HISTORY_DAYS = 252  # less than a year of data is worth knowing about


@dataclass
class Issue:
    ticker: str
    level: Literal["error", "warn"]
    check: str
    message: str


def check_prices(ticker: str, raw: pd.DataFrame, calendar: pd.DatetimeIndex, today: date) -> list[Issue]:
    """Run every check on one ticker. `calendar` is the benchmark's (SPY's) dates."""
    issues: list[Issue] = []

    def add(level, check, message):
        issues.append(Issue(ticker, level, check, message))

    idx = raw.index
    # --- Dates -------------------------------------------------------------
    future = idx[idx >= pd.Timestamp(today)]
    if len(future):
        add("error", "future_dates", f"{len(future)} rows dated today or later, first {future[0].date()}")
    if idx.has_duplicates:
        add("error", "duplicate_dates", f"{idx.duplicated().sum()} duplicate dates")
    if not idx.is_monotonic_increasing:
        add("error", "unsorted", "dates are not in increasing order")

    # The remaining checks need clean, sorted, unique dates.
    df = raw[~idx.duplicated()].sort_index()
    prices = df[["open", "high", "low", "close"]]

    # --- Price sanity --------------------------------------------------------
    n_missing = int(prices.isna().any(axis=1).sum())
    if n_missing:
        add("error", "missing_values", f"{n_missing} rows with a missing open/high/low/close")
    if (prices <= 0).any().any():
        add("error", "nonpositive_price", "zero or negative prices found")
    top = df[["open", "close"]].max(axis=1)
    bottom = df[["open", "close"]].min(axis=1)
    bad_ohlc = (df["high"] < top * (1 - TOLERANCE)) | (df["low"] > bottom * (1 + TOLERANCE))
    if bad_ohlc.any():
        add("warn", "ohlc_inconsistent", f"{bad_ohlc.sum()} rows where high/low do not contain open/close")

    if len(df) < MIN_HISTORY_DAYS:
        add("warn", "short_history", f"only {len(df)} trading days of data")

    # --- Missing trading days -----------------------------------------------
    if len(df):
        expected = calendar[(calendar >= df.index[0]) & (calendar <= df.index[-1])]
        missing = expected.difference(df.index)
        if len(missing):
            add("warn", "missing_days", f"{len(missing)} benchmark trading days missing")

    # --- Splits and big moves ------------------------------------------------
    daily_move = (df["close"] / df["close"].shift(1) - 1).abs()
    big = daily_move > JUMP_THRESHOLD
    split_day = df["splits"] > 0
    for day in df.index[big & split_day]:
        add("error", "split_jump", f"{daily_move[day]:.0%} move on split day {day.date()}: split not adjusted")
    for day in df.index[big & ~split_day]:
        add("warn", "unexplained_jump", f"{daily_move[day]:.0%} move on {day.date()} with no split")

    # --- Dividends -----------------------------------------------------------
    div_fraction = df["dividends"] / df["close"].shift(1)
    for day in df.index[div_fraction > MAX_DIVIDEND_FRACTION]:
        add("warn", "dividend_sanity", f"dividend is {div_fraction[day]:.0%} of price on {day.date()}")

    return issues


def check_benchmark_dividends(raw: pd.DataFrame) -> Issue | None:
    """Sanity-check the dividend adjustment on the benchmark (SPY).

    Total return (with dividends) minus price return, per year, should be
    roughly SPY's dividend yield. If not, dividends are missing or wrong.
    """
    adj = add_adjusted(raw)
    years = (raw.index[-1] - raw.index[0]).days / 365.25
    total_cagr = (adj["adj_close"].iloc[-1] / adj["adj_close"].iloc[0]) ** (1 / years) - 1
    price_cagr = (raw["close"].iloc[-1] / raw["close"].iloc[0]) ** (1 / years) - 1
    implied_yield = total_cagr - price_cagr
    if MIN_BENCHMARK_YIELD <= implied_yield <= MAX_BENCHMARK_YIELD:
        return None
    return Issue(
        BENCHMARK, "error", "benchmark_dividends",
        f"implied dividend yield {implied_yield:.2%}/yr is outside "
        f"{MIN_BENCHMARK_YIELD:.1%}-{MAX_BENCHMARK_YIELD:.1%}: dividend data looks wrong",
    )


def check_all(tickers: list[str], today: date) -> pd.DataFrame:
    """Check every cached ticker against SPY's calendar; save and return all issues."""
    spy = store.load_frame(f"prices/{BENCHMARK}")
    calendar = spy.index if spy is not None else pd.DatetimeIndex([])
    issues: list[Issue] = []
    if spy is not None:
        benchmark_issue = check_benchmark_dividends(spy)
        if benchmark_issue:
            issues.append(benchmark_issue)
    for ticker in tickers:
        raw = store.load_frame(f"prices/{ticker}")
        if raw is not None:
            issues.extend(check_prices(ticker, raw, calendar, today))
    report = pd.DataFrame([vars(i) for i in issues], columns=["ticker", "level", "check", "message"])
    store.save_frame(report, "quality_report")
    return report
