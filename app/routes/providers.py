"""Provider health endpoint.

GET /providers/health — returns per-provider success rate, latency, and last error
                        accumulated since process start.
"""
from __future__ import annotations

from fastapi import APIRouter

from app.services.providers.metrics import all_stats
from app.services.providers.symbols import MACRO_SYMBOLS, PRICE_SYMBOLS

router = APIRouter(prefix="/providers", tags=["providers"])


@router.get("/health")
async def providers_health() -> list[dict]:
    """Return in-process health metrics for every provider seen so far."""
    stats = all_stats()

    return [
        {
            "provider":        s.provider,
            "success_rate":    round(s.success_rate, 4),
            "avg_latency_ms":  round(s.avg_latency_ms, 1),
            "success_count":   s.success_count,
            "error_count":     s.error_count,
            "empty_count":     s.empty_count,
            "total_calls":     s.total_calls,
            "last_error":      s.last_error,
            "last_checked_at": s.last_checked_at.isoformat() if s.last_checked_at else None,
        }
        for s in sorted(stats, key=lambda x: x.provider)
    ]


@router.get("/symbols")
async def providers_symbols() -> dict:
    """Return the full symbol registry (read-only, for debugging)."""
    return {
        "price_symbols": {
            sym: dict(tickers) for sym, tickers in PRICE_SYMBOLS.items()
        },
        "macro_symbols": {
            key: dict(ids) for key, ids in MACRO_SYMBOLS.items()
        },
    }
