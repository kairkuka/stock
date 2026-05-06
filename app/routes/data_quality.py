import logging

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.data_quality import DataQualityCheck
from app.schemas.data_quality import DataQualityCheckOut, DataQualityRunResponse
from app.services.data_quality_service import run_data_quality_checks

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/data-quality", tags=["data-quality"])


# ── GET /data-quality ─────────────────────────────────────────────────────────

@router.get("", response_model=list[DataQualityCheckOut])
async def list_quality_checks(
    entity_type: str | None = Query(None, description="Filter by entity type: asset_price, macro_factor, market_event"),
    db: AsyncSession = Depends(get_db),
) -> list[DataQualityCheck]:
    """Return the latest quality check per (entity_type, entity_key)."""
    # Subquery: max checked_at per group.
    subq = (
        select(
            DataQualityCheck.entity_type,
            DataQualityCheck.entity_key,
            func.max(DataQualityCheck.checked_at).label("max_checked_at"),
        )
        .group_by(DataQualityCheck.entity_type, DataQualityCheck.entity_key)
        .subquery()
    )

    stmt = (
        select(DataQualityCheck)
        .join(
            subq,
            (DataQualityCheck.entity_type == subq.c.entity_type)
            & (DataQualityCheck.entity_key == subq.c.entity_key)
            & (DataQualityCheck.checked_at == subq.c.max_checked_at),
        )
        .order_by(DataQualityCheck.entity_type, DataQualityCheck.entity_key)
    )

    if entity_type:
        stmt = stmt.where(DataQualityCheck.entity_type == entity_type)

    result = await db.execute(stmt)
    return list(result.scalars().all())


# ── GET /data-quality/{entity_key} ───────────────────────────────────────────

@router.get("/{entity_key}", response_model=list[DataQualityCheckOut])
async def get_entity_quality(
    entity_key: str,
    limit: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
) -> list[DataQualityCheck]:
    """Return quality check history for a specific entity key (e.g. BTC, all)."""
    result = await db.execute(
        select(DataQualityCheck)
        .where(DataQualityCheck.entity_key == entity_key.upper())
        .order_by(DataQualityCheck.checked_at.desc())
        .limit(limit)
    )
    rows = list(result.scalars().all())
    if not rows:
        raise HTTPException(status_code=404, detail=f"No quality checks found for '{entity_key}'")
    return rows


# ── POST /data-quality/run ────────────────────────────────────────────────────

@router.post("/run", response_model=DataQualityRunResponse, status_code=202)
async def run_checks(db: AsyncSession = Depends(get_db)) -> dict:
    """Run all data quality checks and persist results."""
    logger.info("[data_quality] manual run triggered via API")
    return await run_data_quality_checks(db)
