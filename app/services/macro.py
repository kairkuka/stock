"""Fetch macro factors from FRED. Static FOMC schedule is the fed_rate fallback.

FRED series:
  us10y     DGS10   — 10-Year Treasury Constant Maturity Rate (daily, %)
  fed_rate  DFF     — Effective Federal Funds Rate (daily, %)
  inflation T10YIE  — 10-Year Breakeven Inflation Rate (daily, %)
"""
from __future__ import annotations

import logging
import time
from datetime import date

from app.config import settings
from app.database import AsyncSessionLocal
from app.services.base import NormalizedMacro, upsert_macro
from app.services.providers.metrics import get_stats
from app.services.providers.rate_limiter import get_limiter
from app.services.providers.symbols import MACRO_SYMBOLS
from app.services.providers.fred import FREDProvider
from app.services.providers.validation import (
    IngestionResult,
    compute_confidence,
    validate_macro,
)

logger = logging.getLogger(__name__)

SOURCE_FRED = "fred"
SOURCE_FOMC = "fomc"

# ── Static FOMC fed_rate fallback ─────────────────────────────────────────────
_FED_RATE_SCHEDULE: list[tuple[str, float]] = [
    ("2022-03-17", 0.25), ("2022-05-05", 0.75), ("2022-06-16", 1.50),
    ("2022-07-28", 2.25), ("2022-09-22", 3.00), ("2022-11-03", 3.75),
    ("2022-12-15", 4.25), ("2023-02-02", 4.50), ("2023-03-23", 4.75),
    ("2023-05-04", 5.00), ("2023-07-27", 5.25), ("2023-11-02", 5.50),
    ("2024-09-19", 5.00), ("2024-11-07", 4.75), ("2024-12-19", 4.50),
    ("2025-01-29", 4.50), ("2025-03-20", 4.50),
]


async def fetch_macro_factors(days: int = 30, dry_run: bool = False) -> int:
    tag = " [DRY-RUN]" if dry_run else ""
    logger.info("Fetching macro factors (days=%d)%s", days, tag)

    fred = FREDProvider(settings.FRED_API_KEY)
    result = IngestionResult(service="macro")
    records: list[NormalizedMacro] = []

    for factor_key, series_map in MACRO_SYMBOLS.items():
        series_id = series_map["fred"]
        result.attempted.append(factor_key)

        # Rate-limited, metrics-tracked FRED fetch
        await get_limiter(SOURCE_FRED).acquire()
        t0 = time.monotonic()
        raw_rows = None
        try:
            raw_rows = await fred.fetch_series(factor_key, series_id, days)
            latency_ms = (time.monotonic() - t0) * 1000
            stats = get_stats(SOURCE_FRED)
            if raw_rows:
                stats.record_success(latency_ms)
            else:
                stats.record_empty(latency_ms)
        except Exception as exc:
            latency_ms = (time.monotonic() - t0) * 1000
            get_stats(SOURCE_FRED).record_error(str(exc), latency_ms)
            logger.error("  %s (%s): FRED failed — %s", factor_key, series_id, exc)

        # FRED empty or failed → fed_rate falls back to static schedule
        if not raw_rows:
            if factor_key == "fed_rate":
                logger.info("  fed_rate: using static FOMC schedule as fallback")
                raw_rows = _fomc_rows(days)
                source = SOURCE_FOMC
            else:
                if raw_rows is not None:  # empty (not exception)
                    logger.warning("  %s (%s): empty response from FRED — skipping", factor_key, series_id)
                result.record_failure(factor_key)
                continue
        else:
            source = SOURCE_FRED

        clean = validate_macro(raw_rows, factor_key)
        if not clean:
            logger.error("  %s: all rows dropped by validation — skipping", factor_key)
            result.record_failure(factor_key)
            continue

        conf = compute_confidence(source, len(raw_rows), len(clean))
        result.record_success(factor_key, source, conf, len(clean))

        for r in clean:
            records.append(NormalizedMacro(
                factor_key=factor_key,
                date=r["date"],
                value=r["value"],
                source=source,
            ))

    result.log_summary(logger)

    if dry_run:
        logger.info("[DRY-RUN] would upsert %d macro records (not written)", len(records))
        return len(records)

    async with AsyncSessionLocal() as session:
        return await upsert_macro(session, records)


def _fomc_rows(days: int) -> list[dict]:
    """Return FOMC schedule rows within the requested window as MacroRow-compatible dicts."""
    today = date.today().isoformat()
    return [
        {"date": day, "value": rate}
        for day, rate in _FED_RATE_SCHEDULE
        if day <= today
    ]
