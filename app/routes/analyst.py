from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.limiter import limiter
from app.schemas.analyst import AnalystRequest, AnalystResponse, AnalystSourcesOut
from app.services.analyst_service import answer_question

router = APIRouter(prefix="/analyst", tags=["analyst"])


@router.post("/ask", response_model=AnalystResponse)
@limiter.limit(settings.RATE_LIMIT_ANALYST)
async def ask(
    request: Request,
    body: AnalystRequest,
    session: Annotated[AsyncSession, Depends(get_db)],
):
    try:
        result = await answer_question(session, body)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    return AnalystResponse(
        question=result["question"],
        question_type=result["question_type"],
        answer=result["answer"],
        sources=AnalystSourcesOut(**result["sources"]),
        suggested_followups=result["suggested_followups"],
        ai_mode=result["ai_mode"],
    )
