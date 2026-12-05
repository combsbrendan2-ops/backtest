"""Step 1: evaluate the candidate in research/candidate.json on the TRAIN window.

Edit candidate.json (strategy name, params, freq) and re-run as often as you
like. This only ever looks at 2010-2024.

    python research/train.py
"""
from _common import load_candidate, print_metrics

from bt.config import TRAIN_END, TRAIN_START
from bt.engine.data import load_market_data
from bt.research import run_window

candidate = load_candidate()
data = load_market_data(end=TRAIN_END)  # the test period is not even loaded
out = run_window(data, candidate, TRAIN_START, TRAIN_END)
print(f"Candidate: {candidate}")
print_metrics(f"Train window {TRAIN_START} to {TRAIN_END} (costs included)", out["metrics"])
if data.excluded:
    print(f"\nExcluded for bad data: {data.excluded}")
