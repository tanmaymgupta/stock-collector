"""DuckDB / MotherDuck connection factory and schema management.

All other modules must import the connection exclusively through get_conn().
No other module should call duckdb.connect() directly.
"""

from __future__ import annotations

import duckdb

_DDL_TICKERS = """
CREATE TABLE IF NOT EXISTS tickers (
    ticker       VARCHAR PRIMARY KEY,
    company_name VARCHAR,
    sector       VARCHAR,
    last_updated TIMESTAMP
)
"""

_DDL_DAILY = """
CREATE TABLE IF NOT EXISTS daily_prices (
    ticker    VARCHAR,
    date      DATE,
    open      DOUBLE,
    high      DOUBLE,
    low       DOUBLE,
    close     DOUBLE,
    adj_close DOUBLE,
    volume    BIGINT,
    PRIMARY KEY (ticker, date)
)
"""

_DDL_WEEKLY = """
CREATE TABLE IF NOT EXISTS weekly_prices (
    ticker    VARCHAR,
    week_end  DATE,
    open      DOUBLE,
    high      DOUBLE,
    low       DOUBLE,
    close     DOUBLE,
    adj_close DOUBLE,
    volume    BIGINT,
    PRIMARY KEY (ticker, week_end)
)
"""

_conn: duckdb.DuckDBPyConnection | None = None


def get_conn() -> duckdb.DuckDBPyConnection:
    """Return a singleton connection to MotherDuck.

    The connection string and token are read from src.config on first call so
    tests can override environment variables before importing this module.
    """
    global _conn  # noqa: PLW0603
    if _conn is None:
        from src.config import MOTHERDUCK_DB, MOTHERDUCK_TOKEN

        _conn = duckdb.connect(
            MOTHERDUCK_DB,
            config={"motherduck_token": MOTHERDUCK_TOKEN},
        )
    return _conn


def init_schema(conn: duckdb.DuckDBPyConnection) -> None:
    """Create all tables if they do not already exist. Safe to call multiple times."""
    conn.execute(_DDL_TICKERS)
    conn.execute(_DDL_DAILY)
    conn.execute(_DDL_WEEKLY)


def drop_price_tables(conn: duckdb.DuckDBPyConnection) -> None:
    """Drop daily_prices and weekly_prices (used by --mode init --force).

    The tickers table is intentionally preserved.
    """
    conn.execute("DROP TABLE IF EXISTS daily_prices")
    conn.execute("DROP TABLE IF EXISTS weekly_prices")
