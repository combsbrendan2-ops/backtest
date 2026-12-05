"""Hand-computed tests for the backtest engine."""
import numpy as np
import pandas as pd
import pytest

from bt.engine.backtest import Costs, rebalance_dates, run_backtest
from bt.engine.data import MarketData

NO_COSTS = Costs(commission_bps=0, slippage_bps=0, borrow_annual=0)
DATES = pd.bdate_range("2024-01-01", periods=4)


def market(opens: dict, closes: dict) -> MarketData:
    o = pd.DataFrame(opens, index=DATES, dtype=float)
    c = pd.DataFrame(closes, index=DATES, dtype=float)
    return MarketData.from_panels(o, o.combine(c, np.maximum), o.combine(c, np.minimum), c, c * 0 + 1, pd.DataFrame(index=DATES))


def constant(weights: dict):
    """A strategy that always wants the same weights."""
    return lambda data, params: pd.DataFrame(weights, index=data.dates)


def test_single_asset_buy_hold_matches_price_return():
    data = market({"SPY": [100, 101, 102, 104]}, {"SPY": [100, 102, 103, 105]})
    res = run_backtest(data, constant({"SPY": 1.0}), freq="D", costs=NO_COSTS)
    # Signal at close of day 0, bought at the day-1 open (101), held to the last close (105).
    assert res.equity.iloc[-1] == pytest.approx(105 / 101)
    assert res.returns.iloc[0] == 0.0


def test_trade_fills_next_open():
    """A jump between close t and open t+1 is NOT earned by a signal from day t."""
    data = market({"SPY": [100, 150, 150, 150]}, {"SPY": [100, 150, 150, 150]})
    res = run_backtest(data, constant({"SPY": 1.0}), freq="D", costs=NO_COSTS)
    assert res.equity.iloc[-1] == pytest.approx(1.0)


def test_costs_charged_on_turnover():
    flat = {"SPY": [100] * 4}
    res = run_backtest(market(flat, flat), constant({"SPY": 1.0}), freq="D", costs=Costs(5, 5, 0))
    assert res.turnover.sum() == pytest.approx(1.0)  # bought once, then held
    assert res.equity.iloc[-1] == pytest.approx(1 - 0.0010)
    assert res.costs.sum() == pytest.approx(0.0010)


def test_gross_capped():
    flat = {"A": [100] * 4, "B": [100] * 4}
    res = run_backtest(market(flat, flat), constant({"A": 2.0, "B": -2.0}), freq="D", costs=NO_COSTS, max_gross=2.0)
    held = res.weights.iloc[-1]
    assert held["A"] == pytest.approx(1.0) and held["B"] == pytest.approx(-1.0)


def test_missing_price_blocks_trade():
    opens = {"A": [100] * 4, "B": [np.nan, np.nan, 100, 100]}  # B not trading on day 1
    res = run_backtest(market(opens, opens), constant({"A": 0.5, "B": 0.5}), freq="D", costs=NO_COSTS)
    assert res.weights["B"].iloc[1] == 0.0
    assert res.weights["B"].iloc[2] == pytest.approx(0.5)  # bought once it trades
    assert res.blocked_trades == 1


def test_borrow_fee_on_shorts():
    flat = {"A": [100] * 4}
    res = run_backtest(market(flat, flat), constant({"A": -1.0}), freq="D", costs=Costs(0, 0, 0.0252))
    # Short from day 1: 3 days of fee at 2.52%/252 = 0.01% per day.
    assert res.equity.iloc[-1] == pytest.approx((1 - 0.0001) ** 3)


def test_all_zero_weights_is_cash():
    data = market({"A": [100, 50, 25, 10]}, {"A": [100, 50, 25, 10]})
    res = run_backtest(data, constant({"A": 0.0}), freq="D", costs=NO_COSTS)
    assert (res.equity == 1.0).all()


def test_weights_for_unknown_tickers_are_ignored():
    flat = {"A": [100] * 4}
    res = run_backtest(market(flat, flat), constant({"A": 1.0, "ZZZ": 1.0}), freq="D", costs=NO_COSTS)
    assert list(res.weights.columns) == ["A"]


def test_monthly_rebalance_dates_are_month_ends():
    dates = pd.bdate_range("2024-01-01", "2024-03-31")
    got = rebalance_dates(dates, "M")
    assert list(got.strftime("%m-%d")) == ["01-31", "02-29", "03-29"]
    assert len(rebalance_dates(dates, "D")) == len(dates)
    assert all(d.weekday() == 4 for d in rebalance_dates(dates, "W")[:-1])  # Fridays


def test_monthly_strategy_invests_from_first_day():
    """The first day of a backtest is always a signal day, so we don't sit in
    cash until the first month-end (found comparing spy_buy_hold to SPY)."""
    days = pd.bdate_range("2024-01-01", periods=10)  # all inside January
    px = pd.DataFrame({"SPY": np.linspace(100, 110, 10)}, index=days)
    data = MarketData.from_panels(px, px, px, px, px, pd.DataFrame(index=days))
    res = run_backtest(data, constant({"SPY": 1.0}), freq="M", costs=NO_COSTS)
    assert res.weights["SPY"].iloc[1] > 0.99  # bought at day-1 open


def test_engine_buy_hold_matches_benchmark():
    """Running 100% SPY through the engine with no costs must reproduce SPY's
    own return day by day (after the first day's next-open entry)."""
    from bt import strategies
    from bt.engine.data import synthetic_market_data
    from bt.engine.metrics import benchmark_returns

    data = synthetic_market_data(n_tickers=3, n_days=300)
    res = run_backtest(data, strategies.get("spy_buy_hold").weights, costs=NO_COSTS)
    bench = benchmark_returns(data, res.returns.index)
    assert (res.returns - bench).iloc[2:].abs().max() < 1e-12


def test_loss_across_missing_price_gap_is_counted():
    """Holding through days with no price must not erase the move across the gap."""
    days = pd.bdate_range("2024-01-01", periods=6)
    c = pd.DataFrame({"A": [100, 100, np.nan, np.nan, 50, 50]}, index=days, dtype=float)
    data = MarketData.from_panels(c, c, c, c, c * 0 + 1, pd.DataFrame(index=days))
    res = run_backtest(data, lambda d, p: pd.DataFrame({"A": 1.0}, index=d.dates), freq="M", costs=NO_COSTS)
    assert res.equity.iloc[-1] == pytest.approx(0.5)


def test_missing_open_with_close_still_counts_the_move():
    days = pd.bdate_range("2024-01-01", periods=4)
    o = pd.DataFrame({"A": [100, 100, np.nan, 50]}, index=days, dtype=float)
    c = pd.DataFrame({"A": [100, 100, 50, 50]}, index=days, dtype=float)
    data = MarketData.from_panels(o, c, c, c, c * 0 + 1, pd.DataFrame(index=days))
    res = run_backtest(data, lambda d, p: pd.DataFrame({"A": 1.0}, index=d.dates), freq="M", costs=NO_COSTS)
    assert res.equity.iloc[-1] == pytest.approx(0.5)


def test_empty_window_raises_clear_error():
    flat = {"A": [100] * 4}
    with pytest.raises(ValueError, match="no trading days"):
        run_backtest(market(flat, flat), constant({"A": 1.0}), start="2024-02-01", end="2024-01-02")
