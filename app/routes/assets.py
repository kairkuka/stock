from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.cache import cache_get, cache_set
from app.config import settings
from app.database import get_db
from app.models.asset import Asset
from app.models.price import Price
from app.schemas.asset import AssetOut
from app.services.dashboard_service import get_asset_detail, get_latest_snapshot

router = APIRouter(prefix="/assets", tags=["assets"])


@router.get("", response_model=list[AssetOut])
async def list_assets(db: AsyncSession = Depends(get_db)) -> list[Asset]:
    result = await db.execute(select(Asset).order_by(Asset.symbol))
    return result.scalars().all()


@router.get("/{symbol}/detail")
async def asset_detail(
    symbol: str,
    from_date: date | None = Query(None, alias="from", description="Start date YYYY-MM-DD"),
    to_date: date | None = Query(None, alias="to", description="End date YYYY-MM-DD"),
    horizon_days: int | None = Query(None, description="Filter forecasts to one horizon: 7, 30, or 90"),
    db: AsyncSession = Depends(get_db),
) -> dict:
    if horizon_days is not None and horizon_days not in {7, 30, 90}:
        raise HTTPException(status_code=422, detail="horizon_days must be 7, 30, or 90")

    # Only cache the default (unfiltered) view — date-filtered requests bypass cache.
    cache_key = f"asset_detail:{symbol.upper()}:{horizon_days or 'all'}"
    use_cache = from_date is None and to_date is None
    if use_cache:
        cached = await cache_get(cache_key)
        if cached is not None:
            return cached

    detail = await get_asset_detail(db, symbol.upper(), from_date, to_date, horizon_days)
    if detail is None:
        raise HTTPException(status_code=404, detail=f"Asset '{symbol.upper()}' not found")

    if use_cache:
        await cache_set(cache_key, detail, ttl=settings.CACHE_TTL_ASSET_DETAIL)
    return detail


@router.get("/{symbol}/price-history")
async def price_history(
    symbol: str,
    from_date: date | None = Query(None, alias="from", description="Start date YYYY-MM-DD"),
    to_date: date | None = Query(None, alias="to", description="End date YYYY-MM-DD"),
    limit: int = Query(default=90, ge=1, le=365),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    result = await db.execute(select(Asset).where(Asset.symbol == symbol.upper()))
    if not result.scalar_one_or_none():
        raise HTTPException(status_code=404, detail=f"Asset '{symbol.upper()}' not found")

    stmt = (
        select(Price)
        .where(Price.asset_symbol == symbol.upper())
        .order_by(Price.date.desc())
        .limit(limit)
    )
    if from_date:
        stmt = stmt.where(Price.date >= from_date)
    if to_date:
        stmt = stmt.where(Price.date <= to_date)

    prices_result = await db.execute(stmt)
    prices = list(reversed(prices_result.scalars().all()))

    return [
        {
            "date":   p.date.isoformat(),
            "open":   float(p.open),
            "high":   float(p.high),
            "low":    float(p.low),
            "close":  float(p.close),
            "volume": float(p.volume) if p.volume is not None else None,
        }
        for p in prices
    ]


@router.get("/{symbol}/latest-snapshot")
async def latest_snapshot(
    symbol: str,
    db: AsyncSession = Depends(get_db),
) -> dict:
    snapshot = await get_latest_snapshot(db, symbol.upper())
    if snapshot is None:
        raise HTTPException(status_code=404, detail=f"Asset '{symbol.upper()}' not found")
    return snapshot
