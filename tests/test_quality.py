"""Tests for data-quality checks. Each test breaks exactly one rule."""
from datetime import date

import pandas as pd

from bt.data import quality

DATES = pd.bdate_range("2024-01-01", periods=5)  # Mon Jan 1 .. Fri Jan 5
TODAY = date(2024, 1, 10)


def clean_frame() -> pd.DataFrame:
    closes = [100.0, 101.0, 102.0, 101.0, 103.0]
    return pd.DataFrame(
        {
            "open": closes,
            "high": [c + 1 for c in closes],
            "low": [c - 1 for c in closes],
            "close": closes,
            "volume": [1000.0] * 5,
            "dividends": [0.0] * 5,
            "splits": [0.0] * 5,
            "yahoo_adj_close": closes,
        },
        index=pd.DatetimeIndex(DATES, name="date"),
    )


def checks_found(df, calendar=DATES, today=TODAY) -> set[str]:
    return {i.check for i in quality.check_prices("AAA", df, calendar, today)}


def test_clean_frame_has_no_issues():
    assert checks_found(clean_frame()) - {"short_history"} == set()


def test_future_dates():
    df = clean_frame()
    df.index = pd.DatetimeIndex(list(DATES[:4]) + [pd.Timestamp("2024-02-01")], name="date")
    assert "future_dates" in checks_found(df)


def test_duplicate_dates():
    df = clean_frame()
    df.index = pd.DatetimeIndex(list(DATES[:4]) + [DATES[3]], name="date")
    assert "duplicate_dates" in checks_found(df)


def test_unsorted():
    df = clean_frame().iloc[[0, 2, 1, 3, 4]]
    assert "unsorted" in checks_found(df)


def test_nonpositive_price():
    df = clean_frame()
    df.loc[DATES[2], "close"] = 0.0
    assert "nonpositive_price" in checks_found(df)


def test_ohlc_inconsistent():
    df = clean_frame()
    df.loc[DATES[2], "high"] = 50.0  # high below close
    assert "ohlc_inconsistent" in checks_found(df)


def test_missing_days():
    df = clean_frame().drop(DATES[2])
    issues = quality.check_prices("AAA", df, DATES, TODAY)
    missing = [i for i in issues if i.check == "missing_days"]
    assert missing and missing[0].level == "warn" and "1" in missing[0].message


def test_split_jump():
    df = clean_frame()
    df.loc[DATES[3], ["open", "high", "low", "close"]] = [51.0, 52.0, 50.0, 51.0]
    df.loc[DATES[3], "splits"] = 2.0  # split day, but prices were NOT adjusted
    issues = quality.check_prices("AAA", df, DATES, TODAY)
    assert any(i.check == "split_jump" and i.level == "error" for i in issues)


def test_unexplained_jump():
    df = clean_frame()
    df.loc[DATES[3], ["open", "high", "low", "close"]] = [40.0, 41.0, 39.0, 40.0]
    issues = quality.check_prices("AAA", df, DATES, TODAY)
    assert any(i.check == "unexplained_jump" and i.level == "warn" for i in issues)


def test_dividend_sanity():
    df = clean_frame()
    df.loc[DATES[3], "dividends"] = 50.0  # 50% of the price: suspicious
    assert "dividend_sanity" in checks_found(df)


def test_missing_values():
    df = clean_frame()
    df.loc[DATES[2], "close"] = float("nan")
    issues = quality.check_prices("AAA", df, DATES, TODAY)
    assert any(i.check == "missing_values" and i.level == "error" for i in issues)


def test_benchmark_dividend_check():
    """Spec: SPY total return minus price return should be roughly its dividend yield."""
    days = pd.bdate_range("2020-01-01", "2023-12-31")
    df = pd.DataFrame(
        {c: 100.0 for c in ["open", "high", "low", "close", "yahoo_adj_close"]}
        | {"volume": 1.0, "dividends": 0.0, "splits": 0.0},
        index=pd.DatetimeIndex(days, name="date"),
    )
    assert quality.check_benchmark_dividends(df) is not None  # no dividends at all: suspicious
    quarter_ends = df.index[df.index.is_quarter_end]
    df.loc[quarter_ends, "dividends"] = 0.4  # ~1.6%/yr, a realistic SPY yield
    assert quality.check_benchmark_dividends(df) is None


def test_short_history():
    """A ticker with under a year of data (e.g. TECH: Yahoo had 1 row) is flagged."""
    issues = quality.check_prices("AAA", clean_frame(), DATES, TODAY)
    short = [i for i in issues if i.check == "short_history"]
    assert short and short[0].level == "warn"
