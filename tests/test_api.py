"""API tests. Route functions are plain Python, so we call them directly
(no extra HTTP test dependency needed)."""
import pytest
from fastapi import HTTPException

from api import main
from bt.engine.data import synthetic_market_data

DATA = synthetic_market_data(n_tickers=6, n_days=600)


@pytest.fixture(autouse=True)
def fake_data(monkeypatch, data_dir):
    monkeypatch.setattr(main, "get_data", lambda: DATA)


def test_health():
    h = main.health()
    assert h["status"] == "ok" and h["n_tickers"] == 6


def test_prices_bars_and_stats():
    out = main.prices("T01")
    bar = out["bars"][-1]
    assert set(bar) == {"time", "open", "high", "low", "close", "volume"}
    assert out["stats"]["ret_1m"] is not None


def test_unknown_ticker_is_404():
    with pytest.raises(HTTPException) as e:
        main.prices("NOPE")
    assert e.value.status_code == 404


def test_backtest_runs_and_compares_to_spy():
    req = main.BacktestRequest(strategy="trend_filter", params={"sma_days": 50},
                               start="2015-06-01", end="2016-12-30")
    out = main.backtest(req)
    assert {"strategy", "benchmark"} == set(out["metrics"])
    assert len(out["equity"]) == len(out["benchmark_equity"]) > 0
    assert out["metrics"]["strategy"]["annual_turnover"] is not None


def test_backtest_refuses_test_period():
    """The UI can never run the out-of-sample period; only the frozen script can."""
    req = main.BacktestRequest(strategy="trend_filter", start="2020-01-01", end="2025-06-30")
    with pytest.raises(HTTPException) as e:
        main.backtest(req)
    assert e.value.status_code == 400 and "2024-12-31" in e.value.detail


def test_unknown_strategy_is_404():
    with pytest.raises(HTTPException) as e:
        main.backtest(main.BacktestRequest(strategy="nope"))
    assert e.value.status_code == 404


def test_compare_vs_spy():
    out = main.compare("T01")
    assert out["points"][0]["a"] == pytest.approx(100)


def test_results_missing_is_404():
    with pytest.raises(HTTPException) as e:
        main.results()
    assert e.value.status_code == 404


def test_results_with_nan_values_are_served_as_null(monkeypatch, tmp_path):
    """The OOS report contains NaN (e.g. SPY has no turnover); JSON has no NaN."""
    f = tmp_path / "oos.json"
    f.write_text('{"metrics": {"benchmark": {"annual_turnover": NaN}}}')
    monkeypatch.setattr(main, "RESULTS_FILE", f)
    import json
    out = main.results()
    json.dumps(out, allow_nan=False)  # must not raise
    assert out["metrics"]["benchmark"]["annual_turnover"] is None


@pytest.mark.parametrize("patch", [
    {"start": "2016-06-01", "end": "2015-06-01"},   # start after end
    {"end": "garbage"},                            # unparseable date
    {"commission_bps": -5},                        # negative costs = fake gains
    {"max_gross": 0},                              # no exposure / flips sign
    {"params": {"sma_days": "x"}},                 # wrong parameter type
    {"params": {"nope": 3}},                       # unknown parameter
])
def test_backtest_rejects_bad_input_with_400(patch):
    req = main.BacktestRequest(**{"strategy": "trend_filter", "start": "2015-03-01", "end": "2016-12-30", **patch})
    with pytest.raises(HTTPException) as e:
        main.backtest(req)
    assert e.value.status_code == 400


def test_results_report_how_many_reruns_exist(monkeypatch, tmp_path):
    f = tmp_path / "oos.json"
    f.write_text('{"verdict": "first"}')
    (tmp_path / "oos_rerun_20260101T000000.json").write_text('{"verdict": "second"}')
    monkeypatch.setattr(main, "RESULTS_FILE", f)
    out = main.results()
    assert out["verdict"] == "first" and out["reruns"] == 1
