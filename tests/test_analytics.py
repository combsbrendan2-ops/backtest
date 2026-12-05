"""Tests for the terminal's analytics (stats, watchlist summary, compare)."""
import numpy as np
import pandas as pd
import pytest

from bt import analytics
from bt.engine.data import synthetic_market_data

DAYS = pd.bdate_range("2023-01-02", periods=300)


def test_period_return_and_missing_history():
    s = pd.Series(np.linspace(100, 130, 300), index=DAYS)
    assert analytics.period_return(s, 21) == pytest.approx(s.iloc[-1] / s.iloc[-22] - 1)
    assert analytics.period_return(s, 1000) is None  # not enough history: None, not a guess


def test_security_stats_known_values():
    s = pd.Series(100 * 1.001 ** np.arange(300), index=DAYS)
    st = analytics.security_stats(s, s)
    assert st["ret_1y"] == pytest.approx(1.001**252 - 1)
    assert st["beta_1y"] == pytest.approx(1.0)
    assert st["max_drawdown"] == pytest.approx(0.0)
    assert st["dist_from_high"] == pytest.approx(0.0)
    assert st["ret_ytd"] == pytest.approx(s.iloc[-1] / s[s.index.year < s.index[-1].year].iloc[-1] - 1)


def test_summary_table_has_row_per_ticker():
    data = synthetic_market_data(n_tickers=5, n_days=300)
    table = analytics.summary_table(data)
    assert list(table["ticker"]) == data.tickers
    assert {"last", "chg_1d", "ret_1m", "ret_ytd", "ret_1y", "vol_1y", "spark"} <= set(table.columns)
    assert len(table["spark"].iloc[0]) == 63


def test_compare_rebases_to_100_and_beta():
    a = pd.Series(100 * 1.002 ** np.arange(300), index=DAYS)
    rng = np.random.default_rng(0)
    b = pd.Series(100 * np.cumprod(1 + rng.normal(0, 0.01, 300)), index=DAYS)
    a2 = b * 2  # moves exactly like b: beta 1, correlation 1
    out = analytics.compare(a2, b, window=63)
    assert out["a"].iloc[0] == pytest.approx(100) and out["b"].iloc[0] == pytest.approx(100)
    assert out["beta"].iloc[-1] == pytest.approx(1.0) and out["corr"].iloc[-1] == pytest.approx(1.0)
    assert out["relative"].iloc[-1] == pytest.approx(100)


def test_cpi_shown_as_year_over_year():
    months = pd.date_range("2020-01-01", periods=24, freq="MS")
    cpi = pd.Series(100 * 1.002 ** np.arange(24), index=months)
    yoy = analytics.macro_display("CPIAUCSL", cpi)
    assert yoy.dropna().iloc[-1] == pytest.approx((1.002**12 - 1) * 100)
