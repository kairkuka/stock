import logging
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.decision_note import DecisionNote
from app.schemas.decision_note import DecisionNoteCreate, DecisionNotePatch

logger = logging.getLogger(__name__)


async def create_note(session: AsyncSession, data: DecisionNoteCreate) -> DecisionNote:
    note = DecisionNote(
        user_id=data.user_id,
        asset_symbol=data.asset_symbol,
        forecast_id=data.forecast_id,
        portfolio_id=data.portfolio_id,
        scenario_payload=data.scenario_payload,
        note_type=data.note_type,
        title=data.title,
        body=data.body,
        tags=data.tags,
        review_at=data.review_at,
    )
    session.add(note)
    await session.commit()
    await session.refresh(note)
    logger.info(
        "[decision_notes] created  id=%s  type=%s  asset=%s  forecast=%s",
        note.id, note.note_type, note.asset_symbol, note.forecast_id,
    )
    return note


async def list_notes(
    session: AsyncSession,
    asset_symbol: str | None = None,
    note_type: str | None = None,
    forecast_id: uuid.UUID | None = None,
    portfolio_id: uuid.UUID | None = None,
    user_id: uuid.UUID | None = None,
    limit: int = 50,
) -> list[DecisionNote]:
    stmt = select(DecisionNote).order_by(DecisionNote.created_at.desc()).limit(limit)
    if asset_symbol:
        stmt = stmt.where(DecisionNote.asset_symbol == asset_symbol.upper())
    if note_type:
        stmt = stmt.where(DecisionNote.note_type == note_type)
    if forecast_id:
        stmt = stmt.where(DecisionNote.forecast_id == forecast_id)
    if portfolio_id:
        stmt = stmt.where(DecisionNote.portfolio_id == portfolio_id)
    if user_id:
        stmt = stmt.where(DecisionNote.user_id == user_id)
    result = await session.execute(stmt)
    return list(result.scalars().all())


async def get_note(session: AsyncSession, note_id: uuid.UUID) -> DecisionNote | None:
    result = await session.execute(
        select(DecisionNote).where(DecisionNote.id == note_id)
    )
    return result.scalar_one_or_none()


async def update_note(
    session: AsyncSession,
    note_id: uuid.UUID,
    patch: DecisionNotePatch,
) -> DecisionNote | None:
    note = await get_note(session, note_id)
    if note is None:
        return None

    changed = False
    if patch.note_type is not None:
        note.note_type = patch.note_type
        changed = True
    if patch.title is not None:
        note.title = patch.title
        changed = True
    if patch.body is not None:
        note.body = patch.body
        changed = True
    if patch.tags is not None:
        note.tags = patch.tags
        changed = True
    if patch.review_at is not None or "review_at" in patch.model_fields_set:
        note.review_at = patch.review_at
        changed = True
    if patch.scenario_payload is not None or "scenario_payload" in patch.model_fields_set:
        note.scenario_payload = patch.scenario_payload
        changed = True

    if changed:
        note.updated_at = datetime.now(tz=timezone.utc)
        await session.commit()
        await session.refresh(note)
        logger.info("[decision_notes] updated  id=%s", note_id)

    return note


async def delete_note(session: AsyncSession, note_id: uuid.UUID) -> bool:
    note = await get_note(session, note_id)
    if note is None:
        return False
    await session.delete(note)
    await session.commit()
    logger.info("[decision_notes] deleted  id=%s", note_id)
    return True


async def get_review_due(
    session: AsyncSession,
    limit: int = 50,
) -> list[DecisionNote]:
    """Return notes whose review_at is in the past (overdue for review)."""
    now = datetime.now(tz=timezone.utc)
    result = await session.execute(
        select(DecisionNote)
        .where(DecisionNote.review_at <= now)
        .order_by(DecisionNote.review_at.asc())
        .limit(limit)
    )
    return list(result.scalars().all())


async def get_notes_for_asset(
    session: AsyncSession,
    asset_symbol: str,
    limit: int = 10,
) -> list[dict[str, Any]]:
    """Lightweight helper for embedding notes in asset detail responses."""
    notes = await list_notes(session, asset_symbol=asset_symbol, limit=limit)
    return [
        {
            "id":         str(n.id),
            "note_type":  n.note_type,
            "title":      n.title,
            "body":       n.body,
            "tags":       n.tags,
            "review_at":  n.review_at.isoformat() if n.review_at else None,
            "created_at": n.created_at.isoformat(),
            "updated_at": n.updated_at.isoformat(),
        }
        for n in notes
    ]


async def get_notes_for_forecast(
    session: AsyncSession,
    forecast_id: uuid.UUID,
    limit: int = 10,
) -> list[dict[str, Any]]:
    """Lightweight helper for embedding notes in forecast responses."""
    notes = await list_notes(session, forecast_id=forecast_id, limit=limit)
    return [
        {
            "id":         str(n.id),
            "note_type":  n.note_type,
            "title":      n.title,
            "body":       n.body,
            "tags":       n.tags,
            "review_at":  n.review_at.isoformat() if n.review_at else None,
            "created_at": n.created_at.isoformat(),
            "updated_at": n.updated_at.isoformat(),
        }
        for n in notes
    ]


async def get_notes_for_portfolio(
    session: AsyncSession,
    portfolio_id: uuid.UUID,
    limit: int = 10,
) -> list[dict[str, Any]]:
    """Lightweight helper for embedding notes in portfolio responses."""
    notes = await list_notes(session, portfolio_id=portfolio_id, limit=limit)
    return [
        {
            "id":         str(n.id),
            "note_type":  n.note_type,
            "title":      n.title,
            "body":       n.body,
            "tags":       n.tags,
            "review_at":  n.review_at.isoformat() if n.review_at else None,
            "created_at": n.created_at.isoformat(),
            "updated_at": n.updated_at.isoformat(),
        }
        for n in notes
    ]
