"""Step 4: run the FROZEN strategy once on the out-of-sample period (2025+).

Refuses to run unless:
  - research/frozen/freeze.json exists and is committed with no local edits,
  - every fingerprinted code file is committed and still matches its frozen SHA-256, and
  - the ticker universe is exactly the one that was frozen.
Every run is appended to research/frozen/run_log.csv, so re-runs are visible.
The first run's result (research/results/oos.json) is never overwritten; any
re-run is saved separately as oos_rerun_<time>.json.

    python research/test_oos.py
"""
import csv
import json
import subprocess
import sys
from datetime import datetime, timezone

from _common import FREEZE, RESULTS, ROOT, RUN_LOG

from bt.config import TEST_START
from bt.engine.data import load_market_data
from bt.engine.metrics import drawdown
from bt.research import LIMITATIONS, require_committed, results_path, run_window, verdict, verify_hashes, verify_universe


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True).stdout.strip()


def points(series):
    return [{"time": d.strftime("%Y-%m-%d"), "value": float(v)} for d, v in series.dropna().items()]


if not FREEZE.exists():
    sys.exit("No freeze found. Run research/freeze.py first (when you are done tuning).")
rel = str(FREEZE.relative_to(ROOT))
freeze_commit = git("log", "-1", "--format=%H", "--", rel)
if not freeze_commit or git("status", "--porcelain", "--", rel):
    sys.exit(f"{rel} must be committed (with no local edits) before the test can run.")

manifest = json.loads(FREEZE.read_text())
verify_hashes(manifest)  # raises if any frozen code file changed
require_committed(list(manifest["file_hashes"]))  # ...and the frozen code is in git

previous_runs = 0
if RUN_LOG.exists():
    previous_runs = sum(1 for _ in RUN_LOG.open()) - 1
    print(f"WARNING: the out-of-sample test has already been run {previous_runs} time(s). "
          "This run is logged too. Report the FIRST run's result.")

data = load_market_data()
verify_universe(manifest, data.tickers)  # same tickers as when frozen
test_end = data.dates[-1].date().isoformat()
candidate = {"strategy": manifest["strategy"], "params": manifest["params"], "freq": manifest["freq"]}
out = run_window(data, candidate, TEST_START, test_end)
res, bench = out["result"], out["benchmark"]
bench_equity = (1 + bench).cumprod()

report = {
    "strategy": manifest["strategy"],
    "description": manifest["description"],
    "params": manifest["params"],
    "frozen_at": manifest["frozen_at"],
    "freeze_commit": freeze_commit,
    "code_sha256": manifest["file_hashes"],
    "run_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    "test_start": TEST_START,
    "test_end": test_end,
    "costs": manifest["costs"],
    "metrics": out["metrics"],
    "train_metrics": manifest["train_metrics"],
    "robustness": manifest["robustness"],
    "equity": points(res.equity),
    "benchmark_equity": points(bench_equity),
    "drawdown": points(drawdown(res.equity)),
    "benchmark_drawdown": points(drawdown(bench_equity)),
    "verdict": verdict(out["metrics"]["strategy"], out["metrics"]["benchmark"], len(res.returns)),
    "limitations": LIMITATIONS,
    "previous_runs": previous_runs,
}
report["code_sha256"] = " ".join(f"{p}:{h[:12]}" for p, h in manifest["file_hashes"].items())
RESULTS.parent.mkdir(parents=True, exist_ok=True)
out_path = results_path(RESULTS)  # never overwrites the first run
out_path.write_text(json.dumps(report, indent=2, default=float))

new_log = not RUN_LOG.exists()
with RUN_LOG.open("a", newline="") as f:
    w = csv.writer(f)
    if new_log:
        w.writerow(["run_at", "freeze_commit", "test_start", "test_end", "cagr", "sharpe", "spy_cagr", "spy_sharpe"])
    s, b = out["metrics"]["strategy"], out["metrics"]["benchmark"]
    w.writerow([report["run_at"], freeze_commit, TEST_START, test_end, s["cagr"], s["sharpe"], b["cagr"], b["sharpe"]])

print(report["verdict"])
print(f"\nStrategy CAGR {s['cagr']:.1%}, Sharpe {s['sharpe']:.2f} | SPY CAGR {b['cagr']:.1%}, Sharpe {b['sharpe']:.2f}")
print(f"Saved {out_path.relative_to(ROOT)}. Commit it with the run log.")
if out_path != RESULTS:
    print(f"This was a re-run. The Results page keeps showing the first run ({RESULTS.relative_to(ROOT)}).")
