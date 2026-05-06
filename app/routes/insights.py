from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.insight import VALID_INSIGHT_TYPES, VALID_SEVERITIES
from app.schemas.insight import InsightOut
from app.services.insight_service import list_insights

router = APIRouter(prefix="/insights", tags=["insights"])


@router.get("", response_model=list[InsightOut])
async def get_insights(
    asset: str | None = Query(None, description="Filter by asset symbol, e.g. BTC"),
    severity: str | None = Query(None, description="Filter by severity: low, medium, high"),
    type: str | None = Query(None, description="Filter by insight type", alias="type"),
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
) -> list[InsightOut]:
    if severity and severity not in VALID_SEVERITIES:
        raise HTTPException(
            status_code=422,
            detail=f"Invalid severity '{severity}'. Valid: {sorted(VALID_SEVERITIES)}",
        )
    if type and type not in VALID_INSIGHT_TYPES:
        raise HTTPException(
            status_code=422,
            detail=f"Invalid insight type '{type}'. Valid: {sorted(VALID_INSIGHT_TYPES)}",
        )
    rows = await list_insights(
        db,
        asset_symbol=asset,
        severity=severity,
        insight_type=type,
        limit=limit,
    )
    return [InsightOut.model_validate(r) for r in rows]
