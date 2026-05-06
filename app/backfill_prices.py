"""Backfill historical price and macro data for all assets.

Fetches a longer historical window than the regular scheduler jobs and upserts
everything into the database.  Safe to run multiple times — all writes are
upserts with ON CONFLICT DO UPDATE.

Usage:
    python -m app.backfill_prices                   # default: 90d prices, 2y macro
    python -m app.backfill_prices --period 180d     # custom period for all price assets
    python -m app.backfill_prices --macro-period 5y # custom period for macro (US10Y)
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
import time

from app.middleware.logging_config import configure_logging

configure_logging()

from app.services.commodity import fetch_commodity_prices
from app.services.crypto import fetch_crypto_prices
from app.services.fx import fetch_fx_rates
from app.services.index import fetch_index_prices
from app.services.macro import fetch_macro_factors

logger = logging.getLogger("backfill")

# Default historical windows — longer than scheduler's 7d window
_DEFAULT_PRICE_PERIOD = "90d"
_DEFAULT_MACRO_PERIOD = "2y"


async def _run_all(price_period: str, macro_period: str) -> None:
    results: dict[str, int] = {}
    failures: list[str] = []

    steps: list[tuple[str, object]] = [
        ("crypto", None),          # crypto uses days= not period=
        ("commodity", price_period),
        ("index", price_period),
        ("fx", price_period),
        ("macro", macro_period),
    ]

    for name, period in steps:
        t0 = time.monotonic()
        try:
            if name == "crypto":
                # Convert period string like "90d" → integer days
                days = _period_to_days(price_period)
                n = await fetch_crypto_prices(days=days)
            elif name == "commodity":
                n = await fetch_commodity_prices(period=period)  # type: ignore[arg-type]
            elif name == "index":
                n = await fetch_index_prices(period=period)  # type: ignore[arg-type]
            elif name == "fx":
                n = await fetch_fx_rates(period=period)  # type: ignore[arg-type]
            else:
                n = await fetch_macro_factors(period=period)  # type: ignore[arg-type]

            elapsed = time.monotonic() - t0
            results[name] = n
            logger.info("[backfill] %-10s %4d rows  %.1fs", name, n, elapsed)
        except Exception:
            elapsed = time.monotonic() - t0
            logger.exception("[backfill] %-10s FAILED  %.1fs", name, elapsed)
            failures.append(name)

    # ── Summary ──────────────────────────────────────────────────────────────
    total = sum(results.values())
    print()
    print("=" * 52)
    print(f"  Backfill complete — {total} total rows upserted")
    for name, n in results.items():
        print(f"    {name:<12} {n:>5} rows")
    if failures:
        print(f"  FAILED: {', '.join(failures)}")
    print("=" * 52)

    if failures:
        sys.exit(1)


def _period_to_days(period: str) -> int:
    """Convert yfinance-style period string to an integer number of days."""
    period = period.strip().lower()
    if period.endswith("y"):
        return int(period[:-1]) * 365
    if period.endswith("mo"):
        return int(period[:-2]) * 30
    if period.endswith("d"):
        return int(period[:-1])
    raise ValueError(f"Unrecognised period format: {period!r} (expected e.g. '90d', '6mo', '2y')")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Backfill historical price/macro data for all assets.",
    )
    parser.add_argument(
        "--period",
        default=_DEFAULT_PRICE_PERIOD,
        metavar="PERIOD",
        help=f"yfinance period for price assets (default: {_DEFAULT_PRICE_PERIOD}). "
             "Examples: 30d, 90d, 6mo, 1y",
    )
    parser.add_argument(
        "--macro-period",
        default=_DEFAULT_MACRO_PERIOD,
        metavar="PERIOD",
        dest="macro_period",
        help=f"yfinance period for macro factors / US10Y (default: {_DEFAULT_MACRO_PERIOD}). "
             "Examples: 1y, 2y, 5y",
    )
    args = parser.parse_args()

    logger.info(
        "[backfill] Starting — price_period=%s  macro_period=%s",
        args.period,
        args.macro_period,
    )
    asyncio.run(_run_all(args.period, args.macro_period))


if __name__ == "__main__":
    main()
