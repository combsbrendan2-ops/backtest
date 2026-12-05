"""Step 2: robustness checks on the TRAIN window only.

  - Parameter sensitivity: each parameter at 0.5x, 0.75x, 1x, 1.25x, 1.5x.
    A good strategy degrades gracefully; a fragile one only works at one value.
  - Costs: default, 2x and 5x trading costs.

    python research/robustness.py
"""
from _common import load_candidate

from bt.config import TRAIN_END, TRAIN_START
from bt.engine.data import load_market_data
from bt.research import cost_stress, sensitivity

candidate = load_candidate()
data = load_market_data(end=TRAIN_END)
print(f"Candidate: {candidate}  (train window {TRAIN_START} to {TRAIN_END})\n")

print(f"{'param':14}{'value':>10}{'CAGR':>10}{'Sharpe':>10}{'Max DD':>10}")
for r in sensitivity(data, candidate):
    chosen = " <- chosen" if candidate["params"].get(r["param"]) == r["value"] else ""
    print(f"{r['param']:14}{r['value']:>10}{r['cagr']:>10.1%}{r['sharpe']:>10.2f}{r['max_drawdown']:>10.1%}{chosen}")

print(f"\n{'costs':24}{'bps/trade':>10}{'CAGR':>10}{'Sharpe':>10}")
for r in cost_stress(data, candidate):
    print(f"{r['label']:24}{r['total_bps']:>10}{r['cagr']:>10.1%}{r['sharpe']:>10.2f}")
