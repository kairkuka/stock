"""
Transparent rule-based prediction engine.

Pipeline for a single (asset, horizon) pair:
  1. Fetch last 90 days of price history          (via signals.py)
  2. Compute momentum signals                      (via signals.py)
  3. Compute structural factor score               (via signals.py)
  4. Load latest market regime; apply per-regime factor weight multipliers
  5. Blend with horizon-dependent weights
     short horizon → momentum-driven  |  long horizon → factor-driven
  6. Derive direction, probability, confidence, and price range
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
_BASE_CONFIDENCE     = 0.80
_VOL_PENALTY_SCALE   = 6.0
_MAX_VOL_PENALTY     = 0.35
_MAX_DATA_PENALTY    = 0.30
_NO_FACTORS_PENALTY  = 0.10
_RETURN_RATE         = 0.005
_RANGE_MULTIPLIER    = 2.0

# Extra confidence reduction applied in a crisis regime.
_CRISIS_CONFIDENCE_PENALTY = 0.10

# ── regime weight multipliers ─────────────────────────────────────────────────
# Values > 1 increase a factor's effective weight; < 1 decrease it.
# Only factor_keys present in the asset's relations are affected.
# Missing keys default to 1.0 (no adjustment).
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
    """
    Return a list of _AdjRelation with weights scaled by regime multipliers.
    The original FactorRelation objects are not mutated.
    """
    mults = _REGIME_WEIGHT_MULTIPLIERS.get(regime_key, {})
    return [
        _AdjRelation(
            factor_key=r.factor_key,
            relationship_type=r.relationship_type,
            weight=float(r.weight) * mults.get(r.factor_key, 1.0),
        )
        for r in relations
    ]


# ── internal result dataclass ─────────────────────────────────────────────────

@dataclass
class _ForecastCalc:
    direction: str
    probability: float
    confidence: float
    base_price: float | None
    expected_min_price: float | None
    expected_max_price: float | None


# ── core computation ──────────────────────────────────────────────────────────

def build_forecast_calc(horizon_days: int, ctx: SignalContext) -> _ForecastCalc:
    combined = ctx.combined_score

    if combined > _DIRECTION_THRESHOLD:
        direction = "up"
    elif combined < -_DIRECTION_THRESHOLD:
        direction = "down"
    else:
        direction = "neutral"

    probability = max(0.05, min(0.95, 0.5 + combined * _PROB_SENSITIVITY))

    vol_penalty  = min(_MAX_VOL_PENALTY, ctx.daily_volatility * _VOL_PENALTY_SCALE)
    data_penalty = _MAX_DATA_PENALTY * (1.0 - ctx.data_coverage)
    no_fac_pen   = _NO_FACTORS_PENALTY if not ctx.relations else 0.0
    confidence   = max(0.05, _BASE_CONFIDENCE - vol_penalty - data_penalty - no_fac_pen)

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
        confidence=round(confidence, 4),
        base_price=base_price,
        expected_min_price=expected_min,
        expected_max_price=expected_max,
    )


# ── public entrypoint ─────────────────────────────────────────────────────────

async def generate_forecast(
    session: AsyncSession,
    asset_symbol: str,
    horizon_days: int,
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

    ctx = await build_signal_context(session, symbol, horizon_days, _HORIZON_BLEND)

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

    logger.info(
        "[prediction] %s h=%dd  regime=%s  prices=%d  relations=%d",
        symbol, horizon_days, regime_key, len(ctx.prices), len(ctx.relations),
    )

    fc = build_forecast_calc(horizon_days, ctx)

    # Crisis regime: additional confidence penalty.
    if regime_key == "crisis":
        fc = dataclasses.replace(
            fc,
            confidence=round(max(0.05, fc.confidence - _CRISIS_CONFIDENCE_PENALTY), 4),
        )
        logger.info("[prediction] %s h=%dd  crisis penalty applied  conf→%.3f", symbol, horizon_days, fc.confidence)

    logger.info(
        "[prediction] %s h=%dd  momentum=%.3f  factor=%.3f  combined=%.3f  "
        "vol=%.4f  coverage=%.2f  → %s  prob=%.2f  conf=%.2f",
        symbol, horizon_days,
        ctx.momentum_score, ctx.factor_score, ctx.combined_score,
        ctx.daily_volatility, ctx.data_coverage,
        fc.direction, fc.probability, fc.confidence,
    )

    def _d(v: float | None) -> Decimal | None:
        return Decimal(str(round(v, 8))) if v is not None else None

    row = Forecast(
        asset_symbol=symbol,
        horizon_days=horizon_days,
        direction=fc.direction,
        probability=Decimal(str(fc.probability)),
        confidence=Decimal(str(fc.confidence)),
        expected_min_price=_d(fc.expected_min_price),
        expected_max_price=_d(fc.expected_max_price),
        base_price=_d(fc.base_price),
        generated_at=datetime.now(tz=timezone.utc),
        market_regime_key=regime_key,
    )
    session.add(row)
    await session.commit()
    await session.refresh(row)
    return row, ctx, regime
