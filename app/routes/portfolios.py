import logging
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.schemas.decision_note import DecisionNoteOut
from app.schemas.portfolio import (
    PortfolioAnalysisOut,
    PortfolioCreate,
    PortfolioDetailOut,
    PortfolioOut,
    PositionCreate,
    PositionOut,
    PositionUpdate,
)
from app.services.action_service import generate_actions
from app.services.decision_note_service import list_notes
from app.services.portfolio_service import (
    add_position,
    analyze_portfolio,
    create_portfolio,
    delete_position,
    get_portfolio_with_positions,
    list_portfolios,
    update_position,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/portfolios", tags=["portfolios"])


# ── helpers ───────────────────────────────────────────────────────────────────

async def _get_portfolio_or_404(portfolio_id: uuid.UUID, session: AsyncSession) -> None:
    if await get_portfolio_with_positions(session, portfolio_id) is None:
        raise HTTPException(status_code=404, detail=f"Portfolio '{portfolio_id}' not found")


# ── POST /portfolios ──────────────────────────────────────────────────────────

@router.post("", response_model=PortfolioOut, status_code=status.HTTP_201_CREATED)
async def create(
    body: PortfolioCreate,
    session: Annotated[AsyncSession, Depends(get_db)],
):
    return await create_portfolio(session, body.name)


# ── GET /portfolios ───────────────────────────────────────────────────────────

@router.get("", response_model=list[PortfolioOut])
async def list_all(session: Annotated[AsyncSession, Depends(get_db)]):
    return await list_portfolios(session)


# ── GET /portfolios/{id} ──────────────────────────────────────────────────────

@router.get("/{portfolio_id}", response_model=PortfolioDetailOut)
async def get_detail(
    portfolio_id: uuid.UUID,
    session: Annotated[AsyncSession, Depends(get_db)],
):
    portfolio = await get_portfolio_with_positions(session, portfolio_id)
    if portfolio is None:
        raise HTTPException(status_code=404, detail=f"Portfolio '{portfolio_id}' not found")
    return portfolio


# ── POST /portfolios/{id}/positions ──────────────────────────────────────────

@router.post(
    "/{portfolio_id}/positions",
    response_model=PositionOut,
    status_code=status.HTTP_201_CREATED,
)
async def add_pos(
    portfolio_id: uuid.UUID,
    body: PositionCreate,
    session: Annotated[AsyncSession, Depends(get_db)],
):
    await _get_portfolio_or_404(portfolio_id, session)
    try:
        return await add_position(
            session, portfolio_id, body.asset_symbol, body.quantity, body.avg_price
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


# ── PATCH /portfolios/{id}/positions/{position_id} ────────────────────────────

@router.patch(
    "/{portfolio_id}/positions/{position_id}",
    response_model=PositionOut,
)
async def patch_pos(
    portfolio_id: uuid.UUID,
    position_id: uuid.UUID,
    body: PositionUpdate,
    session: Annotated[AsyncSession, Depends(get_db)],
):
    await _get_portfolio_or_404(portfolio_id, session)
    row = await update_position(session, position_id, body.quantity, body.avg_price)
    if row is None:
        raise HTTPException(status_code=404, detail=f"Position '{position_id}' not found")
    if row.portfolio_id != portfolio_id:
        raise HTTPException(status_code=404, detail=f"Position '{position_id}' not found")
    return row


# ── DELETE /portfolios/{id}/positions/{position_id} ───────────────────────────

@router.delete(
    "/{portfolio_id}/positions/{position_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_pos(
    portfolio_id: uuid.UUID,
    position_id: uuid.UUID,
    session: Annotated[AsyncSession, Depends(get_db)],
):
    await _get_portfolio_or_404(portfolio_id, session)
    deleted = await delete_position(session, position_id)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Position '{position_id}' not found")


# ── GET /portfolios/{id}/analysis ─────────────────────────────────────────────

@router.get("/{portfolio_id}/analysis", response_model=PortfolioAnalysisOut)
async def get_analysis(
    portfolio_id: uuid.UUID,
    session: Annotated[AsyncSession, Depends(get_db)],
):
    result = await analyze_portfolio(session, portfolio_id)
    if result is None:
        raise HTTPException(status_code=404, detail=f"Portfolio '{portfolio_id}' not found")

    try:
        await generate_actions(session, portfolio_id=portfolio_id)
    except Exception:
        logger.exception("[actions] portfolio action generation failed — continuing")

    return result


# ── GET /portfolios/{id}/notes ─────────────────────────────────────────────────

@router.get("/{portfolio_id}/notes", response_model=list[DecisionNoteOut])
async def get_portfolio_notes(
    portfolio_id: uuid.UUID,
    limit: int = Query(default=20, ge=1, le=100),
    session: Annotated[AsyncSession, Depends(get_db)] = ...,
):
    """Return decision notes attached to this portfolio."""
    await _get_portfolio_or_404(portfolio_id, session)
    return await list_notes(session, portfolio_id=portfolio_id, limit=limit)
