from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.cache import cache_get, cache_set
from app.config import settings
from app.database import get_db
from app.services.dashboard_service import get_dashboard

router = APIRouter(prefix="/dashboard", tags=["dashboard"])

_CACHE_KEY = "dashboard:global"


@router.get("", response_model=list[dict])
async def dashboard(db: AsyncSession = Depends(get_db)) -> list[dict]:
    """
    One entry per asset: latest price with daily change % and all available
    forecasts (7d / 30d / 90d).
    """
    cached = await cache_get(_CACHE_KEY)
    if cached is not None:
        return cached

    result = await get_dashboard(db)
    await cache_set(_CACHE_KEY, result, ttl=settings.CACHE_TTL_DASHBOARD)
    return result
