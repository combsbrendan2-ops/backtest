"""Performance metrics. Every formula is the textbook one, written out plainly."""
import numpy as np
import pandas as pd

from bt.config import BENCHMARK
from bt.engine.data import MarketData

TRADING_DAYS = 252


def drawdown(equity: pd.Series) -> pd.Series:
    """How far below its previous peak the equity curve is, e.g. -0.25 = 25% down."""
    return equity / equity.cummax() - 1


def compute_metrics(
    returns: pd.Series,
    rf_daily: pd.Series | None = None,
    turnover: pd.Series | None = None,
    costs: pd.Series | None = None,
) -> dict:
    """Standard metrics for a daily return series."""
    returns = returns.fillna(0.0)
    equity = (1 + returns).cumprod()
    years = len(returns) / TRADING_DAYS
    rf = rf_daily.reindex(returns.index).fillna(0.0) if rf_daily is not None else 0.0
    excess = returns - rf
    std = excess.std()
    monthly = (1 + returns).resample("ME").prod() - 1

    return {
        "total_return": equity.iloc[-1] - 1,
        "cagr": equity.iloc[-1] ** (1 / years) - 1 if years > 0 else np.nan,
        "volatility": returns.std() * np.sqrt(TRADING_DAYS),
        # Sharpe = average excess return / its volatility, annualized.
        # Undefined (NaN) when volatility is zero, rather than infinite.
        "sharpe": excess.mean() / std * np.sqrt(TRADING_DAYS) if std > 1e-12 else np.nan,
        # Equity starts at 1.0 before the first day, so include that peak.
        "max_drawdown": drawdown(pd.concat([pd.Series([1.0]), equity])).min(),
        "win_rate_days": (returns > 0).mean(),
        "win_rate_months": (monthly > 0).mean(),
        "annual_turnover": turnover.sum() / years if turnover is not None and years > 0 else np.nan,
        "total_costs": costs.sum() if costs is not None else np.nan,
    }


def benchmark_returns(data: MarketData, index: pd.DatetimeIndex) -> pd.Series:
    """SPY buy-and-hold total return (dividends reinvested) on the same days."""
    spy = data.close[BENCHMARK].reindex(index)
    return spy.pct_change().fillna(0.0).rename(BENCHMARK)


def risk_free_daily(data: MarketData, index: pd.DatetimeIndex) -> pd.Series | None:
    """Daily risk-free rate from the 3-month T-bill (DTB3, in percent per year)."""
    if "DTB3" not in data.macro:
        return None
    return (data.macro["DTB3"].reindex(index).ffill() / 100 / TRADING_DAYS).fillna(0.0)
