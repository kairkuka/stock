from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.schemas.backtest import BacktestMetricsOut, EvaluateDueOut, EvaluationOut
from app.services.backtest_service import (
    evaluate_due_forecasts,
    get_backtest_metrics,
    list_evaluations,
)

router = APIRouter(prefix="/backtests", tags=["backtests"])


@router.post("/evaluate-due", response_model=EvaluateDueOut)
async def run_evaluate_due(session: Annotated[AsyncSession, Depends(get_db)]):
    result = await evaluate_due_forecasts(session)
    return EvaluateDueOut(
        evaluated=result["evaluated"],
        skipped_no_price=result["skipped_no_price"],
        already_done=0,
    )


@router.get("/evaluations", response_model=list[EvaluationOut])
async def get_evaluations(
    session: Annotated[AsyncSession, Depends(get_db)],
    asset: Annotated[str | None, Query(description="Filter by asset symbol")] = None,
    horizon_days: Annotated[int | None, Query(description="Filter by horizon days")] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
):
    rows = await list_evaluations(session, asset_symbol=asset, horizon_days=horizon_days, limit=limit)
    return rows


@router.get("/metrics", response_model=BacktestMetricsOut)
async def get_metrics(
    session: Annotated[AsyncSession, Depends(get_db)],
    asset: Annotated[str | None, Query(description="Filter by asset symbol")] = None,
    horizon_days: Annotated[int | None, Query(description="Filter by horizon days")] = None,
):
    return await get_backtest_metrics(session, asset_symbol=asset, horizon_days=horizon_days)
