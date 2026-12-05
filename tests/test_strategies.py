"""Tests for the example strategies and the registry."""
import numpy as np
import pandas as pd

from bt import strategies
from bt.engine.data import MarketData, synthetic_market_data


def test_registry_has_examples():
    assert {"spy_buy_hold", "momentum", "trend_filter"} <= set(strategies.REGISTRY)
    for module in strategies.REGISTRY.values():
        assert module.NAME and module.DESCRIPTION and isinstance(module.PARAMS, dict)


def test_momentum_longs_best_and_shorts_worst():
    dates = pd.bdate_range("2020-01-01", periods=300)
    growth = {"SPY": 0.0, "WIN": 0.002, "MID": 0.0005, "LOSE": -0.002}
    close = pd.DataFrame({t: 100 * np.exp(g * np.arange(300)) for t, g in growth.items()}, index=dates)
    data = MarketData.from_panels(close, close, close, close, close, pd.DataFrame(index=dates))
    w = strategies.get("momentum").weights(data, {"lookback": 252, "skip": 21, "top_n": 1, "bottom_n": 1})
    last = w.iloc[-1]
    assert last["WIN"] == 1.0 and last["LOSE"] == -1.0 and last["MID"] == 0.0 and last["SPY"] == 0.0
    assert (w.iloc[:252] == 0).all().all()  # not enough history yet: no positions


def test_trend_filter_in_cash_when_falling():
    dates = pd.bdate_range("2020-01-01", periods=300)
    close = pd.DataFrame({"SPY": 100 * np.exp(-0.001 * np.arange(300))}, index=dates)
    data = MarketData.from_panels(close, close, close, close, close, pd.DataFrame(index=dates))
    w = strategies.get("trend_filter").weights(data, {"sma_days": 200})
    assert (w["SPY"] == 0).all()


def test_buy_hold_is_all_spy():
    data = synthetic_market_data(n_tickers=3, n_days=10)
    w = strategies.get("spy_buy_hold").weights(data, {})
    assert (w["SPY"] == 1.0).all() and (w.drop(columns="SPY") == 0).all().all()
