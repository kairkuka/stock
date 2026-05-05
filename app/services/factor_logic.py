"""Market logic service: query and analyse factor relations for an asset."""

from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.factor_relation import FactorRelation


@dataclass(frozen=True)
class FactorSummary:
    asset_symbol: str
    total_weight: Decimal
    factor_count: int
    positive_count: int
    negative_count: int
    mixed_count: int
    normalized_weights: dict[str, Decimal]  # factor_key → share of total weight


async def get_factors(
    session: AsyncSession,
    asset_symbol: str,
) -> list[FactorRelation]:
    result = await session.execute(
        select(FactorRelation)
        .where(FactorRelation.asset_symbol == asset_symbol)
        .order_by(FactorRelation.weight.desc())
    )
    return list(result.scalars().all())


async def get_top_factors(
    session: AsyncSession,
    asset_symbol: str,
    limit: int = 3,
) -> list[FactorRelation]:
    rows = await get_factors(session, asset_symbol)
    return rows[:limit]


async def get_factors_by_direction(
    session: AsyncSession,
    asset_symbol: str,
    relationship_type: str,
) -> list[FactorRelation]:
    result = await session.execute(
        select(FactorRelation)
        .where(
            FactorRelation.asset_symbol == asset_symbol,
            FactorRelation.relationship_type == relationship_type,
        )
        .order_by(FactorRelation.weight.desc())
    )
    return list(result.scalars().all())


async def get_factor_summary(
    session: AsyncSession,
    asset_symbol: str,
) -> FactorSummary:
    rows = await get_factors(session, asset_symbol)

    if not rows:
        return FactorSummary(
            asset_symbol=asset_symbol,
            total_weight=Decimal("0"),
            factor_count=0,
            positive_count=0,
            negative_count=0,
            mixed_count=0,
            normalized_weights={},
        )

    total = sum(r.weight for r in rows)
    normalized = {
        r.factor_key: round(r.weight / total, 6) if total > 0 else Decimal("0")
        for r in rows
    }

    return FactorSummary(
        asset_symbol=asset_symbol,
        total_weight=total,
        factor_count=len(rows),
        positive_count=sum(1 for r in rows if r.relationship_type == "positive"),
        negative_count=sum(1 for r in rows if r.relationship_type == "negative"),
        mixed_count=sum(1 for r in rows if r.relationship_type == "mixed"),
        normalized_weights=normalized,
    )
