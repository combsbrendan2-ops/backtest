"""Pull and cache all data with one command.

Usage:
    python scripts/pull_data.py                  # everything (uses the cache)
    python scripts/pull_data.py --refresh        # ignore the cache, re-download all
    python scripts/pull_data.py --tickers AAPL,MSFT   # quick run on a few tickers

Stops with an error if SPY (the benchmark) fails. Tickers with data-quality
ERRORS are reported here and automatically left out of backtests.
"""
import argparse
import sys
from datetime import date
from pathlib import Path

# Let "python scripts/pull_data.py" find the bt package in the repo root.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from bt.data import store  # noqa: E402
from bt.data.pipeline import pull_all  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--refresh", action="store_true", help="ignore the cache and re-download")
    parser.add_argument("--tickers", help="comma-separated subset, e.g. AAPL,MSFT")
    args = parser.parse_args()
    tickers = args.tickers.split(",") if args.tickers else None

    report = pull_all(date.today(), refresh=args.refresh, tickers=tickers, progress=print)

    print("\n=== Pull summary ===")
    print(report["status"].value_counts().to_string())
    failed = report[report["status"] == "failed"]
    if len(failed):
        print(f"\n{len(failed)} FAILED downloads (excluded, nothing was filled in):")
        print(failed[["ticker", "message"]].to_string(index=False))

    issues = store.load_frame("quality_report")
    errors = issues[issues["level"] == "error"]
    print(f"\n=== Data quality: {len(errors)} errors, {(issues['level'] == 'warn').sum()} warnings ===")
    if len(issues):
        print(issues.groupby(["level", "check"]).size().to_string())
    if len(errors):
        print("\nErrors:")
        print(errors.to_string(index=False))
    print(f"\nFull reports: {store.path_for('pull_report').with_suffix('.csv')} and quality_report.parquet")
    if len(errors):
        print("Tickers with errors are excluded from backtests automatically (see the Data page).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
