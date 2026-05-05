from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.macro_factor import MacroFactor
from app.schemas.macro_factor import MacroFactorOut

router = APIRouter(prefix="/macro", tags=["macro"])


@router.get("", response_model=list[MacroFactorOut])
async def get_macro(
    factor: str = Query(..., description="Factor key, e.g. fed_rate"),
    from_date: date | None = Query(None, alias="from", description="Start date YYYY-MM-DD"),
    to_date: date | None = Query(None, alias="to", description="End date YYYY-MM-DD"),
    db: AsyncSession = Depends(get_db),
) -> list[MacroFactor]:
    stmt = select(MacroFactor).where(MacroFactor.factor_key == factor.lower())

    if from_date:
        stmt = stmt.where(MacroFactor.date >= from_date)
    if to_date:
        stmt = stmt.where(MacroFactor.date <= to_date)

    stmt = stmt.order_by(MacroFactor.date.asc())
    result = await db.execute(stmt)
    rows = result.scalars().all()

    if not rows:
        raise HTTPException(status_code=404, detail=f"No data found for factor '{factor}'")

    return rows
