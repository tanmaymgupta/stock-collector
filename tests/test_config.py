"""Tests for src/config.py — RED phase runs against stub, GREEN after implementation."""

from __future__ import annotations

import importlib
import os
import sys
from unittest.mock import patch


def reload_config() -> object:
    """Force a fresh import of config so env var changes take effect."""
    if "src.config" in sys.modules:
        del sys.modules["src.config"]
    return importlib.import_module("src.config")


def test_raises_when_token_missing() -> None:
    """ValueError raised with helpful message when MOTHERDUCK_TOKEN not set."""
    import pytest

    env = {k: v for k, v in os.environ.items() if k != "MOTHERDUCK_TOKEN"}
    # Patch at the source so the re-imported src.config gets the mock via `from dotenv import load_dotenv`
    with patch("dotenv.load_dotenv"), patch.dict(os.environ, env, clear=True):
        if "src.config" in sys.modules:
            del sys.modules["src.config"]
        with pytest.raises(ValueError, match="MOTHERDUCK_TOKEN"):
            importlib.import_module("src.config")


def test_defaults_without_optional_vars() -> None:
    """MOTHERDUCK_DB, HISTORY_YEARS, LOG_LEVEL fall back to documented defaults."""
    minimal_env = {"MOTHERDUCK_TOKEN": "test-token"}
    with patch.dict(os.environ, minimal_env, clear=True):
        cfg = reload_config()
        assert cfg.MOTHERDUCK_DB == "md:stock_market"  # type: ignore[attr-defined]
        assert cfg.HISTORY_YEARS == 5  # type: ignore[attr-defined]
        assert cfg.LOG_LEVEL == "INFO"  # type: ignore[attr-defined]


def test_token_reads_from_env() -> None:
    """MOTHERDUCK_TOKEN is read from the environment."""
    with patch.dict(os.environ, {"MOTHERDUCK_TOKEN": "my-secret"}, clear=True):
        cfg = reload_config()
        assert cfg.MOTHERDUCK_TOKEN == "my-secret"  # type: ignore[attr-defined]


def test_overrides_respected() -> None:
    """Optional env vars override defaults when present."""
    overrides = {
        "MOTHERDUCK_TOKEN": "tok",
        "MOTHERDUCK_DB": "md:custom_db",
        "HISTORY_YEARS": "10",
        "LOG_LEVEL": "DEBUG",
    }
    with patch.dict(os.environ, overrides, clear=True):
        cfg = reload_config()
        assert cfg.MOTHERDUCK_DB == "md:custom_db"  # type: ignore[attr-defined]
        assert cfg.HISTORY_YEARS == 10  # type: ignore[attr-defined]
        assert cfg.LOG_LEVEL == "DEBUG"  # type: ignore[attr-defined]
