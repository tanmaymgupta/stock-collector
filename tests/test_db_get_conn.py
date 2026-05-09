"""Tests for src/db.get_conn() — covers the singleton connection factory path."""

from __future__ import annotations

import sys
from unittest.mock import MagicMock, patch


def _reset_db_module() -> None:
    """Remove cached db module so _conn singleton is reset between tests."""
    for mod in list(sys.modules.keys()):
        if mod in ("src.db", "src.config"):
            del sys.modules[mod]


def test_get_conn_returns_connection() -> None:
    """get_conn returns a duckdb connection when called with a valid config."""
    _reset_db_module()

    fake_conn = MagicMock()
    with (
        patch.dict(
            "os.environ",
            {"MOTHERDUCK_TOKEN": "test-token", "MOTHERDUCK_DB": "md:test_db"},
            clear=True,
        ),
        patch("duckdb.connect", return_value=fake_conn) as mock_connect,
    ):
        from src.db import get_conn

        conn = get_conn()
        assert conn is fake_conn
        mock_connect.assert_called_once()


def test_get_conn_is_singleton() -> None:
    """get_conn returns the same connection object on repeated calls."""
    _reset_db_module()

    fake_conn = MagicMock()
    with (
        patch.dict(
            "os.environ",
            {"MOTHERDUCK_TOKEN": "test-token", "MOTHERDUCK_DB": "md:test_db"},
            clear=True,
        ),
        patch("duckdb.connect", return_value=fake_conn) as mock_connect,
    ):
        from src.db import get_conn

        conn1 = get_conn()
        conn2 = get_conn()
        assert conn1 is conn2
        # duckdb.connect should only be called once — the second call reuses _conn
        mock_connect.assert_called_once()


def test_get_conn_passes_token_to_duckdb() -> None:
    """get_conn passes the motherduck_token from config to duckdb.connect."""
    _reset_db_module()

    fake_conn = MagicMock()
    with (
        patch.dict(
            "os.environ",
            {"MOTHERDUCK_TOKEN": "my-secret-token"},
            clear=True,
        ),
        patch("duckdb.connect", return_value=fake_conn) as mock_connect,
    ):
        from src.db import get_conn

        get_conn()
        _, kwargs = mock_connect.call_args
        assert kwargs.get("config", {}).get("motherduck_token") == "my-secret-token"
