"""CLI entry point for the stock market data collector."""

from __future__ import annotations

import argparse
import sys
from datetime import UTC


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="stock-collector",
        description="Fetch S&P 500 OHLCV data and store it in MotherDuck/DuckDB.",
    )
    parser.add_argument(
        "--mode",
        choices=["daily", "weekly", "init"],
        required=True,
        help=(
            "daily: incremental daily update; "
            "weekly: ticker refresh + weekly recompute; "
            "init: full historical reload (requires --force)"
        ),
    )
    parser.add_argument(
        "--force",
        action="store_true",
        default=False,
        help="Required with --mode init. Drops price tables and re-fetches all history.",
    )
    return parser


def main(argv: list[str] | None = None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.force and args.mode != "init":
        parser.error("--force may only be used with --mode init")
    if args.mode == "init" and not args.force:
        parser.error("--mode init requires --force to prevent accidental data loss")

    # Deferred imports so stubs don't break --help
    import logging
    import os
    from datetime import datetime

    _log_level = os.environ.get("LOG_LEVEL", "INFO").upper()
    logging.basicConfig(
        level=getattr(logging, _log_level, logging.INFO),
        format="%(asctime)s %(levelname)s %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S%z",
        stream=sys.stdout,
    )
    log = logging.getLogger(__name__)

    log.info("stock-collector starting mode=%s force=%s", args.mode, args.force)
    start = datetime.now(tz=UTC)

    try:
        from src.db import get_conn, init_schema

        conn = get_conn()
        init_schema(conn)

        from src.ingest import run_daily, run_weekly

        if args.mode == "daily":
            result = run_daily(conn)
        elif args.mode == "weekly":
            result = run_weekly(conn)
        else:  # init --force
            from src.db import drop_price_tables

            drop_price_tables(conn)
            result = run_daily(conn)

        elapsed = (datetime.now(tz=UTC) - start).total_seconds()
        log.info("done elapsed=%.1fs result=%s", elapsed, result)

    except Exception:
        log.exception("fatal error")
        sys.exit(1)


if __name__ == "__main__":
    main()
