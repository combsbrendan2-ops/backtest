"""Tests for the MarketData container the engine and strategies use."""
import numpy as np
import pandas as pd

from bt.engine.data import MarketData, synthetic_market_data


def test_until_truncates_all_panels():
    data = synthetic_market_data(n_tickers=3, n_days=50)
    cut = data.dates[20]
    small = data.until(cut)
    for panel in [small.open, small.high, small.low, small.close, small.volume, small.macro]:
        assert panel.index.max() == cut
    assert len(data.close) == 50  # original untouched


def test_macro_is_lagged_one_day():
    dates = pd.bdate_range("2024-01-01", periods=4)
    prices = pd.DataFrame({"SPY": [1.0, 2, 3, 4]}, index=dates)
    raw_macro = pd.DataFrame({"DGS10": [4.0, 4.1, 4.2, 4.3]}, index=dates)
    data = MarketData.from_panels(prices, prices, prices, prices, prices, raw_macro)
    # The value published on day 1 is only visible to strategies on day 2.
    assert np.isnan(data.macro["DGS10"].iloc[0])
    assert data.macro["DGS10"].iloc[1] == 4.0


def test_synthetic_is_deterministic():
    a = synthetic_market_data(seed=1)
    b = synthetic_market_data(seed=1)
    pd.testing.assert_frame_equal(a.close, b.close)
    assert "SPY" in a.tickers
    assert (a.high >= a.close).all().all() and (a.low <= a.open).all().all()


def test_tickers_with_quality_errors_are_excluded(data_dir):
    """Tickers whose data failed a quality ERROR (e.g. EXPE's unadjusted 2011
    split) are left out of backtests by default, and the exclusion is recorded."""
    from bt.data import store
    from bt.engine.data import load_market_data
    from tests.test_prices import make_raw

    days = pd.bdate_range("2024-01-01", periods=5)
    for t in ["SPY", "GOOD", "BAD"]:
        store.save_frame(make_raw(days, [100.0] * 5), f"prices/{t}")
    store.save_frame(
        pd.DataFrame([{"ticker": "BAD", "level": "error", "check": "split_jump", "message": "x"},
                      {"ticker": "GOOD", "level": "warn", "check": "unexplained_jump", "message": "y"}]),
        "quality_report",
    )
    data = load_market_data(["GOOD", "BAD"], start="2024-01-01")
    assert data.tickers == ["SPY", "GOOD"]
    assert data.excluded == {"BAD": "split_jump"}
    assert load_market_data(["GOOD", "BAD"], start="2024-01-01", exclude_quality_errors=False).tickers == ["SPY", "GOOD", "BAD"]
