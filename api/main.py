"""HTTP API for the terminal UI.

This file is deliberately thin: every number comes from a function in bt/.
Run it with:  uvicorn api.main:app --port 8000
"""
import json
import math
from functools import lru_cache

import pandas as pd
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from bt import analytics, strategies
from bt.config import BENCHMARK, FRED_SERIES, REPO_ROOT, TRAIN_END, TRAIN_START
from bt.data import fundamentals, store
from bt.engine.backtest import Costs, run_backtest
from bt.engine.data import MarketData, load_market_data
from bt.engine.metrics import benchmark_returns, compute_metrics, drawdown, risk_free_daily

app = FastAPI(title="Research Terminal API")
RESULTS_FILE = REPO_ROOT / "research" / "results" / "oos.json"


@lru_cache(maxsize=1)
def get_data() -> MarketData:
    """Load all cached market data once per server process (a few seconds)."""
    return load_market_data()


def clean(x):
    """Make a value JSON-safe: NaN/inf become null, numpy numbers become floats."""
    if isinstance(x, dict):
        return {k: clean(v) for k, v in x.items()}
    if isinstance(x, list | tuple):
        return [clean(v) for v in x]
    if isinstance(x, float | int) and not isinstance(x, bool):
        return None if not math.isfinite(x) else x
    if hasattr(x, "item"):  # numpy scalar
        return clean(x.item())
    return x


def series_points(s: pd.Series, key: str = "value") -> list[dict]:
    """A Series as [{"time": "YYYY-MM-DD", key: value}, ...] for charts."""
    s = s.dropna()
    return [{"time": d.strftime("%Y-%m-%d"), key: float(v)} for d, v in s.items()]


def _require_ticker(ticker: str) -> str:
    ticker = ticker.upper()
    if ticker not in get_data().tickers:
        raise HTTPException(404, f"Unknown ticker {ticker!r}")
    return ticker


@app.get("/api/health")
def health():
    data = get_data()
    return {"status": "ok", "n_tickers": len(data.tickers), "last_date": data.dates[-1].date().isoformat(),
            "excluded": data.excluded}


@app.get("/api/universe")
def universe_list():
    """All tickers with name and sector (from the fundamentals snapshot, if any)."""
    data = get_data()
    funda = fundamentals.load_fundamentals()
    info = funda.set_index("ticker")[["name", "sector"]].to_dict("index") if funda is not None else {}
    return clean([{"ticker": t, **info.get(t, {"name": None, "sector": None})} for t in data.tickers])


@lru_cache(maxsize=4)
def _summary(data_id: int) -> list[dict]:
    return analytics.summary_table(get_data()).to_dict("records")


@app.get("/api/summary")
def summary():
    """Watchlist rows for every ticker."""
    return clean(_summary(id(get_data())))


@app.get("/api/prices/{ticker}")
def prices(ticker: str):
    """Daily OHLCV bars (total-return adjusted) plus headline stats."""
    ticker = _require_ticker(ticker)
    data = get_data()
    frame = pd.DataFrame({
        "open": data.open[ticker], "high": data.high[ticker], "low": data.low[ticker],
        "close": data.close[ticker], "volume": data.volume[ticker],
    }).dropna()
    bars = [{"time": d.strftime("%Y-%m-%d"), **row} for d, row in frame.to_dict("index").items()]
    stats = analytics.security_stats(data.close[ticker], data.close[BENCHMARK])
    return clean({"ticker": ticker, "bars": bars, "stats": stats})


@app.get("/api/fundamentals/{ticker}")
def fundamentals_for(ticker: str):
    funda = fundamentals.load_fundamentals()
    if funda is None or ticker.upper() not in set(funda["ticker"]):
        raise HTTPException(404, f"No fundamentals for {ticker!r}")
    return clean(funda.set_index("ticker").loc[ticker.upper()].to_dict())


@app.get("/api/compare/{ticker}")
def compare(ticker: str, vs: str = BENCHMARK, window: int = 63):
    ticker, vs = _require_ticker(ticker), _require_ticker(vs)
    data = get_data()
    out = analytics.compare(data.close[ticker], data.close[vs], window=window)
    points = [{"time": d.strftime("%Y-%m-%d"), **row} for d, row in out.to_dict("index").items()]
    return clean({"ticker": ticker, "vs": vs, "window": window, "points": points})


@app.get("/api/macro")
def macro():
    """FRED series as shown in the UI (CPI as year-over-year %). Not lagged: display only."""
    from bt.data import fred

    out = []
    for sid, label in FRED_SERIES.items():
        s = fred.load_series(sid)
        if s is None:
            continue
        shown = analytics.macro_display(sid, s).loc["2008-01-01":]
        label = "CPI inflation, year over year (%)" if sid == "CPIAUCSL" else label
        out.append({"id": sid, "label": label, "points": series_points(shown)})
    return clean(out)


@app.get("/api/strategies")
def strategy_list():
    return [{"name": m.NAME, "description": m.DESCRIPTION, "params": m.PARAMS} for m in strategies.REGISTRY.values()]


class BacktestRequest(BaseModel):
    strategy: str
    params: dict = {}
    start: str = TRAIN_START
    end: str = TRAIN_END
    freq: str = "M"
    commission_bps: float = 5.0
    slippage_bps: float = 5.0
    borrow_annual: float = 0.005
    max_gross: float = 2.0


def _parse_date(text: str, name: str) -> pd.Timestamp:
    try:
        return pd.Timestamp(text)
    except (ValueError, TypeError) as exc:
        raise HTTPException(400, f"{name} is not a valid date: {text!r} (use YYYY-MM-DD)") from exc


def _check_params(defaults: dict, given: dict) -> dict:
    """Only known parameters, with the same kind of value as the default."""
    checked = {}
    for name, value in given.items():
        if name not in defaults:
            raise HTTPException(400, f"Unknown parameter {name!r}. This strategy takes: {', '.join(defaults)}.")
        default = defaults[name]
        is_number = isinstance(value, int | float) and not isinstance(value, bool)
        if isinstance(default, int | float) and not isinstance(default, bool):
            if not is_number:
                raise HTTPException(400, f"Parameter {name!r} must be a number, got {value!r}.")
            if isinstance(default, int):
                if float(value) != int(value):
                    raise HTTPException(400, f"Parameter {name!r} must be a whole number, got {value!r}.")
                value = int(value)
        elif type(value) is not type(default):
            raise HTTPException(400, f"Parameter {name!r} must be a {type(default).__name__}, got {value!r}.")
        checked[name] = value
    return checked


@app.post("/api/backtest")
def backtest(req: BacktestRequest):
    """Run a strategy on the TRAIN window only. The test period is off-limits here."""
    try:
        module = strategies.get(req.strategy)
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    start, end = _parse_date(req.start, "start"), _parse_date(req.end, "end")
    if end > pd.Timestamp(TRAIN_END):
        raise HTTPException(400, f"End date must be on or before {TRAIN_END}: the test period is only "
                                 "run once, by the frozen-strategy script.")
    if start > end:
        raise HTTPException(400, "Start date must be before the end date.")
    if req.freq not in ("D", "W", "M"):
        raise HTTPException(400, "freq must be D, W or M")
    # Negative costs would show fake profits; a gross cap <= 0 would flip or erase positions.
    if min(req.commission_bps, req.slippage_bps, req.borrow_annual) < 0:
        raise HTTPException(400, "Costs cannot be negative.")
    if req.max_gross <= 0:
        raise HTTPException(400, "max_gross must be greater than 0.")
    params = {**module.PARAMS, **_check_params(module.PARAMS, req.params)}

    data = get_data()
    costs = Costs(req.commission_bps, req.slippage_bps, req.borrow_annual)
    try:
        res = run_backtest(data, module.weights, params, start=start, end=end,
                           freq=req.freq, costs=costs, max_gross=req.max_gross)
    except ValueError as exc:  # e.g. no trading days in the window
        raise HTTPException(400, str(exc)) from exc
    bench = benchmark_returns(data, res.returns.index)
    rf = risk_free_daily(data, res.returns.index)
    bench_equity = (1 + bench).cumprod()
    monthly_turnover = res.turnover.resample("ME").sum()

    return clean({
        "strategy": req.strategy,
        "params": params,
        "metrics": {
            "strategy": compute_metrics(res.returns, rf, res.turnover, res.costs),
            "benchmark": compute_metrics(bench, rf),
        },
        "equity": series_points(res.equity),
        "benchmark_equity": series_points(bench_equity),
        "drawdown": series_points(drawdown(res.equity)),
        "benchmark_drawdown": series_points(drawdown(bench_equity)),
        "monthly_turnover": series_points(monthly_turnover),
        "blocked_trades": res.blocked_trades,
        "excluded": data.excluded,
        "latest_weights": {t: w for t, w in res.weights.iloc[-1].items() if abs(w) > 1e-6},
    })


@app.get("/api/results")
def results():
    """The frozen strategy's out-of-sample report, once it has been run."""
    if not RESULTS_FILE.exists():
        raise HTTPException(404, "No out-of-sample results yet: the strategy has not been frozen and tested.")
    report = json.loads(RESULTS_FILE.read_text())  # always the FIRST run
    report["reruns"] = len(list(RESULTS_FILE.parent.glob("oos_rerun_*.json")))
    return clean(report)


@app.get("/api/data-status")
def data_status():
    """Pull report and quality issues, so data problems are visible in the UI."""
    pull = store.load_frame("pull_report")
    quality = store.load_frame("quality_report")
    return clean({
        "pull": pull.to_dict("records") if pull is not None else [],
        "quality": quality.to_dict("records") if quality is not None else [],
        "excluded": get_data().excluded,
    })
