"""Tests for building the stock universe from Wikipedia tables (offline)."""
import pytest

from bt.data import universe


def _table(header: str, rows: list[str]) -> str:
    """Build a tiny HTML table with one named column of interest."""
    body = "".join(f"<tr><td>{r}</td><td>x</td></tr>" for r in rows)
    return f"<table><tr><th>{header}</th><th>Other</th></tr>{body}</table>"


# Wikipedia pages have hundreds of rows; we fake enough to pass the size check.
SP500_NAMES = ["AAPL", "MSFT", "BRK.B"] + [f"S{i:03d}" for i in range(400)]
NDX_NAMES = ["AAPL", "MSFT", "NFLX"] + [f"N{i:03d}" for i in range(90)]
SP500_HTML = _table("Symbol", SP500_NAMES)
# The real Nasdaq-100 page has other tables before the constituents table.
NDX_HTML = _table("Year", ["2020", "2021"]) + _table("Ticker", NDX_NAMES)


def fake_fetch(url: str) -> str:
    """Serve the two real Wikipedia URLs; anything else is a bug."""
    pages = {
        "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies": SP500_HTML,
        # Constituents live on their own page (moved off the main Nasdaq-100 page).
        "https://en.wikipedia.org/wiki/List_of_NASDAQ-100_companies": NDX_HTML,
    }
    return pages[url]


def test_normalize_dot_ticker():
    assert universe.normalize_ticker(" brk.b ") == "BRK-B"


def test_parse_sp500():
    tickers = universe.parse_sp500(SP500_HTML)
    assert tickers[:3] == ["AAPL", "MSFT", "BRK-B"]


def test_parse_ndx_finds_ticker_table():
    tickers = universe.parse_ndx(NDX_HTML)
    assert "NFLX" in tickers and "2020" not in tickers


def test_build_universe_dedupes_and_flags(data_dir):
    df = universe.build_universe(fetch_html=fake_fetch)
    assert df["ticker"].is_unique
    aapl = df.set_index("ticker").loc["AAPL"]
    assert aapl["in_sp500"] and aapl["in_ndx"] and not aapl["is_etf"]
    for etf in ["SPY", "QQQ", "XLK", "XLRE"]:
        assert df.set_index("ticker").loc[etf, "is_etf"]
    assert list(df["ticker"]) == sorted(df["ticker"])
    assert universe.load_universe() == list(df["ticker"])


def test_build_universe_raises_if_list_too_small(data_dir):
    def tiny_fetch(url):
        return _table("Symbol", ["AAPL"]) if "S%26P" in url else NDX_HTML

    with pytest.raises(ValueError):
        universe.build_universe(fetch_html=tiny_fetch)


@pytest.mark.live
def test_build_universe_live(data_dir):
    """Real Wikipedia pages still parse (catches layout changes)."""
    df = universe.build_universe()
    print(f"universe: {len(df)} tickers, S&P {df.in_sp500.sum()}, NDX {df.in_ndx.sum()}")
    assert df["in_sp500"].sum() >= 400 and df["in_ndx"].sum() >= 90
