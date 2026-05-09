"""Tests for src/main.py — mocks DB and ingest, no MotherDuck connection."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

# Provide a fake token so config module loads without error
pytestmark = pytest.mark.usefixtures("_fake_env")


@pytest.fixture(autouse=True)
def _fake_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MOTHERDUCK_TOKEN", "fake-token-for-tests")


def _run_main(argv: list[str]) -> None:
    """Import and call main() with given argv, resetting module state between tests."""
    # Patch get_conn and init_schema so we never touch MotherDuck
    fake_conn = MagicMock()
    with (
        patch("src.db.get_conn", return_value=fake_conn),
        patch("src.db.init_schema"),
        patch("src.ingest.run_daily", return_value={"rows_daily": 5, "rows_weekly": 2}),
        patch("src.ingest.run_weekly", return_value={"rows_tickers": 500, "rows_weekly": 50}),
        patch("src.db.drop_price_tables"),
    ):
        from src.main import main

        main(argv)


def test_help_exits_cleanly() -> None:
    """--help prints usage and exits with code 0."""
    from src.main import build_parser

    parser = build_parser()
    with pytest.raises(SystemExit) as exc_info:
        parser.parse_args(["--help"])
    assert exc_info.value.code == 0


def test_mode_daily_runs_without_error() -> None:
    """--mode daily calls run_daily and exits cleanly."""
    _run_main(["--mode", "daily"])


def test_mode_weekly_runs_without_error() -> None:
    """--mode weekly calls run_weekly and exits cleanly."""
    _run_main(["--mode", "weekly"])


def test_mode_init_force_runs_without_error() -> None:
    """--mode init --force calls drop_price_tables then run_daily."""
    fake_conn = MagicMock()
    with (
        patch("src.db.get_conn", return_value=fake_conn),
        patch("src.db.init_schema"),
        patch("src.db.drop_price_tables") as mock_drop,
        patch("src.ingest.run_daily", return_value={"rows_daily": 0, "rows_weekly": 0}),
    ):
        from src.main import main

        main(["--mode", "init", "--force"])
        mock_drop.assert_called_once()


def test_force_without_init_exits_with_error() -> None:
    """--force without --mode init exits with non-zero code."""
    from src.main import main

    with pytest.raises(SystemExit) as exc_info:
        main(["--mode", "daily", "--force"])
    assert exc_info.value.code != 0


def test_fatal_error_exits_with_code_1() -> None:
    """Unhandled exception from run_daily causes exit code 1."""
    fake_conn = MagicMock()
    with (
        patch("src.db.get_conn", return_value=fake_conn),
        patch("src.db.init_schema"),
        patch("src.ingest.run_daily", side_effect=RuntimeError("boom")),
        pytest.raises(SystemExit) as exc_info,
    ):
        from src.main import main

        main(["--mode", "daily"])
    assert exc_info.value.code == 1
