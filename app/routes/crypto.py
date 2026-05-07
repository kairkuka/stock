"""Crypto-specific endpoints: overview, market structure, derivatives, flows, regime."""
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.price import Price
from app.services.crypto_derivatives_service import (
    get_derivatives_overview,
    get_funding_rates,
    get_liquidations,
    get_open_interest,
)
from app.services.crypto_flows_service import (
    get_etf_flows,
    get_exchange_flows,
    get_flows_overview,
    get_stablecoin_supply,
)
from app.services.crypto_market_service import (
    get_crypto_market_structure,
    get_crypto_overview,
)
from app.services.crypto_regime_service import detect_crypto_regime

router = APIRouter(prefix="/crypto", tags=["crypto"])


# ── Overview / market structure ───────────────────────────────────────────────

@router.get("/overview")
async def crypto_overview(session: Annotated[AsyncSession, Depends(get_db)]):
    return await get_crypto_overview(session)


@router.get("/market-structure")
async def crypto_market_structure(session: Annotated[AsyncSession, Depends(get_db)]):
    return await get_crypto_market_structure(session)


@router.get("/history")
async def crypto_history(
    session: Annotated[AsyncSession, Depends(get_db)],
    asset: str = Query(..., description="Crypto symbol, e.g. BTC or ETH"),
    from_date: date | None = Query(None, alias="from"),
    to_date: date | None = Query(None, alias="to"),
):
    sym = asset.upper()
    if sym not in {"BTC", "ETH"}:
        raise HTTPException(status_code=400, detail="asset must be BTC or ETH")
    stmt = select(Price.date, Price.open, Price.high, Price.low, Price.close, Price.volume).where(
        Price.asset_symbol == sym
    )
    if from_date:
        stmt = stmt.where(Price.date >= from_date)
    if to_date:
        stmt = stmt.where(Price.date <= to_date)
    stmt = stmt.order_by(Price.date.asc())
    rows = (await session.execute(stmt)).all()
    return {
        "asset": sym,
        "history": [
            {"date": r[0].isoformat(), "open": float(r[1]), "high": float(r[2]),
             "low": float(r[3]), "close": float(r[4]),
             "volume": float(r[5]) if r[5] is not None else None}
            for r in rows
        ],
    }


# ── Derivatives ───────────────────────────────────────────────────────────────

@router.get("/derivatives")
async def crypto_derivatives(session: Annotated[AsyncSession, Depends(get_db)]):
    return await get_derivatives_overview(session)


@router.get("/funding-rates")
async def crypto_funding_rates(
    session: Annotated[AsyncSession, Depends(get_db)],
    asset: str = Query("BTC"),
):
    if asset.upper() not in {"BTC", "ETH"}:
        raise HTTPException(status_code=400, detail="asset must be BTC or ETH")
    return await get_funding_rates(session, asset)


@router.get("/open-interest")
async def crypto_open_interest(
    session: Annotated[AsyncSession, Depends(get_db)],
    asset: str = Query("BTC"),
):
    if asset.upper() not in {"BTC", "ETH"}:
        raise HTTPException(status_code=400, detail="asset must be BTC or ETH")
    return await get_open_interest(session, asset)


@router.get("/liquidations")
async def crypto_liquidations(session: Annotated[AsyncSession, Depends(get_db)]):
    return await get_liquidations(session)


# ── Flows ─────────────────────────────────────────────────────────────────────

@router.get("/flows")
async def crypto_flows(session: Annotated[AsyncSession, Depends(get_db)]):
    return await get_flows_overview(session)


@router.get("/etf-flows")
async def crypto_etf_flows(session: Annotated[AsyncSession, Depends(get_db)]):
    return await get_etf_flows(session)


@router.get("/exchange-flows")
async def crypto_exchange_flows(
    session: Annotated[AsyncSession, Depends(get_db)],
    asset: str = Query("BTC"),
):
    if asset.upper() not in {"BTC", "ETH"}:
        raise HTTPException(status_code=400, detail="asset must be BTC or ETH")
    return await get_exchange_flows(session, asset)


@router.get("/stablecoin-supply")
async def crypto_stablecoin_supply(session: Annotated[AsyncSession, Depends(get_db)]):
    return await get_stablecoin_supply(session)


# ── Crypto-specific regime ────────────────────────────────────────────────────

@router.get("/regime/latest")
async def crypto_regime_latest(session: Annotated[AsyncSession, Depends(get_db)]):
    return await detect_crypto_regime(session)


@router.post("/regime/detect")
async def crypto_regime_detect(session: Annotated[AsyncSession, Depends(get_db)]):
    """Recompute regime now (currently identical to /latest — no persistence layer)."""
    return await detect_crypto_regime(session)


@router.get("/regime/history")
async def crypto_regime_history():
    """Stub — regime history persistence not yet implemented."""
    return {
        "history": [],
        "missing_data": ["regime_history_persistence"],
        "explanation": (
            "Crypto regime detection currently runs on-demand and is not "
            "persisted between calls. Persistence layer pending."
        ),
    }
