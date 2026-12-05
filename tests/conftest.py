"""Shared test fixtures."""
import pytest


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    """Point the data store at a fresh temporary folder for each test,
    so tests never touch the real data/ cache."""
    monkeypatch.setenv("BT_DATA_DIR", str(tmp_path))
    return tmp_path
