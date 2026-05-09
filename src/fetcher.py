"""yfinance download wrapper — batches all tickers in a single API call."""

from __future__ import annotations

import logging

import pandas as pd
import yfinance as yf

log = logging.getLogger(__name__)

# yfinance column names → our schema column names
_YF_COL_MAP = {
    "Open": "open",
    "High": "high",
    "Low": "low",
    "Close": "close",
    "Adj Close": "adj_close",
    "Volume": "volume",
}


def download_daily(tickers: list[str], start: str, end: str) -> pd.DataFrame:
    """Download daily OHLCV bars for a list of tickers in a single batch call.

    Bad tickers (all-NaN data) are silently dropped with a warning log.

    Args:
        tickers: List of ticker symbols.
        start:   Start date string (inclusive), e.g. "2020-01-01".
        end:     End date string (exclusive), e.g. "2025-01-01".

    Returns:
        Long-format DataFrame with columns:
        ticker, date, open, high, low, close, adj_close, volume
        Returns an empty DataFrame when no valid tickers produce data.
    """
    if not tickers:
        return _empty_df()

    raw: pd.DataFrame = yf.download(
        tickers=tickers,
        start=start,
        end=end,
        auto_adjust=False,
        progress=False,
        group_by="ticker",
        threads=True,
    )

    if raw.empty:
        log.warning("yfinance returned no data for tickers=%s", tickers)
        return _empty_df()

    # yfinance may return flat or MultiIndex columns depending on version and ticker count.
    # Detect at runtime rather than assuming based on len(tickers).
    if isinstance(raw.columns, pd.MultiIndex):
        raw = _pivot_multi(raw, tickers)
    else:
        raw = _pivot_single(raw, tickers[0] if len(tickers) == 1 else "")

    # Drop rows where all price columns are NaN (bad ticker residuals)
    price_cols = ["open", "high", "low", "close", "adj_close"]
    raw = raw.dropna(subset=price_cols, how="all")

    # Ensure date column contains date objects (not Timestamps)
    raw["date"] = pd.to_datetime(raw["date"]).dt.date

    # Drop any remaining NaN rows in price columns
    raw = raw.dropna(subset=price_cols)

    log.info(
        "downloaded %d daily rows for %d tickers",
        len(raw),
        raw["ticker"].nunique(),
    )
    return raw.reset_index(drop=True)


def _pivot_single(raw: pd.DataFrame, ticker: str) -> pd.DataFrame:
    """Convert single-ticker wide DataFrame to long format."""
    df = raw.copy()
    df = df.rename(columns=_YF_COL_MAP)
    df["ticker"] = ticker
    df["date"] = pd.DatetimeIndex(df.index).date
    cols = ["ticker", "date"] + list(_YF_COL_MAP.values())
    present = [c for c in cols if c in df.columns]
    return df[present].reset_index(drop=True)


def _pivot_multi(raw: pd.DataFrame, tickers: list[str]) -> pd.DataFrame:
    """Convert multi-ticker wide DataFrame (MultiIndex columns) to long format."""
    frames: list[pd.DataFrame] = []
    for ticker in tickers:
        try:
            # Select columns for this ticker; level 0 = ticker, level 1 = field
            sub: pd.DataFrame = raw.xs(ticker, axis=1, level=0)  # type: ignore[assignment]
        except KeyError:
            log.warning("ticker %s not found in yfinance response — skipping", ticker)
            continue

        if sub.isna().all().all():
            log.warning("ticker %s has all-NaN data — skipping", ticker)
            continue

        sub = sub.rename(columns=_YF_COL_MAP)
        sub["ticker"] = ticker
        sub["date"] = pd.DatetimeIndex(sub.index).date
        cols = ["ticker", "date"] + list(_YF_COL_MAP.values())
        present = [c for c in cols if c in sub.columns]
        frames.append(sub[present])

    if not frames:
        return _empty_df()
    return pd.concat(frames, ignore_index=True)


def _empty_df() -> pd.DataFrame:
    """Return an empty DataFrame with the expected schema."""
    return pd.DataFrame(
        columns=["ticker", "date", "open", "high", "low", "close", "adj_close", "volume"]
    )
