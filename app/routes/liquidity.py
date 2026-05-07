from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.macro_factor import MacroFactor
from app.services.liquidity_service import (
    compute_liquidity_overview,
    compute_liquidity_score,
)

router = APIRouter(prefix="/liquidity", tags=["liquidity"])

_LIQUIDITY_KEYS = ["m2", "fed_balance_sheet", "reverse_repo", "bank_reserves", "dxy"]


@router.get("/overview")
async def liquidity_overview(session: Annotated[AsyncSession, Depends(get_db)]):
    return await compute_liquidity_overview(session)


@router.get("/score")
async def liquidity_score(session: Annotated[AsyncSession, Depends(get_db)]):
    return await compute_liquidity_score(session)


@router.get("/history")
async def liquidity_history(
    session: Annotated[AsyncSession, Depends(get_db)],
    factor: str | None = Query(None, description="Optional single factor; default = all liquidity inputs"),
    from_date: date | None = Query(None, alias="from"),
    to_date: date | None = Query(None, alias="to"),
):
    keys = [factor] if factor else _LIQUIDITY_KEYS
    series: dict = {}
    for k in keys:
        stmt = select(MacroFactor.date, MacroFactor.value, MacroFactor.source).where(MacroFactor.factor_key == k)
        if from_date:
            stmt = stmt.where(MacroFactor.date >= from_date)
        if to_date:
            stmt = stmt.where(MacroFactor.date <= to_date)
        stmt = stmt.order_by(MacroFactor.date.asc())
        rows = (await session.execute(stmt)).all()
        series[k] = [{"date": r[0].isoformat(), "value": float(r[1]), "source": r[2]} for r in rows]
    return {"series": series}
