"""Tests for src/ingest.py — mocks fetcher and tickers, uses in-memory DuckDB."""

from __future__ import annotations

from datetime import date, timedelta
from unittest.mock import patch

import duckdb
import pandas as pd
import pytest

from src.db import init_schema
from src.ingest import run_daily, run_weekly


def _make_daily_df(tickers: list[str], start: str, end: str) -> pd.DataFrame:
    """Create a synthetic long-format daily DataFrame."""
    rows = []
    d = pd.date_range(start, end, freq="B")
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


@pytest.fixture()
def mem_conn() -> duckdb.DuckDBPyConnection:
    conn = duckdb.connect(":memory:")
    init_schema(conn)
    # Seed the tickers table
    conn.execute("""
        INSERT INTO tickers (ticker, company_name, sector, last_updated)
        VALUES
            ('AAPL', 'Apple Inc.', 'Technology', CURRENT_TIMESTAMP),
            ('MSFT', 'Microsoft', 'Technology', CURRENT_TIMESTAMP)
    """)
    return conn


def _patch_download(daily_df: pd.DataFrame):  # type: ignore[no-untyped-def]
    return patch("src.ingest.download_daily", return_value=daily_df)


def test_run_daily_first_run_populates_prices(mem_conn: duckdb.DuckDBPyConnection) -> None:
    """First run inserts rows into daily_prices and weekly_prices."""
    today = date.today()
    start = (today - timedelta(days=365)).isoformat()
    daily_df = _make_daily_df(["AAPL", "MSFT"], start, today.isoformat())

    with _patch_download(daily_df):
        result = run_daily(mem_conn)

    daily_count = mem_conn.execute("SELECT COUNT(*) FROM daily_prices").fetchone()[0]
    weekly_count = mem_conn.execute("SELECT COUNT(*) FROM weekly_prices").fetchone()[0]
    assert daily_count > 0
    assert weekly_count > 0
    assert result["rows_daily"] == daily_count
    assert result["rows_weekly"] == weekly_count


def test_run_daily_second_run_is_idempotent(mem_conn: duckdb.DuckDBPyConnection) -> None:
    """Second run with same data inserts 0 new rows."""
    today = date.today()
    start = (today - timedelta(days=30)).isoformat()
    daily_df = _make_daily_df(["AAPL"], start, today.isoformat())

    with _patch_download(daily_df):
        run_daily(mem_conn)
        # Second call should fetch nothing new — mock returns empty
        with patch("src.ingest.download_daily", return_value=pd.DataFrame(
            columns=["ticker", "date", "open", "high", "low", "close", "adj_close", "volume"]
        )):
            result2 = run_daily(mem_conn)

    assert result2["rows_daily"] == 0


def test_run_daily_returns_dict_with_counts(mem_conn: duckdb.DuckDBPyConnection) -> None:
    """run_daily returns a dict with rows_daily and rows_weekly keys."""
    daily_df = _make_daily_df(["AAPL"], "2024-01-02", "2024-01-31")
    with _patch_download(daily_df):
        result = run_daily(mem_conn)
    assert "rows_daily" in result
    assert "rows_weekly" in result
    assert isinstance(result["rows_daily"], int)
    assert isinstance(result["rows_weekly"], int)


def test_run_weekly_refreshes_tickers(mem_conn: duckdb.DuckDBPyConnection) -> None:
    """run_weekly calls upsert_tickers to refresh the constituent list."""
    new_tickers_df = pd.DataFrame(
        {
            "ticker": ["AAPL", "MSFT", "NVDA"],
            "company_name": ["Apple", "Microsoft", "Nvidia"],
            "sector": ["Tech", "Tech", "Tech"],
        }
    )
    with (
        patch("src.ingest.fetch_sp500_tickers", return_value=new_tickers_df),
        patch("src.ingest.upsert_tickers", return_value=3) as mock_upsert,
        patch("src.ingest.download_daily", return_value=pd.DataFrame(
            columns=["ticker", "date", "open", "high", "low", "close", "adj_close", "volume"]
        )),
    ):
        run_weekly(mem_conn)
        mock_upsert.assert_called_once()


def test_run_weekly_returns_dict(mem_conn: duckdb.DuckDBPyConnection) -> None:
    """run_weekly returns a dict with at minimum rows_weekly key."""
    with (
        patch("src.ingest.fetch_sp500_tickers", return_value=pd.DataFrame(
            {"ticker": ["AAPL"], "company_name": ["Apple"], "sector": ["Tech"]}
        )),
        patch("src.ingest.upsert_tickers", return_value=1),
        patch("src.ingest.download_daily", return_value=pd.DataFrame(
            columns=["ticker", "date", "open", "high", "low", "close", "adj_close", "volume"]
        )),
    ):
        result = run_weekly(mem_conn)
    assert "rows_weekly" in result
