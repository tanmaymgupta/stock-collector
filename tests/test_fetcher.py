"""Tests for src/fetcher.py — mocks yfinance, no network calls."""

from __future__ import annotations

from datetime import date
from unittest.mock import patch

import pandas as pd

from src.fetcher import download_daily


def _make_yf_result(tickers: list[str], start: str, end: str) -> pd.DataFrame:
    """Build a long-format DataFrame mimicking download_daily output."""
    rows = []
    d = pd.date_range(start, end, freq="B")  # business days
    for t in tickers:
        for dt in d:
            rows.append(
                {
                    "ticker": t,
                    "date": dt.date(),
                    "open": 100.0,
                    "high": 101.0,
                    "low": 99.0,
                    "close": 100.5,
                    "adj_close": 100.5,
                    "volume": 1_000_000,
                }
            )
    return pd.DataFrame(rows)


def _make_yf_download_mock(valid_tickers: list[str]):  # type: ignore[no-untyped-def]
    """Return a yf.download mock that only returns data for valid_tickers."""

    def _download(
        tickers: list[str],
        start: str,
        end: str,
        **kwargs: object,
    ) -> pd.DataFrame:
        good = [t for t in tickers if t in valid_tickers]
        if not good:
            # Return empty multi-level columns like yfinance does for bad tickers
            return pd.DataFrame()
        # Simulate wide multi-level columns: (ticker, field) — matches current yfinance
        d = pd.date_range(start, end, freq="B")
        fields = ["Open", "High", "Low", "Close", "Adj Close", "Volume"]
        cols = pd.MultiIndex.from_product([good, fields], names=["Ticker", "Price"])
        data = {}
        for t in good:
            for field in fields:
                val = 1_000_000 if field == "Volume" else 100.0
                data[(t, field)] = [val] * len(d)
        return pd.DataFrame(data, index=d, columns=cols)

    return _download


def test_returns_long_format() -> None:
    """download_daily returns a long-format DataFrame with expected columns."""
    mock_download = _make_yf_download_mock(["AAPL", "MSFT"])
    with patch("yfinance.download", side_effect=mock_download):
        df = download_daily(["AAPL", "MSFT"], "2024-01-02", "2024-01-05")
    required = {"ticker", "date", "open", "high", "low", "close", "adj_close", "volume"}
    assert required.issubset(df.columns)


def test_bad_ticker_silently_dropped() -> None:
    """A ticker that returns all-NaN data is dropped with a warning, not an exception."""
    mock_download = _make_yf_download_mock(["AAPL"])  # INVALID_XYZ has no data
    with patch("yfinance.download", side_effect=mock_download):
        df = download_daily(["AAPL", "INVALID_XYZ"], "2024-01-02", "2024-01-05")
    assert "INVALID_XYZ" not in df["ticker"].values
    assert "AAPL" in df["ticker"].values


def test_no_nan_rows_in_output() -> None:
    """Output DataFrame contains no rows with NaN in price columns."""
    mock_download = _make_yf_download_mock(["AAPL"])
    with patch("yfinance.download", side_effect=mock_download):
        df = download_daily(["AAPL"], "2024-01-02", "2024-01-31")
    price_cols = ["open", "high", "low", "close", "adj_close"]
    assert not df[price_cols].isna().any().any()


def test_date_column_is_date_type() -> None:
    """The date column contains date objects (not datetime)."""
    mock_download = _make_yf_download_mock(["AAPL"])
    with patch("yfinance.download", side_effect=mock_download):
        df = download_daily(["AAPL"], "2024-01-02", "2024-01-05")
    assert all(isinstance(v, date) for v in df["date"])


def test_returns_empty_df_when_all_bad() -> None:
    """Returns an empty DataFrame (not an exception) when no tickers have data."""
    with patch("yfinance.download", return_value=pd.DataFrame()):
        df = download_daily(["INVALID_A", "INVALID_B"], "2024-01-02", "2024-01-05")
    assert isinstance(df, pd.DataFrame)
    assert len(df) == 0
