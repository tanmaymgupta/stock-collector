"""Daily → weekly bar resampling logic."""

from __future__ import annotations

import logging

import pandas as pd

log = logging.getLogger(__name__)


def resample_to_weekly(daily_df: pd.DataFrame) -> pd.DataFrame:
    """Resample a long-format daily DataFrame into weekly bars.

    Each weekly bar covers Mon–Fri. The bar is identified by its week_end (Friday) date.
    Weeks that end on a date with no trading (e.g. holiday on Friday) use the last
    available trading day in that week for close and adj_close.

    Args:
        daily_df: Long-format DataFrame with columns:
                  ticker, date, open, high, low, close, adj_close, volume

    Returns:
        Long-format DataFrame with columns:
        ticker, week_end, open, high, low, close, adj_close, volume
    """
    if daily_df.empty:
        return _empty_weekly_df()

    daily_df = daily_df.copy()
    daily_df["date"] = pd.to_datetime(daily_df["date"])

    frames: list[pd.DataFrame] = []
    for ticker, group in daily_df.groupby("ticker", sort=False):
        group = group.set_index("date").sort_index()

        weekly = pd.DataFrame(
            {
                "open": group["open"].resample("W-FRI").first(),
                "high": group["high"].resample("W-FRI").max(),
                "low": group["low"].resample("W-FRI").min(),
                "close": group["close"].resample("W-FRI").last(),
                "adj_close": group["adj_close"].resample("W-FRI").last(),
                "volume": group["volume"].resample("W-FRI").sum(),
            }
        )
        # Drop weeks with no trading data (all-NaN open)
        weekly = weekly.dropna(subset=["open"])

        weekly["ticker"] = ticker
        weekly["week_end"] = pd.DatetimeIndex(weekly.index).date
        weekly = weekly.reset_index(drop=True)

        frames.append(weekly)

    if not frames:
        return _empty_weekly_df()

    result = pd.concat(frames, ignore_index=True)
    cols = ["ticker", "week_end", "open", "high", "low", "close", "adj_close", "volume"]
    return result[cols]


def _empty_weekly_df() -> pd.DataFrame:
    """Return an empty DataFrame with the expected weekly schema."""
    return pd.DataFrame(
        columns=["ticker", "week_end", "open", "high", "low", "close", "adj_close", "volume"]
    )
