"""The no-lookahead check, applied to every strategy by the test suite.

Two ways a strategy could peek at the future, and how we catch them:
1. Truncation: compute weights with all data, and again with data cut off at
   day t. If row t differs, the full-data version used something after t.
2. Poisoning: replace everything after day t with garbage (prices x1000).
   Row t must not change.
"""
import numpy as np
import pandas as pd

from bt.engine.data import MarketData


def _poison_after(data: MarketData, t: pd.Timestamp) -> MarketData:
    def poison(df: pd.DataFrame) -> pd.DataFrame:
        out = df.copy()
        out.loc[out.index > t] = out.loc[out.index > t] * 1000 + 7
        return out

    return MarketData(*(poison(df) for df in (data.open, data.high, data.low, data.close, data.volume, data.macro)))


def assert_no_lookahead(strategy, data: MarketData, n_checks: int = 20, seed: int = 0) -> None:
    """Raise AssertionError if `strategy.weights` uses any data after day t."""
    params = dict(strategy.PARAMS)
    full = strategy.weights(data, params).reindex(columns=data.tickers).fillna(0.0)
    rng = np.random.default_rng(seed)
    # Check days spread across the sample, excluding the very last day.
    picks = sorted(rng.choice(len(data.dates) - 1, size=min(n_checks, len(data.dates) - 1), replace=False))

    for i in picks:
        t = data.dates[i]
        for label, view in [("truncated", data.until(t)), ("poisoned", _poison_after(data, t))]:
            row = strategy.weights(view, params).reindex(columns=data.tickers).fillna(0.0).loc[t]
            if not np.allclose(row.to_numpy(), full.loc[t].to_numpy(), atol=1e-12):
                raise AssertionError(
                    f"lookahead detected in {strategy.NAME!r}: weights on {t.date()} change "
                    f"when data after that day is {label}"
                )
