"""Tests for src/db.py — uses in-memory DuckDB, no MotherDuck token needed."""

from __future__ import annotations

import duckdb
import pytest

from src.db import drop_price_tables, init_schema


@pytest.fixture()
def mem_conn() -> duckdb.DuckDBPyConnection:
    """Fresh in-memory DuckDB connection for each test."""
    return duckdb.connect(":memory:")


def _table_names(conn: duckdb.DuckDBPyConnection) -> set[str]:
    rows = conn.execute("SHOW TABLES").fetchall()
    return {row[0] for row in rows}


def test_init_schema_creates_all_tables(mem_conn: duckdb.DuckDBPyConnection) -> None:
    """init_schema creates tickers, daily_prices, and weekly_prices."""
    init_schema(mem_conn)
    tables = _table_names(mem_conn)
    assert "tickers" in tables
    assert "daily_prices" in tables
    assert "weekly_prices" in tables


def test_init_schema_is_idempotent(mem_conn: duckdb.DuckDBPyConnection) -> None:
    """Calling init_schema twice does not raise."""
    init_schema(mem_conn)
    init_schema(mem_conn)  # must not throw
    assert len(_table_names(mem_conn)) == 3


def test_tickers_schema(mem_conn: duckdb.DuckDBPyConnection) -> None:
    """tickers table has the expected columns."""
    init_schema(mem_conn)
    cols = {row[0] for row in mem_conn.execute("DESCRIBE tickers").fetchall()}
    assert cols >= {"ticker", "company_name", "sector", "last_updated"}


def test_daily_prices_schema(mem_conn: duckdb.DuckDBPyConnection) -> None:
    """daily_prices table has the expected columns."""
    init_schema(mem_conn)
    cols = {row[0] for row in mem_conn.execute("DESCRIBE daily_prices").fetchall()}
    assert cols >= {"ticker", "date", "open", "high", "low", "close", "adj_close", "volume"}


def test_weekly_prices_schema(mem_conn: duckdb.DuckDBPyConnection) -> None:
    """weekly_prices table has the expected columns."""
    init_schema(mem_conn)
    cols = {row[0] for row in mem_conn.execute("DESCRIBE weekly_prices").fetchall()}
    assert cols >= {"ticker", "week_end", "open", "high", "low", "close", "adj_close", "volume"}


def test_drop_price_tables(mem_conn: duckdb.DuckDBPyConnection) -> None:
    """drop_price_tables removes daily_prices and weekly_prices but keeps tickers."""
    init_schema(mem_conn)
    drop_price_tables(mem_conn)
    tables = _table_names(mem_conn)
    assert "tickers" in tables
    assert "daily_prices" not in tables
    assert "weekly_prices" not in tables
