"""Tests for the FRED macro download (offline, fake fetcher)."""
from datetime import date

import numpy as np
import pandas as pd

from bt.data import fred

CSV = "observation_date,DGS10\n2024-01-02,3.95\n2024-01-03,.\n2024-01-04,3.99\n"


def test_parse_fred_csv_handles_dots():
    s = fred.parse_fred_csv(CSV, "DGS10")
    assert s.name == "DGS10"
    assert isinstance(s.index, pd.DatetimeIndex)
    assert s.iloc[0] == 3.95 and np.isnan(s.iloc[1]) and s.iloc[2] == 3.99


def test_fred_second_run_cached(data_dir):
    calls = []

    def fake_fetch(series_id):
        calls.append(series_id)
        return CSV

    s1, status1 = fred.update_series("DGS10", date(2024, 1, 5), fetch_text=fake_fetch)
    s2, status2 = fred.update_series("DGS10", date(2024, 1, 5), fetch_text=fake_fetch)
    assert (status1, status2) == ("full", "cached")
    assert calls == ["DGS10"]
    pd.testing.assert_series_equal(s1, s2)
    # A new day means a new pull (FRED data is revised, so we refetch it all).
    _, status3 = fred.update_series("DGS10", date(2024, 1, 6), fetch_text=fake_fetch)
    assert status3 == "full" and len(calls) == 2
