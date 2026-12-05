"""Project-wide settings in one place.

Every date, ticker list and data source that the rest of the code relies on
lives here, so a reviewer can see all the assumptions at a glance.
"""
import os
from pathlib import Path

# Root of the repository (this file is bt/config.py, so go up two levels).
REPO_ROOT = Path(__file__).resolve().parent.parent


def data_dir() -> Path:
    """Folder where all downloaded data is cached.

    Read at call time (not import time) so tests can point it at a temporary
    folder with the BT_DATA_DIR environment variable.
    """
    return Path(os.environ.get("BT_DATA_DIR", REPO_ROOT / "data"))


# --- Dates ------------------------------------------------------------------
# Prices start two years before training so strategies have a warm-up period
# (e.g. 12-month momentum needs a year of history before its first signal).
PRICE_START = "2008-01-01"
TRAIN_START = "2010-01-01"
TRAIN_END = "2024-12-31"
TEST_START = "2025-01-01"  # out-of-sample: only the frozen strategy may touch it

# --- Universe ---------------------------------------------------------------
BENCHMARK = "SPY"
# SPDR sector ETFs, one per GICS sector.
SECTOR_ETFS = ["XLK", "XLF", "XLE", "XLV", "XLY", "XLP", "XLI", "XLB", "XLU", "XLRE", "XLC"]
# Always included even though they are not index members.
EXTRA_TICKERS = ["SPY", "QQQ"]

# --- Macro (FRED) -----------------------------------------------------------
FRED_SERIES = {
    "DGS10": "10-Year Treasury yield (%)",
    "DGS2": "2-Year Treasury yield (%)",
    "DTB3": "3-Month T-bill rate (%)",
    "FEDFUNDS": "Effective Fed Funds rate (%)",
    "T10Y2Y": "10Y minus 2Y spread (%)",
    "CPIAUCSL": "CPI, all urban consumers (index)",
    "UNRATE": "Unemployment rate (%)",
    "VIXCLS": "VIX volatility index",
    "BAMLH0A0HYM2": "High-yield credit spread (%)",
}

# Monthly series are dated the 1st of the month they describe but published
# weeks later (e.g. November unemployment comes out in early December).
# We treat a value dated M-01 as known only from M-01 + MONTHLY_RELEASE_LAG.
MONTHLY_MACRO = {"FEDFUNDS", "CPIAUCSL", "UNRATE"}
MONTHLY_RELEASE_LAG = {"months": 1, "days": 20}
