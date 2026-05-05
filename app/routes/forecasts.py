import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.asset import Asset
from app.models.forecast import Forecast
from app.models.forecast_explanation import ForecastExplanation
from app.schemas.forecast import ForecastOut, ForecastRequest, ForecastWithExplanationOut
from app.schemas.forecast_explanation import ForecastExplanationOut
from app.schemas.market_regime import MarketRegimeSnapshotOut
from app.services.alert_service import detect_forecast_alerts
from app.services.explanation import generate_explanation
from app.services.prediction import generate_forecast

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/forecasts", tags=["forecasts"])


# ── helpers ────────────────────────────────────────────────────────────────────

async def _assert_asset_exists(symbol: str, db: AsyncSession) -> None:
    result = await db.execute(select(Asset).where(Asset.symbol == symbol))
    if not result.scalar_one_or_none():
        raise HTTPException(status_code=404, detail=f"Asset '{symbol}' not found")


async def _get_forecast_or_404(forecast_id: uuid.UUID, db: AsyncSession) -> Forecast:
    result = await db.execute(select(Forecast).where(Forecast.id == forecast_id))
    row = result.scalar_one_or_none()
    if not row:
        raise HTTPException(status_code=404, detail=f"Forecast '{forecast_id}' not found")
    return row


# ── POST /forecasts/generate ──────────────────────────────────────────────────

@router.post("/generate", response_model=ForecastWithExplanationOut, status_code=status.HTTP_201_CREATED)
async def generate(
    body: ForecastRequest,
    db: AsyncSession = Depends(get_db),
) -> ForecastWithExplanationOut:
    await _assert_asset_exists(body.asset_symbol, db)
    try:
        forecast, ctx, regime = await generate_forecast(db, body.asset_symbol, body.horizon_days)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    explanation = await generate_explanation(db, forecast.id, ctx=ctx)

    try:
        await detect_forecast_alerts(db, forecast.asset_symbol, forecast.horizon_days)
    except Exception:
        logger.exception("[alerts] forecast alert detection failed — continuing")

    return ForecastWithExplanationOut(
        forecast=ForecastOut.model_validate(forecast),
        explanation=ForecastExplanationOut.model_validate(explanation),
        market_regime=MarketRegimeSnapshotOut.model_validate(regime) if regime else None,
    )


# ── GET /forecasts?asset=BTC&limit=20 ─────────────────────────────────────────

@router.get("", response_model=list[ForecastOut])
async def list_forecasts(
    asset: str | None = Query(None, description="Asset symbol, e.g. BTC"),
    horizon_days: int | None = Query(None, description="Filter by horizon: 7, 30, or 90"),
    limit: int = Query(default=20, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
) -> list[Forecast]:
    stmt = select(Forecast).order_by(Forecast.generated_at.desc()).limit(limit)
    if asset:
        stmt = stmt.where(Forecast.asset_symbol == asset.upper())
    if horizon_days is not None:
        if horizon_days not in {7, 30, 90}:
            raise HTTPException(status_code=422, detail="horizon_days must be 7, 30, or 90")
        stmt = stmt.where(Forecast.horizon_days == horizon_days)
    result = await db.execute(stmt)
    return result.scalars().all()


# ── GET /forecasts/latest?asset=BTC&horizon_days=7 ────────────────────────────

@router.get("/latest", response_model=ForecastOut)
async def latest_forecast(
    asset: str = Query(..., description="Asset symbol, e.g. BTC"),
    horizon_days: int = Query(7, description="Horizon in days: 7, 30, or 90"),
    db: AsyncSession = Depends(get_db),
) -> Forecast:
    if horizon_days not in {7, 30, 90}:
        raise HTTPException(status_code=422, detail="horizon_days must be 7, 30, or 90")
    result = await db.execute(
        select(Forecast)
        .where(Forecast.asset_symbol == asset.upper(), Forecast.horizon_days == horizon_days)
        .order_by(Forecast.generated_at.desc())
        .limit(1)
    )
    row = result.scalar_one_or_none()
    if not row:
        raise HTTPException(status_code=404, detail=f"No forecast for {asset.upper()} h={horizon_days}d")
    return row


# ── POST /forecasts/{forecast_id}/explanation ─────────────────────────────────

@router.post("/{forecast_id}/explanation", response_model=ForecastExplanationOut, status_code=status.HTTP_201_CREATED)
async def create_explanation(
    forecast_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> ForecastExplanation:
    await _get_forecast_or_404(forecast_id, db)
    try:
        return await generate_explanation(db, forecast_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


# ── GET /forecasts/{forecast_id}/explanation ──────────────────────────────────

@router.get("/{forecast_id}/explanation", response_model=ForecastExplanationOut)
async def get_explanation(
    forecast_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> ForecastExplanation:
    result = await db.execute(
        select(ForecastExplanation).where(ForecastExplanation.forecast_id == forecast_id)
    )
    row = result.scalar_one_or_none()
    if not row:
        raise HTTPException(status_code=404, detail=f"No explanation found for forecast '{forecast_id}'")
    return row
