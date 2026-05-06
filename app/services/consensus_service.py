"""
Forecast Consensus Layer.

Builds 5 independent component forecasts and combines them into a weighted
consensus.  All logic is deterministic — no ML, no randomness.

Components
----------
  momentum     — derived from price returns and volatility
  factor       — derived from factor-relation structural score
  regime       — derived from regime amplification of factor weights
  events       — derived from recent high-impact market events
  data_quality — confidence modifier reflecting data freshness/completeness

Consensus
---------
  weighted_avg(component_probability × component_confidence)
  disagreement = weighted standard deviation of component probabilities
  confidence   = weighted_avg(component_confidence) × (1 − disagreement_penalty)
"""

import logging
import math
import uuid
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.forecast_component import ForecastComponent
from app.models.market_regime import MarketRegime
from app.services.signals import SignalContext, compute_factor_score

logger = logging.getLogger(__name__)

# ── component weights by horizon ──────────────────────────────────────────────

_COMPONENT_WEIGHTS: dict[int, dict[str, float]] = {
    7:  {"momentum": 0.40, "factor": 0.20, "regime": 0.20, "events": 0.15, "data_quality": 0.05},
    30: {"momentum": 0.25, "factor": 0.30, "regime": 0.20, "events": 0.15, "data_quality": 0.10},
    90: {"momentum": 0.15, "factor": 0.35, "regime": 0.25, "events": 0.15, "data_quality": 0.10},
}

# Disagreement penalty: each unit of disagreement (std-dev in prob space) costs this much confidence.
_DISAGREEMENT_SCALE = 0.50
_MAX_DISAGREEMENT_PENALTY = 0.25

# Neutral zone: probabilities in (0.45, 0.55) → neutral direction.
_UPPER_NEUTRAL = 0.55
_LOWER_NEUTRAL = 0.45


# ── internal component result ─────────────────────────────────────────────────

@dataclass
class _ComponentResult:
    component_type: str
    direction: str
    probability: float   # probability of "up" (0.5 = neutral)
    confidence: float    # reliability of this component's signal
    metadata: dict[str, Any]


def _direction(probability: float) -> str:
    if probability > _UPPER_NEUTRAL:
        return "up"
    if probability < _LOWER_NEUTRAL:
        return "down"
    return "neutral"


def _clamp(v: float, lo: float = 0.05, hi: float = 0.95) -> float:
    return max(lo, min(hi, v))


# ── component builders (pure functions) ──────────────────────────────────────

def _build_momentum_component(ctx: SignalContext) -> _ComponentResult:
    prob = _clamp(0.5 + ctx.momentum_score * 0.45)

    vol_stability = max(0.0, 1.0 - ctx.daily_volatility / 0.06)
    confidence = _clamp(0.60 * ctx.data_coverage + 0.40 * vol_stability, 0.05, 0.95)

    return _ComponentResult(
        component_type="momentum",
        direction=_direction(prob),
        probability=round(prob, 4),
        confidence=round(confidence, 4),
        metadata={
            "r7":               round(ctx.r7, 6),
            "r30":              round(ctx.r30, 6),
            "momentum_score":   round(ctx.momentum_score, 4),
            "daily_volatility": round(ctx.daily_volatility, 6),
            "data_coverage":    round(ctx.data_coverage, 4),
        },
    )


def _build_factor_component(ctx: SignalContext) -> _ComponentResult:
    prob = _clamp(0.5 + ctx.factor_score * 0.40)

    n = len(ctx.relations)
    confidence = _clamp(min(1.0, n / 6) * 0.90, 0.10, 0.90)

    return _ComponentResult(
        component_type="factor",
        direction=_direction(prob),
        probability=round(prob, 4),
        confidence=round(confidence, 4),
        metadata={
            "factor_score": round(ctx.factor_score, 4),
            "n_relations":  n,
            "top_factors": [
                {"key": r.factor_key, "type": r.relationship_type, "weight": round(float(r.weight), 4)}
                for r in ctx.relations[:3]
            ],
        },
    )


def _build_regime_component(
    regime: MarketRegime | None,
    ctx: SignalContext,
) -> _ComponentResult:
    if regime is None or regime.regime_key == "neutral" or not ctx.relations:
        regime_key = regime.regime_key if regime else None
        confidence = float(regime.confidence) if regime else 0.40
        return _ComponentResult(
            component_type="regime",
            direction="neutral",
            probability=0.5,
            confidence=round(_clamp(confidence, 0.10, 0.90), 4),
            metadata={"regime_key": regime_key, "signal": "neutral_regime"},
        )

    from app.services.prediction import _apply_regime_to_relations  # noqa: PLC0415
    adj_rels = _apply_regime_to_relations(ctx.relations, regime.regime_key)
    adj_score = compute_factor_score(adj_rels)
    base_score = compute_factor_score(ctx.relations)
    regime_delta = adj_score - base_score

    # Probability: regime's directional nudge mapped to probability
    prob = _clamp(0.5 + regime_delta * 0.40)
    confidence = _clamp(float(regime.confidence), 0.10, 0.90)

    return _ComponentResult(
        component_type="regime",
        direction=_direction(prob),
        probability=round(prob, 4),
        confidence=round(confidence, 4),
        metadata={
            "regime_key":            regime.regime_key,
            "regime_confidence":     round(float(regime.confidence), 4),
            "base_factor_score":     round(base_score, 4),
            "adjusted_factor_score": round(adj_score, 4),
            "regime_delta":          round(regime_delta, 4),
        },
    )


def _build_events_component(events: list[dict[str, Any]]) -> _ComponentResult:
    if not events:
        return _ComponentResult(
            component_type="events",
            direction="neutral",
            probability=0.5,
            confidence=0.20,
            metadata={"event_count": 0},
        )

    sentiment_map = {"positive": 1.0, "negative": -1.0, "neutral": 0.0}
    total_impact = sum(float(e.get("impact_score", 0)) for e in events)

    if total_impact == 0:
        return _ComponentResult(
            component_type="events",
            direction="neutral",
            probability=0.5,
            confidence=0.20,
            metadata={"event_count": len(events), "total_impact": 0},
        )

    net_sentiment = sum(
        sentiment_map.get(e.get("sentiment", "neutral"), 0.0) * float(e.get("impact_score", 0))
        for e in events
    ) / total_impact

    prob = _clamp(0.5 + net_sentiment * 0.30)
    avg_impact = total_impact / len(events)
    confidence = _clamp(0.20 + avg_impact * 0.40 + min(len(events), 5) * 0.06, 0.15, 0.80)

    return _ComponentResult(
        component_type="events",
        direction=_direction(prob),
        probability=round(prob, 4),
        confidence=round(confidence, 4),
        metadata={
            "event_count":   len(events),
            "avg_impact":    round(avg_impact, 3),
            "net_sentiment": round(net_sentiment, 3),
        },
    )


def _build_data_quality_component(dq_score: float | None) -> _ComponentResult:
    # No directional view; acts purely as a confidence signal.
    score = dq_score if dq_score is not None else 0.70
    return _ComponentResult(
        component_type="data_quality",
        direction="neutral",
        probability=0.5,
        confidence=round(_clamp(score, 0.05, 0.95), 4),
        metadata={
            "dq_score":         round(score, 4),
            "has_recent_check": dq_score is not None,
        },
    )


# ── consensus computation ─────────────────────────────────────────────────────

@dataclass
class ConsensusResult:
    components: list[_ComponentResult]
    consensus_direction: str
    consensus_probability: float
    consensus_confidence: float
    disagreement_score: float


def build_consensus(
    ctx: SignalContext,
    regime: MarketRegime | None,
    horizon_days: int,
    events: list[dict[str, Any]],
    dq_score: float | None,
) -> ConsensusResult:
    """
    Pure function: build 5 components and combine into a consensus.
    Returns ConsensusResult; does not touch the database.
    """
    weights = _COMPONENT_WEIGHTS[horizon_days]

    components = [
        _build_momentum_component(ctx),
        _build_factor_component(ctx),
        _build_regime_component(regime, ctx),
        _build_events_component(events),
        _build_data_quality_component(dq_score),
    ]

    # Effective weight = declared_weight × component_confidence
    eff_w = {c.component_type: weights[c.component_type] * c.confidence for c in components}
    total_eff_w = sum(eff_w.values())

    if total_eff_w == 0:
        consensus_prob = 0.5
        disagreement = 0.0
    else:
        consensus_prob = sum(c.probability * eff_w[c.component_type] for c in components) / total_eff_w

        # Weighted variance of component probabilities → disagreement.
        variance = sum(
            eff_w[c.component_type] * (c.probability - consensus_prob) ** 2
            for c in components
        ) / total_eff_w
        disagreement = round(math.sqrt(variance), 4)

    consensus_prob = round(consensus_prob, 4)
    direction = _direction(consensus_prob)

    # Base confidence = weighted average of component confidences (by declared weight).
    base_confidence = sum(weights[c.component_type] * c.confidence for c in components)

    # Penalise confidence by disagreement.
    penalty = min(_MAX_DISAGREEMENT_PENALTY, disagreement * _DISAGREEMENT_SCALE)
    consensus_confidence = round(_clamp(base_confidence * (1 - penalty)), 4)

    logger.debug(
        "[consensus] horizon=%dd  prob=%.3f  dir=%s  conf=%.3f  disagreement=%.3f",
        horizon_days, consensus_prob, direction, consensus_confidence, disagreement,
    )

    return ConsensusResult(
        components=components,
        consensus_direction=direction,
        consensus_probability=consensus_prob,
        consensus_confidence=consensus_confidence,
        disagreement_score=disagreement,
    )


# ── DB persistence ────────────────────────────────────────────────────────────

async def store_components(
    session: AsyncSession,
    forecast_id: uuid.UUID,
    result: ConsensusResult,
    horizon_days: int,
) -> list[ForecastComponent]:
    """Persist ForecastComponent rows for a completed ConsensusResult."""
    weights = _COMPONENT_WEIGHTS[horizon_days]
    rows: list[ForecastComponent] = []

    for comp in result.components:
        row = ForecastComponent(
            forecast_id=forecast_id,
            component_type=comp.component_type,
            direction=comp.direction,
            probability=Decimal(str(comp.probability)),
            confidence=Decimal(str(comp.confidence)),
            weight=Decimal(str(weights[comp.component_type])),
            component_metadata=comp.metadata,
        )
        session.add(row)
        rows.append(row)

    await session.flush()  # assign IDs without committing
    return rows


# ── public read helpers ───────────────────────────────────────────────────────

async def get_components_for_forecast(
    session: AsyncSession,
    forecast_id: uuid.UUID,
) -> list[ForecastComponent]:
    result = await session.execute(
        select(ForecastComponent)
        .where(ForecastComponent.forecast_id == forecast_id)
        .order_by(ForecastComponent.weight.desc())
    )
    return list(result.scalars().all())


def compute_disagreement_from_rows(components: list[ForecastComponent]) -> float:
    """Recompute disagreement score from stored component rows."""
    if not components:
        return 0.0
    eff_w = [float(c.weight) * float(c.confidence) for c in components]
    total = sum(eff_w)
    if total == 0:
        return 0.0
    probs = [float(c.probability) for c in components]
    mean = sum(p * w for p, w in zip(probs, eff_w)) / total
    variance = sum(w * (p - mean) ** 2 for p, w in zip(probs, eff_w)) / total
    return round(math.sqrt(variance), 4)
