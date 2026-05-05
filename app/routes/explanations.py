from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.forecast import Forecast
from app.models.forecast_explanation import ForecastExplanation
from app.schemas.forecast_explanation import ForecastExplanationOut

router = APIRouter(prefix="/explanations", tags=["explanations"])


@router.get("/latest", response_model=ForecastExplanationOut)
async def latest_explanation(
    asset: str = Query(..., description="Asset symbol, e.g. BTC"),
    horizon_days: int = Query(7, description="Horizon in days: 7, 30, or 90"),
    db: AsyncSession = Depends(get_db),
) -> ForecastExplanation:
    if horizon_days not in {7, 30, 90}:
        raise HTTPException(status_code=422, detail="horizon_days must be 7, 30, or 90")

    # Join through the forecast to filter by horizon and pick the most recent.
    result = await db.execute(
        select(ForecastExplanation)
        .join(Forecast, ForecastExplanation.forecast_id == Forecast.id)
        .where(
            ForecastExplanation.asset_symbol == asset.upper(),
            Forecast.horizon_days == horizon_days,
        )
        .order_by(Forecast.generated_at.desc())
        .limit(1)
    )
    row = result.scalar_one_or_none()
    if not row:
        raise HTTPException(
            status_code=404,
            detail=f"No explanation found for {asset.upper()} h={horizon_days}d",
        )
    return row
