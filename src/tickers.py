"""S&P 500 constituent scraper and ticker upsert logic."""

from __future__ import annotations

import logging
import urllib.request
from datetime import UTC, datetime

import duckdb
import pandas as pd

log = logging.getLogger(__name__)

_WIKI_URL = "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies"

# Wikipedia column name → our schema column name
_COL_MAP = {
    "Symbol": "ticker",
    "Security": "company_name",
    "GICS Sector": "sector",
}


def fetch_sp500_tickers() -> pd.DataFrame:
    """Scrape the S&P 500 constituent table from Wikipedia.

    Returns:
        DataFrame with columns: ticker, company_name, sector
        Tickers containing '.' are normalised to '-' (Yahoo Finance convention).
    """
    req = urllib.request.Request(_WIKI_URL, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req) as resp:
        html = resp.read()
    tables = pd.read_html(html, attrs={"class": "wikitable"})
    df: pd.DataFrame = tables[0]

    # Keep only the columns we care about and rename them
    df = df[list(_COL_MAP.keys())].rename(columns=_COL_MAP)

    # Normalise dots in tickers: BRK.B → BRK-B
    df["ticker"] = df["ticker"].str.replace(".", "-", regex=False)

    # Drop rows with any null in the key columns
    df = df.dropna(subset=["ticker", "company_name", "sector"])

    log.info("fetched %d S&P 500 tickers from Wikipedia", len(df))
    return df.reset_index(drop=True)


def upsert_tickers(conn: duckdb.DuckDBPyConnection, df: pd.DataFrame) -> int:
    """Upsert ticker rows into the tickers table.

    Args:
        conn: Active DuckDB connection (in-memory or MotherDuck).
        df:   DataFrame with columns ticker, company_name, sector.

    Returns:
        Number of rows written.
    """
    now = datetime.now(tz=UTC)
    df = df.copy()
    df["last_updated"] = now

    # Register the DataFrame as a temporary view so we can INSERT from it
    conn.register("_tickers_staging", df)
    try:
        conn.execute("""
            INSERT OR REPLACE INTO tickers (ticker, company_name, sector, last_updated)
            SELECT ticker, company_name, sector, last_updated
            FROM _tickers_staging
        """)
    finally:
        conn.unregister("_tickers_staging")

    log.info("upserted %d tickers", len(df))
    return len(df)
