"""CryptoMarketService — BTC/ETH overview + market structure summary.

All values come from the existing prices table + macro_factors. Crypto-native
metrics that have no provider configured (dominance, ETH/BTC ratio computed,
market cap) return null with a `missing_data` reason.
"""
from __future__ import annotations

import logging
import math
from datetime import date, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.price import Price
from app.services.macro_reader import (
    get_macro_latest,
    get_price_latest,
    get_price_momentum,
)

logger = logging.getLogger(__name__)


async def _realized_volatility_30d(session: AsyncSession, symbol: str) -> float | None:
    """Annualised realised volatility of daily log returns over the last 30 days."""
    cutoff = date.today() - timedelta(days=45)
    rows = (await session.execute(
        select(Price.date, Price.close)
        .where(Price.asset_symbol == symbol, Price.date >= cutoff)
        .order_by(Price.date.asc())
    )).all()
    closes = [float(r[1]) for r in rows][-31:]  # need 31 prices for 30 returns
    if len(closes) < 10:
        return None
    rets: list[float] = []
    for i in range(1, len(closes)):
        if closes[i - 1] > 0:
            rets.append(math.log(closes[i] / closes[i - 1]))
    if len(rets) < 5:
        return None
    mean = sum(rets) / len(rets)
    var = sum((r - mean) ** 2 for r in rets) / max(len(rets) - 1, 1)
    return math.sqrt(var * 365.0) * 100.0


async def get_crypto_overview(session: AsyncSession) -> dict[str, Any]:
    """Return BTC/ETH overview + market structure summary."""
    btc = await get_price_latest(session, "BTC")
    eth = await get_price_latest(session, "ETH")

    btc_mom_7 = await get_price_momentum(session, "BTC", 7)
    btc_mom_30 = await get_price_momentum(session, "BTC", 30)
    eth_mom_7 = await get_price_momentum(session, "ETH", 7)
    eth_mom_30 = await get_price_momentum(session, "ETH", 30)

    btc_rv = await _realized_volatility_30d(session, "BTC")
    eth_rv = await _realized_volatility_30d(session, "ETH")

    # Compute ETH/BTC ratio if both present
    eth_btc_ratio: float | None = None
    if btc and eth and btc["close"]:
        eth_btc_ratio = eth["close"] / btc["close"]

    # Crypto-native series we don't yet ingest — return as missing
    dominance = await get_macro_latest(session, "btc_dominance")
    total_mcap = await get_macro_latest(session, "total_crypto_market_cap")
    altcoin_mcap = await get_macro_latest(session, "altcoin_market_cap")

    missing: list[str] = []
    if not btc:
        missing.append("BTC price")
    if not eth:
        missing.append("ETH price")
    if dominance.missing:
        missing.append("btc_dominance")
    if total_mcap.missing:
        missing.append("total_crypto_market_cap")

    structure_bits = []
    if btc_mom_30 is not None:
        structure_bits.append(f"BTC 30d {btc_mom_30:+.1f}%")
    if eth_mom_30 is not None:
        structure_bits.append(f"ETH 30d {eth_mom_30:+.1f}%")
    if eth_btc_ratio is not None:
        structure_bits.append(f"ETH/BTC {eth_btc_ratio:.4f}")
    if btc_rv is not None:
        structure_bits.append(f"BTC RV30 {btc_rv:.1f}%")

    structure = " · ".join(structure_bits) if structure_bits else "Insufficient price history."

    return {
        "btc": {
            **(btc or {"symbol": "BTC", "close": None, "change_pct": None, "date": None}),
            "momentum_7d_pct": btc_mom_7,
            "momentum_30d_pct": btc_mom_30,
            "realized_volatility_30d_pct": btc_rv,
        },
        "eth": {
            **(eth or {"symbol": "ETH", "close": None, "change_pct": None, "date": None}),
            "momentum_7d_pct": eth_mom_7,
            "momentum_30d_pct": eth_mom_30,
            "realized_volatility_30d_pct": eth_rv,
        },
        "market_structure": {
            "eth_btc_ratio": eth_btc_ratio,
            "btc_dominance_pct": dominance.value,
            "total_crypto_market_cap_usd_bn": total_mcap.value,
            "altcoin_market_cap_usd_bn": altcoin_mcap.value,
            "summary": structure,
        },
        "missing_data": missing,
    }


async def get_crypto_market_structure(session: AsyncSession) -> dict[str, Any]:
    """Subset focused on market structure only."""
    full = await get_crypto_overview(session)
    return {
        "market_structure": full["market_structure"],
        "missing_data": [m for m in full["missing_data"]
                         if m in ("btc_dominance", "total_crypto_market_cap")],
    }
