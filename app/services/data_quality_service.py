"""
Data Quality and Source Reliability service.

For each tracked entity (asset_price, macro_factor, market_event), computes
three 0-1 scores:
  - freshness_score:    how recently was data last seen?
  - completeness_score: what fraction of expected data is present?
  - reliability_score:  are there duplicates or anomalous values?

Results are persisted to data_quality_checks.
The forecast confidence pipeline reads the latest check per asset to
adjust the data_quality component of confidence_breakdown.
"""

import logging
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.asset import Asset
from app.models.data_quality import DataQualityCheck
from app.models.macro_factor import MacroFactor
from app.models.market_event import MarketEvent
from app.models.price import Price

logger = logging.getLogger(__name__)

# ── freshness thresholds ──────────────────────────────────────────────────────

# List of (max_age_days, score) — first match wins.
_PRICE_FRESHNESS: list[tuple[float, float]] = [
    (1,  1.00),
    (2,  0.90),
    (3,  0.75),
    (7,  0.55),
    (14, 0.35),
]
_PRICE_FRESHNESS_STALE = 0.10

_MACRO_FRESHNESS: list[tuple[float, float]] = [
    (7,  1.00),
    (30, 0.80),
    (90, 0.60),
]
_MACRO_FRESHNESS_STALE = 0.30

_EVENT_FRESHNESS: list[tuple[float, float]] = [
    (1, 1.00),
    (3, 0.80),
    (7, 0.60),
]
_EVENT_FRESHNESS_STALE = 0.20

# Target distinct price dates in a 30-day window (conservative for all asset types).
_PRICE_COMPLETENESS_IDEAL = 20
# Target number of market events per 7-day window.
_EVENT_COMPLETENESS_IDEAL = 5

# Quality checks older than this are ignored when blending into forecast confidence.
_MAX_QUALITY_CHECK_AGE_HOURS = 24


def _freshness_score(
    age_days: float | None,
    thresholds: list[tuple[float, float]],
    stale: float,
) -> float:
    if age_days is None:
        return stale
    for max_age, score in thresholds:
        if age_days <= max_age:
            return score
    return stale


# ── asset price checks ────────────────────────────────────────────────────────

async def _check_asset_prices(session: AsyncSession, symbol: str) -> DataQualityCheck:
    now = datetime.now(tz=timezone.utc)
    issues: list[dict[str, Any]] = []

    # Freshness: age of latest price row.
    latest_date_row = await session.execute(
        select(Price.date)
        .where(Price.asset_symbol == symbol)
        .order_by(Price.date.desc())
        .limit(1)
    )
    latest_date = latest_date_row.scalar_one_or_none()

    if latest_date is None:
        freshness = _PRICE_FRESHNESS_STALE
        issues.append({"type": "no_price_data", "detail": f"No price data found for {symbol}"})
    else:
        age_days = (now.date() - latest_date).days
        freshness = _freshness_score(age_days, _PRICE_FRESHNESS, _PRICE_FRESHNESS_STALE)
        if age_days > 1:
            issues.append({
                "type": "stale_price",
                "detail": f"Latest price is {age_days} day(s) old (last seen: {latest_date})",
            })

    # Completeness: distinct date count in last 30 days.
    thirty_ago = now.date() - timedelta(days=30)
    day_count_row = await session.execute(
        select(func.count(func.distinct(Price.date)))
        .where(Price.asset_symbol == symbol, Price.date >= thirty_ago)
    )
    distinct_days: int = day_count_row.scalar_one() or 0
    completeness = min(1.0, distinct_days / _PRICE_COMPLETENESS_IDEAL)

    if distinct_days < _PRICE_COMPLETENESS_IDEAL:
        issues.append({
            "type": "missing_candles",
            "detail": (
                f"Only {distinct_days} of ~{_PRICE_COMPLETENESS_IDEAL} expected days"
                f" have price data in the last 30 days"
            ),
        })

    # Reliability: duplicate dates and invalid close prices.
    dup_row = await session.execute(
        text("""
            SELECT COUNT(*) FROM (
                SELECT date
                FROM prices
                WHERE asset_symbol = :sym
                GROUP BY date
                HAVING COUNT(*) > 1
            ) d
        """),
        {"sym": symbol},
    )
    dup_count: int = dup_row.scalar_one() or 0

    invalid_row = await session.execute(
        select(func.count(Price.id)).where(Price.asset_symbol == symbol, Price.close <= 0)
    )
    invalid_count: int = invalid_row.scalar_one() or 0

    reliability = 1.0
    if dup_count > 0:
        reliability -= min(0.30, 0.10 * dup_count)
        issues.append({
            "type": "duplicate_dates",
            "detail": f"{dup_count} date(s) have multiple price rows",
        })
    if invalid_count > 0:
        reliability -= 0.20
        issues.append({
            "type": "invalid_prices",
            "detail": f"{invalid_count} row(s) with zero or negative close price",
        })
    reliability = max(0.0, round(reliability, 4))

    return DataQualityCheck(
        entity_type="asset_price",
        entity_key=symbol,
        source="prices",
        freshness_score=Decimal(str(round(freshness, 4))),
        completeness_score=Decimal(str(round(completeness, 4))),
        reliability_score=Decimal(str(reliability)),
        issues=issues,
        checked_at=now,
    )


# ── macro factor checks ───────────────────────────────────────────────────────

async def _check_macro_factors(session: AsyncSession) -> DataQualityCheck:
    now = datetime.now(tz=timezone.utc)
    issues: list[dict[str, Any]] = []

    # Freshness: age of the most recent macro reading.
    latest_row = await session.execute(
        select(MacroFactor.date).order_by(MacroFactor.date.desc()).limit(1)
    )
    latest_date = latest_row.scalar_one_or_none()

    if latest_date is None:
        freshness = 0.10
        issues.append({"type": "no_macro_data", "detail": "No macro factor data found"})
    else:
        age_days = (now.date() - latest_date).days
        freshness = _freshness_score(age_days, _MACRO_FRESHNESS, _MACRO_FRESHNESS_STALE)
        if age_days > 7:
            issues.append({
                "type": "stale_macro",
                "detail": f"Latest macro factor reading is {age_days} day(s) old",
            })

    # Completeness: fraction of known factor keys with data in last 90 days.
    ninety_ago = now.date() - timedelta(days=90)
    active_row = await session.execute(
        select(func.count(func.distinct(MacroFactor.factor_key)))
        .where(MacroFactor.date >= ninety_ago)
    )
    active_count: int = active_row.scalar_one() or 0

    total_row = await session.execute(
        select(func.count(func.distinct(MacroFactor.factor_key)))
    )
    total_count: int = total_row.scalar_one() or 1
    completeness = min(1.0, active_count / max(total_count, 1))

    if active_count == 0:
        issues.append({
            "type": "no_active_factors",
            "detail": "No macro factors with data in the last 90 days",
        })
    elif completeness < 0.50:
        issues.append({
            "type": "low_factor_coverage",
            "detail": f"Only {active_count} of {total_count} factor keys have recent data",
        })

    # Reliability: duplicate (factor_key, date) entries.
    dup_row = await session.execute(
        text("""
            SELECT COUNT(*) FROM (
                SELECT factor_key, date
                FROM macro_factors
                GROUP BY factor_key, date
                HAVING COUNT(*) > 1
            ) d
        """)
    )
    dup_count: int = dup_row.scalar_one() or 0
    reliability = max(0.0, round(1.0 - min(0.30, 0.05 * dup_count), 4))
    if dup_count > 0:
        issues.append({
            "type": "duplicate_factor_readings",
            "detail": f"{dup_count} (factor_key, date) pair(s) have multiple rows",
        })

    return DataQualityCheck(
        entity_type="macro_factor",
        entity_key="all",
        source="macro_factors",
        freshness_score=Decimal(str(round(freshness, 4))),
        completeness_score=Decimal(str(round(completeness, 4))),
        reliability_score=Decimal(str(reliability)),
        issues=issues,
        checked_at=now,
    )


# ── market event checks ───────────────────────────────────────────────────────

async def _check_market_events(session: AsyncSession) -> DataQualityCheck:
    now = datetime.now(tz=timezone.utc)
    issues: list[dict[str, Any]] = []

    # Freshness: age of the latest event.
    latest_row = await session.execute(
        select(MarketEvent.occurred_at).order_by(MarketEvent.occurred_at.desc()).limit(1)
    )
    latest_at = latest_row.scalar_one_or_none()

    if latest_at is None:
        freshness = 0.20
        issues.append({"type": "no_events", "detail": "No market events found"})
    else:
        age_days = (now - latest_at).total_seconds() / 86400
        freshness = _freshness_score(age_days, _EVENT_FRESHNESS, _EVENT_FRESHNESS_STALE)
        if age_days > 3:
            issues.append({
                "type": "stale_events",
                "detail": f"Latest market event is {age_days:.1f} day(s) old",
            })

    # Completeness: event count in last 7 days vs. target.
    seven_ago = now - timedelta(days=7)
    count_row = await session.execute(
        select(func.count(MarketEvent.id)).where(MarketEvent.occurred_at >= seven_ago)
    )
    recent_count: int = count_row.scalar_one() or 0
    completeness = min(1.0, recent_count / _EVENT_COMPLETENESS_IDEAL)

    if recent_count == 0:
        issues.append({"type": "no_recent_events", "detail": "No market events in the last 7 days"})
    elif recent_count < 3:
        issues.append({
            "type": "low_event_coverage",
            "detail": f"Only {recent_count} event(s) in the last 7 days (target: {_EVENT_COMPLETENESS_IDEAL}+)",
        })

    # Reliability: fraction of events with a meaningful impact score (> 0).
    total_row = await session.execute(select(func.count(MarketEvent.id)))
    total_events: int = total_row.scalar_one() or 0

    if total_events > 0:
        zero_row = await session.execute(
            select(func.count(MarketEvent.id)).where(MarketEvent.impact_score == 0)
        )
        zero_count: int = zero_row.scalar_one() or 0
        reliability = round(max(0.50, 1.0 - (zero_count / total_events) * 0.50), 4)
    else:
        reliability = 0.50

    return DataQualityCheck(
        entity_type="market_event",
        entity_key="all",
        source="market_events",
        freshness_score=Decimal(str(round(freshness, 4))),
        completeness_score=Decimal(str(round(completeness, 4))),
        reliability_score=Decimal(str(reliability)),
        issues=issues,
        checked_at=now,
    )


# ── public API ────────────────────────────────────────────────────────────────

async def run_data_quality_checks(session: AsyncSession) -> dict[str, Any]:
    """Run all quality checks, persist results, and return a summary."""
    assets_result = await session.execute(select(Asset.symbol).order_by(Asset.symbol))
    symbols = [row[0] for row in assets_result]

    asset_checks: list[DataQualityCheck] = []
    for symbol in symbols:
        check = await _check_asset_prices(session, symbol)
        session.add(check)
        asset_checks.append(check)

    macro_check = await _check_macro_factors(session)
    session.add(macro_check)

    event_check = await _check_market_events(session)
    session.add(event_check)

    await session.commit()

    warnings: list[str] = []
    for chk in asset_checks:
        for issue in chk.issues:
            warnings.append(f"[{chk.entity_key}] {issue['detail']}")
    for issue in macro_check.issues:
        warnings.append(f"[macro] {issue['detail']}")
    for issue in event_check.issues:
        warnings.append(f"[events] {issue['detail']}")

    total = len(asset_checks) + 2
    logger.info(
        "[data_quality] %d checks complete (%d asset, 1 macro, 1 event)  warnings=%d",
        total, len(asset_checks), len(warnings),
    )

    return {
        "checked": total,
        "asset_price_checks": len(asset_checks),
        "macro_factor_checks": 1,
        "market_event_checks": 1,
        "warnings": warnings,
    }


async def get_latest_quality_check(
    session: AsyncSession,
    entity_key: str,
    entity_type: str = "asset_price",
) -> DataQualityCheck | None:
    """Return the most recent quality check for a given entity."""
    result = await session.execute(
        select(DataQualityCheck)
        .where(
            DataQualityCheck.entity_key == entity_key,
            DataQualityCheck.entity_type == entity_type,
        )
        .order_by(DataQualityCheck.checked_at.desc())
        .limit(1)
    )
    return result.scalar_one_or_none()


async def get_composite_quality_score(
    session: AsyncSession,
    entity_key: str,
) -> float | None:
    """
    Return a single 0-1 composite quality score for an asset.

    Used by the forecast confidence pipeline to adjust the data_quality component.
    Returns None if no check exists or the latest check is older than 24 hours.

    Composite weighting: freshness 40%, completeness 40%, reliability 20%.
    """
    check = await get_latest_quality_check(session, entity_key)
    if check is None:
        return None
    age_hours = (datetime.now(tz=timezone.utc) - check.checked_at).total_seconds() / 3600
    if age_hours > _MAX_QUALITY_CHECK_AGE_HOURS:
        return None
    return round(
        0.40 * float(check.freshness_score)
        + 0.40 * float(check.completeness_score)
        + 0.20 * float(check.reliability_score),
        4,
    )
