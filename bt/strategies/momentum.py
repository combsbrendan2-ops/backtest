"""Cross-sectional momentum (the classic "12-1" signal).

Score each stock by its return from 12 months ago to 1 month ago. Skipping the
most recent month avoids short-term reversal. Go long the `top_n` highest
scores and short the `bottom_n` lowest, equal weight within each side.
"""
import pandas as pd

from bt.config import BENCHMARK

NAME = "momentum"
DESCRIPTION = "Long the top-N and short the bottom-N stocks by 12-1 month return, equal weight."
PARAMS = {"lookback": 252, "skip": 21, "top_n": 20, "bottom_n": 0}


def weights(data, params: dict) -> pd.DataFrame:
    p = {**PARAMS, **params}
    close = data.close.drop(columns=[BENCHMARK], errors="ignore")
    # shift() only looks backwards, so row t uses prices from t-skip and t-lookback.
    score = close.shift(p["skip"]) / close.shift(p["lookback"]) - 1
    # Only rank stocks that have a price today (can't buy a stock that isn't trading).
    score = score.where(close.notna())

    rank_from_top = score.rank(axis=1, ascending=False)
    rank_from_bottom = score.rank(axis=1, ascending=True)
    w = pd.DataFrame(0.0, index=close.index, columns=close.columns)
    if p["top_n"] > 0:
        w[rank_from_top <= p["top_n"]] = 1.0 / p["top_n"]
    if p["bottom_n"] > 0:
        w[rank_from_bottom <= p["bottom_n"]] = -1.0 / p["bottom_n"]
    return w.reindex(columns=data.tickers, fill_value=0.0)
