import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.action import VALID_ACTION_TYPES, VALID_PRIORITIES
from app.schemas.action import ActionOut
from app.services.action_service import list_actions

router = APIRouter(prefix="/actions", tags=["actions"])


@router.get("", response_model=list[ActionOut])
async def get_actions(
    asset: str | None = Query(None, description="Filter by asset symbol, e.g. BTC"),
    portfolio_id: uuid.UUID | None = Query(None, description="Filter by portfolio UUID"),
    action_type: str | None = Query(None, description="Filter by type: reduce, increase, hedge, wait, review"),
    priority: str | None = Query(None, description="Filter by priority: low, medium, high"),
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
) -> list[ActionOut]:
    if action_type and action_type not in VALID_ACTION_TYPES:
        raise HTTPException(
            status_code=422,
            detail=f"Invalid action_type '{action_type}'. Valid: {sorted(VALID_ACTION_TYPES)}",
        )
    if priority and priority not in VALID_PRIORITIES:
        raise HTTPException(
            status_code=422,
            detail=f"Invalid priority '{priority}'. Valid: {sorted(VALID_PRIORITIES)}",
        )
    rows = await list_actions(
        db,
        asset_symbol=asset,
        portfolio_id=portfolio_id,
        action_type=action_type,
        priority=priority,
        limit=limit,
    )
    return [ActionOut.model_validate(r) for r in rows]
