"""Additional tests for src/ingest.py covering uncovered branches."""

from __future__ import annotations

from datetime import date, timedelta
from unittest.mock import patch

import duckdb
import pandas as pd
import pytest

from src.db import init_schema
from src.ingest import _upsert_daily, _upsert_weekly, run_daily, run_weekly


@pytest.fixture()
def empty_conn() -> duckdb.DuckDBPyConnection:
    """In-memory DuckDB with schema but NO tickers seeded."""
    conn = duckdb.connect(":memory:")
    init_schema(conn)
    return conn


@pytest.fixture()
def seeded_conn() -> duckdb.DuckDBPyConnection:
    """In-memory DuckDB with schema and two tickers seeded."""
    conn = duckdb.connect(":memory:")
    init_schema(conn)
    conn.execute("""
        INSERT INTO tickers (ticker, company_name, sector, last_updated)
        VALUES
            ('AAPL', 'Apple Inc.', 'Technology', CURRENT_TIMESTAMP),
            ('MSFT', 'Microsoft', 'Technology', CURRENT_TIMESTAMP)
    """)
    return conn


def _empty_daily_df() -> pd.DataFrame:
    return pd.DataFrame(
        columns=["ticker", "date", "open", "high", "low", "close", "adj_close", "volume"]
    )


# ---------------------------------------------------------------------------
# run_daily — no tickers in DB (lines 31-32)
# ---------------------------------------------------------------------------


def test_run_daily_with_no_tickers_returns_zero_counts(
    empty_conn: duckdb.DuckDBPyConnection,
) -> None:
    """run_daily returns zero counts and does not call download when tickers table is empty."""
    with patch("src.ingest.download_daily") as mock_download:
        result = run_daily(empty_conn)

    assert result == {"rows_daily": 0, "rows_weekly": 0}
    mock_download.assert_not_called()


# ---------------------------------------------------------------------------
# run_daily — download returns empty DataFrame (lines 55-56)
# ---------------------------------------------------------------------------


def test_run_daily_empty_download_returns_zero_counts(
    seeded_conn: duckdb.DuckDBPyConnection,
) -> None:
    """run_daily returns zero counts when yfinance returns no data."""
    with patch("src.ingest.download_daily", return_value=_empty_daily_df()):
        result = run_daily(seeded_conn)

    assert result["rows_daily"] == 0
    assert result["rows_weekly"] == 0
    assert seeded_conn.execute("SELECT COUNT(*) FROM daily_prices").fetchone()[0] == 0


# ---------------------------------------------------------------------------
# run_daily — data already up to date (fetch_start >= today, line 48-49)
# ---------------------------------------------------------------------------


def test_run_daily_up_to_date_skips_download(seeded_conn: duckdb.DuckDBPyConnection) -> None:
    """run_daily skips the download when all tickers are already current."""
    today = date.today()

    # Insert a row dated today so fetch_start (today+1) >= today
    seeded_conn.execute(f"""
        INSERT INTO daily_prices (ticker, date, open, high, low, close, adj_close, volume)
        VALUES ('AAPL', '{today.isoformat()}', 100.0, 101.0, 99.0, 100.5, 100.5, 1000000),
               ('MSFT', '{today.isoformat()}', 200.0, 202.0, 198.0, 201.0, 201.0, 2000000)
    """)

    with patch("src.ingest.download_daily") as mock_download:
        result = run_daily(seeded_conn)

    assert result == {"rows_daily": 0, "rows_weekly": 0}
    mock_download.assert_not_called()


# ---------------------------------------------------------------------------
# run_weekly — no tickers after upsert (line 79)
# ---------------------------------------------------------------------------


def test_run_weekly_no_tickers_after_upsert_returns_zero_weekly(
    empty_conn: duckdb.DuckDBPyConnection,
) -> None:
    """run_weekly returns rows_weekly=0 when the tickers table is still empty after upsert."""
    # Patch fetch_sp500_tickers to return data but upsert_tickers to insert nothing
    # and the tickers table to remain empty (we use the empty_conn fixture)
    with (
        patch(
            "src.ingest.fetch_sp500_tickers",
            return_value=pd.DataFrame(
                {"ticker": [], "company_name": [], "sector": []}
            ),
        ),
        patch("src.ingest.upsert_tickers", return_value=0),
    ):
        result = run_weekly(empty_conn)

    assert result["rows_weekly"] == 0


# ---------------------------------------------------------------------------
# run_weekly — produces actual weekly rows (lines 87-90)
# ---------------------------------------------------------------------------


def test_run_weekly_writes_weekly_rows_when_data_available(
    seeded_conn: duckdb.DuckDBPyConnection,
) -> None:
    """run_weekly upserts weekly bars derived from daily_prices (not yfinance)."""
    today = date.today()
    cutoff = today - timedelta(days=14)
    dates = pd.date_range(cutoff.isoformat(), today.isoformat(), freq="B")
    rows = []
    for dt in dates:
        for t in ["AAPL", "MSFT"]:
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
    daily_df = pd.DataFrame(rows)

    # Seed daily_prices directly — run_weekly now reads from the DB, not yfinance
    _upsert_daily(seeded_conn, daily_df)

    with (
        patch(
            "src.ingest.fetch_sp500_tickers",
            return_value=pd.DataFrame(
                {
                    "ticker": ["AAPL", "MSFT"],
                    "company_name": ["Apple", "Microsoft"],
                    "sector": ["Tech", "Tech"],
                }
            ),
        ),
        patch("src.ingest.upsert_tickers", return_value=2),
    ):
        result = run_weekly(seeded_conn)

    assert result["rows_tickers"] == 2
    assert result["rows_weekly"] > 0
    weekly_count = seeded_conn.execute("SELECT COUNT(*) FROM weekly_prices").fetchone()[0]
    assert weekly_count == result["rows_weekly"]


# ---------------------------------------------------------------------------
# _upsert_daily — empty df returns 0 without DB call (line 127)
# ---------------------------------------------------------------------------


def test_upsert_daily_empty_df_returns_zero(seeded_conn: duckdb.DuckDBPyConnection) -> None:
    """_upsert_daily returns 0 immediately when passed an empty DataFrame."""
    result = _upsert_daily(seeded_conn, _empty_daily_df())
    assert result == 0
    assert seeded_conn.execute("SELECT COUNT(*) FROM daily_prices").fetchone()[0] == 0


# ---------------------------------------------------------------------------
# _upsert_weekly — empty df returns 0 without DB call (line 145)
# ---------------------------------------------------------------------------


def test_upsert_weekly_empty_df_returns_zero(seeded_conn: duckdb.DuckDBPyConnection) -> None:
    """_upsert_weekly returns 0 immediately when passed an empty DataFrame."""
    empty_weekly = pd.DataFrame(
        columns=["ticker", "week_end", "open", "high", "low", "close", "adj_close", "volume"]
    )
    result = _upsert_weekly(seeded_conn, empty_weekly)
    assert result == 0
    assert seeded_conn.execute("SELECT COUNT(*) FROM weekly_prices").fetchone()[0] == 0


# ---------------------------------------------------------------------------
# run_daily — split download: new tickers vs existing tickers (ingest.py)
# ---------------------------------------------------------------------------


def test_run_daily_new_and_existing_tickers_downloaded_separately(
    seeded_conn: duckdb.DuckDBPyConnection,
) -> None:
    """New S&P 500 entrants and existing tickers are fetched in separate
    download_daily calls so a quarterly rebalance doesn't re-fetch 5 years
    of history for all 500 tickers."""
    # Seed AAPL with old data so it is "existing"; MSFT has no data so it is "new"
    old_date = date(2023, 1, 10)
    seeded_conn.execute(f"""
        INSERT INTO daily_prices (ticker, date, open, high, low, close, adj_close, volume)
        VALUES ('AAPL', '{old_date.isoformat()}', 100.0, 101.0, 99.0, 100.5, 100.5, 1000000)
    """)

    download_calls: list[tuple[list[str], str]] = []

    def capture(tickers: list[str], start: str, end: str) -> pd.DataFrame:
        download_calls.append((list(tickers), start))
        return _empty_daily_df()

    with patch("src.ingest.download_daily", side_effect=capture):
        run_daily(seeded_conn)

    # Two separate calls — one for each group
    assert len(download_calls) == 2

    new_call = next(c for c in download_calls if "MSFT" in c[0])
    existing_call = next(c for c in download_calls if "AAPL" in c[0])

    # Tickers must not bleed across calls
    assert "AAPL" not in new_call[0]
    assert "MSFT" not in existing_call[0]

    # Existing ticker starts from the day after its last known date, not from history_start
    expected_start = (old_date + timedelta(days=1)).isoformat()
    assert existing_call[1] == expected_start
