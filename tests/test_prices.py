"""Tests for downloading, caching and adjusting prices (offline, fake downloader)."""
from datetime import date

import numpy as np
import pandas as pd
import pytest

from bt.data import prices, store


def make_raw(dates, closes, dividends=None, splits=None) -> pd.DataFrame:
    """Build a frame in the raw schema that prices.py stores."""
    closes = np.asarray(closes, dtype=float)
    n = len(closes)
    return pd.DataFrame(
        {
            "open": closes,
            "high": closes,
            "low": closes,
            "close": closes,
            "volume": np.full(n, 1000.0),
            "dividends": np.zeros(n) if dividends is None else np.asarray(dividends, float),
            "splits": np.zeros(n) if splits is None else np.asarray(splits, float),
            "yahoo_adj_close": closes,
        },
        index=pd.DatetimeIndex(dates, name="date"),
    )


class FakeDownloader:
    """Stands in for Yahoo. Serves rows from a 'true' history and records calls."""

    def __init__(self, history: pd.DataFrame):
        self.history = history
        self.calls = []

    def __call__(self, ticker, start, end):
        self.calls.append((ticker, start, end))
        h = self.history
        return h[(h.index >= pd.Timestamp(start)) & (h.index < pd.Timestamp(end))].copy()


# Business days from 2024-01-01 (Mon) to 2024-01-12 (Fri).
DATES = pd.bdate_range("2024-01-01", "2024-01-12")
HISTORY = make_raw(DATES, np.arange(100, 100 + len(DATES)))


def test_first_run_downloads_full_history(data_dir):
    fake = FakeDownloader(HISTORY)
    df, status = prices.update_ticker("AAA", date(2024, 1, 13), downloader=fake)
    assert status == "full"
    assert fake.calls[0][1] == "2008-01-01"
    assert len(df) == len(DATES)


def test_second_run_uses_cache(data_dir):
    """Phase 1 acceptance test: a second run makes no network calls."""
    fake = FakeDownloader(HISTORY)
    prices.update_ticker("AAA", date(2024, 1, 13), downloader=fake)
    fake.calls.clear()
    df, status = prices.update_ticker("AAA", date(2024, 1, 13), downloader=fake)
    assert status == "cached"
    assert fake.calls == []
    assert len(df) == len(DATES)


def test_incremental_appends_new_days(data_dir):
    fake = FakeDownloader(HISTORY)
    # First pull on Jan 9: only Jan 1-8 are complete days.
    df, _ = prices.update_ticker("AAA", date(2024, 1, 9), downloader=fake)
    assert df.index[-1] == pd.Timestamp("2024-01-08")
    df, status = prices.update_ticker("AAA", date(2024, 1, 13), downloader=fake)
    assert status == "updated"
    assert fake.calls[-1][1] != "2008-01-01"  # did not refetch everything
    assert df.index[-1] == pd.Timestamp("2024-01-12")
    assert df.index.is_unique
    pd.testing.assert_series_equal(df["close"], HISTORY["close"], check_freq=False)


def test_overlap_mismatch_triggers_full_refetch(data_dir):
    fake = FakeDownloader(HISTORY)
    prices.update_ticker("AAA", date(2024, 1, 9), downloader=fake)
    # A 2-for-1 split happened: Yahoo now reports the whole history halved.
    fake.history = HISTORY.assign(close=HISTORY["close"] / 2)
    df, status = prices.update_ticker("AAA", date(2024, 1, 13), downloader=fake)
    assert status == "full"
    assert fake.calls[-1][1] == "2008-01-01"
    assert df["close"].iloc[0] == pytest.approx(50.0)


def test_drops_today_and_future_rows(data_dir):
    fake = FakeDownloader(HISTORY)  # history runs to Jan 12
    df, _ = prices.update_ticker("AAA", date(2024, 1, 10), downloader=fake)
    # Jan 10 is "today" (a partial bar during market hours) -> dropped.
    assert df.index.max() == pd.Timestamp("2024-01-09")


def test_dividend_adjustment_hand_example():
    raw = make_raw(DATES[:3], [100, 100, 100], dividends=[0, 0, 1])
    adj = prices.add_adjusted(raw)
    # Before the $1 ex-dividend day, prices are scaled by (1 - 1/100) = 0.99.
    assert list(adj["adj_close"].round(10)) == [99.0, 99.0, 100.0]
    # Adjusted return on the ex-day ~= the total return (price + dividend) of 1%.
    # The standard method gives 100/99 - 1 = 1.0101%; the tiny gap is a known
    # second-order effect of scaling by (1 - D / prior close).
    total_return = adj["adj_close"].iloc[2] / adj["adj_close"].iloc[1] - 1
    assert total_return == pytest.approx(100 / 99 - 1)
    assert total_return == pytest.approx(0.01, abs=2e-4)
    assert "adj_open" in adj and "adj_high" in adj and "adj_low" in adj


def test_last_completed_day_skips_weekend():
    assert prices.last_completed_day(date(2024, 1, 15)) == date(2024, 1, 12)  # Mon -> Fri
    assert prices.last_completed_day(date(2024, 1, 10)) == date(2024, 1, 9)


def test_load_prices_returns_adjusted(data_dir):
    store.save_frame(make_raw(DATES[:3], [100, 100, 100], dividends=[0, 0, 1]), "prices/AAA")
    df = prices.load_prices("AAA")
    assert df["adj_close"].iloc[0] == pytest.approx(99.0)


@pytest.mark.live
@pytest.mark.parametrize("ticker", ["AAPL", "SPY"])
def test_adjusted_matches_yahoo_adj_close(ticker):
    raw = prices.yahoo_downloader(ticker, "2010-01-01", "2025-01-01")
    adj = prices.add_adjusted(raw)
    # Compare daily RETURNS, not price levels: Yahoo's Adj Close is also scaled
    # by dividends paid after our end date, which shifts every level by the
    # same constant factor but leaves returns unchanged.
    our_returns = adj["adj_close"].pct_change()
    yahoo_returns = raw["yahoo_adj_close"].pct_change()
    max_diff = (our_returns - yahoo_returns).abs().max()
    print(f"{ticker}: max daily return diff vs Yahoo Adj Close = {max_diff:.2e}")
    assert max_diff < 1e-4


# --- Fixes from the final review -------------------------------------------


def test_empty_overlap_download_keeps_cache(data_dir):
    """An empty incremental download must not wipe the cached history."""
    fake = FakeDownloader(HISTORY)
    prices.update_ticker("AAA", date(2024, 1, 9), downloader=fake)
    fake.history = HISTORY.iloc[0:0]  # Yahoo suddenly returns nothing
    with pytest.raises(prices.DownloadError):
        prices.update_ticker("AAA", date(2024, 1, 13), downloader=fake)
    assert len(store.load_frame("prices/AAA")) == 6  # Jan 1-8 still cached


def test_fresh_through_avoids_holiday_refetch(data_dir):
    """Day after a holiday: if SPY's latest day is cached, others are fresh too."""
    fake = FakeDownloader(HISTORY.iloc[:-1])  # Jan 12 is a 'holiday': no row
    prices.update_ticker("AAA", date(2024, 1, 13), downloader=fake)
    fake.calls.clear()
    _, status = prices.update_ticker(
        "AAA", date(2024, 1, 13), downloader=fake, fresh_through=date(2024, 1, 11)
    )
    assert status == "cached" and fake.calls == []


def test_nan_close_before_dividend_still_adjusts():
    """A missing close right before an ex-date must not drop the dividend."""
    raw = make_raw(DATES[:4], [100, 100, np.nan, 100], dividends=[0, 0, 0, 1])
    adj = prices.add_adjusted(raw)
    # Uses the last known close (100): factor 0.99 applies to days before the ex-date.
    assert adj["adj_close"].iloc[0] == pytest.approx(99.0)


def test_update_with_nothing_new_says_so(data_dir):
    fake = FakeDownloader(HISTORY.iloc[:6])  # Yahoo stops at Jan 8
    prices.update_ticker("AAA", date(2024, 1, 9), downloader=fake)
    _, status = prices.update_ticker("AAA", date(2024, 1, 13), downloader=fake)
    assert status == "no_new_data"
