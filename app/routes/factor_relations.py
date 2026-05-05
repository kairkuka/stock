import uuid
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.asset import Asset
from app.models.factor_relation import FactorRelation
from app.schemas.factor_relation import FactorRelationCreate, FactorRelationOut, FactorRelationPatch
from app.services.factor_logic import get_factor_summary, get_factors, get_factors_by_direction, get_top_factors

router = APIRouter(prefix="/factor-relations", tags=["factor-relations"])


# ── helpers ────────────────────────────────────────────────────────────────────

async def _assert_asset_exists(symbol: str, db: AsyncSession) -> None:
    result = await db.execute(select(Asset).where(Asset.symbol == symbol.upper()))
    if not result.scalar_one_or_none():
        raise HTTPException(status_code=404, detail=f"Asset '{symbol}' not found")


async def _get_relation_or_404(relation_id: uuid.UUID, db: AsyncSession) -> FactorRelation:
    result = await db.execute(select(FactorRelation).where(FactorRelation.id == relation_id))
    row = result.scalar_one_or_none()
    if not row:
        raise HTTPException(status_code=404, detail=f"Factor relation '{relation_id}' not found")
    return row


# ── GET /factor-relations ──────────────────────────────────────────────────────

@router.get("", response_model=list[FactorRelationOut])
async def list_factor_relations(
    asset: str | None = Query(None, description="Filter by asset symbol, e.g. BTC"),
    relationship_type: str | None = Query(None, description="Filter by type: positive | negative | mixed"),
    db: AsyncSession = Depends(get_db),
) -> list[FactorRelation]:
    stmt = select(FactorRelation).order_by(FactorRelation.asset_symbol, FactorRelation.weight.desc())

    if asset:
        stmt = stmt.where(FactorRelation.asset_symbol == asset.upper())
    if relationship_type:
        if relationship_type not in {"positive", "negative", "mixed"}:
            raise HTTPException(status_code=422, detail="relationship_type must be positive, negative, or mixed")
        stmt = stmt.where(FactorRelation.relationship_type == relationship_type)

    result = await db.execute(stmt)
    return result.scalars().all()


# ── GET /factor-relations/{asset_symbol} ──────────────────────────────────────

@router.get("/{asset_symbol}", response_model=list[FactorRelationOut])
async def get_relations_for_asset(
    asset_symbol: str,
    db: AsyncSession = Depends(get_db),
) -> list[FactorRelation]:
    await _assert_asset_exists(asset_symbol, db)
    rows = await get_factors(db, asset_symbol.upper())
    return rows


# ── POST /factor-relations ────────────────────────────────────────────────────

@router.post("", response_model=FactorRelationOut, status_code=status.HTTP_201_CREATED)
async def create_factor_relation(
    body: FactorRelationCreate,
    db: AsyncSession = Depends(get_db),
) -> FactorRelation:
    body = body.model_copy(update={"asset_symbol": body.asset_symbol.upper()})
    await _assert_asset_exists(body.asset_symbol, db)

    row = FactorRelation(
        asset_symbol=body.asset_symbol,
        factor_key=body.factor_key.strip().lower(),
        relationship_type=body.relationship_type,
        weight=body.weight,
        lag_days=body.lag_days,
        description=body.description,
    )
    db.add(row)
    try:
        await db.commit()
        await db.refresh(row)
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Factor relation already exists for asset '{body.asset_symbol}' and factor '{body.factor_key}'",
        )
    return row


# ── PATCH /factor-relations/{id} ─────────────────────────────────────────────

@router.patch("/{relation_id}", response_model=FactorRelationOut)
async def update_factor_relation(
    relation_id: uuid.UUID,
    body: FactorRelationPatch,
    db: AsyncSession = Depends(get_db),
) -> FactorRelation:
    row = await _get_relation_or_404(relation_id, db)

    patch = body.model_dump(exclude_unset=True)
    if not patch:
        raise HTTPException(status_code=422, detail="No fields provided for update")

    for field, value in patch.items():
        setattr(row, field, value)

    # manually refresh updated_at since SQLAlchemy onupdate only fires on flush
    from sqlalchemy import func, update
    await db.execute(
        update(FactorRelation)
        .where(FactorRelation.id == relation_id)
        .values(**patch, updated_at=func.now())
    )
    await db.commit()
    await db.refresh(row)
    return row


# ── DELETE /factor-relations/{id} ────────────────────────────────────────────

@router.delete("/{relation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_factor_relation(
    relation_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> None:
    row = await _get_relation_or_404(relation_id, db)
    await db.delete(row)
    await db.commit()


# ── GET /factor-relations/{asset_symbol}/summary ─────────────────────────────

@router.get("/{asset_symbol}/summary", response_model=dict)
async def factor_summary(
    asset_symbol: str,
    db: AsyncSession = Depends(get_db),
) -> dict:
    await _assert_asset_exists(asset_symbol, db)
    summary = await get_factor_summary(db, asset_symbol.upper())
    return {
        "asset_symbol": summary.asset_symbol,
        "factor_count": summary.factor_count,
        "total_weight": str(summary.total_weight),
        "positive_count": summary.positive_count,
        "negative_count": summary.negative_count,
        "mixed_count": summary.mixed_count,
        "normalized_weights": {k: str(v) for k, v in summary.normalized_weights.items()},
    }


# ── GET /factor-relations/{asset_symbol}/top ─────────────────────────────────

@router.get("/{asset_symbol}/top", response_model=list[FactorRelationOut])
async def top_factors(
    asset_symbol: str,
    limit: int = Query(default=3, ge=1, le=20),
    db: AsyncSession = Depends(get_db),
) -> list[FactorRelation]:
    await _assert_asset_exists(asset_symbol, db)
    return await get_top_factors(db, asset_symbol.upper(), limit=limit)
