"""Integration tests — skipped unless INTEGRATION=1 env var is set.

These tests make real network calls to Yahoo Finance and use an in-memory DuckDB.
No MOTHERDUCK_TOKEN is needed.

Run with:
    INTEGRATION=1 pytest tests/test_integration.py -v
"""

from __future__ import annotations

import os

import duckdb
import pytest

# Skip the entire module unless INTEGRATION=1
pytestmark = pytest.mark.skipif(
    os.environ.get("INTEGRATION") != "1",
    reason="Set INTEGRATION=1 to run integration tests",
)


@pytest.fixture()
def mem_conn() -> duckdb.DuckDBPyConnection:
    """In-memory DuckDB with schema initialised."""
    from src.db import init_schema

    conn = duckdb.connect(":memory:")
    init_schema(conn)
    conn.execute("""
        INSERT INTO tickers (ticker, company_name, sector, last_updated)
        VALUES
            ('AAPL', 'Apple Inc.', 'Technology', CURRENT_TIMESTAMP),
            ('MSFT', 'Microsoft Corporation', 'Technology', CURRENT_TIMESTAMP)
    """)
    return conn


def test_download_daily_real_data() -> None:
    """download_daily fetches real data for AAPL and MSFT over 30 days."""
    from src.fetcher import download_daily

    df = download_daily(["AAPL", "MSFT"], "2024-01-02", "2024-02-01")

    assert len(df) > 0
    assert set(df["ticker"].unique()) >= {"AAPL", "MSFT"}
    price_cols = ["open", "high", "low", "close", "adj_close"]
    assert not df[price_cols].isna().any().any()
    assert (df["volume"] > 0).all()


def test_run_daily_end_to_end(mem_conn: duckdb.DuckDBPyConnection) -> None:
    """Full run_daily pipeline writes data to both price tables."""
    import unittest.mock as mock

    from src.fetcher import download_daily
    from src.ingest import run_daily

    # Fetch real data then hand it to run_daily via a partial mock
    real_df = download_daily(["AAPL", "MSFT"], "2024-01-02", "2024-02-01")

    with mock.patch("src.ingest.download_daily", return_value=real_df):
        result = run_daily(mem_conn)

    assert result["rows_daily"] > 0
    assert result["rows_weekly"] > 0

    daily_count = mem_conn.execute("SELECT COUNT(*) FROM daily_prices").fetchone()[0]
    weekly_count = mem_conn.execute("SELECT COUNT(*) FROM weekly_prices").fetchone()[0]
    assert daily_count == result["rows_daily"]
    assert weekly_count == result["rows_weekly"]


def test_run_daily_idempotent(mem_conn: duckdb.DuckDBPyConnection) -> None:
    """Running run_daily twice with the same data produces no duplicates."""
    import unittest.mock as mock

    from src.fetcher import download_daily
    from src.ingest import run_daily

    real_df = download_daily(["AAPL"], "2024-01-02", "2024-01-31")

    with mock.patch("src.ingest.download_daily", return_value=real_df):
        run_daily(mem_conn)
        count_after_first = mem_conn.execute(
            "SELECT COUNT(*) FROM daily_prices"
        ).fetchone()[0]

        # Second run with same data — row count must not grow
        run_daily(mem_conn)
        count_after_second = mem_conn.execute(
            "SELECT COUNT(*) FROM daily_prices"
        ).fetchone()[0]

    assert count_after_first == count_after_second
