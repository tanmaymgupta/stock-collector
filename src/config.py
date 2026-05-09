"""Configuration — reads all settings from environment variables.

Required:
    MOTHERDUCK_TOKEN  MotherDuck service token (no default — raises if absent)

Optional:
    MOTHERDUCK_DB     Connection string for the target database (default: md:stock_market)
    HISTORY_YEARS     Years of history to load on first run (default: 5)
    LOG_LEVEL         Python logging level name (default: INFO)
"""

from __future__ import annotations

import os

from dotenv import load_dotenv

# Load .env file if present (no-op in production / Docker where vars are injected)
load_dotenv()

_token = os.environ.get("MOTHERDUCK_TOKEN", "")
if not _token:
    raise ValueError(
        "MOTHERDUCK_TOKEN environment variable is required but not set. "
        "Copy .env.example to .env and fill in your MotherDuck token."
    )

MOTHERDUCK_TOKEN: str = _token
MOTHERDUCK_DB: str = os.environ.get("MOTHERDUCK_DB", "md:stock_market")
HISTORY_YEARS: int = int(os.environ.get("HISTORY_YEARS", "5"))
LOG_LEVEL: str = os.environ.get("LOG_LEVEL", "INFO")
