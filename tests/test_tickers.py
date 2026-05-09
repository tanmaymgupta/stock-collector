"""Tests for src/tickers.py — mocks Wikipedia HTML, uses in-memory DuckDB."""

from __future__ import annotations

from unittest.mock import patch

import duckdb
import pandas as pd
import pytest

from src.db import init_schema
from src.tickers import fetch_sp500_tickers, upsert_tickers

# Pre-parse fixture DataFrames once — avoids recursive mock when patching pd.read_html
_WIKI_DF = pd.DataFrame(
    {
        "Symbol": ["AAPL", "MSFT"],
        "Security": ["Apple Inc.", "Microsoft Corporation"],
        "GICS Sector": ["Information Technology", "Information Technology"],
    }
)

_WIKI_DF_DOT = pd.DataFrame(
    {
        "Symbol": ["BRK.B", "MSFT"],
        "Security": ["Berkshire Hathaway Inc.", "Microsoft Corporation"],
        "GICS Sector": ["Financials", "Information Technology"],
    }
)


def _make_mock(df: pd.DataFrame):  # type: ignore[no-untyped-def]
    """Return a callable that mimics pd.read_html, returning a fixed DataFrame."""

    def _inner(url: str, **kwargs: object) -> list[pd.DataFrame]:  # noqa: ARG001
        return [df]

    return _inner


@pytest.fixture()
def mem_conn() -> duckdb.DuckDBPyConnection:
    conn = duckdb.connect(":memory:")
    init_schema(conn)
    return conn


def test_fetch_returns_required_columns() -> None:
    """fetch_sp500_tickers returns a DataFrame with ticker, company_name, sector columns."""
    with patch("pandas.read_html", side_effect=_make_mock(_WIKI_DF)):
        df = fetch_sp500_tickers()
    assert set(df.columns) >= {"ticker", "company_name", "sector"}


def test_fetch_strips_dot_tickers() -> None:
    """Tickers like BRK.B are normalised to BRK-B (Yahoo Finance convention)."""
    with patch("pandas.read_html", side_effect=_make_mock(_WIKI_DF_DOT)):
        df = fetch_sp500_tickers()
    assert "BRK-B" in df["ticker"].values
    assert "BRK.B" not in df["ticker"].values


def test_fetch_no_null_values() -> None:
    """All returned rows have non-null ticker, company_name, and sector."""
    with patch("pandas.read_html", side_effect=_make_mock(_WIKI_DF)):
        df = fetch_sp500_tickers()
    assert df["ticker"].notna().all()
    assert df["company_name"].notna().all()
    assert df["sector"].notna().all()


def test_upsert_inserts_rows(mem_conn: duckdb.DuckDBPyConnection) -> None:
    """upsert_tickers writes rows to the tickers table and returns the count."""
    with patch("pandas.read_html", side_effect=_make_mock(_WIKI_DF)):
        df = fetch_sp500_tickers()
    n = upsert_tickers(mem_conn, df)
    assert n == 2
    count = mem_conn.execute("SELECT COUNT(*) FROM tickers").fetchone()[0]
    assert count == 2


def test_upsert_is_idempotent(mem_conn: duckdb.DuckDBPyConnection) -> None:
    """Running upsert twice does not duplicate rows."""
    with patch("pandas.read_html", side_effect=_make_mock(_WIKI_DF)):
        df = fetch_sp500_tickers()
    upsert_tickers(mem_conn, df)
    upsert_tickers(mem_conn, df)
    count = mem_conn.execute("SELECT COUNT(*) FROM tickers").fetchone()[0]
    assert count == 2


def test_upsert_sets_last_updated(mem_conn: duckdb.DuckDBPyConnection) -> None:
    """last_updated is populated for every row."""
    with patch("pandas.read_html", side_effect=_make_mock(_WIKI_DF)):
        df = fetch_sp500_tickers()
    upsert_tickers(mem_conn, df)
    nulls = mem_conn.execute(
        "SELECT COUNT(*) FROM tickers WHERE last_updated IS NULL"
    ).fetchone()[0]
    assert nulls == 0
