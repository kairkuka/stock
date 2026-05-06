from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.services.review_service import (
    generate_review_summary,
    get_accuracy_vs_confidence,
    get_mistakes,
)

router = APIRouter(prefix="/reviews", tags=["reviews"])


# ── GET /reviews/summary ──────────────────────────────────────────────────────

@router.get("/summary")
async def review_summary(
    asset: str | None = Query(None, description="Filter by asset symbol, e.g. BTC"),
    db: AsyncSession = Depends(get_db),
):
    """
    Return a full review summary: direction accuracy, mistake patterns, calibration,
    data-driven lessons, and decision notes that are due for review.
    """
    symbol = asset.strip().upper() if asset else None
    return await generate_review_summary(db, asset_symbol=symbol)


# ── GET /reviews/mistakes ─────────────────────────────────────────────────────

@router.get("/mistakes")
async def review_mistakes(
    asset: str | None = Query(None, description="Filter by asset symbol"),
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
):
    """
    Return high-confidence wrong forecasts and decision notes tagged as mistakes.
    """
    symbol = asset.strip().upper() if asset else None
    return await get_mistakes(db, asset_symbol=symbol, limit=limit)


# ── GET /reviews/accuracy-vs-confidence ──────────────────────────────────────

@router.get("/accuracy-vs-confidence")
async def accuracy_vs_confidence(
    asset: str | None = Query(None, description="Filter by asset symbol"),
    db: AsyncSession = Depends(get_db),
):
    """
    Return a bucketed breakdown of forecast accuracy by confidence level.
    Reveals whether high-confidence forecasts are actually more accurate.
    """
    symbol = asset.strip().upper() if asset else None
    return await get_accuracy_vs_confidence(db, asset_symbol=symbol)
