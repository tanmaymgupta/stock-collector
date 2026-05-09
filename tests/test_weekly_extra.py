"""Additional tests for src/weekly.py covering uncovered branches."""

from __future__ import annotations

import pandas as pd

from src.weekly import _empty_weekly_df, resample_to_weekly

# ---------------------------------------------------------------------------
# resample_to_weekly — empty input (line 29)
# ---------------------------------------------------------------------------


def test_resample_empty_input_returns_empty_df() -> None:
    """resample_to_weekly with an empty DataFrame returns an empty weekly DataFrame."""
    empty = pd.DataFrame(
        columns=["ticker", "date", "open", "high", "low", "close", "adj_close", "volume"]
    )
    result = resample_to_weekly(empty)
    assert isinstance(result, pd.DataFrame)
    assert len(result) == 0
    expected = {"ticker", "week_end", "open", "high", "low", "close", "adj_close", "volume"}
    assert expected == set(result.columns)


# ---------------------------------------------------------------------------
# resample_to_weekly — no frames produced (line 58)
# This path is exercised by passing a DataFrame whose rows are all-NaN after
# grouping, so the weekly.dropna(subset=["open"]) removes every row and no
# frame is appended to the list.
# ---------------------------------------------------------------------------


def test_resample_all_nan_open_returns_empty_df() -> None:
    """resample_to_weekly with all-NaN open values produces an empty output."""
    dates = pd.date_range("2024-01-02", "2024-01-05", freq="B")
    df = pd.DataFrame(
        {
            "ticker": ["AAPL"] * len(dates),
            "date": [d.date() for d in dates],
            "open": [float("nan")] * len(dates),
            "high": [101.0] * len(dates),
            "low": [99.0] * len(dates),
            "close": [100.5] * len(dates),
            "adj_close": [100.5] * len(dates),
            "volume": [1_000_000] * len(dates),
        }
    )
    result = resample_to_weekly(df)
    assert isinstance(result, pd.DataFrame)
    assert len(result) == 0
    expected = {"ticker", "week_end", "open", "high", "low", "close", "adj_close", "volume"}
    assert expected == set(result.columns)


# ---------------------------------------------------------------------------
# _empty_weekly_df helper (line 67)
# ---------------------------------------------------------------------------


def test_empty_weekly_df_has_correct_columns() -> None:
    """_empty_weekly_df returns a DataFrame with the canonical weekly column set."""
    df = _empty_weekly_df()
    expected = {"ticker", "week_end", "open", "high", "low", "close", "adj_close", "volume"}
    assert expected == set(df.columns)
    assert len(df) == 0


def test_empty_weekly_df_is_new_instance_each_call() -> None:
    """_empty_weekly_df returns a fresh DataFrame on each call (not a shared singleton)."""
    df1 = _empty_weekly_df()
    df2 = _empty_weekly_df()
    assert df1 is not df2
