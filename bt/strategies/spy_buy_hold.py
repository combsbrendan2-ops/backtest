"""Baseline: 100% SPY, always."""
import pandas as pd

from bt.config import BENCHMARK

NAME = "spy_buy_hold"
DESCRIPTION = "Hold 100% SPY at all times (the benchmark, run through the engine with costs)."
PARAMS: dict = {}


def weights(data, params: dict) -> pd.DataFrame:
    w = pd.DataFrame(0.0, index=data.dates, columns=data.tickers)
    w[BENCHMARK] = 1.0
    return w
