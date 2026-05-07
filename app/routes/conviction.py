from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.asset import Asset
from app.services.conviction_service import build_conviction_score

router = APIRouter(prefix="/conviction", tags=["conviction"])


@router.get("")
async def get_conviction(
    session: Annotated[AsyncSession, Depends(get_db)],
    asset: str = Query(..., description="Asset symbol, e.g. BTC"),
    horizon_days: int = Query(7, ge=1, le=365),
):
    sym = asset.upper()
    result = await session.execute(select(Asset).where(Asset.symbol == sym))
    if result.scalar_one_or_none() is None:
        raise HTTPException(status_code=404, detail=f"Asset '{sym}' not found.")

    return await build_conviction_score(session, sym, horizon_days)
