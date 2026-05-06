import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.market_event import VALID_EVENT_TYPES, VALID_SENTIMENTS
from app.schemas.market_event import MarketEventCreate, MarketEventOut
from app.services.event_service import create_event, list_events

router = APIRouter(prefix="/events", tags=["events"])


@router.post("", response_model=MarketEventOut, status_code=status.HTTP_201_CREATED)
async def create_market_event(
    body: MarketEventCreate,
    db: AsyncSession = Depends(get_db),
) -> MarketEventOut:
    row = await create_event(db, body)
    return MarketEventOut.model_validate(row)


@router.get("/recent", response_model=list[MarketEventOut])
async def recent_events(
    limit: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
) -> list[MarketEventOut]:
    rows = await list_events(db, limit=limit)
    return [MarketEventOut.model_validate(r) for r in rows]


@router.get("", response_model=list[MarketEventOut])
async def get_events(
    asset: str | None = Query(None, description="Filter by asset symbol (expands to relevant factors)"),
    factor: str | None = Query(None, description="Filter by factor key, e.g. fed_rate"),
    type: str | None = Query(None, description="Filter by event type", alias="type"),
    sentiment: str | None = Query(None, description="Filter by sentiment: positive, negative, neutral"),
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
) -> list[MarketEventOut]:
    if type and type not in VALID_EVENT_TYPES:
        raise HTTPException(
            status_code=422,
            detail=f"Invalid event type '{type}'. Valid: {sorted(VALID_EVENT_TYPES)}",
        )
    if sentiment and sentiment not in VALID_SENTIMENTS:
        raise HTTPException(
            status_code=422,
            detail=f"Invalid sentiment '{sentiment}'. Valid: {sorted(VALID_SENTIMENTS)}",
        )
    rows = await list_events(
        db,
        asset_symbol=asset,
        factor_key=factor,
        event_type=type,
        sentiment=sentiment,
        limit=limit,
    )
    return [MarketEventOut.model_validate(r) for r in rows]
