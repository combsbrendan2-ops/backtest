"""Tests for the Parquet file store."""
import pandas as pd

from bt.data import store


def test_roundtrip(data_dir):
    df = pd.DataFrame(
        {"close": [1.0, 2.0]},
        index=pd.DatetimeIndex(["2024-01-02", "2024-01-03"], name="date"),
    )
    store.save_frame(df, "example")
    loaded = store.load_frame("example")
    pd.testing.assert_frame_equal(loaded, df, check_freq=False)
    assert isinstance(loaded.index, pd.DatetimeIndex)


def test_missing_returns_none(data_dir):
    assert store.load_frame("does_not_exist") is None


def test_nested_name_creates_dirs(data_dir):
    store.save_frame(pd.DataFrame({"x": [1]}), "prices/AAPL")
    assert (data_dir / "prices" / "AAPL.parquet").exists()
    assert store.path_for("prices/AAPL") == data_dir / "prices" / "AAPL.parquet"
