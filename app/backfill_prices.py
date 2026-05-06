"""Backfill historical price and macro data for all assets.

Fetches a longer historical window than the regular scheduler jobs and upserts
everything into the database.  Safe to run multiple times — all writes are
upserts with ON CONFLICT DO UPDATE.

Usage:
    python -m app.backfill_prices                   # default: 90d prices, 730d macro
    python -m app.backfill_prices --days 180        # custom days for all price assets
    python -m app.backfill_prices --macro-days 365  # custom days for macro (FRED)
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

_DEFAULT_PRICE_DAYS = 90
_DEFAULT_MACRO_DAYS = 730   # ~2 years


async def _run_all(price_days: int, macro_days: int) -> None:
    results: dict[str, int] = {}
    failures: list[str] = []

    steps: list[tuple[str, int]] = [
        ("crypto",    price_days),
        ("commodity", price_days),
        ("index",     price_days),
        ("fx",        price_days),
        ("macro",     macro_days),
    ]

    for name, days in steps:
        t0 = time.monotonic()
        try:
            if name == "crypto":
                n = await fetch_crypto_prices(days=days)
            elif name == "commodity":
                n = await fetch_commodity_prices(days=days)
            elif name == "index":
                n = await fetch_index_prices(days=days)
            elif name == "fx":
                n = await fetch_fx_rates(days=days)
            else:
                n = await fetch_macro_factors(days=days)

            elapsed = time.monotonic() - t0
            results[name] = n
            logger.info("[backfill] %-10s %4d rows  %.1fs", name, n, elapsed)
        except Exception:
            elapsed = time.monotonic() - t0
            logger.exception("[backfill] %-10s FAILED  %.1fs", name, elapsed)
            failures.append(name)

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


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Backfill historical price/macro data for all assets.",
    )
    parser.add_argument(
        "--days",
        type=int,
        default=_DEFAULT_PRICE_DAYS,
        metavar="N",
        help=f"Number of days to backfill for price assets (default: {_DEFAULT_PRICE_DAYS})",
    )
    parser.add_argument(
        "--macro-days",
        type=int,
        default=_DEFAULT_MACRO_DAYS,
        metavar="N",
        dest="macro_days",
        help=f"Number of days to backfill for macro factors via FRED (default: {_DEFAULT_MACRO_DAYS})",
    )
    args = parser.parse_args()

    logger.info(
        "[backfill] Starting — price_days=%d  macro_days=%d",
        args.days,
        args.macro_days,
    )
    asyncio.run(_run_all(args.days, args.macro_days))


if __name__ == "__main__":
    main()
