"""The research protocol: train -> robustness -> FREEZE -> test once.

Why this exists: if you tune a strategy while looking at the test period, the
test result is meaningless (you have fitted the noise). So:
  1. Tune on the train window only (2010-2024).
  2. Check robustness on the train window: does it fall apart if a parameter
     moves a little, or if costs are higher?
  3. Freeze: record the exact parameters and a SHA-256 fingerprint of every
     code file the result depends on. Commit that file.
  4. Test once on 2025+. The test refuses to run if any fingerprint changed.
"""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from bt import strategies
from bt.config import REPO_ROOT, TRAIN_END, TRAIN_START
from bt.engine.backtest import Costs, run_backtest
from bt.engine.data import MarketData
from bt.engine.metrics import benchmark_returns, compute_metrics, risk_free_daily

# Engine files whose behavior the result depends on (the strategy file is added per run).
ENGINE_FILES = ["bt/engine/backtest.py", "bt/engine/data.py", "bt/engine/metrics.py", "bt/data/prices.py"]
SENSITIVITY_MULTIPLIERS = [0.5, 0.75, 1.0, 1.25, 1.5]
COST_SCENARIOS = [("Default (5 + 5 bps)", 1), ("2x costs", 2), ("5x costs", 5)]


class FreezeViolation(Exception):
    """The code or parameters changed after the strategy was frozen."""


def run_window(data: MarketData, candidate: dict, start: str, end: str, costs: Costs = Costs()) -> dict:
    """Backtest a candidate on one window; return metrics for it and for SPY."""
    module = strategies.get(candidate["strategy"])
    params = {**module.PARAMS, **candidate["params"]}
    res = run_backtest(data, module.weights, params, start=start, end=end, freq=candidate.get("freq", "M"), costs=costs)
    rf = risk_free_daily(data, res.returns.index)
    bench = benchmark_returns(data, res.returns.index)
    return {
        "result": res,
        "benchmark": bench,
        "metrics": {
            "strategy": compute_metrics(res.returns, rf, res.turnover, res.costs),
            "benchmark": compute_metrics(bench, rf),
        },
    }


def _summary(metrics: dict) -> dict:
    return {k: metrics[k] for k in ("cagr", "sharpe", "max_drawdown")}


def sensitivity(data: MarketData, candidate: dict, start: str = TRAIN_START, end: str = TRAIN_END) -> list[dict]:
    """Move each numeric parameter to 0.5x..1.5x of its value, one at a time."""
    rows = []
    for name, value in candidate["params"].items():
        if not isinstance(value, int | float) or value == 0:
            continue
        for m in SENSITIVITY_MULTIPLIERS:
            new = round(value * m) if isinstance(value, int) else value * m
            if isinstance(value, int) and new < 1:
                continue
            trial = {**candidate, "params": {**candidate["params"], name: new}}
            metrics = run_window(data, trial, start, end)["metrics"]["strategy"]
            rows.append({"param": name, "value": new, **_summary(metrics)})
    return rows


def cost_stress(data: MarketData, candidate: dict, start: str = TRAIN_START, end: str = TRAIN_END) -> list[dict]:
    """Same strategy with default, 2x and 5x trading costs."""
    base = Costs()
    rows = []
    for label, mult in COST_SCENARIOS:
        costs = Costs(base.commission_bps * mult, base.slippage_bps * mult, base.borrow_annual)
        metrics = run_window(data, candidate, start, end, costs)["metrics"]["strategy"]
        rows.append({"label": label, "total_bps": int((costs.commission_bps + costs.slippage_bps)), **_summary(metrics)})
    return rows


def file_hashes(paths: list[str]) -> dict[str, str]:
    """SHA-256 fingerprint of each file (any edit changes the fingerprint)."""
    return {p: hashlib.sha256((REPO_ROOT / p).read_bytes()).hexdigest() for p in paths}


def strategy_file(name: str) -> str:
    return f"bt/strategies/{strategies.get(name).__name__.rsplit('.', 1)[-1]}.py"


def freeze(data: MarketData, candidate: dict, path: Path, train_start: str = TRAIN_START, train_end: str = TRAIN_END) -> dict:
    """Write the freeze manifest. Refuses to overwrite an existing freeze."""
    path = Path(path)
    if path.exists():
        raise FileExistsError(f"{path} already exists. A frozen strategy is never changed; this is final.")
    module = strategies.get(candidate["strategy"])
    params = {**module.PARAMS, **candidate["params"]}
    full = {**candidate, "params": params}
    train = run_window(data, full, train_start, train_end)
    manifest = {
        "strategy": candidate["strategy"],
        "description": module.DESCRIPTION,
        "params": params,
        "freq": candidate.get("freq", "M"),
        "costs": vars(Costs()),
        "train_start": train_start,
        "train_end": train_end,
        "frozen_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "file_hashes": file_hashes([strategy_file(candidate["strategy"]), *ENGINE_FILES]),
        "train_metrics": train["metrics"],
        "robustness": {
            "sensitivity": sensitivity(data, full, train_start, train_end),
            "costs": cost_stress(data, full, train_start, train_end),
        },
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(manifest, indent=2, default=float))
    return manifest


def verify_hashes(manifest: dict) -> None:
    """Raise FreezeViolation if any frozen file has changed since the freeze."""
    current = file_hashes(list(manifest["file_hashes"]))
    changed = [p for p, h in manifest["file_hashes"].items() if current[p] != h]
    if changed:
        raise FreezeViolation(f"Code changed after freezing: {', '.join(changed)}. The test cannot run.")


def verdict(strategy: dict, benchmark: dict, n_days: int) -> str:
    """A plain-language, honest summary. Never claims more than the data shows."""
    months = round(n_days / 21)
    better_return = strategy["cagr"] > benchmark["cagr"]
    better_sharpe = (strategy["sharpe"] or float("-inf")) > (benchmark["sharpe"] or float("-inf"))
    if better_return and better_sharpe:
        head = f"Out of sample, the strategy outperformed SPY on both return and risk-adjusted return over {months} months."
    elif not better_return and not better_sharpe:
        head = f"Out of sample, the strategy underperformed SPY on both return and risk-adjusted return over {months} months."
    else:
        head = (f"Out of sample, the result is mixed over {months} months: the strategy "
                f"{'beat' if better_return else 'trailed'} SPY on return but "
                f"{'beat' if better_sharpe else 'trailed'} it on risk-adjusted return (Sharpe).")
    return (f"{head} This is not enough data to conclude that the strategy has a lasting edge or lacks one: "
            "one or two years of daily returns cannot separate skill from luck.")


LIMITATIONS = [
    "Survivorship bias: the universe is today's S&P 500 and Nasdaq-100 members, so companies that failed or were removed are missing. Stock-picking results look better than reality.",
    "Small out-of-sample sample: the test period is under two years, too short to separate skill from luck.",
    "Regime dependence: 2010-2024 was mostly a strong bull market; a strategy tuned on it may not survive a different regime.",
    "Data quality: prices come from Yahoo Finance (unofficial). Tickers that failed quality checks are excluded; a few have very short histories.",
    "Costs are flat estimates (5 bps commission + 5 bps slippage per trade, 0.5%/yr borrow). Real costs vary with size, liquidity and how hard a stock is to borrow.",
    "Execution assumes every trade fills at the next day's open price, with no market impact.",
    "Tickers are excluded when their data fails a quality check anywhere in their history (e.g. EXPE's 2011 split). That decision uses the full history, a small form of hindsight.",
]
