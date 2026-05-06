import logging

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.cache import cache_delete, cache_get, cache_set
from app.config import settings
from app.database import get_db
from app.schemas.market_regime import MarketRegimeOut
from app.services.alert_service import detect_regime_alerts
from app.services.insight_service import generate_insights
from app.services.regime_service import (
    detect_and_store_regime,
    get_latest_regime,
    get_regime_history,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/market-regimes", tags=["market-regimes"])


_CACHE_KEY = "market_regime:latest"


@router.post("/detect", response_model=MarketRegimeOut, status_code=201)
async def detect_regime(db: AsyncSession = Depends(get_db)) -> MarketRegimeOut:
    """
    Run regime detection against the latest available market signals and
    persist the result.  Safe to call repeatedly — each call creates a new row.
    """
    row = await detect_and_store_regime(db)

    try:
        await detect_regime_alerts(db)
    except Exception:
        logger.exception("[alerts] regime alert detection failed — continuing")

    try:
        await generate_insights(db)
    except Exception:
        logger.exception("[insights] regime insight generation failed — continuing")

    await cache_delete(_CACHE_KEY)
    return MarketRegimeOut.model_validate(row)


@router.get("/latest", response_model=MarketRegimeOut)
async def latest_regime(db: AsyncSession = Depends(get_db)) -> MarketRegimeOut:
    cached = await cache_get(_CACHE_KEY)
    if cached is not None:
        return cached

    row = await get_latest_regime(db)
    if not row:
        raise HTTPException(status_code=404, detail="No market regime has been detected yet")

    result = MarketRegimeOut.model_validate(row)
    await cache_set(_CACHE_KEY, result.model_dump(), ttl=settings.CACHE_TTL_MARKET_REGIME)
    return result


@router.get("/history", response_model=list[MarketRegimeOut])
async def regime_history(
    limit: int = Query(default=30, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
) -> list[MarketRegimeOut]:
    rows = await get_regime_history(db, limit=limit)
    return [MarketRegimeOut.model_validate(r) for r in rows]
