"""Backfill historical price and macro data for all assets.

Safe to run multiple times — all writes are upserts (ON CONFLICT DO UPDATE).

Usage:
    python -m app.backfill_prices                      # 90d prices, 730d macro
    python -m app.backfill_prices --days 180           # custom window
    python -m app.backfill_prices --macro-days 365     # custom macro window
    python -m app.backfill_prices --dry-run            # fetch + validate, no DB writes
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
_DEFAULT_MACRO_DAYS = 730   # ~2 years of daily macro data


async def _run_all(price_days: int, macro_days: int, dry_run: bool) -> None:
    if dry_run:
        logger.info("[backfill] DRY-RUN mode — data will be fetched and validated but NOT written")

    results: dict[str, int] = {}
    failures: list[str] = []

    steps: list[tuple[str, int, bool]] = [
        ("crypto",    price_days, False),   # crypto has no dry_run parameter yet
        ("commodity", price_days, dry_run),
        ("index",     price_days, dry_run),
        ("fx",        price_days, dry_run),
        ("macro",     macro_days, dry_run),
    ]

    for name, days, dr in steps:
        t0 = time.monotonic()
        try:
            if name == "crypto":
                # fetch_crypto_prices doesn't support dry_run — run it normally
                # In dry-run mode we still call it so we can see what CoinGecko returns,
                # but we pass days only.
                n = await fetch_crypto_prices(days=days) if not dry_run else 0
                if dry_run:
                    logger.info("[backfill] crypto        [DRY-RUN skipped]")
                    results[name] = 0
                    continue
            elif name == "commodity":
                n = await fetch_commodity_prices(days=days, dry_run=dr)
            elif name == "index":
                n = await fetch_index_prices(days=days, dry_run=dr)
            elif name == "fx":
                n = await fetch_fx_rates(days=days, dry_run=dr)
            else:
                n = await fetch_macro_factors(days=days, dry_run=dr)

            elapsed = time.monotonic() - t0
            results[name] = n
            label = "would insert" if dry_run else "upserted"
            logger.info("[backfill] %-10s %4d rows %-13s %.1fs", name, n, label, elapsed)
        except Exception:
            elapsed = time.monotonic() - t0
            logger.exception("[backfill] %-10s FAILED  %.1fs", name, elapsed)
            failures.append(name)

    total = sum(results.values())
    dry_note = " (DRY-RUN — nothing written)" if dry_run else ""
    print()
    print("=" * 56)
    print(f"  Backfill complete{dry_note}")
    print(f"  Total rows: {total}")
    for name, n in results.items():
        print(f"    {name:<12} {n:>5} rows")
    if failures:
        print(f"  FAILED: {', '.join(failures)}")
    print("=" * 56)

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
        help=f"Days to backfill for price assets (default: {_DEFAULT_PRICE_DAYS})",
    )
    parser.add_argument(
        "--macro-days",
        type=int,
        default=_DEFAULT_MACRO_DAYS,
        metavar="N",
        dest="macro_days",
        help=f"Days to backfill for macro factors via FRED (default: {_DEFAULT_MACRO_DAYS})",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        default=False,
        dest="dry_run",
        help="Fetch and validate data but do NOT write to the database",
    )
    args = parser.parse_args()

    logger.info(
        "[backfill] Starting — days=%d  macro_days=%d  dry_run=%s",
        args.days, args.macro_days, args.dry_run,
    )
    asyncio.run(_run_all(args.days, args.macro_days, args.dry_run))


if __name__ == "__main__":
    main()
