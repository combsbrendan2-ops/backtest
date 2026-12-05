"""Analytics shown in the terminal: returns, volatility, drawdown, beta, compare.

All inputs are total-return adjusted closing prices (dividends reinvested).
When there is not enough history for a number, it is None: never a guess.
"""
import numpy as np
import pandas as pd

from bt.config import BENCHMARK
from bt.engine.data import MarketData
from bt.engine.metrics import drawdown

TRADING_DAYS = 252
PERIODS = {"1d": 1, "1w": 5, "1m": 21, "3m": 63, "6m": 126, "1y": 252, "3y": 756, "5y": 1260}


def _num(x) -> float | None:
    """Float, or None for NaN/inf (so the UI shows a dash instead of a fake number)."""
    return None if x is None or not np.isfinite(x) else float(x)


def period_return(prices: pd.Series, days: int) -> float | None:
    """Return over the last `days` trading days."""
    prices = prices.dropna()
    if len(prices) <= days:
        return None
    return _num(prices.iloc[-1] / prices.iloc[-1 - days] - 1)


def ytd_return(prices: pd.Series) -> float | None:
    """Return since the last close of the previous calendar year."""
    prices = prices.dropna()
    before = prices[prices.index.year < prices.index[-1].year]
    return None if before.empty else _num(prices.iloc[-1] / before.iloc[-1] - 1)


def security_stats(prices: pd.Series, benchmark: pd.Series) -> dict:
    """Headline numbers for one security (the security page's stat cards)."""
    prices = prices.dropna()
    returns = prices.pct_change().dropna()
    last_year = returns.iloc[-TRADING_DAYS:]
    bench = benchmark.pct_change().reindex(last_year.index)
    beta = last_year.cov(bench) / bench.var() if bench.var() > 0 else np.nan
    high_52w = prices.iloc[-TRADING_DAYS:].max()

    stats = {f"ret_{k}": period_return(prices, d) for k, d in PERIODS.items()}
    stats.update(
        {
            "ret_ytd": ytd_return(prices),
            "vol_1y": _num(last_year.std() * np.sqrt(TRADING_DAYS)) if len(last_year) > 20 else None,
            "max_drawdown": _num(drawdown(prices).min()),
            "max_drawdown_1y": _num(drawdown(prices.iloc[-TRADING_DAYS:]).min()),
            "dist_from_high": _num(prices.iloc[-1] / high_52w - 1),
            "beta_1y": _num(beta) if len(last_year) > 20 else None,
            "first_date": prices.index[0].date().isoformat(),
            "last_date": prices.index[-1].date().isoformat(),
        }
    )
    return stats


def summary_table(data: MarketData, spark_days: int = 63) -> pd.DataFrame:
    """One row per ticker for the watchlist, computed for all tickers at once."""
    close = data.close
    rows = []
    for ticker in close.columns:
        s = close[ticker].dropna()
        if s.empty:
            continue
        yearly = s.pct_change().iloc[-TRADING_DAYS:]
        rows.append(
            {
                "ticker": ticker,
                "last": _num(s.iloc[-1]),
                "last_date": s.index[-1].date().isoformat(),
                "chg_1d": period_return(s, 1),
                "ret_1m": period_return(s, 21),
                "ret_3m": period_return(s, 63),
                "ret_ytd": ytd_return(s),
                "ret_1y": period_return(s, 252),
                "vol_1y": _num(yearly.std() * np.sqrt(TRADING_DAYS)) if len(yearly) > 20 else None,
                "dist_from_high": _num(s.iloc[-1] / s.iloc[-TRADING_DAYS:].max() - 1),
                "spark": [float(v) for v in s.iloc[-spark_days:]],
            }
        )
    return pd.DataFrame(rows)


def compare(a: pd.Series, b: pd.Series, window: int = 63) -> pd.DataFrame:
    """Compare two price series over their common dates.

    a, b:      both rebased to 100 on the first common day
    relative:  a / b rebased to 100 (rising = a is outperforming)
    beta/corr: rolling `window`-day beta of a vs b and correlation
    """
    both = pd.concat({"a": a, "b": b}, axis=1).dropna()
    rebased = both / both.iloc[0] * 100
    ra, rb = both["a"].pct_change(), both["b"].pct_change()
    return pd.DataFrame(
        {
            "a": rebased["a"],
            "b": rebased["b"],
            "relative": rebased["a"] / rebased["b"] * 100,
            "beta": ra.rolling(window).cov(rb) / rb.rolling(window).var(),
            "corr": ra.rolling(window).corr(rb),
        }
    )


def macro_display(series_id: str, s: pd.Series) -> pd.Series:
    """How each FRED series is shown. CPI is an index level, so show YoY % change."""
    if series_id == "CPIAUCSL":
        return (s / s.shift(12) - 1) * 100
    return s


def benchmark_series(data: MarketData) -> pd.Series:
    return data.close[BENCHMARK]
