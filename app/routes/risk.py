from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.services.risk_appetite_service import compute_risk_overview, compute_risk_score

router = APIRouter(prefix="/risk", tags=["risk"])


@router.get("/overview")
async def risk_overview(session: Annotated[AsyncSession, Depends(get_db)]):
    return await compute_risk_overview(session)


@router.get("/score")
async def risk_score(session: Annotated[AsyncSession, Depends(get_db)]):
    return await compute_risk_score(session)
