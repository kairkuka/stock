"""
Smart alert detection service.

Three detectors:
  detect_forecast_alerts(session, asset_symbol, horizon_days)
      Compare latest two forecasts for the same asset + horizon.
      Fires on: direction change, probability shift >= 0.10,
                confidence drop >= 0.15, high-risk state.

  detect_regime_alerts(session)
      Compare latest two market_regimes rows.
      Fires on: regime_key change.

  detect_factor_alerts(session)
      Compare latest two macro_factor values per factor_key.
      Fires on: value change exceeding per-factor thresholds.

Deduplication
-------------
Every alert carries a `dedup_key` in its metadata JSONB.  Before inserting,
we check whether a row with the same dedup_key exists within the past 24 h.
If one does, the alert is silently skipped.  This prevents alert storms when
the scheduler generates forecasts repeatedly.

All detector functions return the number of alerts created (0 = nothing new).
"""

import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.alert import Alert
from app.models.forecast import Forecast
from app.models.market_regime import MarketRegime

logger = logging.getLogger(__name__)

# ── threshold constants ───────────────────────────────────────────────────────
_PROB_CHANGE_THRESHOLD  = 0.10   # |new - old| probability
_CONF_DROP_THRESHOLD    = 0.15   # old - new confidence
_HIGH_RISK_CONF_CEILING = 0.40   # confidence below this is "high risk"
_HIGH_RISK_MIN_PROB     = 0.55   # bearish probability above this is "high risk"

# Factor spike thresholds: (absolute_change, relative_change)
# The check passes if EITHER bound is exceeded.
# None means "don't check this bound".
_FACTOR_THRESHOLDS: dict[str, tuple[float | None, float | None]] = {
    # rate factors — absolute change in percentage points
    "fed_rate":   (0.25, None),
    "us10y":      (0.30, None),
    "ecb_rate":   (0.25, None),
    "nbrk_rate":  (0.50, None),
    "real_yields":(0.30, None),
    "inflation_expectations": (0.30, None),
    # inflation — absolute change in percentage points
    "inflation":  (0.50, None),
    "us_inflation":(0.50, None),
    "kz_inflation":(1.00, None),
    # commodity / price — relative change
    "brent":         (None, 0.05),
    "global_demand": (None, 0.10),
    # default for anything not listed
    "_default":      (None, 0.10),
}

# Factors whose spikes are high-severity (everything else is medium)
_HIGH_SEVERITY_FACTORS = frozenset({"fed_rate", "us10y", "ecb_rate", "inflation", "us_inflation"})

# Regime severity map
_REGIME_SEVERITY = {
    "crisis":       "critical",
    "risk_off":     "high",
    "recessionary": "high",
    "inflationary": "medium",
    "risk_on":      "medium",
    "neutral":      "low",
}


# ── deduplication ─────────────────────────────────────────────────────────────

async def _is_duplicate(session: AsyncSession, dedup_key: str) -> bool:
    """Return True if an alert with this dedup_key was created in the past 24 h."""
    cutoff = datetime.now(tz=timezone.utc) - timedelta(hours=24)
    result = await session.execute(
        select(Alert.id)
        .where(
            Alert.alert_metadata["dedup_key"].as_string() == dedup_key,
            Alert.triggered_at > cutoff,
        )
        .limit(1)
    )
    return result.scalar_one_or_none() is not None


async def _create_alert(
    session: AsyncSession,
    *,
    asset_symbol: str | None,
    alert_type: str,
    severity: str,
    title: str,
    message: str,
    meta: dict[str, Any],
    dedup_key: str,
) -> bool:
    """
    Create an alert if no duplicate exists within 24 h.
    Returns True if the alert was created, False if deduplicated.
    """
    if await _is_duplicate(session, dedup_key):
        logger.debug("[alerts] skipped duplicate  key=%s", dedup_key)
        return False

    row = Alert(
        asset_symbol=asset_symbol,
        alert_type=alert_type,
        severity=severity,
        title=title,
        message=message,
        alert_metadata={**meta, "dedup_key": dedup_key},
    )
    session.add(row)
    await session.flush()   # assign id without committing — caller commits
    logger.info("[alerts] created  type=%s  sev=%s  asset=%s  key=%s", alert_type, severity, asset_symbol, dedup_key)
    return True


# ── severity helpers ──────────────────────────────────────────────────────────

def _prob_change_severity(delta: float) -> str:
    return "high" if delta >= 0.20 else "medium"


def _conf_drop_severity(drop: float) -> str:
    return "high" if drop >= 0.25 else "medium"


def _direction_change_severity(old_dir: str, new_dir: str, regime_key: str | None) -> str:
    if regime_key == "crisis":
        return "critical"
    if new_dir == "down" or (old_dir == "up" and new_dir != "up"):
        return "high"
    return "medium"


# ── forecast alerts ───────────────────────────────────────────────────────────

async def detect_forecast_alerts(
    session: AsyncSession,
    asset_symbol: str,
    horizon_days: int,
) -> int:
    """
    Compare the two most recent forecasts for asset + horizon and fire alerts
    for meaningful changes.  Returns the number of new alerts created.
    """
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
    if len(rows) < 2:
        return 0   # need a previous forecast to compare against

    new_fc, old_fc = rows[0], rows[1]
    sym = asset_symbol
    h = horizon_days
    regime_key = new_fc.market_regime_key

    created = 0

    # ── direction change ─────────────────────────────────────────────────────
    if new_fc.direction != old_fc.direction:
        sev = _direction_change_severity(old_fc.direction, new_fc.direction, regime_key)
        if await _create_alert(
            session,
            asset_symbol=sym,
            alert_type="forecast_direction_change",
            severity=sev,
            title=f"{sym} {h}d forecast direction changed",
            message=(
                f"{sym} {h}-day forecast changed from "
                f"{old_fc.direction} to {new_fc.direction}."
            ),
            meta={
                "horizon_days":  h,
                "old_direction": old_fc.direction,
                "new_direction": new_fc.direction,
                "old_probability": float(old_fc.probability),
                "new_probability": float(new_fc.probability),
            },
            dedup_key=f"dir_change_{sym}_{h}_{old_fc.direction}_{new_fc.direction}",
        ):
            created += 1

    # ── probability change ───────────────────────────────────────────────────
    prob_delta = abs(float(new_fc.probability) - float(old_fc.probability))
    if prob_delta >= _PROB_CHANGE_THRESHOLD:
        old_pct = int(float(old_fc.probability) * 100)
        new_pct = int(float(new_fc.probability) * 100)
        direction_word = "bullish" if new_fc.direction == "up" else (
            "bearish" if new_fc.direction == "down" else "neutral"
        )
        # Bucket dedup_key to the nearest 5% so very small additional changes don't re-fire
        bucket = round(float(new_fc.probability) * 20) / 20
        if await _create_alert(
            session,
            asset_symbol=sym,
            alert_type="forecast_probability_change",
            severity=_prob_change_severity(prob_delta),
            title=f"{sym} {h}d forecast probability shifted",
            message=(
                f"{sym} {h}-day {direction_word} probability changed "
                f"from {old_pct}% to {new_pct}%."
            ),
            meta={
                "horizon_days":    h,
                "old_probability": float(old_fc.probability),
                "new_probability": float(new_fc.probability),
                "probability_delta": round(prob_delta, 4),
                "direction":       new_fc.direction,
            },
            dedup_key=f"prob_change_{sym}_{h}_{new_fc.direction}_{bucket}",
        ):
            created += 1

    # ── confidence drop ──────────────────────────────────────────────────────
    conf_drop = float(old_fc.confidence) - float(new_fc.confidence)
    if conf_drop >= _CONF_DROP_THRESHOLD:
        old_pct = int(float(old_fc.confidence) * 100)
        new_pct = int(float(new_fc.confidence) * 100)
        bucket = round(float(new_fc.confidence) * 20) / 20
        if await _create_alert(
            session,
            asset_symbol=sym,
            alert_type="confidence_drop",
            severity=_conf_drop_severity(conf_drop),
            title=f"{sym} {h}d forecast confidence dropped",
            message=(
                f"{sym} {h}-day forecast confidence dropped "
                f"from {old_pct}% to {new_pct}%."
            ),
            meta={
                "horizon_days":   h,
                "old_confidence": float(old_fc.confidence),
                "new_confidence": float(new_fc.confidence),
                "confidence_drop": round(conf_drop, 4),
            },
            dedup_key=f"conf_drop_{sym}_{h}_{bucket}",
        ):
            created += 1

    # ── high-risk state ──────────────────────────────────────────────────────
    # Bearish forecast with low confidence signals an especially uncertain outlook
    bearish_prob = float(new_fc.probability) if new_fc.direction == "down" else (
        1.0 - float(new_fc.probability)
    )
    if (
        new_fc.direction == "down"
        and float(new_fc.confidence) < _HIGH_RISK_CONF_CEILING
        and bearish_prob >= _HIGH_RISK_MIN_PROB
    ):
        conf_pct = int(float(new_fc.confidence) * 100)
        prob_pct = int(float(new_fc.probability) * 100)
        bucket = round(float(new_fc.confidence) * 10) / 10
        if await _create_alert(
            session,
            asset_symbol=sym,
            alert_type="high_risk",
            severity="high",
            title=f"{sym} {h}d high-risk bearish outlook",
            message=(
                f"{sym} {h}-day forecast is bearish ({prob_pct}% probability) "
                f"with low confidence ({conf_pct}%). Elevated downside risk."
            ),
            meta={
                "horizon_days": h,
                "probability":  float(new_fc.probability),
                "confidence":   float(new_fc.confidence),
                "direction":    new_fc.direction,
            },
            dedup_key=f"high_risk_{sym}_{h}_{bucket}",
        ):
            created += 1

    if created:
        await session.commit()

    return created


# ── regime alerts ─────────────────────────────────────────────────────────────

async def detect_regime_alerts(session: AsyncSession) -> int:
    """
    Compare the two most recent market regimes.
    Fires an alert when the regime_key changes.
    Returns the number of new alerts created.
    """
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

    sev = _REGIME_SEVERITY.get(new_r.regime_key, "medium")
    old_label = old_r.label
    new_label = new_r.label

    created = 0
    if await _create_alert(
        session,
        asset_symbol=None,
        alert_type="market_regime_change",
        severity=sev,
        title=f"Market regime changed to {new_label}",
        message=f"Market regime changed from {old_label} to {new_label}.",
        meta={
            "old_regime_key": old_r.regime_key,
            "new_regime_key": new_r.regime_key,
            "old_confidence": float(old_r.confidence),
            "new_confidence": float(new_r.confidence),
        },
        dedup_key=f"regime_change_{old_r.regime_key}_{new_r.regime_key}",
    ):
        created += 1

    if created:
        await session.commit()

    return created


# ── factor alerts ─────────────────────────────────────────────────────────────

async def detect_factor_alerts(session: AsyncSession) -> int:
    """
    For every factor_key in macro_factors, compare the two most recent values.
    Fires an alert when the change exceeds the configured threshold.
    Returns the number of new alerts created.
    """
    stmt = text("""
        SELECT factor_key, value, date
        FROM (
            SELECT *,
                   ROW_NUMBER() OVER (PARTITION BY factor_key ORDER BY date DESC) AS rn
            FROM macro_factors
        ) t
        WHERE rn <= 2
        ORDER BY factor_key, date DESC
    """)
    result = await session.execute(stmt)
    rows = result.mappings().all()

    # Group into {factor_key: [latest_row, prev_row]}
    by_key: dict[str, list[Any]] = {}
    for row in rows:
        by_key.setdefault(row["factor_key"], []).append(row)

    created = 0
    for factor_key, values in by_key.items():
        if len(values) < 2:
            continue
        new_val = float(values[0]["value"])
        old_val = float(values[1]["value"])
        if old_val == 0:
            continue

        abs_change = abs(new_val - old_val)
        rel_change = abs_change / abs(old_val)

        abs_thresh, rel_thresh = _FACTOR_THRESHOLDS.get(
            factor_key, _FACTOR_THRESHOLDS["_default"]
        )

        triggered = (
            (abs_thresh is not None and abs_change >= abs_thresh)
            or (rel_thresh is not None and rel_change >= rel_thresh)
        )
        if not triggered:
            continue

        direction = "up" if new_val > old_val else "down"
        sev = "high" if factor_key in _HIGH_SEVERITY_FACTORS else "medium"
        factor_label = factor_key.replace("_", " ").title()
        change_desc = (
            f"{abs_change:+.4f} ({rel_change * 100:+.1f}%)"
            if abs_thresh is not None
            else f"{rel_change * 100:+.1f}%"
        )

        bucket = round(new_val * 4) / 4  # quarter-unit dedup bucket
        if await _create_alert(
            session,
            asset_symbol=None,
            alert_type="factor_spike",
            severity=sev,
            title=f"{factor_label} moved significantly ({direction})",
            message=(
                f"{factor_label} changed from {old_val:.4f} to {new_val:.4f} "
                f"({change_desc})."
            ),
            meta={
                "factor_key":  factor_key,
                "old_value":   old_val,
                "new_value":   new_val,
                "abs_change":  round(abs_change, 6),
                "rel_change":  round(rel_change, 6),
                "direction":   direction,
            },
            dedup_key=f"factor_spike_{factor_key}_{direction}_{bucket}",
        ):
            created += 1

    if created:
        await session.commit()

    return created


# ── CRUD helpers for the route layer ─────────────────────────────────────────

async def list_alerts(
    session: AsyncSession,
    *,
    unread_only: bool = False,
    severity: str | None = None,
    asset_symbol: str | None = None,
    limit: int = 50,
) -> list[Alert]:
    stmt = select(Alert).order_by(Alert.triggered_at.desc()).limit(limit)
    if unread_only:
        stmt = stmt.where(Alert.is_read.is_(False))
    if severity:
        stmt = stmt.where(Alert.severity == severity)
    if asset_symbol:
        stmt = stmt.where(Alert.asset_symbol == asset_symbol.upper())
    result = await session.execute(stmt)
    return list(result.scalars().all())


async def get_alert(session: AsyncSession, alert_id) -> Alert | None:
    result = await session.execute(select(Alert).where(Alert.id == alert_id))
    return result.scalar_one_or_none()


async def mark_read(session: AsyncSession, alert_id) -> Alert | None:
    row = await get_alert(session, alert_id)
    if row is None:
        return None
    row.is_read = True
    await session.commit()
    await session.refresh(row)
    return row


async def mark_all_read(session: AsyncSession) -> int:
    result = await session.execute(
        update(Alert)
        .where(Alert.is_read.is_(False))
        .values(is_read=True)
        .returning(Alert.id)
    )
    await session.commit()
    return len(result.fetchall())
