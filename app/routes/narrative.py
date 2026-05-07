from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.asset import Asset
from app.services.narrative_service import build_market_narrative
from app.services.regime_transition_service import detect_regime_transition

router = APIRouter(tags=["narrative"])


@router.get("/narrative")
async def get_narrative(
    session: Annotated[AsyncSession, Depends(get_db)],
    asset: str = Query(..., description="Asset symbol, e.g. BTC"),
):
    sym = asset.upper()
    result = await session.execute(select(Asset).where(Asset.symbol == sym))
    if result.scalar_one_or_none() is None:
        raise HTTPException(status_code=404, detail=f"Asset '{sym}' not found.")

    return await build_market_narrative(session, sym)


@router.get("/regime/transitions")
async def get_regime_transitions(
    session: Annotated[AsyncSession, Depends(get_db)],
):
    return await detect_regime_transition(session)
