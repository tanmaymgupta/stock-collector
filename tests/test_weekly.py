"""Tests for src/weekly.py — pure pandas transforms, no network or DB."""

from __future__ import annotations

import pandas as pd

from src.weekly import resample_to_weekly


def _make_daily_df(ticker: str, start: str, end: str) -> pd.DataFrame:
    """Build a synthetic daily DataFrame for one ticker."""
    dates = pd.date_range(start, end, freq="B")
    return pd.DataFrame(
        {
            "ticker": ticker,
            "date": [d.date() for d in dates],
            "open": [float(i + 100) for i in range(len(dates))],
            "high": [float(i + 101) for i in range(len(dates))],
            "low": [float(i + 99) for i in range(len(dates))],
            "close": [float(i + 100) for i in range(len(dates))],
            "adj_close": [float(i + 100) for i in range(len(dates))],
            "volume": [1_000_000 * (i + 1) for i in range(len(dates))],
        }
    )


def test_week_end_is_always_friday() -> None:
    """Every week_end date is a Friday (weekday == 4)."""
    daily = _make_daily_df("AAPL", "2024-01-02", "2024-03-29")
    weekly = resample_to_weekly(daily)
    assert (weekly["week_end"].apply(lambda d: d.weekday()) == 4).all()


def test_volume_is_summed() -> None:
    """Weekly volume equals the sum of daily volumes within the week."""
    daily = _make_daily_df("AAPL", "2024-01-02", "2024-01-12")  # two complete weeks
    weekly = resample_to_weekly(daily)
    total_daily_vol = daily["volume"].sum()
    total_weekly_vol = weekly["volume"].sum()
    assert total_daily_vol == total_weekly_vol


def test_output_columns() -> None:
    """Weekly DataFrame has ticker, week_end, open, high, low, close, adj_close, volume."""
    daily = _make_daily_df("AAPL", "2024-01-02", "2024-01-12")
    weekly = resample_to_weekly(daily)
    expected = {"ticker", "week_end", "open", "high", "low", "close", "adj_close", "volume"}
    assert expected.issubset(set(weekly.columns))


def test_multiple_tickers() -> None:
    """resample_to_weekly handles multiple tickers independently."""
    aapl = _make_daily_df("AAPL", "2024-01-02", "2024-01-12")
    msft = _make_daily_df("MSFT", "2024-01-02", "2024-01-12")
    daily = pd.concat([aapl, msft], ignore_index=True)
    weekly = resample_to_weekly(daily)
    assert set(weekly["ticker"].unique()) == {"AAPL", "MSFT"}


def test_partial_week_included() -> None:
    """A partial week at the start of the range is included in the output."""
    # 2024-01-03 is a Wednesday — partial week (Wed-Fri only)
    daily = _make_daily_df("AAPL", "2024-01-03", "2024-01-12")
    weekly = resample_to_weekly(daily)
    # First week_end should be 2024-01-05 (Friday)
    assert pd.Timestamp("2024-01-05").date() in weekly["week_end"].values


def test_no_nan_in_output() -> None:
    """Weekly bars contain no NaN values."""
    daily = _make_daily_df("AAPL", "2024-01-02", "2024-03-29")
    weekly = resample_to_weekly(daily)
    assert not weekly.isna().any().any()


def test_adj_close_is_last_day_of_week() -> None:
    """adj_close in weekly bar equals the Friday (last trading day) adj_close."""
    daily = _make_daily_df("AAPL", "2024-01-02", "2024-01-12")
    weekly = resample_to_weekly(daily)
    # For the week ending 2024-01-05, Friday is 2024-01-05
    fri_adj = daily.loc[
        daily["date"] == pd.Timestamp("2024-01-05").date(), "adj_close"
    ].iloc[0]
    week_row = weekly[weekly["week_end"] == pd.Timestamp("2024-01-05").date()]
    assert week_row["adj_close"].iloc[0] == fri_adj
