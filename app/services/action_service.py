"""
Action Engine.

Generates deterministic, trigger-based action recommendations derived from:
  - Latest forecasts (high-risk bearish, signal conflict, strong conviction)
  - Portfolio positions (concentration risk)
  - Market regime state (risk-on → risk-off transition)

Deduplication
-------------
Each action stores a ``dedup_key`` inside its ``rationale`` JSONB column.
Before insertion, we query for any action with the same key created within
DEDUP_WINDOW_HOURS to prevent duplicate storms from repeated scheduler calls.

Public API
----------
generate_actions(session, asset_symbol, horizon_days, portfolio_id) → int
    Run all applicable triggers. Returns the number of new actions created.

list_actions(session, *, asset_symbol, portfolio_id, action_type, priority, limit) → list[Action]
    CRUD helper used by the route layer.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.action import Action
from app.models.forecast import Forecast
from app.models.market_regime import MarketRegime
from app.models.portfolio import Portfolio
from app.models.portfolio_position import PortfolioPosition
from app.models.price import Price

logger = logging.getLogger(__name__)

# ── thresholds ────────────────────────────────────────────────────────────────

_HIGH_RISK_CONFIDENCE_CEILING  = 0.45   # bearish + confidence below this → reduce
_STRONG_CONVICTION_FLOOR       = 0.65   # bullish + confidence above this → consider increase
_HIGH_DISAGREEMENT_THRESHOLD   = 0.30   # disagreement_score above this → wait
_CONCENTRATION_THRESHOLD       = 0.40   # position weight above this → review
DEDUP_WINDOW_HOURS             = 6

# Regimes that represent a deteriorating environment (trigger regime-shift actions
# when transitioning from a positive regime into any of these).
_NEGATIVE_REGIMES = frozenset({"risk_off", "recessionary", "crisis"})
_POSITIVE_REGIMES = frozenset({"risk_on"})


# ── deduplication ─────────────────────────────────────────────────────────────

async def _is_duplicate(session: AsyncSession, dedup_key: str) -> bool:
    cutoff = datetime.now(tz=timezone.utc) - timedelta(hours=DEDUP_WINDOW_HOURS)
    result = await session.execute(
        select(Action.id)
        .where(
            Action.rationale["dedup_key"].as_string() == dedup_key,
            Action.created_at > cutoff,
        )
        .limit(1)
    )
    return result.scalar_one_or_none() is not None


async def _create_action(
    session: AsyncSession,
    *,
    asset_symbol: str | None,
    portfolio_id: uuid.UUID | None,
    action_type: str,
    priority: str,
    title: str,
    message: str,
    rationale: dict[str, Any],
    dedup_key: str,
) -> bool:
    if await _is_duplicate(session, dedup_key):
        logger.debug("[actions] skipped duplicate  key=%s", dedup_key)
        return False
    row = Action(
        asset_symbol=asset_symbol,
        portfolio_id=portfolio_id,
        action_type=action_type,
        priority=priority,
        title=title,
        message=message,
        rationale={**rationale, "dedup_key": dedup_key},
    )
    session.add(row)
    await session.flush()
    logger.info(
        "[actions] created  type=%s  pri=%s  asset=%s  portfolio=%s  key=%s",
        action_type, priority, asset_symbol, portfolio_id, dedup_key,
    )
    return True


# ── trigger 1 & 3: forecast-based actions ────────────────────────────────────

async def _forecast_actions(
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
        .limit(1)
    )
    fc = result.scalar_one_or_none()
    if not fc:
        return 0

    sym      = asset_symbol
    h        = horizon_days
    prob     = float(fc.probability)
    conf     = float(fc.confidence)
    direction = fc.direction
    created  = 0

    # ── trigger 1: high-risk bearish ─────────────────────────────────────────
    if direction == "down" and conf < _HIGH_RISK_CONFIDENCE_CEILING:
        prob_pct = int(prob * 100)
        conf_pct = int(conf * 100)
        bucket   = round(conf * 10) / 10
        if await _create_action(
            session,
            asset_symbol=sym,
            portfolio_id=None,
            action_type="reduce",
            priority="high",
            title=f"Review {sym} exposure — bearish signal with low confidence",
            message=(
                f"{sym} {h}-day forecast is bearish ({prob_pct}% probability) "
                f"with low signal confidence ({conf_pct}%). "
                f"Elevated downside uncertainty warrants a position review."
            ),
            rationale={
                "trigger":     "high_risk_forecast",
                "horizon_days": h,
                "direction":   direction,
                "probability": prob,
                "confidence":  conf,
            },
            dedup_key=f"high_risk_forecast_{sym}_{h}_{bucket}",
        ):
            created += 1

    # ── trigger 2: signal conflict (high disagreement) ────────────────────────
    bd = fc.confidence_breakdown or {}
    disagreement = bd.get("disagreement_score", 0.0)
    if isinstance(disagreement, float) and disagreement > _HIGH_DISAGREEMENT_THRESHOLD:
        bucket = round(disagreement * 10) / 10
        if await _create_action(
            session,
            asset_symbol=sym,
            portfolio_id=None,
            action_type="wait",
            priority="medium",
            title=f"Mixed signals for {sym} — wait for clarity",
            message=(
                f"{sym} {h}-day forecast components show high disagreement "
                f"(score: {disagreement:.2f}). "
                f"Signal quality is insufficient for high-conviction positioning."
            ),
            rationale={
                "trigger":          "signal_conflict",
                "horizon_days":     h,
                "disagreement_score": disagreement,
                "direction":        direction,
                "confidence":       conf,
            },
            dedup_key=f"signal_conflict_{sym}_{h}_{bucket}",
        ):
            created += 1

    # ── trigger 3: strong conviction bullish ──────────────────────────────────
    if direction == "up" and conf > _STRONG_CONVICTION_FLOOR:
        prob_pct = int(prob * 100)
        conf_pct = int(conf * 100)
        bucket   = round(conf * 10) / 10
        if await _create_action(
            session,
            asset_symbol=sym,
            portfolio_id=None,
            action_type="increase",
            priority="medium",
            title=f"Strong bullish signal for {sym}",
            message=(
                f"{sym} {h}-day forecast is bullish ({prob_pct}% probability) "
                f"with high confidence ({conf_pct}%). "
                f"Conditions are consistent with adding exposure."
            ),
            rationale={
                "trigger":     "strong_conviction",
                "horizon_days": h,
                "direction":   direction,
                "probability": prob,
                "confidence":  conf,
            },
            dedup_key=f"strong_conviction_{sym}_{h}_{bucket}",
        ):
            created += 1

    return created


# ── trigger 4: portfolio concentration ────────────────────────────────────────

async def _concentration_actions(
    session: AsyncSession,
    portfolio_id: uuid.UUID,
) -> int:
    # Fetch positions
    pos_result = await session.execute(
        select(PortfolioPosition).where(PortfolioPosition.portfolio_id == portfolio_id)
    )
    positions = list(pos_result.scalars().all())
    if not positions:
        return 0

    # Compute approximate current values using latest price per asset
    values: dict[str, float] = {}
    for pos in positions:
        price_result = await session.execute(
            select(Price.close)
            .where(Price.asset_symbol == pos.asset_symbol)
            .order_by(Price.date.desc())
            .limit(1)
        )
        close = price_result.scalar_one_or_none()
        if close is not None:
            values[pos.asset_symbol] = float(close) * float(pos.quantity)
        else:
            values[pos.asset_symbol] = float(pos.avg_price) * float(pos.quantity)

    total = sum(values.values())
    if total <= 0:
        return 0

    created = 0
    for pos in positions:
        sym    = pos.asset_symbol
        weight = values[sym] / total
        if weight > _CONCENTRATION_THRESHOLD:
            bucket = round(weight * 10) / 10
            pct    = int(weight * 100)
            if await _create_action(
                session,
                asset_symbol=sym,
                portfolio_id=portfolio_id,
                action_type="review",
                priority="high",
                title=f"Portfolio concentration: {sym} at {pct}%",
                message=(
                    f"{sym} represents {pct}% of the portfolio — "
                    f"above the {int(_CONCENTRATION_THRESHOLD * 100)}% concentration threshold. "
                    f"Consider rebalancing to reduce single-asset risk."
                ),
                rationale={
                    "trigger":      "portfolio_concentration",
                    "asset_symbol": sym,
                    "weight":       round(weight, 4),
                    "total_value":  round(total, 2),
                },
                dedup_key=f"concentration_{portfolio_id}_{sym}_{bucket}",
            ):
                created += 1

    return created


# ── trigger 5: regime shift ───────────────────────────────────────────────────

async def _regime_shift_actions(session: AsyncSession) -> int:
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

    # Only trigger when moving from a positive to a negative regime
    if old_r.regime_key not in _POSITIVE_REGIMES or new_r.regime_key not in _NEGATIVE_REGIMES:
        return 0

    new_pct = int(float(new_r.confidence) * 100)
    created = 0
    if await _create_action(
        session,
        asset_symbol=None,
        portfolio_id=None,
        action_type="reduce",
        priority="high",
        title=f"Regime shift: {old_r.label} → {new_r.label}",
        message=(
            f"Market regime has shifted from {old_r.label} to {new_r.label} "
            f"(confidence: {new_pct}%). "
            f"Risk asset positioning should be reviewed in light of changing conditions."
        ),
        rationale={
            "trigger":        "regime_shift",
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

async def generate_actions(
    session: AsyncSession,
    asset_symbol: str | None = None,
    horizon_days: int = 7,
    portfolio_id: uuid.UUID | None = None,
) -> int:
    """
    Run all applicable action triggers. Returns the number of new actions created.

    - asset_symbol: when provided, runs forecast-based triggers for this asset
    - portfolio_id: when provided, runs portfolio concentration trigger
    - regime shift trigger always runs (no arguments required)
    """
    created = 0

    if asset_symbol:
        created += await _forecast_actions(session, asset_symbol.upper(), horizon_days)

    if portfolio_id:
        created += await _concentration_actions(session, portfolio_id)

    created += await _regime_shift_actions(session)

    if created:
        await session.commit()

    return created


# ── CRUD helper ───────────────────────────────────────────────────────────────

async def list_actions(
    session: AsyncSession,
    *,
    asset_symbol: str | None = None,
    portfolio_id: uuid.UUID | None = None,
    action_type: str | None = None,
    priority: str | None = None,
    limit: int = 50,
) -> list[Action]:
    stmt = (
        select(Action)
        .order_by(Action.created_at.desc())
        .limit(limit)
    )
    if asset_symbol:
        stmt = stmt.where(Action.asset_symbol == asset_symbol.upper())
    if portfolio_id:
        stmt = stmt.where(Action.portfolio_id == portfolio_id)
    if action_type:
        stmt = stmt.where(Action.action_type == action_type)
    if priority:
        stmt = stmt.where(Action.priority == priority)
    result = await session.execute(stmt)
    return list(result.scalars().all())
