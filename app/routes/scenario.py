import logging

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.limiter import limiter
from app.schemas.scenario import ScenarioOut, ScenarioRequest
from app.services.scenario_service import simulate_scenario

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/scenario", tags=["scenario"])


@router.post("", response_model=ScenarioOut)
@limiter.limit(settings.RATE_LIMIT_SCENARIO)
async def run_scenario(
    request: Request,
    body: ScenarioRequest,
    db: AsyncSession = Depends(get_db),
) -> ScenarioOut:
    """
    Simulate how changes in macro factors affect the forecast for an asset.

    `overrides` is a map of factor_key → relative delta (e.g. `{"fed_rate": 0.01}`
    means "simulate as if the Fed rate is 1% higher").  Values must be within ±50%.
    """
    try:
        return await simulate_scenario(db, body)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
