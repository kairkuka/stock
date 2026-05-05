"""
Transparent rule-based prediction engine.

Pipeline for a single (asset, horizon) pair:
  1. Fetch last 90 days of price history
  2. Compute momentum signals  (7d return, 30d return, daily volatility)
  3. Compute structural factor score from factor_relations
  4. Blend with horizon-dependent weights
     short horizon → momentum-driven  |  long horizon → factor-driven
  5. Derive direction, probability, confidence, and price range
  6. Persist Forecast record

All intermediate values are logged so the reasoning is fully inspectable.
"""

import logging
import math
import statistics
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.factor_relation import FactorRelation
from app.models.forecast import Forecast, VALID_HORIZONS
from app.models.price import Price

logger = logging.getLogger(__name__)

# ── horizon weights: (momentum_weight, factor_weight) ─────────────────────────
# Short-term price action is momentum-driven; long-term is fundamentals/factor-driven.
_HORIZON_BLEND: dict[int, tuple[float, float]] = {
    7:  (0.70, 0.30),
    30: (0.50, 0.50),
    90: (0.30, 0.70),
}

# Direction threshold: combined score must exceed this to be non-neutral.
_DIRECTION_THRESHOLD = 0.08

# Probability is 0.5 + combined_score * this factor.  Keeps it in [0.10, 0.90].
_PROB_SENSITIVITY = 0.40

# Confidence starts here and is reduced by penalties.
_BASE_CONFIDENCE = 0.80

# Volatility penalty: each unit of daily_vol costs this much confidence.
# A 5 % daily vol (crypto typical) → 0.30 penalty → confidence = 0.50.
_VOL_PENALTY_SCALE = 6.0
_MAX_VOL_PENALTY = 0.35

# Missing-data penalty: applied proportionally when price history is thin.
_MAX_DATA_PENALTY = 0.30

# No factor relations defined → additional confidence hit.
_NO_FACTORS_PENALTY = 0.10

# Annualised scaling of tanh inputs so typical moves give meaningful scores.
_TANH_SCALE_7D = 15.0   # 7 % 7-day move → tanh(1.05) ≈ 0.78
_TANH_SCALE_30D = 7.0   # 15 % 30-day move → tanh(1.05) ≈ 0.78

# Expected return per unit combined_score per horizon day (used for price centre).
_RETURN_RATE = 0.005    # 0.5 % daily expected drift at max signal (score=1)

# Price range width = base_price × daily_vol × sqrt(horizon) × this multiplier.
_RANGE_MULTIPLIER = 2.0


# ── internal result dataclass ─────────────────────────────────────────────────

@dataclass
class _ForecastData:
    direction: str
    probability: float
    confidence: float
    base_price: float | None
    expected_min_price: float | None
    expected_max_price: float | None
    # diagnostics (logged but not stored)
    momentum_score: float
    factor_score: float
    combined_score: float
    daily_volatility: float
    data_coverage: float


# ── step 1: price history ─────────────────────────────────────────────────────

async def _fetch_prices(session: AsyncSession, asset_symbol: str, days: int = 90) -> list[Price]:
    """Return up to `days` most-recent price rows, sorted oldest→newest.

    When multiple sources exist for the same date we take the latest close
    (via subquery dedup) so momentum maths see one data point per calendar day.
    """
    result = await session.execute(
        select(Price)
        .where(Price.asset_symbol == asset_symbol)
        .order_by(Price.date.desc())
        .limit(days)
    )
    rows = list(result.scalars().all())
    # deduplicate by date, keep the row we fetched first (highest close tends to
    # be from the primary source, order is stable from the DB sort)
    seen: set = set()
    unique: list[Price] = []
    for row in rows:
        if row.date not in seen:
            seen.add(row.date)
            unique.append(row)
    unique.reverse()   # oldest first
    return unique


# ── step 2: momentum signals ─────────────────────────────────────────────────

def _compute_momentum(prices: list[Price]) -> tuple[float, float, float]:
    """
    Returns (momentum_score, daily_volatility, data_coverage).

    momentum_score  : [-1, 1] blend of 7d and 30d tanh-normalised returns
    daily_volatility: std of daily log returns (dimensionless, ~0.01–0.06 for equities)
    data_coverage   : fraction of ideal 30-day window that is populated [0, 1]
    """
    if len(prices) < 2:
        return 0.0, 0.0, 0.0

    closes = [float(p.close) for p in prices]  # oldest … newest
    latest = closes[-1]

    # 7-day return (fall back to whatever we have if < 7 rows)
    lookback_7 = min(7, len(closes) - 1)
    r7 = (latest - closes[-1 - lookback_7]) / closes[-1 - lookback_7]

    # 30-day return
    lookback_30 = min(30, len(closes) - 1)
    r30 = (latest - closes[-1 - lookback_30]) / closes[-1 - lookback_30]

    # Daily log-returns for volatility (use last 30 rows)
    window = closes[-31:] if len(closes) > 31 else closes
    daily_returns = [
        (window[i] - window[i - 1]) / window[i - 1]
        for i in range(1, len(window))
    ]
    daily_vol = statistics.stdev(daily_returns) if len(daily_returns) >= 2 else 0.0

    # Momentum score: tanh squashes any return into [-1, 1]
    score_7d  = math.tanh(r7  * _TANH_SCALE_7D)
    score_30d = math.tanh(r30 * _TANH_SCALE_30D)
    momentum_score = 0.60 * score_7d + 0.40 * score_30d

    data_coverage = min(1.0, len(closes) / 30.0)

    return momentum_score, daily_vol, data_coverage


# ── step 3: factor score ──────────────────────────────────────────────────────

async def _fetch_factor_relations(session: AsyncSession, asset_symbol: str) -> list[FactorRelation]:
    result = await session.execute(
        select(FactorRelation).where(FactorRelation.asset_symbol == asset_symbol)
    )
    return list(result.scalars().all())


def _compute_factor_score(relations: list[FactorRelation]) -> float:
    """
    Structural directional score in [-1, 1].

    Each factor contributes (direction_sign × weight).  The result is
    normalised by total weight so assets with fewer factors aren't penalised.

    positive → bullish for asset (+1)
    negative → bearish for asset (-1)
    mixed    → no net contribution (0)
    """
    if not relations:
        return 0.0

    total_weight = sum(float(r.weight) for r in relations)
    if total_weight == 0.0:
        return 0.0

    sign_map = {"positive": 1.0, "negative": -1.0, "mixed": 0.0}
    weighted = sum(sign_map[r.relationship_type] * float(r.weight) for r in relations)
    return weighted / total_weight   # [-1, 1]


# ── step 4-5: combine and derive outputs ──────────────────────────────────────

def _build_forecast(
    horizon_days: int,
    prices: list[Price],
    relations: list[FactorRelation],
) -> _ForecastData:
    w_mom, w_fac = _HORIZON_BLEND[horizon_days]

    momentum_score, daily_vol, data_coverage = _compute_momentum(prices)
    factor_score = _compute_factor_score(relations)

    # Combined directional score [-1, 1]
    combined_score = w_mom * momentum_score + w_fac * factor_score

    # ── direction ──────────────────────────────────────────────────────────────
    if combined_score > _DIRECTION_THRESHOLD:
        direction = "up"
    elif combined_score < -_DIRECTION_THRESHOLD:
        direction = "down"
    else:
        direction = "neutral"

    # ── probability ───────────────────────────────────────────────────────────
    # Maps combined_score [-1, 1] → probability [0.10, 0.90]
    probability = max(0.05, min(0.95, 0.5 + combined_score * _PROB_SENSITIVITY))

    # ── confidence ────────────────────────────────────────────────────────────
    vol_penalty      = min(_MAX_VOL_PENALTY, daily_vol * _VOL_PENALTY_SCALE)
    data_penalty     = _MAX_DATA_PENALTY * (1.0 - data_coverage)
    no_factor_pen    = _NO_FACTORS_PENALTY if not relations else 0.0
    confidence = max(0.05, _BASE_CONFIDENCE - vol_penalty - data_penalty - no_factor_pen)

    # ── price range ───────────────────────────────────────────────────────────
    base_price: float | None = float(prices[-1].close) if prices else None
    expected_min: float | None = None
    expected_max: float | None = None

    if base_price is not None and base_price > 0:
        # Expected drift: combined_score × drift_rate × horizon
        # A perfect bullish signal (1.0) yields 0.5 % × horizon days drift.
        expected_drift = combined_score * _RETURN_RATE * horizon_days
        center = base_price * (1.0 + expected_drift)

        if daily_vol > 0:
            half_width = base_price * daily_vol * math.sqrt(horizon_days) * _RANGE_MULTIPLIER
        else:
            # No volatility data: use a flat ±5 % assumption
            half_width = base_price * 0.05 * math.sqrt(horizon_days)

        expected_min = max(0.0, center - half_width)
        expected_max = center + half_width

    return _ForecastData(
        direction=direction,
        probability=round(probability, 4),
        confidence=round(confidence, 4),
        base_price=base_price,
        expected_min_price=expected_min,
        expected_max_price=expected_max,
        momentum_score=round(momentum_score, 4),
        factor_score=round(factor_score, 4),
        combined_score=round(combined_score, 4),
        daily_volatility=round(daily_vol, 6),
        data_coverage=round(data_coverage, 4),
    )


# ── public entrypoint ─────────────────────────────────────────────────────────

async def generate_forecast(
    session: AsyncSession,
    asset_symbol: str,
    horizon_days: int,
) -> Forecast:
    """
    Compute and persist a forecast for the given asset and horizon.

    Each call creates a new Forecast row — re-running does not replace previous
    forecasts so history is preserved.
    """
    if horizon_days not in VALID_HORIZONS:
        raise ValueError(f"horizon_days must be one of {VALID_HORIZONS}, got {horizon_days}")

    symbol = asset_symbol.upper()

    prices = await _fetch_prices(session, symbol)
    relations = await _fetch_factor_relations(session, symbol)

    logger.info(
        "[prediction] %s h=%dd  prices=%d  relations=%d",
        symbol, horizon_days, len(prices), len(relations),
    )

    fd = _build_forecast(horizon_days, prices, relations)

    logger.info(
        "[prediction] %s h=%dd  momentum=%.3f  factor=%.3f  combined=%.3f  "
        "vol=%.4f  coverage=%.2f  → %s  prob=%.2f  conf=%.2f",
        symbol, horizon_days,
        fd.momentum_score, fd.factor_score, fd.combined_score,
        fd.daily_volatility, fd.data_coverage,
        fd.direction, fd.probability, fd.confidence,
    )

    def _dec(v: float | None) -> Decimal | None:
        return Decimal(str(round(v, 8))) if v is not None else None

    now = datetime.now(tz=timezone.utc)
    row = Forecast(
        asset_symbol=symbol,
        horizon_days=horizon_days,
        direction=fd.direction,
        probability=Decimal(str(fd.probability)),
        confidence=Decimal(str(fd.confidence)),
        expected_min_price=_dec(fd.expected_min_price),
        expected_max_price=_dec(fd.expected_max_price),
        base_price=_dec(fd.base_price),
        generated_at=now,
    )
    session.add(row)
    await session.commit()
    await session.refresh(row)
    return row
