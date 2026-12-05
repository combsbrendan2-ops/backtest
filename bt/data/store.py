"""The only module that reads or writes cached data files.

Each dataset is one Parquet file under the data folder, addressed by a short
name such as "universe" or "prices/AAPL". Keeping all file access here means
the storage format could be swapped later without touching anything else.
"""
from pathlib import Path

import pandas as pd

from bt.config import data_dir


def path_for(name: str) -> Path:
    """File path for a dataset name, e.g. "prices/AAPL" -> data/prices/AAPL.parquet."""
    return data_dir() / f"{name}.parquet"


def save_frame(df: pd.DataFrame, name: str) -> Path:
    """Save a DataFrame, creating sub-folders as needed. Returns the file path."""
    path = path_for(name)
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(path)
    return path


def load_frame(name: str) -> pd.DataFrame | None:
    """Load a DataFrame, or return None if it has never been saved."""
    path = path_for(name)
    if not path.exists():
        return None
    return pd.read_parquet(path)
