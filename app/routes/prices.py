from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.price import Price
from app.schemas.price import PriceOut

router = APIRouter(prefix="/prices", tags=["prices"])


@router.get("", response_model=list[PriceOut])
async def get_prices(
    asset: str = Query(..., description="Asset symbol, e.g. BTC"),
    from_date: date | None = Query(None, alias="from", description="Start date YYYY-MM-DD"),
    to_date: date | None = Query(None, alias="to", description="End date YYYY-MM-DD"),
    db: AsyncSession = Depends(get_db),
) -> list[Price]:
    stmt = select(Price).where(Price.asset_symbol == asset.upper())

    if from_date:
        stmt = stmt.where(Price.date >= from_date)
    if to_date:
        stmt = stmt.where(Price.date <= to_date)

    stmt = stmt.order_by(Price.date.asc())
    result = await db.execute(stmt)
    rows = result.scalars().all()

    if not rows:
        raise HTTPException(status_code=404, detail=f"No prices found for asset '{asset}'")

    return rows
