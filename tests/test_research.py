"""Tests for the research protocol: robustness, freeze, and the one-time test."""
import json

import pytest

from bt import research
from bt.engine.data import synthetic_market_data

DATA = synthetic_market_data(n_tickers=8, n_days=900, seed=5)
CANDIDATE = {"strategy": "trend_filter", "params": {"sma_days": 100}, "freq": "M"}
WINDOW = dict(train_start="2015-06-01", train_end="2017-12-29")


def test_sensitivity_varies_one_param_at_a_time():
    rows = research.sensitivity(DATA, CANDIDATE, start=WINDOW["train_start"], end=WINDOW["train_end"])
    values = sorted(r["value"] for r in rows if r["param"] == "sma_days")
    assert values == [50, 75, 100, 125, 150]  # x0.5 .. x1.5, integers stay integers
    assert all({"cagr", "sharpe", "max_drawdown"} <= set(r) for r in rows)


def test_cost_stress_scenarios():
    rows = research.cost_stress(DATA, CANDIDATE, start=WINDOW["train_start"], end=WINDOW["train_end"])
    assert [r["total_bps"] for r in rows] == [10, 20, 50]
    # Higher costs can only hurt.
    assert rows[0]["cagr"] >= rows[1]["cagr"] >= rows[2]["cagr"]


def test_freeze_writes_manifest_and_refuses_to_overwrite(tmp_path):
    path = tmp_path / "freeze.json"
    research.freeze(DATA, CANDIDATE, path, **WINDOW)
    manifest = json.loads(path.read_text())
    assert manifest["strategy"] == "trend_filter" and manifest["params"] == {"sma_days": 100}
    assert "bt/strategies/trend_filter.py" in manifest["file_hashes"]
    assert "bt/engine/backtest.py" in manifest["file_hashes"]
    assert manifest["robustness"]["costs"] and manifest["train_metrics"]["strategy"]
    with pytest.raises(FileExistsError):
        research.freeze(DATA, CANDIDATE, path, **WINDOW)


def test_verify_hashes_detects_changed_code(tmp_path):
    manifest = {"file_hashes": {"bt/engine/backtest.py": "0" * 64}}
    with pytest.raises(research.FreezeViolation, match="backtest.py"):
        research.verify_hashes(manifest)


@pytest.mark.parametrize(
    "s_cagr,s_sharpe,word",
    [(0.20, 1.5, "outperformed"), (0.05, 0.3, "underperformed"), (0.20, 0.3, "mixed")],
)
def test_verdict_is_honest(s_cagr, s_sharpe, word):
    text = research.verdict({"cagr": s_cagr, "sharpe": s_sharpe}, {"cagr": 0.10, "sharpe": 0.8}, n_days=480)
    assert word in text
    assert "not enough" in text  # under ~2 years is never called proof
