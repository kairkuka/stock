"""
Auto Insight Engine.

Generates actionable, natural-language insights when meaningful changes occur
in forecasts, market regimes, or signal quality.

Five trigger types
------------------
forecast_shift   — probability change ≥ 0.15 or direction change
confidence_drop  — latest forecast confidence < 0.40
signal_conflict  — momentum and structural factors point in opposite directions
                   (detected via confidence_breakdown.signal_alignment < 0.45)
regime_shift     — market regime key changed between the two latest regimes
high_risk        — bearish forecast (≥ 0.55 probability) with confidence < 0.45

Deduplication
-------------
Every insight stores a dedup_key in its metadata JSONB.  Before insertion we
check for the same key within DEDUP_WINDOW_HOURS.  This prevents insight storms
from repeated scheduler calls.

Public API
----------
generate_insights(session, asset_symbol, horizon_days) → int
    Generate all applicable insights. Returns the number of new insights created.

list_insights(session, *, asset_symbol, severity, insight_type, limit) → list[Insight]
    CRUD helper for the route layer.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.forecast import Forecast
from app.models.insight import Insight
from app.models.market_regime import MarketRegime

logger = logging.getLogger(__name__)

# ── thresholds ────────────────────────────────────────────────────────────────

_PROB_SHIFT_THRESHOLD      = 0.15   # |new - old| probability
_LOW_CONFIDENCE_THRESHOLD  = 0.40   # absolute confidence ceiling for confidence_drop
_HIGH_RISK_CONF_CEILING    = 0.45   # confidence ceiling for high_risk
_HIGH_RISK_BEARISH_PROB    = 0.55   # minimum bearish probability for high_risk
_SIGNAL_CONFLICT_THRESHOLD = 0.45   # signal_alignment below this → conflict
DEDUP_WINDOW_HOURS         = 6

_REGIME_SEVERITY: dict[str, str] = {
    "crisis":       "high",
    "risk_off":     "high",
    "recessionary": "high",
    "inflationary": "medium",
    "risk_on":      "medium",
    "neutral":      "low",
}

_REGIME_IMPACT: dict[str, str] = {
    "risk_on":      "Risk assets and growth equities are favoured.",
    "risk_off":     "Defensive assets outperform; risk assets face headwinds.",
    "inflationary": "Real assets and commodity-linked instruments are supported.",
    "recessionary": "Defensive positioning is preferred; cyclicals face pressure.",
    "crisis":       "All risk assets carry heightened downside uncertainty.",
    "neutral":      "No dominant trend — factor weights remain at baseline.",
}


# ── deduplication ─────────────────────────────────────────────────────────────

async def _is_duplicate(session: AsyncSession, dedup_key: str) -> bool:
    cutoff = datetime.now(tz=timezone.utc) - timedelta(hours=DEDUP_WINDOW_HOURS)
    result = await session.execute(
        select(Insight.id)
        .where(
            Insight.insight_metadata["dedup_key"].as_string() == dedup_key,
            Insight.created_at > cutoff,
        )
        .limit(1)
    )
    return result.scalar_one_or_none() is not None


async def _create_insight(
    session: AsyncSession,
    *,
    asset_symbol: str | None,
    insight_type: str,
    severity: str,
    title: str,
    message: str,
    meta: dict[str, Any],
    dedup_key: str,
) -> bool:
    if await _is_duplicate(session, dedup_key):
        logger.debug("[insights] skipped duplicate  key=%s", dedup_key)
        return False
    row = Insight(
        asset_symbol=asset_symbol,
        insight_type=insight_type,
        severity=severity,
        title=title,
        message=message,
        insight_metadata={**meta, "dedup_key": dedup_key},
    )
    session.add(row)
    await session.flush()
    logger.info(
        "[insights] created  type=%s  sev=%s  asset=%s  key=%s",
        insight_type, severity, asset_symbol, dedup_key,
    )
    return True


# ── forecast-based insights ───────────────────────────────────────────────────

def _direction_word(direction: str) -> str:
    return {"up": "bullish", "down": "bearish", "neutral": "neutral"}.get(direction, direction)


async def _forecast_insights(
    session: AsyncSession,
    asset_symbol: str,
    horizon_days: int,
) -> int:
    result = await session.execute(
        select(Forecast)
        .where(
            Forecast.asset_symbol == asset_symbol,
            Forecast.horizon_days == horizon_days,
        )
        .order_by(Forecast.generated_at.desc())
        .limit(2)
    )
    rows = list(result.scalars().all())
    new_fc = rows[0] if rows else None
    old_fc = rows[1] if len(rows) > 1 else None

    sym = asset_symbol
    h   = horizon_days
    created = 0

    if not new_fc:
        return 0

    new_prob = float(new_fc.probability)
    new_conf = float(new_fc.confidence)
    new_dir  = new_fc.direction

    # ── 1. forecast_shift ─────────────────────────────────────────────────────
    if old_fc:
        old_prob = float(old_fc.probability)
        old_conf = float(old_fc.confidence)
        old_dir  = old_fc.direction

        direction_changed = new_dir != old_dir
        prob_delta = abs(new_prob - old_prob)

        if direction_changed:
            severity = "high" if new_dir == "down" else "medium"
            old_pct = int(old_prob * 100)
            new_pct = int(new_prob * 100)
            if await _create_insight(
                session,
                asset_symbol=sym,
                insight_type="forecast_shift",
                severity=severity,
                title=f"{sym} {h}d forecast direction changed",
                message=(
                    f"{sym} {h}-day outlook shifted from {_direction_word(old_dir)} "
                    f"({old_pct}%) to {_direction_word(new_dir)} ({new_pct}%)."
                ),
                meta={
                    "horizon_days":   h,
                    "old_direction":  old_dir,
                    "new_direction":  new_dir,
                    "old_probability": old_prob,
                    "new_probability": new_prob,
                },
                dedup_key=f"forecast_shift_{sym}_{h}_{old_dir}_{new_dir}",
            ):
                created += 1

        elif prob_delta >= _PROB_SHIFT_THRESHOLD:
            severity = "high" if prob_delta >= 0.25 else "medium"
            old_pct = int(old_prob * 100)
            new_pct = int(new_prob * 100)
            direction_label = _direction_word(new_dir)
            weakened = new_prob < old_prob if new_dir == "up" else new_prob > old_prob
            verb = "weakened" if weakened else "strengthened"
            bucket = round(new_prob * 10) / 10
            if await _create_insight(
                session,
                asset_symbol=sym,
                insight_type="forecast_shift",
                severity=severity,
                title=f"{sym} {h}d {direction_label} probability {verb}",
                message=(
                    f"{sym} {h}-day {direction_label} probability shifted "
                    f"from {old_pct}% to {new_pct}%."
                ),
                meta={
                    "horizon_days":    h,
                    "direction":       new_dir,
                    "old_probability": old_prob,
                    "new_probability": new_prob,
                    "prob_delta":      round(prob_delta, 4),
                },
                dedup_key=f"forecast_shift_{sym}_{h}_{new_dir}_{bucket}",
            ):
                created += 1

    # ── 2. confidence_drop ────────────────────────────────────────────────────
    if new_conf < _LOW_CONFIDENCE_THRESHOLD:
        conf_pct = int(new_conf * 100)
        bucket = round(new_conf * 10) / 10
        # Provide detail from breakdown if available
        detail = ""
        if new_fc.confidence_breakdown:
            bd = new_fc.confidence_breakdown
            weak_keys = sorted(
                (k for k in bd if bd[k] < 0.50),
                key=lambda k: bd[k],
            )[:2]
            if weak_keys:
                labels = [k.replace("_", " ") for k in weak_keys]
                detail = f" Weak components: {', '.join(labels)}."
        if await _create_insight(
            session,
            asset_symbol=sym,
            insight_type="confidence_drop",
            severity="high",
            title=f"{sym} {h}d forecast confidence critically low",
            message=(
                f"{sym} {h}-day forecast confidence is {conf_pct}% — "
                f"below the reliable threshold.{detail}"
            ),
            meta={
                "horizon_days": h,
                "confidence":   new_conf,
                "breakdown":    new_fc.confidence_breakdown,
            },
            dedup_key=f"confidence_drop_{sym}_{h}_{bucket}",
        ):
            created += 1

    # ── 3. signal_conflict ────────────────────────────────────────────────────
    bd = new_fc.confidence_breakdown or {}
    signal_alignment = bd.get("signal_alignment")
    if signal_alignment is not None and signal_alignment < _SIGNAL_CONFLICT_THRESHOLD:
        align_pct = int(signal_alignment * 100)
        bucket = round(signal_alignment * 10) / 10
        if await _create_insight(
            session,
            asset_symbol=sym,
            insight_type="signal_conflict",
            severity="medium",
            title=f"{sym} forecast signals diverging",
            message=(
                f"{sym} {h}-day forecast shows diverging signals — "
                f"momentum and structural factors are not aligned "
                f"(alignment score: {align_pct}%). "
                f"Forecast uncertainty is elevated."
            ),
            meta={
                "horizon_days":    h,
                "signal_alignment": signal_alignment,
                "direction":        new_dir,
                "confidence":       new_conf,
            },
            dedup_key=f"signal_conflict_{sym}_{h}_{bucket}",
        ):
            created += 1

    # ── 4. high_risk ──────────────────────────────────────────────────────────
    if (
        new_dir == "down"
        and new_prob >= _HIGH_RISK_BEARISH_PROB
        and new_conf < _HIGH_RISK_CONF_CEILING
    ):
        prob_pct = int(new_prob * 100)
        conf_pct = int(new_conf * 100)
        bucket = round(new_conf * 10) / 10
        if await _create_insight(
            session,
            asset_symbol=sym,
            insight_type="high_risk",
            severity="high",
            title=f"{sym} {h}d high-risk bearish state",
            message=(
                f"{sym} is in a high-risk bearish state — "
                f"{prob_pct}% bearish probability with only {conf_pct}% confidence. "
                f"Elevated downside uncertainty."
            ),
            meta={
                "horizon_days": h,
                "direction":    new_dir,
                "probability":  new_prob,
                "confidence":   new_conf,
            },
            dedup_key=f"high_risk_{sym}_{h}_{bucket}",
        ):
            created += 1

    return created


# ── regime-based insights ─────────────────────────────────────────────────────

async def _regime_insights(session: AsyncSession) -> int:
    result = await session.execute(
        select(MarketRegime)
        .order_by(MarketRegime.detected_at.desc())
        .limit(2)
    )
    rows = list(result.scalars().all())
    if len(rows) < 2:
        return 0

    new_r, old_r = rows[0], rows[1]
    if new_r.regime_key == old_r.regime_key:
        return 0

    severity = _REGIME_SEVERITY.get(new_r.regime_key, "medium")
    impact   = _REGIME_IMPACT.get(new_r.regime_key, "")
    new_pct  = int(float(new_r.confidence) * 100)

    created = 0
    if await _create_insight(
        session,
        asset_symbol=None,
        insight_type="regime_shift",
        severity=severity,
        title=f"Market regime shifted to {new_r.label}",
        message=(
            f"Market entered the {new_r.label} regime "
            f"(from {old_r.label}, confidence: {new_pct}%). "
            f"{impact}"
        ),
        meta={
            "old_regime_key": old_r.regime_key,
            "new_regime_key": new_r.regime_key,
            "old_label":      old_r.label,
            "new_label":      new_r.label,
            "confidence":     float(new_r.confidence),
        },
        dedup_key=f"regime_shift_{old_r.regime_key}_{new_r.regime_key}",
    ):
        created += 1

    return created


# ── public entry point ────────────────────────────────────────────────────────

async def generate_insights(
    session: AsyncSession,
    asset_symbol: str | None = None,
    horizon_days: int = 7,
) -> int:
    """
    Generate insights for the given asset (forecast-based triggers) and/or
    the latest market regime (regime shift trigger).

    Returns the number of new insights created.
    """
    created = 0

    if asset_symbol:
        created += await _forecast_insights(session, asset_symbol, horizon_days)

    created += await _regime_insights(session)

    if created:
        await session.commit()

    return created


# ── CRUD helpers ──────────────────────────────────────────────────────────────

async def list_insights(
    session: AsyncSession,
    *,
    asset_symbol: str | None = None,
    severity: str | None = None,
    insight_type: str | None = None,
    limit: int = 50,
) -> list[Insight]:
    stmt = (
        select(Insight)
        .order_by(Insight.created_at.desc())
        .limit(limit)
    )
    if asset_symbol:
        stmt = stmt.where(Insight.asset_symbol == asset_symbol.upper())
    if severity:
        stmt = stmt.where(Insight.severity == severity)
    if insight_type:
        stmt = stmt.where(Insight.insight_type == insight_type)
    result = await session.execute(stmt)
    return list(result.scalars().all())
