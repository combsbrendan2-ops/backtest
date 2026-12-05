"""Hand-computed tests for performance metrics."""
import numpy as np
import pandas as pd
import pytest

from bt.engine.metrics import compute_metrics, drawdown

DAYS = pd.bdate_range("2020-01-01", periods=252)


def test_constant_return_metrics():
    r = pd.Series(0.001, index=DAYS)
    m = compute_metrics(r)
    assert m["total_return"] == pytest.approx(1.001**252 - 1)
    assert m["cagr"] == pytest.approx(1.001**252 - 1)  # exactly one year
    assert m["volatility"] == pytest.approx(0.0)
    assert m["max_drawdown"] == pytest.approx(0.0)
    assert m["win_rate_days"] == pytest.approx(1.0)
    assert np.isnan(m["sharpe"])  # zero volatility: Sharpe undefined, not infinite


def test_drawdown_known_path():
    equity = pd.Series([1.0, 1.2, 0.9, 1.3])
    assert list(drawdown(equity).round(6)) == [0.0, 0.0, -0.25, 0.0]


def test_sharpe_uses_risk_free():
    rng = np.random.default_rng(0)
    r = pd.Series(rng.normal(0.0005, 0.01, 252), index=DAYS)
    rf = pd.Series(0.0002, index=DAYS)
    excess = r - rf
    expected = excess.mean() / excess.std() * np.sqrt(252)
    assert compute_metrics(r, rf_daily=rf)["sharpe"] == pytest.approx(expected)


def test_turnover_and_costs_reported():
    r = pd.Series(0.0, index=DAYS)
    m = compute_metrics(r, turnover=pd.Series(0.5, index=DAYS[:4]), costs=pd.Series(0.001, index=DAYS[:4]))
    assert m["annual_turnover"] == pytest.approx(2.0)
    assert m["total_costs"] == pytest.approx(0.004)
