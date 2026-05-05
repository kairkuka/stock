from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.factor import VALID_CATEGORIES
from app.services.factor_service import get_factor, get_factor_assets, list_factors

router = APIRouter(prefix="/factors", tags=["factors"])


@router.get("", response_model=list[dict])
async def factors_list(
    category: str | None = Query(None, description=f"Filter by category: {sorted(VALID_CATEGORIES)}"),
    search: str | None = Query(None, description="Search name, key, or description"),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    if category and category.lower() not in VALID_CATEGORIES:
        raise HTTPException(
            status_code=422,
            detail=f"Unknown category '{category}'. Valid: {sorted(VALID_CATEGORIES)}",
        )
    return await list_factors(db, category=category, search=search)


@router.get("/{factor_key}", response_model=dict)
async def factor_detail(
    factor_key: str,
    db: AsyncSession = Depends(get_db),
) -> dict:
    data = await get_factor(db, factor_key.lower())
    if data is None:
        raise HTTPException(status_code=404, detail=f"Factor '{factor_key}' not found")
    return data


@router.get("/{factor_key}/assets", response_model=list[dict])
async def factor_assets(
    factor_key: str,
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    data = await get_factor_assets(db, factor_key.lower())
    if data is None:
        raise HTTPException(status_code=404, detail=f"Factor '{factor_key}' not found")
    return data
