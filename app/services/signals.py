"""
Shared signal computations used by both the prediction engine and the
explanation engine.  All functions are pure (or async-DB-fetch) with no
side-effects so they can be called from anywhere.
"""

import math
import statistics
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.factor_relation import FactorRelation
from app.models.price import Price


@dataclass
class SignalContext:
    """All intermediate values produced during a forecast computation."""
    prices: list[Price]
    relations: list[FactorRelation]
    momentum_score: float
    factor_score: float
    combined_score: float
    daily_volatility: float
    data_coverage: float
    r7: float             # raw 7-day return
    r30: float            # raw 30-day return


# ── price history ─────────────────────────────────────────────────────────────

async def fetch_prices(session: AsyncSession, asset_symbol: str, days: int = 90) -> list[Price]:
    """Return up to `days` most-recent deduplicated price rows, oldest→newest."""
    result = await session.execute(
        select(Price)
        .where(Price.asset_symbol == asset_symbol)
        .order_by(Price.date.desc())
        .limit(days)
    )
    rows = list(result.scalars().all())
    seen: set = set()
    unique: list[Price] = []
    for row in rows:
        if row.date not in seen:
            seen.add(row.date)
            unique.append(row)
    unique.reverse()
    return unique


# ── factor relations ──────────────────────────────────────────────────────────

async def fetch_factor_relations(
    session: AsyncSession,
    asset_symbol: str,
    region_key: str = "global",
) -> list[FactorRelation]:
    """Return factor relations for (asset, region).

    Priority: region-specific rows first; if none exist, fall back to global.
    """
    if region_key != "global":
        result = await session.execute(
            select(FactorRelation).where(
                FactorRelation.asset_symbol == asset_symbol,
                FactorRelation.region_key == region_key,
            )
        )
        rows = list(result.scalars().all())
        if rows:
            return rows

    result = await session.execute(
        select(FactorRelation).where(
            FactorRelation.asset_symbol == asset_symbol,
            FactorRelation.region_key == "global",
        )
    )
    return list(result.scalars().all())


# ── momentum ──────────────────────────────────────────────────────────────────

# tanh scaling: maps typical returns to a meaningful [-1, 1] range
_TANH_SCALE_7D = 15.0
_TANH_SCALE_30D = 7.0


def compute_momentum(prices: list[Price]) -> tuple[float, float, float, float, float]:
    """
    Returns (momentum_score, daily_volatility, data_coverage, r7, r30).
    All values are deterministic given the same price list.
    """
    if len(prices) < 2:
        return 0.0, 0.0, 0.0, 0.0, 0.0

    closes = [float(p.close) for p in prices]
    latest = closes[-1]

    lookback_7 = min(7, len(closes) - 1)
    r7 = (latest - closes[-1 - lookback_7]) / closes[-1 - lookback_7]

    lookback_30 = min(30, len(closes) - 1)
    r30 = (latest - closes[-1 - lookback_30]) / closes[-1 - lookback_30]

    window = closes[-31:] if len(closes) > 31 else closes
    daily_returns = [(window[i] - window[i - 1]) / window[i - 1] for i in range(1, len(window))]
    daily_vol = statistics.stdev(daily_returns) if len(daily_returns) >= 2 else 0.0

    score_7d  = math.tanh(r7  * _TANH_SCALE_7D)
    score_30d = math.tanh(r30 * _TANH_SCALE_30D)
    momentum_score = 0.60 * score_7d + 0.40 * score_30d

    data_coverage = min(1.0, len(closes) / 30.0)
    return momentum_score, daily_vol, data_coverage, r7, r30


# ── factor score ─────────────────────────────────────────────────────────────

def compute_factor_score(relations: list[FactorRelation]) -> float:
    """Structural directional score in [-1, 1]."""
    if not relations:
        return 0.0
    total_weight = sum(float(r.weight) for r in relations)
    if total_weight == 0.0:
        return 0.0
    sign_map = {"positive": 1.0, "negative": -1.0, "mixed": 0.0}
    weighted = sum(sign_map[r.relationship_type] * float(r.weight) for r in relations)
    return weighted / total_weight


# ── convenience: build full SignalContext ─────────────────────────────────────

async def build_signal_context(
    session: AsyncSession,
    asset_symbol: str,
    horizon_days: int,
    horizon_blend: dict[int, tuple[float, float]],
    region_key: str = "global",
) -> SignalContext:
    prices = await fetch_prices(session, asset_symbol)
    relations = await fetch_factor_relations(session, asset_symbol, region_key=region_key)

    momentum_score, daily_vol, data_coverage, r7, r30 = compute_momentum(prices)
    factor_score = compute_factor_score(relations)

    w_mom, w_fac = horizon_blend[horizon_days]
    combined_score = w_mom * momentum_score + w_fac * factor_score

    return SignalContext(
        prices=prices,
        relations=relations,
        momentum_score=round(momentum_score, 4),
        factor_score=round(factor_score, 4),
        combined_score=round(combined_score, 4),
        daily_volatility=round(daily_vol, 6),
        data_coverage=round(data_coverage, 4),
        r7=round(r7, 6),
        r30=round(r30, 6),
    )
