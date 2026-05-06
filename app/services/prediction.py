"""
Transparent rule-based prediction engine.

Pipeline for a single (asset, horizon) pair:
  1. Fetch last 90 days of price history          (via signals.py)
  2. Compute momentum signals                      (via signals.py)
  3. Compute structural factor score               (via signals.py)
  4. Load latest market regime; apply per-regime factor weight multipliers
  5. Blend with horizon-dependent weights
     short horizon → momentum-driven  |  long horizon → factor-driven
  6. Derive direction, probability, confidence breakdown, and price range
  7. Persist Forecast record; return (Forecast, SignalContext, MarketRegime|None)

SignalContext is returned so callers (e.g. the explanation engine) can reuse
the already-computed intermediate values without a second DB round-trip.
MarketRegime is returned so the route can embed it in the API response.
"""

import dataclasses
import logging
import math
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.forecast import Forecast, VALID_HORIZONS
from app.models.market_regime import MarketRegime
from app.services.signals import SignalContext, build_signal_context, compute_factor_score

logger = logging.getLogger(__name__)

# ── horizon weights ───────────────────────────────────────────────────────────
_HORIZON_BLEND: dict[int, tuple[float, float]] = {
    7:  (0.70, 0.30),
    30: (0.50, 0.50),
    90: (0.30, 0.70),
}

_DIRECTION_THRESHOLD = 0.08
_PROB_SENSITIVITY    = 0.40
_RETURN_RATE         = 0.005
_RANGE_MULTIPLIER    = 2.0

# Legacy constants kept for backward compatibility (imported by scenario_service).
_BASE_CONFIDENCE    = 0.80
_VOL_PENALTY_SCALE  = 6.0
_MAX_VOL_PENALTY    = 0.35
_MAX_DATA_PENALTY   = 0.30
_NO_FACTORS_PENALTY = 0.10

# ── confidence component parameters ──────────────────────────────────────────
_IDEAL_RELATIONS   = 6      # target factor-relation count for full factor_coverage
_MAX_STABLE_VOL    = 0.06   # daily vol at which volatility_stability reaches 0

# Weighted combination of the six confidence components.
_CONFIDENCE_WEIGHTS: dict[str, float] = {
    "data_quality":           0.20,
    "price_history_coverage": 0.20,
    "volatility_stability":   0.20,
    "factor_coverage":        0.15,
    "signal_alignment":       0.15,
    "regime_confidence":      0.10,
}

# ── regime weight multipliers ─────────────────────────────────────────────────
_REGIME_WEIGHT_MULTIPLIERS: dict[str, dict[str, float]] = {
    "risk_on": {
        "sp500":           1.30,
        "market_sentiment":1.30,
        "btc":             1.20,
        "network_activity":1.20,
        "earnings_growth": 1.20,
        "ai_sentiment":    1.20,
        "real_yields":     0.70,
        "fed_rate":        0.80,
        "geopolitical_risk": 0.70,
        "recession_risk":  0.70,
    },
    "risk_off": {
        "real_yields":     1.40,
        "usd_index":       1.30,
        "fed_rate":        1.20,
        "geopolitical_risk": 1.30,
        "recession_risk":  1.30,
        "sp500":           0.70,
        "market_sentiment":0.70,
        "btc":             0.70,
        "network_activity":0.70,
        "ai_sentiment":    0.80,
        "earnings_growth": 0.80,
    },
    "inflationary": {
        "inflation":       1.40,
        "us_inflation":    1.40,
        "brent":           1.30,
        "us10y":           1.30,
        "real_yields":     1.30,
        "fed_rate":        1.30,
        "opec_supply":     1.20,
        "global_demand":   1.20,
    },
    "recessionary": {
        "unemployment":    1.40,
        "recession_risk":  1.40,
        "earnings_growth": 1.30,
        "gdp_growth":      1.30,
        "global_demand":   0.80,
        "opec_supply":     0.80,
        "brent":           0.80,
    },
    "crisis": {
        "geopolitical_risk": 1.50,
        "recession_risk":  1.50,
        "real_yields":     1.30,
        "usd_index":       1.30,
        "sp500":           0.50,
        "market_sentiment":0.50,
        "earnings_growth": 0.60,
        "ai_sentiment":    0.60,
        "btc":             0.60,
    },
    "neutral": {},
}


# ── lightweight adjusted-relation wrapper ─────────────────────────────────────

@dataclass
class _AdjRelation:
    """Minimal duck-type for FactorRelation used by compute_factor_score."""
    factor_key: str
    relationship_type: str
    weight: float


def _apply_regime_to_relations(
    relations: list,
    regime_key: str,
) -> list[_AdjRelation]:
    mults = _REGIME_WEIGHT_MULTIPLIERS.get(regime_key, {})
    return [
        _AdjRelation(
            factor_key=r.factor_key,
            relationship_type=r.relationship_type,
            weight=float(r.weight) * mults.get(r.factor_key, 1.0),
        )
        for r in relations
    ]


# ── confidence component scorers ──────────────────────────────────────────────

def _score_data_quality(
    prices: list,
    relations: list,
    external_dq_score: float | None = None,
) -> float:
    """Composite input-data completeness: prices + factor relations + optional external DQ score."""
    has_price = 1.0 if prices else 0.0
    has_rels  = 1.0 if relations else 0.0
    base = round(0.60 * has_price + 0.40 * has_rels, 4)
    if external_dq_score is not None:
        # Blend structural availability (50%) with measured quality (50%).
        return round(0.50 * base + 0.50 * external_dq_score, 4)
    return base


def _score_price_history_coverage(data_coverage: float) -> float:
    """Fraction of the ideal 30-day lookback window that is filled."""
    return round(min(1.0, max(0.0, data_coverage)), 4)


def _score_volatility_stability(daily_vol: float) -> float:
    """Low volatility → high stability.  Linearly hits 0 at _MAX_STABLE_VOL."""
    return round(max(0.0, 1.0 - daily_vol / _MAX_STABLE_VOL), 4)


def _score_factor_coverage(n_relations: int) -> float:
    """More factor relations → closer to ideal analytical coverage."""
    return round(min(1.0, n_relations / _IDEAL_RELATIONS), 4)


def _score_signal_alignment(momentum: float, factor: float) -> float:
    """
    Agreement between momentum and factor scores.
    Both weak   → 0.70 (no conflict, no conviction)
    Same sign   → 0.65–1.00 scaled by strength of the weaker signal
    Opposite    → 0.10–0.50 scaled by conflict strength
    """
    _weak = 0.05
    if abs(momentum) < _weak and abs(factor) < _weak:
        return 0.70
    if momentum * factor > 0:
        strength = min(abs(momentum), abs(factor)) / 0.30
        return round(min(1.0, 0.65 + 0.35 * strength), 4)
    # Conflicting signals
    conflict = min(1.0, min(abs(momentum), abs(factor)) / 0.30)
    return round(max(0.10, 0.50 - 0.40 * conflict), 4)


def _score_regime_confidence(regime: MarketRegime | None) -> float:
    """
    How much the current regime supports confident forecasting.
    Crisis:  outcome is highly uncertain — cap at 0.40
    Neutral: regime is ambiguous — fixed 0.50
    Other:   use the regime's own confidence score
    """
    if regime is None:
        return 0.50
    if regime.regime_key == "crisis":
        return round(max(0.20, float(regime.confidence) * 0.55), 4)
    if regime.regime_key == "neutral":
        return 0.50
    return round(min(1.0, float(regime.confidence)), 4)


def _compute_confidence_breakdown(
    prices: list,
    relations: list,
    data_coverage: float,
    daily_volatility: float,
    momentum_score: float,
    factor_score: float,
    regime_conf_score: float,
    external_dq_score: float | None = None,
) -> dict[str, float]:
    return {
        "data_quality":           _score_data_quality(prices, relations, external_dq_score),
        "price_history_coverage": _score_price_history_coverage(data_coverage),
        "volatility_stability":   _score_volatility_stability(daily_volatility),
        "factor_coverage":        _score_factor_coverage(len(relations)),
        "signal_alignment":       _score_signal_alignment(momentum_score, factor_score),
        "regime_confidence":      round(regime_conf_score, 4),
    }


def _weighted_confidence(breakdown: dict[str, float]) -> float:
    return round(max(0.05, min(0.95, sum(
        breakdown[k] * w for k, w in _CONFIDENCE_WEIGHTS.items()
    ))), 4)


# ── internal result dataclass ─────────────────────────────────────────────────

@dataclass
class _ForecastCalc:
    direction: str
    probability: float
    confidence: float
    confidence_breakdown: dict[str, float]
    base_price: float | None
    expected_min_price: float | None
    expected_max_price: float | None


# ── core computation ──────────────────────────────────────────────────────────

def build_forecast_calc(
    horizon_days: int,
    ctx: SignalContext,
    regime_confidence_score: float = 0.50,
    external_dq_score: float | None = None,
) -> _ForecastCalc:
    """
    Pure function: compute direction, probability, confidence breakdown, and
    price range from a SignalContext.

    `regime_confidence_score` (0–1) is provided by the caller after loading
    the current market regime.  Defaults to 0.50 (neutral / unknown).
    `external_dq_score` (0–1) is the composite data quality score from the
    data_quality_checks table; None means not available (static scoring used).
    """
    combined = ctx.combined_score

    if combined > _DIRECTION_THRESHOLD:
        direction = "up"
    elif combined < -_DIRECTION_THRESHOLD:
        direction = "down"
    else:
        direction = "neutral"

    probability = max(0.05, min(0.95, 0.5 + combined * _PROB_SENSITIVITY))

    breakdown = _compute_confidence_breakdown(
        prices=ctx.prices,
        relations=ctx.relations,
        data_coverage=ctx.data_coverage,
        daily_volatility=ctx.daily_volatility,
        momentum_score=ctx.momentum_score,
        factor_score=ctx.factor_score,
        regime_conf_score=regime_confidence_score,
        external_dq_score=external_dq_score,
    )
    confidence = _weighted_confidence(breakdown)

    base_price: float | None = float(ctx.prices[-1].close) if ctx.prices else None
    expected_min = expected_max = None

    if base_price and base_price > 0:
        expected_drift = combined * _RETURN_RATE * horizon_days
        center = base_price * (1.0 + expected_drift)
        if ctx.daily_volatility > 0:
            half_width = base_price * ctx.daily_volatility * math.sqrt(horizon_days) * _RANGE_MULTIPLIER
        else:
            half_width = base_price * 0.05 * math.sqrt(horizon_days)
        expected_min = max(0.0, center - half_width)
        expected_max = center + half_width

    return _ForecastCalc(
        direction=direction,
        probability=round(probability, 4),
        confidence=confidence,
        confidence_breakdown=breakdown,
        base_price=base_price,
        expected_min_price=expected_min,
        expected_max_price=expected_max,
    )


# ── public entrypoint ─────────────────────────────────────────────────────────

async def generate_forecast(
    session: AsyncSession,
    asset_symbol: str,
    horizon_days: int,
    region_key: str = "global",
) -> tuple[Forecast, SignalContext, MarketRegime | None]:
    """
    Compute and persist a forecast.

    Returns (Forecast, SignalContext, MarketRegime|None):
    - SignalContext: reuse in the explanation engine to avoid a second DB trip
    - MarketRegime: embed in the API response; None if no regime has been detected
    """
    if horizon_days not in VALID_HORIZONS:
        raise ValueError(f"horizon_days must be one of {VALID_HORIZONS}, got {horizon_days}")

    symbol = asset_symbol.upper()

    # Deferred import avoids a circular dependency at module load time.
    from app.services.regime_service import get_latest_regime  # noqa: PLC0415
    regime: MarketRegime | None = await get_latest_regime(session)
    regime_key = regime.regime_key if regime else "neutral"

    ctx = await build_signal_context(session, symbol, horizon_days, _HORIZON_BLEND, region_key=region_key)

    # Apply regime weight adjustments to the factor score.
    if regime_key != "neutral" and ctx.relations:
        adj_relations = _apply_regime_to_relations(ctx.relations, regime_key)
        adj_factor_score = round(compute_factor_score(adj_relations), 4)
        w_mom, w_fac = _HORIZON_BLEND[horizon_days]
        adj_combined = round(w_mom * ctx.momentum_score + w_fac * adj_factor_score, 4)
        ctx = dataclasses.replace(
            ctx,
            factor_score=adj_factor_score,
            combined_score=adj_combined,
        )
        logger.info(
            "[prediction] %s h=%dd  regime=%s  factor_score: baseline→%.3f  adjusted→%.3f",
            symbol, horizon_days, regime_key,
            ctx.factor_score,
            adj_factor_score,
        )

    regime_conf_score = _score_regime_confidence(regime)

    # Optionally blend in a measured data quality score (never blocks forecasting).
    external_dq_score: float | None = None
    try:
        from app.services.data_quality_service import get_composite_quality_score  # noqa: PLC0415
        external_dq_score = await get_composite_quality_score(session, symbol)
    except Exception:
        pass

    # Structural calc for price range (base_price, expected_min/max).
    fc = build_forecast_calc(
        horizon_days, ctx,
        regime_confidence_score=regime_conf_score,
        external_dq_score=external_dq_score,
    )

    # ── consensus layer ───────────────────────────────────────────────────────
    # Fetch recent events (used by the events component).
    recent_events_for_consensus: list[dict] = []
    try:
        from app.services.event_service import get_recent_events_for_asset  # noqa: PLC0415
        recent_events_for_consensus = await get_recent_events_for_asset(
            session, symbol, days=5, limit=10
        )
    except Exception:
        pass

    from app.services.consensus_service import build_consensus, store_components  # noqa: PLC0415
    consensus = build_consensus(
        ctx=ctx,
        regime=regime,
        horizon_days=horizon_days,
        events=recent_events_for_consensus,
        dq_score=external_dq_score,
    )

    # Enrich confidence_breakdown with consensus metadata (non-breaking addition).
    final_breakdown = {
        **fc.confidence_breakdown,
        "disagreement_score": consensus.disagreement_score,
    }

    logger.info(
        "[prediction] %s h=%dd  regime=%s  prices=%d  relations=%d  "
        "momentum=%.3f  factor=%.3f  combined=%.3f  vol=%.4f  coverage=%.2f  "
        "consensus→ %s  prob=%.3f  conf=%.3f  disagreement=%.3f",
        symbol, horizon_days, regime_key, len(ctx.prices), len(ctx.relations),
        ctx.momentum_score, ctx.factor_score, ctx.combined_score,
        ctx.daily_volatility, ctx.data_coverage,
        consensus.consensus_direction,
        consensus.consensus_probability,
        consensus.consensus_confidence,
        consensus.disagreement_score,
    )
    logger.info(
        "[prediction] %s h=%dd  breakdown: dq=%.2f  phc=%.2f  vs=%.2f  "
        "fc=%.2f  sa=%.2f  rc=%.2f  disagreement=%.2f",
        symbol, horizon_days,
        final_breakdown["data_quality"],
        final_breakdown["price_history_coverage"],
        final_breakdown["volatility_stability"],
        final_breakdown["factor_coverage"],
        final_breakdown["signal_alignment"],
        final_breakdown["regime_confidence"],
        final_breakdown["disagreement_score"],
    )

    def _d(v: float | None) -> Decimal | None:
        return Decimal(str(round(v, 8))) if v is not None else None

    row = Forecast(
        asset_symbol=symbol,
        horizon_days=horizon_days,
        # Use consensus direction/probability/confidence as the final values.
        direction=consensus.consensus_direction,
        probability=Decimal(str(consensus.consensus_probability)),
        confidence=Decimal(str(consensus.consensus_confidence)),
        confidence_breakdown=final_breakdown,
        # Price range still derived from the structural calc (physically grounded).
        expected_min_price=_d(fc.expected_min_price),
        expected_max_price=_d(fc.expected_max_price),
        base_price=_d(fc.base_price),
        generated_at=datetime.now(tz=timezone.utc),
        market_regime_key=regime_key,
        region_key=region_key,
    )
    session.add(row)
    await session.flush()   # get forecast.id before storing components

    # Persist component rows — failure must not block the forecast.
    try:
        await store_components(session, row.id, consensus, horizon_days)
    except Exception:
        logger.exception("[prediction] failed to store consensus components — continuing")

    await session.commit()
    await session.refresh(row)
    return row, ctx, regime
