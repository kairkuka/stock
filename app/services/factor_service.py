"""
Read-only service for the factor library.

All functions return plain dicts so routes can return them directly without
additional serialization steps.
"""

from datetime import date
from typing import Any

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.factor import Factor
from app.models.factor_relation import FactorRelation
from app.models.macro_factor import MacroFactor


# ── latest value helpers ──────────────────────────────────────────────────────

async def _latest_values_batch(
    session: AsyncSession,
    factor_keys: list[str],
) -> dict[str, tuple[float, date]]:
    """
    Return {factor_key: (value, date)} for the most recent macro_factor row
    for each key in one query.
    """
    if not factor_keys:
        return {}

    stmt = text("""
        SELECT m.factor_key, m.value, m.date
        FROM (
            SELECT *,
                   ROW_NUMBER() OVER (PARTITION BY factor_key ORDER BY date DESC) AS rn
            FROM macro_factors
            WHERE factor_key = ANY(:keys)
        ) m
        WHERE m.rn = 1
    """)
    result = await session.execute(stmt, {"keys": factor_keys})
    return {row.factor_key: (float(row.value), row.date) for row in result.mappings()}


async def _affected_counts_batch(
    session: AsyncSession,
    factor_keys: list[str],
) -> dict[str, int]:
    """Return {factor_key: count_of_asset_relations} in one query."""
    if not factor_keys:
        return {}
    result = await session.execute(
        select(FactorRelation.factor_key, func.count().label("cnt"))
        .where(FactorRelation.factor_key.in_(factor_keys))
        .group_by(FactorRelation.factor_key)
    )
    return {row.factor_key: row.cnt for row in result}


# ── public API ────────────────────────────────────────────────────────────────

async def list_factors(
    session: AsyncSession,
    category: str | None = None,
    search: str | None = None,
) -> list[dict[str, Any]]:
    stmt = select(Factor).order_by(Factor.category, Factor.name)
    if category:
        stmt = stmt.where(Factor.category == category.lower())
    if search:
        pattern = f"%{search.lower()}%"
        stmt = stmt.where(
            func.lower(Factor.name).like(pattern)
            | func.lower(Factor.factor_key).like(pattern)
            | func.lower(Factor.description).like(pattern)
        )

    result = await session.execute(stmt)
    factors: list[Factor] = list(result.scalars().all())
    if not factors:
        return []

    keys = [f.factor_key for f in factors]
    latest_map = await _latest_values_batch(session, keys)
    count_map = await _affected_counts_batch(session, keys)

    out = []
    for f in factors:
        val_pair = latest_map.get(f.factor_key)
        out.append({
            "factor_key":           f.factor_key,
            "name":                 f.name,
            "category":             f.category,
            "description":          f.description,
            "unit":                 f.unit,
            "source":               f.source,
            "latest_value":         val_pair[0] if val_pair else None,
            "latest_value_date":    val_pair[1].isoformat() if val_pair else None,
            "affected_assets_count": count_map.get(f.factor_key, 0),
        })
    return out


async def get_factor(
    session: AsyncSession,
    factor_key: str,
) -> dict[str, Any] | None:
    result = await session.execute(
        select(Factor).where(Factor.factor_key == factor_key)
    )
    f = result.scalar_one_or_none()
    if not f:
        return None

    latest_map = await _latest_values_batch(session, [factor_key])
    count_map = await _affected_counts_batch(session, [factor_key])

    val_pair = latest_map.get(factor_key)
    return {
        "id":                    str(f.id),
        "factor_key":            f.factor_key,
        "name":                  f.name,
        "category":              f.category,
        "description":           f.description,
        "unit":                  f.unit,
        "source":                f.source,
        "latest_value":          val_pair[0] if val_pair else None,
        "latest_value_date":     val_pair[1].isoformat() if val_pair else None,
        "affected_assets_count": count_map.get(factor_key, 0),
        "created_at":            f.created_at.isoformat(),
        "updated_at":            f.updated_at.isoformat(),
    }


async def get_factor_assets(
    session: AsyncSession,
    factor_key: str,
) -> list[dict[str, Any]] | None:
    # Confirm the factor exists.
    exists = await session.execute(
        select(Factor.factor_key).where(Factor.factor_key == factor_key)
    )
    if not exists.scalar_one_or_none():
        return None

    result = await session.execute(
        select(FactorRelation)
        .where(FactorRelation.factor_key == factor_key)
        .order_by(FactorRelation.weight.desc())
    )
    relations = result.scalars().all()
    return [
        {
            "asset_symbol":      r.asset_symbol,
            "relationship_type": r.relationship_type,
            "weight":            float(r.weight),
            "description":       r.description,
        }
        for r in relations
    ]
