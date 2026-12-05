"""Strategy registry.

A strategy is a Python module that defines:
    NAME:        short id, e.g. "momentum"
    DESCRIPTION: one sentence for the UI
    PARAMS:      dict of default parameters
    weights(data: MarketData, params: dict) -> DataFrame
        Target weights, one row per day, one column per ticker. Row t may only
        use data up to and including day t (enforced by the test suite).

To add your own: create a module in this folder and add it to REGISTRY below.
"""
from bt.strategies import momentum, spy_buy_hold, trend_filter

REGISTRY = {m.NAME: m for m in (spy_buy_hold, momentum, trend_filter)}


def get(name: str):
    if name not in REGISTRY:
        raise KeyError(f"Unknown strategy {name!r}. Available: {sorted(REGISTRY)}")
    return REGISTRY[name]
