"""
Health-check endpoints.

GET /health           — liveness probe (no DB touch)
GET /health/db        — DB round-trip latency
GET /health/services  — DB + cache + scheduler status
"""

from __future__ import annotations

import time
from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.cache import cache_health
from app.database import get_db

router = APIRouter(prefix="/health", tags=["ops"])


@router.get("", summary="Liveness probe")
async def health() -> dict:
    return {"status": "ok", "version": "1.0.0"}


@router.get("/db", summary="Database connectivity")
async def health_db(
    db: Annotated[AsyncSession, Depends(get_db)],
) -> JSONResponse:
    t0 = time.monotonic()
    try:
        await db.execute(text("SELECT 1"))
        latency_ms = round((time.monotonic() - t0) * 1000, 2)
        return JSONResponse({"status": "ok", "latency_ms": latency_ms})
    except Exception as exc:
        latency_ms = round((time.monotonic() - t0) * 1000, 2)
        return JSONResponse(
            status_code=503,
            content={"status": "error", "error": str(exc), "latency_ms": latency_ms},
        )


@router.get("/services", summary="All services status")
async def health_services(
    db: Annotated[AsyncSession, Depends(get_db)],
) -> JSONResponse:
    # DB
    db_status = "ok"
    db_latency = None
    t0 = time.monotonic()
    try:
        await db.execute(text("SELECT 1"))
        db_latency = round((time.monotonic() - t0) * 1000, 2)
    except Exception as exc:
        db_status = f"error: {exc}"

    # Cache
    cache_status = await cache_health()

    # Scheduler — import here to avoid circular imports at module load.
    from app.main import _scheduler  # noqa: PLC0415

    scheduler_status = "running" if (_scheduler and _scheduler.running) else "stopped"

    overall = "ok" if (db_status == "ok") else "degraded"

    payload = {
        "status":    overall,
        "db":        {"status": db_status, "latency_ms": db_latency},
        "cache":     {"backend": cache_status},
        "scheduler": {"status": scheduler_status},
    }

    return JSONResponse(
        status_code=200 if overall == "ok" else 503,
        content=payload,
    )
