import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.schemas.decision_note import DecisionNoteCreate, DecisionNoteOut, DecisionNotePatch
from app.services.decision_note_service import (
    create_note,
    delete_note,
    get_note,
    get_review_due,
    list_notes,
    update_note,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/decision-notes", tags=["decision-notes"])


# ── POST /decision-notes ──────────────────────────────────────────────────────

@router.post("", response_model=DecisionNoteOut, status_code=status.HTTP_201_CREATED)
async def create_decision_note(
    body: DecisionNoteCreate,
    db: AsyncSession = Depends(get_db),
) -> DecisionNoteOut:
    return await create_note(db, body)


# ── GET /decision-notes/review-due  (MUST be before /{id}) ───────────────────

@router.get("/review-due", response_model=list[DecisionNoteOut])
async def review_due(
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
) -> list[DecisionNoteOut]:
    """Return notes whose review_at timestamp is in the past."""
    return await get_review_due(db, limit=limit)


# ── GET /decision-notes ───────────────────────────────────────────────────────

@router.get("", response_model=list[DecisionNoteOut])
async def list_decision_notes(
    asset:        str | None       = Query(None, description="Filter by asset symbol, e.g. BTC"),
    type:         str | None       = Query(None, alias="type", description="Filter by note_type"),
    forecast_id:  uuid.UUID | None = Query(None),
    portfolio_id: uuid.UUID | None = Query(None),
    user_id:      uuid.UUID | None = Query(None),
    limit:        int              = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
) -> list[DecisionNoteOut]:
    return await list_notes(
        db,
        asset_symbol=asset,
        note_type=type,
        forecast_id=forecast_id,
        portfolio_id=portfolio_id,
        user_id=user_id,
        limit=limit,
    )


# ── GET /decision-notes/{id} ──────────────────────────────────────────────────

@router.get("/{note_id}", response_model=DecisionNoteOut)
async def get_decision_note(
    note_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> DecisionNoteOut:
    note = await get_note(db, note_id)
    if note is None:
        raise HTTPException(status_code=404, detail=f"Decision note '{note_id}' not found")
    return note


# ── PATCH /decision-notes/{id} ────────────────────────────────────────────────

@router.patch("/{note_id}", response_model=DecisionNoteOut)
async def patch_decision_note(
    note_id: uuid.UUID,
    body: DecisionNotePatch,
    db: AsyncSession = Depends(get_db),
) -> DecisionNoteOut:
    note = await update_note(db, note_id, body)
    if note is None:
        raise HTTPException(status_code=404, detail=f"Decision note '{note_id}' not found")
    return note


# ── DELETE /decision-notes/{id} ───────────────────────────────────────────────

@router.delete("/{note_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_decision_note(
    note_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> None:
    deleted = await delete_note(db, note_id)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Decision note '{note_id}' not found")
