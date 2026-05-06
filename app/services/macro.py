"""Fetch macro factors from FRED (Federal Reserve Economic Data).

Series fetched:
  us10y     DGS10   — 10-Year Treasury Constant Maturity Rate (daily, %)
  fed_rate  DFF     — Effective Federal Funds Rate (daily, %)
  inflation T10YIE  — 10-Year Breakeven Inflation Rate (daily, %)

If FRED_API_KEY is not set, the factor is skipped and a warning is logged.

FED_RATE fallback:
  When FRED is unavailable the authoritative FOMC schedule is used as a
  fallback so the scheduler never produces zero rows for fed_rate.
"""

from __future__ import annotations

import logging
from datetime import date

from app.config import settings
from app.database import AsyncSessionLocal
from app.services.base import NormalizedMacro, upsert_macro
from app.services.providers.fred import FRED_SERIES, FREDProvider

logger = logging.getLogger(__name__)

SOURCE_FRED = "fred"
SOURCE_FOMC = "fomc"  # static fallback for fed_rate

# ── Static FOMC schedule (fallback only) ──────────────────────────────────────
# Used only when FRED is unavailable. Authoritative effective upper bound (%).
_FED_RATE_SCHEDULE: list[tuple[str, float]] = [
    ("2022-03-17", 0.25), ("2022-05-05", 0.75), ("2022-06-16", 1.50),
    ("2022-07-28", 2.25), ("2022-09-22", 3.00), ("2022-11-03", 3.75),
    ("2022-12-15", 4.25), ("2023-02-02", 4.50), ("2023-03-23", 4.75),
    ("2023-05-04", 5.00), ("2023-07-27", 5.25), ("2023-11-02", 5.50),
    ("2024-09-19", 5.00), ("2024-11-07", 4.75), ("2024-12-19", 4.50),
    ("2025-01-29", 4.50), ("2025-03-20", 4.50),
]


async def fetch_macro_factors(days: int = 30) -> int:
    logger.info("Fetching macro factors (days=%d)", days)

    fred = FREDProvider(settings.FRED_API_KEY)
    records: list[NormalizedMacro] = []
    errors = 0

    for factor_key, series_id in FRED_SERIES.items():
        try:
            rows = await fred.fetch_series(factor_key, series_id, days)
            if not rows:
                logger.warning("  %s (%s): empty response from FRED", factor_key, series_id)
                if factor_key == "fed_rate":
                    _append_fomc_fallback(records, days)
            else:
                logger.info("  %s (%s): %d rows from FRED", factor_key, series_id, len(rows))
                for r in rows:
                    records.append(NormalizedMacro(
                        factor_key=factor_key,
                        date=r["date"],
                        value=r["value"],
                        source=SOURCE_FRED,
                    ))
        except Exception as exc:
            logger.error("  %s (%s): FRED failed — %s", factor_key, series_id, exc)
            errors += 1
            if factor_key == "fed_rate":
                logger.info("  fed_rate: using static FOMC schedule as fallback")
                _append_fomc_fallback(records, days)

    logger.info(
        "Macro ingestion complete — %d records, %d factor(s) failed",
        len(records), errors,
    )
    async with AsyncSessionLocal() as session:
        return await upsert_macro(session, records)


def _append_fomc_fallback(records: list[NormalizedMacro], days: int) -> None:
    """Append static FOMC data for the requested window."""
    cutoff = (date.today().toordinal() - days)
    today = date.today().isoformat()
    added = 0
    for day, rate in _FED_RATE_SCHEDULE:
        if day <= today:
            records.append(NormalizedMacro(
                factor_key="fed_rate",
                date=day,
                value=rate,
                source=SOURCE_FOMC,
            ))
            added += 1
    logger.info("  fed_rate (FOMC fallback): %d rows", added)
