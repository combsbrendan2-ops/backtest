"""Shared helpers for the research scripts."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))  # so "python research/x.py" can import bt

CANDIDATE = ROOT / "research" / "candidate.json"
FREEZE = ROOT / "research" / "frozen" / "freeze.json"
RUN_LOG = ROOT / "research" / "frozen" / "run_log.csv"
RESULTS = ROOT / "research" / "results" / "oos.json"


def load_candidate() -> dict:
    return json.loads(CANDIDATE.read_text())


def print_metrics(title: str, metrics: dict) -> None:
    s, b = metrics["strategy"], metrics["benchmark"]
    print(f"\n{title}")
    print(f"{'':24}{'strategy':>12}{'SPY':>12}")
    for key in ["total_return", "cagr", "volatility", "sharpe", "max_drawdown", "win_rate_months", "annual_turnover", "total_costs"]:
        fmt = (lambda v: f"{v:12.2f}") if key in ("sharpe", "annual_turnover") else (lambda v: f"{v:12.1%}")
        sv = fmt(s[key]) if s[key] == s[key] else f"{'—':>12}"
        bv = fmt(b[key]) if b[key] == b[key] else f"{'—':>12}"
        print(f"{key:24}{sv}{bv}")
