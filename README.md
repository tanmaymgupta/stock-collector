# stock-collector

Dockerized Python service that fetches daily and weekly OHLCV price bars for all S&P 500 constituents from Yahoo Finance and persists them to a MotherDuck-hosted DuckDB database.

## What it does

- **Weekly** (Saturday 01:00 UTC): scrapes the current S&P 500 constituent list from Wikipedia, upserts into `tickers`, recomputes the last 2 weeks of weekly bars from stored daily data.
- **Daily** (Mon–Fri 23:30 UTC): fetches missing trading days since `MAX(date)` per ticker, upserts into `daily_prices` and `weekly_prices`. On first run, performs a full 5-year historical backfill.

## Quick start

```bash
cp .env.example .env
# Edit .env and set MOTHERDUCK_TOKEN

# One-time: populate tickers and run daily backfill
python -m src.main --mode weekly
python -m src.main --mode daily

# Run in Docker (cron-scheduled)
docker compose up -d
```

## CLI reference

```
python -m src.main --mode daily           # incremental daily update
python -m src.main --mode weekly          # ticker refresh + weekly recompute
python -m src.main --mode init --force    # drop price tables and re-fetch all history
```

## Schema (MotherDuck / DuckDB)

| Table | Key | Description |
|---|---|---|
| `tickers` | `ticker` | S&P 500 constituent list with sector |
| `daily_prices` | `(ticker, date)` | Daily OHLCV bars |
| `weekly_prices` | `(ticker, week_end)` | Weekly OHLCV bars (week_end = Friday) |

## Development

```bash
# Install dev dependencies
pip install -r requirements-dev.txt

# Run tests
pytest tests/

# Run tests with coverage
pytest --cov=src --cov-report=term-missing tests/

# Lint
ruff check src/ tests/

# Type check
mypy src/
```

## Environment variables

| Variable | Required | Default | Description |
|---|---|---|---|
| `MOTHERDUCK_TOKEN` | Yes | — | MotherDuck service token |
| `MOTHERDUCK_DB` | No | `md:stock_market` | Target database connection string |
| `HISTORY_YEARS` | No | `5` | Years of history to backfill on first run |
| `LOG_LEVEL` | No | `INFO` | Python logging level |

## Rollback

- **Bad daily run**: re-run `--mode daily` — all upserts are idempotent (`INSERT OR REPLACE`), no duplicates possible.
- **Corrupted price data**: run `--mode init --force` to drop and re-fetch all price tables. Ticker list is preserved.
- **Schema change**: edit `db.py` DDL statements and run `--mode init --force`.
- **MotherDuck outage**: the service will log the error and exit with code 1. The cron job will retry on the next scheduled run. No data loss occurs.
