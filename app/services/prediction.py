"""
Transparent rule-based prediction engine.

Pipeline for a single (asset, horizon) pair:
  1. Fetch last 90 days of price history          (via signals.py)
  2. Compute momentum signals                      (via signals.py)
  3. Compute structural factor score               (via signals.py)
  4. Blend with horizon-dependent weights
     short horizon → momentum-driven  |  long horizon → factor-driven
  5. Derive direction, probability, confidence, and price range
  6. Persist Forecast record; return (Forecast, SignalContext)

SignalContext is returned so callers (e.g. the explanation engine) can reuse
the already-computed intermediate values without a second DB round-trip.
"""

import logging
import math
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.forecast import Forecast, VALID_HORIZONS
from app.services.signals import SignalContext, build_signal_context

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

    vol_penalty   = min(_MAX_VOL_PENALTY, ctx.daily_volatility * _VOL_PENALTY_SCALE)
    data_penalty  = _MAX_DATA_PENALTY * (1.0 - ctx.data_coverage)
    no_fac_pen    = _NO_FACTORS_PENALTY if not ctx.relations else 0.0
    confidence    = max(0.05, _BASE_CONFIDENCE - vol_penalty - data_penalty - no_fac_pen)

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
) -> tuple[Forecast, SignalContext]:
    """
    Compute and persist a forecast.  Returns (Forecast, SignalContext) so
    the caller can pass pre-computed signals to the explanation engine.
    """
    if horizon_days not in VALID_HORIZONS:
        raise ValueError(f"horizon_days must be one of {VALID_HORIZONS}, got {horizon_days}")

    symbol = asset_symbol.upper()
    ctx = await build_signal_context(session, symbol, horizon_days, _HORIZON_BLEND)

    logger.info(
        "[prediction] %s h=%dd  prices=%d  relations=%d",
        symbol, horizon_days, len(ctx.prices), len(ctx.relations),
    )

    fc = build_forecast_calc(horizon_days, ctx)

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
    )
    session.add(row)
    await session.commit()
    await session.refresh(row)
    return row, ctx
