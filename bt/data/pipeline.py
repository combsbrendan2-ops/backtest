"""The one-command data pull: universe -> prices -> macro -> fundamentals -> checks.

Every network function is a parameter, so tests can swap in fakes and prove
that a second run makes no network calls.
"""
from datetime import date
from typing import Callable

import pandas as pd

from bt.config import BENCHMARK, FRED_SERIES
from bt.data import fred, fundamentals, quality, store, universe
from bt.data.prices import DownloadError, update_ticker, yahoo_downloader

REPORT_COLUMNS = ["ticker", "status", "rows", "first_date", "last_date", "message"]


def _spy_checked_through(today: date, refresh: bool) -> date | None:
    """If SPY was already checked today, return its newest cached date.

    This lets a second run on the day after a holiday skip SPY's download too.
    Returns None (use the default target) if SPY has not been checked today.
    """
    log = None if refresh else store.load_frame("spy_checked")
    if log is not None and log["checked_on"].iloc[0] == today.isoformat():
        return date.fromisoformat(log["last_date"].iloc[0])
    return None


def pull_all(
    today: date,
    refresh: bool = False,
    tickers: list[str] | None = None,
    downloader=yahoo_downloader,
    fred_fetch=fred.fetch_text,
    info_fn=fundamentals.yahoo_info,
    html_fetch=universe.fetch_html,
    progress: Callable[[str], None] | None = None,
) -> pd.DataFrame:
    """Pull everything and return a report with one row per dataset.

    status is "cached", "updated", "full" or "failed" (with the reason in
    "message"). Raises if SPY fails, because every comparison depends on it.
    """
    if tickers is None:
        tickers = universe.load_universe()
        if refresh or not tickers:
            tickers = list(universe.build_universe(html_fetch)["ticker"])
    # SPY first, then the rest without duplicates, keeping their order.
    ordered = [BENCHMARK] + [t for t in dict.fromkeys(tickers) if t != BENCHMARK]

    # SPY first. Its newest date tells us the newest trading day, which is the
    # freshness target for every other ticker (this handles market holidays).
    spy, status = update_ticker(
        BENCHMARK, today, downloader=downloader, refresh=refresh,
        fresh_through=_spy_checked_through(today, refresh),
    )
    newest_day = spy.index[-1].date()
    store.save_frame(
        pd.DataFrame({"checked_on": [today.isoformat()], "last_date": [newest_day.isoformat()]}),
        "spy_checked",
    )
    rows = [[BENCHMARK, status, len(spy), spy.index[0].date(), newest_day, ""]]

    for i, ticker in enumerate(ordered[1:], start=2):
        try:
            df, status = update_ticker(
                ticker, today, downloader=downloader, refresh=refresh, fresh_through=newest_day
            )
            rows.append([ticker, status, len(df), df.index[0].date(), df.index[-1].date(), ""])
        except Exception as exc:
            # Any failure (not just DownloadError) is recorded, never fatal, so
            # one bad ticker can't lose the report for the other 500.
            message = str(exc) if isinstance(exc, DownloadError) else f"{type(exc).__name__}: {exc}"
            rows.append([ticker, "failed", 0, None, None, message])
        if progress:
            progress(f"[{i}/{len(ordered)}] {ticker}: {rows[-1][1]} {rows[-1][5]}")

    # Macro series. A failure is reported, never hidden or filled in.
    for series_id in FRED_SERIES:
        label = f"FRED:{series_id}"
        try:
            s, status = fred.update_series(series_id, today, fetch_text=fred_fetch, refresh=refresh)
            rows.append([label, status, len(s), s.index[0].date(), s.index[-1].date(), ""])
        except Exception as exc:
            rows.append([label, "failed", 0, None, None, f"{type(exc).__name__}: {exc}"])

    # Fundamentals snapshot for the tickers that downloaded successfully.
    ok = [r[0] for r in rows if r[1] != "failed" and not r[0].startswith("FRED:")]
    status = "cached" if (not refresh and fundamentals.is_fresh(ok, today)) else "full"
    funda = fundamentals.snapshot(ok, today, info_fn=info_fn, refresh=refresh)
    n_errors = int(funda["error"].notna().sum())
    rows.append(["FUNDAMENTALS", status, len(funda), None, None, f"{n_errors} tickers failed" if n_errors else ""])

    report = pd.DataFrame(rows, columns=REPORT_COLUMNS)
    report["first_date"] = report["first_date"].astype(str)
    report["last_date"] = report["last_date"].astype(str)
    store.save_frame(report, "pull_report")
    report.to_csv(store.path_for("pull_report").with_suffix(".csv"), index=False)

    quality.check_all(ok, today)
    return report
