"""The backtest engine.

How one backtest works
----------------------
1. The strategy computes target weights for every day at once (vectorized).
   Row t may only use data up to day t; tests/test_no_lookahead.py checks this.
2. We only act on targets from rebalance days (the first day, then the last
   trading day of each month or week). A target decided at the CLOSE of day t is traded at the OPEN
   of day t+1. Nothing can be bought at a price the strategy already saw.
3. We step through the days with a plain loop. Each day:
     a. overnight:  holdings earn  open[t] / close[t-1] - 1
     b. trade:      if yesterday was a rebalance day, move to the target
                    weights and pay costs on the amount traded (turnover)
     c. intraday:   holdings earn  close[t] / open[t] - 1
     d. borrow fee: short positions pay a small fee every day
   Weights drift with prices between trades, which is why this part is a
   loop: today's holdings depend on yesterday's.

Weights are fractions of portfolio value: 0.5 = half the money in that stock,
-0.5 = a short worth half the portfolio. Whatever is not invested is cash,
earning 0.
"""
from dataclasses import dataclass, field
from typing import Callable, Literal

import numpy as np
import pandas as pd

from bt.engine.data import MarketData

WeightsFn = Callable[[MarketData, dict], pd.DataFrame]
TRADING_DAYS = 252


@dataclass
class Costs:
    commission_bps: float = 5.0  # per dollar traded, one way
    slippage_bps: float = 5.0  # per dollar traded, one way
    borrow_annual: float = 0.005  # yearly fee on the value of short positions

    @property
    def per_dollar_traded(self) -> float:
        return (self.commission_bps + self.slippage_bps) / 10_000


@dataclass
class BacktestResult:
    returns: pd.Series  # daily portfolio returns (after costs)
    equity: pd.Series  # growth of $1
    weights: pd.DataFrame  # weights held at each close
    turnover: pd.Series  # sum of |weight changes| on each trade day
    costs: pd.Series  # trading costs as a fraction of portfolio value
    blocked_trades: int = 0  # wanted positions that couldn't trade (no price)
    params: dict = field(default_factory=dict)


def rebalance_dates(dates: pd.DatetimeIndex, freq: Literal["D", "W", "M"]) -> pd.DatetimeIndex:
    """Last trading day of each day / week / month in `dates`."""
    if freq == "D":
        return dates
    period = {"W": "W", "M": "M"}[freq]
    s = pd.Series(dates, index=dates)
    return pd.DatetimeIndex(s.groupby(dates.to_period(period)).max().values)


def run_backtest(
    data: MarketData,
    weights_fn: WeightsFn,
    params: dict | None = None,
    start=None,
    end=None,
    freq: Literal["D", "W", "M"] = "M",
    costs: Costs = Costs(),
    max_gross: float = 2.0,
) -> BacktestResult:
    """Simulate a strategy from `start` to `end` (inclusive). See module docstring."""
    params = dict(params or {})
    end = pd.Timestamp(end) if end is not None else data.dates[-1]
    start = pd.Timestamp(start) if start is not None else data.dates[0]

    # The strategy never receives rows after `end`.
    visible = data.until(end)
    tickers = visible.tickers
    targets = weights_fn(visible, params).reindex(index=visible.dates, columns=tickers).fillna(0.0)

    days = visible.dates[visible.dates >= start]
    if len(days) == 0:
        raise ValueError(f"no trading days in window {start.date()} to {end.date()}")
    # Prices used to VALUE positions. On a day with no price we carry the last
    # known close forward, so a move across a gap is counted when trading resumes
    # (instead of silently vanishing). If only the open is missing, use the close.
    last_close = visible.close.ffill()
    closes = last_close.loc[days].to_numpy()
    opens = visible.open.fillna(last_close).loc[days].to_numpy()
    prev_closes = last_close.shift(1).loc[days].to_numpy()
    # Prices used to decide if we CAN trade: only a real opening price counts.
    real_opens = visible.open.loc[days].to_numpy()
    # Rebalance on each period end, plus the first day so we start invested.
    signal_days = set(rebalance_dates(days, freq)) | {days[0]}

    n_days, n_assets = len(days), len(tickers)
    w = np.zeros(n_assets)  # current weights
    pending = None  # target waiting to be traded at the next open
    blocked = 0
    out_returns = np.zeros(n_days)
    out_weights = np.zeros((n_days, n_assets))
    out_turnover = np.zeros(n_days)
    out_costs = np.zeros(n_days)

    for i in range(n_days):
        # a. Overnight move (none on the first day: there is no "yesterday").
        r_overnight = np.nan_to_num(opens[i] / prev_closes[i] - 1) if i > 0 else np.zeros(n_assets)
        growth_overnight = 1 + w @ r_overnight
        w = _drift(w, r_overnight, growth_overnight)

        # b. Trade at the open, if yesterday's close produced a new target.
        cost = 0.0
        if pending is not None:
            target = pending.copy()
            tradable = ~np.isnan(real_opens[i])
            # Can't trade a stock with no price today: keep whatever we hold.
            wants_change = ~tradable & ~np.isclose(target, w)
            blocked += int(wants_change.sum())
            target[~tradable] = w[~tradable]
            gross = np.abs(target).sum()
            if gross > max_gross:
                target *= max_gross / gross
            turnover = np.abs(target - w).sum()
            cost = turnover * costs.per_dollar_traded
            out_turnover[i], out_costs[i] = turnover, cost
            w, pending = target, None

        # c. Intraday move.
        r_intraday = np.nan_to_num(closes[i] / opens[i] - 1)
        growth_intraday = 1 + w @ r_intraday
        w = _drift(w, r_intraday, growth_intraday)

        # d. Borrow fee on shorts, one trading day's worth.
        fee = np.abs(np.minimum(w, 0)).sum() * costs.borrow_annual / TRADING_DAYS

        out_returns[i] = growth_overnight * (1 - cost) * growth_intraday - 1 - fee
        out_weights[i] = w

        # Today's close is a rebalance day: queue the target for tomorrow's open.
        if days[i] in signal_days and i < n_days - 1:
            pending = targets.loc[days[i]].to_numpy()

    returns = pd.Series(out_returns, index=days, name="strategy")
    return BacktestResult(
        returns=returns,
        equity=(1 + returns).cumprod(),
        weights=pd.DataFrame(out_weights, index=days, columns=tickers),
        turnover=pd.Series(out_turnover, index=days),
        costs=pd.Series(out_costs, index=days),
        blocked_trades=blocked,
        params=params,
    )


def _drift(w: np.ndarray, asset_returns: np.ndarray, portfolio_growth: float) -> np.ndarray:
    """New weights after prices move: winners become a bigger share."""
    if portfolio_growth <= 0:
        return np.zeros_like(w)  # wiped out
    return w * (1 + asset_returns) / portfolio_growth
