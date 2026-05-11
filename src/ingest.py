"""Orchestrates the full data pipeline: fetch → transform → upsert."""

from __future__ import annotations

import logging
from datetime import date, timedelta

import duckdb
import pandas as pd

from src.fetcher import download_daily
from src.tickers import fetch_sp500_tickers, upsert_tickers
from src.weekly import resample_to_weekly

log = logging.getLogger(__name__)


def run_daily(conn: duckdb.DuckDBPyConnection) -> dict[str, int]:
    """Incrementally update daily and weekly price bars.

    On first run (empty daily_prices), fetches HISTORY_YEARS of data.
    On subsequent runs, fetches only the missing days since MAX(date).
    New S&P 500 entrants get a full history backfill; existing tickers
    receive only the incremental delta, keeping normal runs fast.

    Returns:
        {"rows_daily": int, "rows_weekly": int}
    """
    from dateutil.relativedelta import relativedelta

    from src.config import HISTORY_YEARS

    tickers = _load_tickers(conn)
    if not tickers:
        log.warning("no tickers in database — run weekly mode first to populate")
        return {"rows_daily": 0, "rows_weekly": 0}

    today = date.today()
    # yfinance end date is exclusive, so pass tomorrow to include today's bars
    tomorrow = today + timedelta(days=1)
    history_start = today - relativedelta(years=HISTORY_YEARS)

    max_dates = _get_max_dates(conn, tickers)
    new_tickers = [t for t in tickers if t not in max_dates]
    existing_tickers = [t for t in tickers if t in max_dates]

    frames: list[pd.DataFrame] = []

    if new_tickers:
        log.info(
            "new tickers detected (%d) — fetching full history from %s",
            len(new_tickers),
            history_start,
        )
        new_df = download_daily(new_tickers, history_start.isoformat(), tomorrow.isoformat())
        if not new_df.empty:
            frames.append(new_df)

    if existing_tickers:
        existing_start = min(max_dates[t] + timedelta(days=1) for t in existing_tickers)
        if existing_start <= today:
            log.info(
                "fetching incremental bars from %s to %s for %d existing tickers",
                existing_start,
                today,
                len(existing_tickers),
            )
            existing_df = download_daily(
                existing_tickers, existing_start.isoformat(), tomorrow.isoformat()
            )
            if not existing_df.empty:
                frames.append(existing_df)
        else:
            log.info("existing tickers up to date through %s — nothing to fetch", today)

    if not frames:
        log.info("no new daily data returned")
        return {"rows_daily": 0, "rows_weekly": 0}

    daily_df = pd.concat(frames, ignore_index=True) if len(frames) > 1 else frames[0]

    rows_daily = _upsert_daily(conn, daily_df)
    weekly_df = resample_to_weekly(daily_df)
    rows_weekly = _upsert_weekly(conn, weekly_df)

    return {"rows_daily": rows_daily, "rows_weekly": rows_weekly}


def run_weekly(conn: duckdb.DuckDBPyConnection) -> dict[str, int]:
    """Refresh the ticker list and recompute the last 2 weeks of weekly bars.

    Returns:
        {"rows_tickers": int, "rows_weekly": int}
    """
    log.info("refreshing S&P 500 ticker list")
    tickers_df = fetch_sp500_tickers()
    rows_tickers = upsert_tickers(conn, tickers_df)

    # Recompute weekly bars from the last 14 days already stored in daily_prices.
    # Reading from daily_prices (not re-downloading) keeps weekly and daily tables
    # consistent and avoids a second round-trip to yfinance.
    cutoff = (date.today() - timedelta(days=14)).isoformat()
    log.info("recomputing weekly bars since %s", cutoff)
    daily_df = conn.execute(
        "SELECT ticker, date, open, high, low, close, adj_close, volume"
        " FROM daily_prices WHERE date >= ?",
        [cutoff],
    ).df()

    if daily_df.empty:
        return {"rows_tickers": rows_tickers, "rows_weekly": 0}

    weekly_df = resample_to_weekly(daily_df)
    rows_weekly = _upsert_weekly(conn, weekly_df)

    return {"rows_tickers": rows_tickers, "rows_weekly": rows_weekly}


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _load_tickers(conn: duckdb.DuckDBPyConnection) -> list[str]:
    rows = conn.execute("SELECT ticker FROM tickers").fetchall()
    return [row[0] for row in rows]


def _get_max_dates(
    conn: duckdb.DuckDBPyConnection,
    tickers: list[str],
) -> dict[str, date]:
    """Return the latest date in daily_prices for each ticker.

    Tickers with no data are omitted from the result; callers use history_start
    as the fallback.
    """
    rows = conn.execute("""
        SELECT ticker, MAX(date) AS max_date
        FROM daily_prices
        GROUP BY ticker
    """).fetchall()
    result: dict[str, date] = {}
    for ticker, max_date in rows:
        if max_date is not None:
            result[ticker] = max_date if isinstance(max_date, date) else max_date.date()
    return result


def _upsert_daily(conn: duckdb.DuckDBPyConnection, df: pd.DataFrame) -> int:
    """Upsert daily price rows. Returns the number of rows written."""
    if df.empty:
        return 0
    conn.register("_daily_staging", df)
    try:
        conn.execute("""
            INSERT OR REPLACE INTO daily_prices
                (ticker, date, open, high, low, close, adj_close, volume)
            SELECT ticker, date, open, high, low, close, adj_close, volume
            FROM _daily_staging
        """)
    finally:
        conn.unregister("_daily_staging")
    log.debug("upserted %d daily rows", len(df))
    return len(df)


def _upsert_weekly(conn: duckdb.DuckDBPyConnection, df: pd.DataFrame) -> int:
    """Upsert weekly price rows. Returns the number of rows written."""
    if df.empty:
        return 0
    conn.register("_weekly_staging", df)
    try:
        conn.execute("""
            INSERT OR REPLACE INTO weekly_prices
                (ticker, week_end, open, high, low, close, adj_close, volume)
            SELECT ticker, week_end, open, high, low, close, adj_close, volume
            FROM _weekly_staging
        """)
    finally:
        conn.unregister("_weekly_staging")
    log.debug("upserted %d weekly rows", len(df))
    return len(df)
