import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.alert import VALID_SEVERITIES
from app.schemas.alert import AlertOut
from app.services.alert_service import (
    get_alert,
    list_alerts,
    mark_all_read,
    mark_read,
)

router = APIRouter(prefix="/alerts", tags=["alerts"])


@router.get("", response_model=list[AlertOut])
async def get_alerts(
    unread: bool = Query(False, description="Return only unread alerts"),
    severity: str | None = Query(None, description="Filter by severity: low, medium, high, critical"),
    asset: str | None = Query(None, description="Filter by asset symbol"),
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
) -> list[AlertOut]:
    if severity and severity not in VALID_SEVERITIES:
        raise HTTPException(
            status_code=422,
            detail=f"Invalid severity '{severity}'. Valid: {sorted(VALID_SEVERITIES)}",
        )
    rows = await list_alerts(
        db,
        unread_only=unread,
        severity=severity,
        asset_symbol=asset,
        limit=limit,
    )
    return [AlertOut.model_validate(r) for r in rows]


@router.get("/{alert_id}", response_model=AlertOut)
async def get_alert_by_id(
    alert_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> AlertOut:
    row = await get_alert(db, alert_id)
    if not row:
        raise HTTPException(status_code=404, detail=f"Alert '{alert_id}' not found")
    return AlertOut.model_validate(row)


@router.patch("/{alert_id}/read", response_model=AlertOut)
async def read_alert(
    alert_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> AlertOut:
    row = await mark_read(db, alert_id)
    if not row:
        raise HTTPException(status_code=404, detail=f"Alert '{alert_id}' not found")
    return AlertOut.model_validate(row)


@router.patch("/read-all", response_model=dict)
async def read_all_alerts(db: AsyncSession = Depends(get_db)) -> dict:
    count = await mark_all_read(db)
    return {"marked_read": count}
