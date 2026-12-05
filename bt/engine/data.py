"""MarketData: everything a strategy is allowed to see, in one object.

Prices are "wide" tables: one row per trading day, one column per ticker.
All prices are total-return adjusted (dividends reinvested).

Macro (FRED) series are shifted by one trading day, so a value published on
day t is first visible on day t+1. Monthly series (CPI, unemployment, Fed
Funds) are dated the 1st of the month they describe but published weeks
later, so they are first re-dated to an estimated release date.
"""
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from bt.config import BENCHMARK, FRED_SERIES, MONTHLY_MACRO, MONTHLY_RELEASE_LAG, PRICE_START
from bt.data import fred, prices, store, universe


@dataclass(frozen=True)
class MarketData:
    open: pd.DataFrame
    high: pd.DataFrame
    low: pd.DataFrame
    close: pd.DataFrame
    volume: pd.DataFrame
    macro: pd.DataFrame  # already lagged by one day
    excluded: dict = field(default_factory=dict)  # ticker -> why it was left out

    @classmethod
    def from_panels(cls, open_, high, low, close, volume, raw_macro: pd.DataFrame) -> "MarketData":
        """Build from price panels plus *un-lagged* macro data (aligned here)."""
        columns = {name: _as_released(name, raw_macro[name].dropna()) for name in raw_macro.columns}
        macro = pd.DataFrame(index=close.index)
        for name, series in columns.items():
            # Carry each value forward until the next one, on the trading calendar.
            macro[name] = series.reindex(close.index.union(series.index)).ffill().reindex(close.index)
        return cls(open_, high, low, close, volume, macro.shift(1))

    @property
    def dates(self) -> pd.DatetimeIndex:
        return self.close.index

    @property
    def tickers(self) -> list[str]:
        return list(self.close.columns)

    def until(self, ts) -> "MarketData":
        """A copy containing only rows dated on or before `ts` (no future data)."""
        ts = pd.Timestamp(ts)
        return MarketData(*(df.loc[:ts] for df in _panels(self)), excluded=self.excluded)


def _as_released(name: str, series: pd.Series) -> pd.Series:
    """Re-date a monthly series from 'month described' to 'estimated release day'."""
    if name not in MONTHLY_MACRO:
        return series
    released = series.copy()
    released.index = series.index + pd.DateOffset(**MONTHLY_RELEASE_LAG)
    return released


def _panels(data: "MarketData") -> tuple:
    return (data.open, data.high, data.low, data.close, data.volume, data.macro)


def load_market_data(
    tickers: list[str] | None = None,
    start: str = PRICE_START,
    end: str | None = None,
    exclude_quality_errors: bool = True,
) -> MarketData:
    """Load cached prices (adjusted) and macro series into a MarketData.

    Dates follow SPY's trading calendar. A ticker missing on a day is NaN.
    Tickers that failed a data-quality ERROR check are left out (their data is
    known to be wrong) and listed in `.excluded`; we never patch data by hand.
    """
    if tickers is None:
        tickers = universe.load_universe() or [BENCHMARK]
    if BENCHMARK not in tickers:
        tickers = [BENCHMARK, *tickers]

    excluded = {}
    report = store.load_frame("quality_report")
    if exclude_quality_errors and report is not None and len(report):
        errors = report[(report["level"] == "error") & (report["ticker"] != BENCHMARK)]
        excluded = errors.groupby("ticker")["check"].first().to_dict()
        tickers = [t for t in tickers if t not in excluded]

    frames = {t: prices.load_prices(t) for t in tickers}
    frames = {t: df for t, df in frames.items() if df is not None}
    calendar = frames[BENCHMARK].loc[start:end].index

    def panel(col: str) -> pd.DataFrame:
        return pd.DataFrame({t: df[col] for t, df in frames.items()}).reindex(calendar)

    macro_series = {sid: fred.load_series(sid) for sid in FRED_SERIES}
    raw_macro = pd.DataFrame({k: v for k, v in macro_series.items() if v is not None})
    data = MarketData.from_panels(
        panel("adj_open"), panel("adj_high"), panel("adj_low"), panel("adj_close"), panel("volume"), raw_macro
    )
    return MarketData(*_panels(data), excluded=excluded)


def synthetic_market_data(n_tickers: int = 20, n_days: int = 800, seed: int = 0) -> MarketData:
    """Random-walk prices for tests. Deterministic for a given seed. Includes SPY."""
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range("2015-01-01", periods=n_days)
    names = [BENCHMARK] + [f"T{i:02d}" for i in range(n_tickers - 1)]
    daily = rng.normal(0.0003, 0.015, size=(n_days, n_tickers))
    close = pd.DataFrame(100 * np.exp(np.cumsum(daily, axis=0)), index=dates, columns=names)
    gap = rng.normal(0, 0.003, size=close.shape)
    open_ = close.shift(1).fillna(close) * np.exp(gap)
    high = np.maximum(open_, close) * 1.005
    low = np.minimum(open_, close) * 0.995
    volume = pd.DataFrame(1e6, index=dates, columns=names)
    macro = pd.DataFrame({"DTB3": 2.0, "VIXCLS": 18 + rng.normal(0, 2, n_days)}, index=dates)
    return MarketData.from_panels(open_, high, low, close, volume, macro)
