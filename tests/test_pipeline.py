"""Tests for the one-command pull (offline, every network call faked)."""
from datetime import date

import pandas as pd
import pytest

from bt.data import fundamentals, pipeline, store
from bt.data.prices import DownloadError
from tests.test_prices import HISTORY, FakeDownloader

TODAY = date(2024, 1, 13)
FRED_CSV = "observation_date,X\n2024-01-02,1.0\n"


class Fakes:
    """All network functions, each recording how often it was called."""

    def __init__(self, failing=("ZZZZ",)):
        self.failing = set(failing)
        self.prices = FakeDownloader(HISTORY)
        self.fred_calls = []
        self.info_calls = []

    def downloader(self, ticker, start, end):
        if ticker in self.failing:
            raise DownloadError("Yahoo returned no rows")
        return self.prices(ticker, start, end)

    def fred_fetch(self, series_id):
        self.fred_calls.append(series_id)
        return FRED_CSV

    def info_fn(self, ticker):
        self.info_calls.append(ticker)
        return {"shortName": f"{ticker} Inc", "sector": "Tech", "marketCap": 1e9}

    def kwargs(self):
        return dict(downloader=self.downloader, fred_fetch=self.fred_fetch, info_fn=self.info_fn)


def test_pull_all_records_failed_ticker(data_dir):
    fakes = Fakes()
    report = pipeline.pull_all(TODAY, tickers=["AAA", "ZZZZ"], **fakes.kwargs())
    by_ticker = report.set_index("ticker")
    assert by_ticker.loc["ZZZZ", "status"] == "failed"
    assert "no rows" in by_ticker.loc["ZZZZ", "message"]
    assert by_ticker.loc["AAA", "status"] == "full"
    assert by_ticker.loc["SPY", "status"] == "full"  # benchmark always included
    assert store.load_frame("pull_report") is not None


def test_pull_all_second_run_no_network(data_dir):
    fakes = Fakes()
    pipeline.pull_all(TODAY, tickers=["AAA"], **fakes.kwargs())
    fakes.prices.calls.clear()
    fakes.fred_calls.clear()
    fakes.info_calls.clear()
    report = pipeline.pull_all(TODAY, tickers=["AAA"], **fakes.kwargs())
    assert fakes.prices.calls == [] and fakes.fred_calls == [] and fakes.info_calls == []
    assert set(report["status"]) == {"cached"}


def test_spy_failure_raises(data_dir):
    fakes = Fakes(failing=["SPY"])
    with pytest.raises(DownloadError):
        pipeline.pull_all(TODAY, tickers=["AAA"], **fakes.kwargs())


def test_fundamentals_snapshot_failure_is_not_fatal(data_dir):
    def info_fn(ticker):
        if ticker == "BAD":
            raise RuntimeError("boom")
        return {"shortName": "Good Co", "trailingPE": 20.0}

    df = fundamentals.snapshot(["GOOD", "BAD"], TODAY, info_fn=info_fn)
    rows = df.set_index("ticker")
    assert rows.loc["GOOD", "name"] == "Good Co" and rows.loc["GOOD", "trailing_pe"] == 20.0
    assert pd.isna(rows.loc["BAD", "name"]) and "boom" in rows.loc["BAD", "error"]
    assert rows.loc["GOOD", "asof"] == "2024-01-13"


def test_fundamentals_refresh_after_seven_days(data_dir):
    calls = []

    def info_fn(ticker):
        calls.append(ticker)
        return {}

    fundamentals.snapshot(["A"], date(2024, 1, 1), info_fn=info_fn)
    fundamentals.snapshot(["A"], date(2024, 1, 7), info_fn=info_fn)  # 6 days: cached
    assert calls == ["A"]
    fundamentals.snapshot(["A"], date(2024, 1, 8), info_fn=info_fn)  # 7 days: refresh
    assert calls == ["A", "A"]


def test_unexpected_exception_is_reported_not_fatal(data_dir):
    fakes = Fakes()

    def downloader(ticker, start, end):
        if ticker == "BAD":
            raise KeyError("Dividends")  # e.g. Yahoo left out a column
        return fakes.downloader(ticker, start, end)

    report = pipeline.pull_all(TODAY, tickers=["AAA", "BAD"], **(fakes.kwargs() | {"downloader": downloader}))
    row = report.set_index("ticker").loc["BAD"]
    assert row["status"] == "failed" and "KeyError" in row["message"]


def test_second_run_after_holiday_makes_no_calls(data_dir):
    """Jan 12 is a holiday (no rows). Second run the same day must not download."""
    fakes = Fakes()
    fakes.prices.history = HISTORY.iloc[:-1]
    pipeline.pull_all(TODAY, tickers=["AAA"], **fakes.kwargs())
    fakes.prices.calls.clear()
    report = pipeline.pull_all(TODAY, tickers=["AAA"], **fakes.kwargs())
    assert fakes.prices.calls == []
    assert set(report["status"]) == {"cached"}
