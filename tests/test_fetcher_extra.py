"""Additional tests for src/fetcher.py covering uncovered branches."""

from __future__ import annotations

from datetime import date
from unittest.mock import patch

import pandas as pd

from src.fetcher import _empty_df, _pivot_multi, _pivot_single, download_daily

# ---------------------------------------------------------------------------
# download_daily — empty tickers list (line 40)
# ---------------------------------------------------------------------------


def test_download_daily_empty_tickers_returns_empty_df() -> None:
    """download_daily with an empty tickers list returns an empty DataFrame without calling yfinance."""
    with patch("yfinance.download") as mock_yf:
        result = download_daily([], "2024-01-02", "2024-01-31")

    assert isinstance(result, pd.DataFrame)
    assert len(result) == 0
    expected_cols = {"ticker", "date", "open", "high", "low", "close", "adj_close", "volume"}
    assert expected_cols == set(result.columns)
    mock_yf.assert_not_called()


# ---------------------------------------------------------------------------
# _pivot_single — flat (non-MultiIndex) columns path (lines 83-89)
# ---------------------------------------------------------------------------


def _make_flat_yf_df(start: str, end: str) -> pd.DataFrame:
    """Build a flat-column DataFrame like yfinance returns for a single ticker."""
    idx = pd.date_range(start, end, freq="B")
    return pd.DataFrame(
        {
            "Open": [100.0] * len(idx),
            "High": [101.0] * len(idx),
            "Low": [99.0] * len(idx),
            "Close": [100.5] * len(idx),
            "Adj Close": [100.5] * len(idx),
            "Volume": [1_000_000] * len(idx),
        },
        index=idx,
    )


def test_download_daily_single_ticker_flat_columns() -> None:
    """download_daily handles a single-ticker flat-column yfinance response."""
    flat_df = _make_flat_yf_df("2024-01-02", "2024-01-05")

    with patch("yfinance.download", return_value=flat_df):
        result = download_daily(["AAPL"], "2024-01-02", "2024-01-05")

    assert "AAPL" in result["ticker"].values
    assert all(isinstance(v, date) for v in result["date"])


def test_pivot_single_attaches_ticker_name() -> None:
    """_pivot_single assigns the supplied ticker name to all rows."""
    flat_df = _make_flat_yf_df("2024-01-02", "2024-01-05")
    result = _pivot_single(flat_df, "GOOG")
    assert (result["ticker"] == "GOOG").all()


def test_pivot_single_produces_expected_columns() -> None:
    """_pivot_single output has ticker, date, and all OHLCV columns."""
    flat_df = _make_flat_yf_df("2024-01-02", "2024-01-05")
    result = _pivot_single(flat_df, "AAPL")
    required = {"ticker", "date", "open", "high", "low", "close", "adj_close", "volume"}
    assert required.issubset(set(result.columns))


def test_pivot_single_date_column_is_date_type() -> None:
    """_pivot_single converts the index to Python date objects."""
    flat_df = _make_flat_yf_df("2024-01-02", "2024-01-05")
    result = _pivot_single(flat_df, "AAPL")
    assert all(isinstance(v, date) for v in result["date"])


# ---------------------------------------------------------------------------
# _pivot_multi — missing ticker KeyError path (lines 100-101)
# ---------------------------------------------------------------------------


def _make_multi_df(tickers: list[str], start: str, end: str) -> pd.DataFrame:
    """Build a multi-ticker wide DataFrame with MultiIndex columns — (ticker, field) matches current yfinance."""
    idx = pd.date_range(start, end, freq="B")
    fields = ["Open", "High", "Low", "Close", "Adj Close", "Volume"]
    cols = pd.MultiIndex.from_product([tickers, fields], names=["Ticker", "Price"])
    data = {}
    for t in tickers:
        for field in fields:
            val = 1_000_000 if field == "Volume" else 100.0
            data[(t, field)] = [val] * len(idx)
    return pd.DataFrame(data, index=idx, columns=cols)


def test_pivot_multi_skips_ticker_missing_from_response() -> None:
    """_pivot_multi skips a ticker that is not present in the MultiIndex response."""
    # Build a MultiIndex DataFrame that only has AAPL, not MSFT
    raw = _make_multi_df(["AAPL"], "2024-01-02", "2024-01-05")
    result = _pivot_multi(raw, ["AAPL", "MSFT"])  # MSFT will KeyError
    assert "AAPL" in result["ticker"].values
    assert "MSFT" not in result["ticker"].values


def test_pivot_multi_all_nan_ticker_skipped() -> None:
    """_pivot_multi skips a ticker whose data is entirely NaN."""
    idx = pd.date_range("2024-01-02", "2024-01-05", freq="B")
    fields = ["Open", "High", "Low", "Close", "Adj Close", "Volume"]
    tickers = ["AAPL", "BAD"]
    cols = pd.MultiIndex.from_product([tickers, fields], names=["Ticker", "Price"])
    data = {}
    for field in fields:
        data[("AAPL", field)] = [100.0] * len(idx)
        data[("BAD", field)] = [float("nan")] * len(idx)  # all-NaN
    raw = pd.DataFrame(data, index=idx, columns=cols)

    result = _pivot_multi(raw, ["AAPL", "BAD"])
    assert "AAPL" in result["ticker"].values
    assert "BAD" not in result["ticker"].values


def test_pivot_multi_returns_empty_df_when_all_skipped() -> None:
    """_pivot_multi returns an empty DataFrame when every ticker is skipped."""
    idx = pd.date_range("2024-01-02", "2024-01-05", freq="B")
    fields = ["Open", "High", "Low", "Close", "Adj Close", "Volume"]
    tickers = ["BAD1", "BAD2"]
    cols = pd.MultiIndex.from_product([tickers, fields], names=["Ticker", "Price"])
    data = {(t, f): [float("nan")] * len(idx) for t in tickers for f in fields}
    raw = pd.DataFrame(data, index=idx, columns=cols)

    result = _pivot_multi(raw, ["BAD1", "BAD2"])
    assert isinstance(result, pd.DataFrame)
    assert len(result) == 0
    expected_cols = {"ticker", "date", "open", "high", "low", "close", "adj_close", "volume"}
    assert expected_cols == set(result.columns)


# ---------------------------------------------------------------------------
# _empty_df helper
# ---------------------------------------------------------------------------


def test_empty_df_has_correct_columns() -> None:
    """_empty_df returns a DataFrame with the canonical column set."""
    df = _empty_df()
    expected = {"ticker", "date", "open", "high", "low", "close", "adj_close", "volume"}
    assert expected == set(df.columns)
    assert len(df) == 0


# ---------------------------------------------------------------------------
# download_daily — multi-ticker flat-column guard (fetcher.py lines 60-63)
# ---------------------------------------------------------------------------


def test_download_daily_multi_ticker_flat_columns_returns_empty() -> None:
    """When yfinance unexpectedly returns flat (non-MultiIndex) columns for a
    multi-ticker request, download_daily returns an empty DataFrame instead of
    rows with ticker='' that would corrupt the database."""
    flat_df = _make_flat_yf_df("2024-01-02", "2024-01-05")  # no MultiIndex

    with patch("yfinance.download", return_value=flat_df):
        result = download_daily(["AAPL", "MSFT"], "2024-01-02", "2024-01-05")

    assert isinstance(result, pd.DataFrame)
    assert len(result) == 0
    # The old code set ticker="" on every row — ensure that never reaches the DB
    assert "" not in result.get("ticker", pd.Series(dtype=str)).values
