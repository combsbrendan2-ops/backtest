"""Trend filter: hold SPY when it is above its moving average, else cash."""
import pandas as pd

from bt.config import BENCHMARK

NAME = "trend_filter"
DESCRIPTION = "Hold SPY when its price is above its N-day moving average, otherwise cash."
PARAMS = {"sma_days": 200}


def weights(data, params: dict) -> pd.DataFrame:
    p = {**PARAMS, **params}
    spy = data.close[BENCHMARK]
    sma = spy.rolling(p["sma_days"]).mean()  # NaN until enough history: stay in cash
    w = pd.DataFrame(0.0, index=data.dates, columns=data.tickers)
    w[BENCHMARK] = (spy > sma).astype(float)
    return w
