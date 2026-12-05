"""Step 3: FREEZE the candidate. Do this only when you are done tuning.

Writes research/frozen/freeze.json with the exact parameters, train-window
metrics, robustness results and a SHA-256 fingerprint of the strategy and
engine code. It refuses to overwrite an existing freeze.

    python research/freeze.py
    git add research/frozen/freeze.json && git commit -m "Freeze strategy"

Only after that commit, run research/test_oos.py.
"""
from _common import FREEZE, load_candidate

from bt.config import TRAIN_END
from bt.engine.data import load_market_data
from bt.research import freeze

candidate = load_candidate()
manifest = freeze(load_market_data(end=TRAIN_END), candidate, FREEZE)
print(f"Frozen {manifest['strategy']} with {manifest['params']} at {manifest['frozen_at']}")
print("Fingerprinted files:")
for path, digest in manifest["file_hashes"].items():
    print(f"  {digest[:12]}  {path}")
print(f"\nNow commit it BEFORE testing:\n  git add {FREEZE.relative_to(FREEZE.parents[2])} && git commit -m \"Freeze {manifest['strategy']}\"")
