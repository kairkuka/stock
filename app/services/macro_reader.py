"""Shared helpers for reading macro_factors and prices from the DB.

Used by liquidity, risk_appetite, crypto_market and crypto_regime services so
that they share consistent missing-data semantics.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import Iterable

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.macro_factor import MacroFactor
from app.models.price import Price

logger = logging.getLogger(__name__)


@dataclass
class MacroLatest:
    factor_key: str
    value: float | None
    previous_value: float | None
    change: float | None
    change_pct: float | None
    trend: str  # "up" | "down" | "flat" | "unknown"
    as_of: date | None
    missing: bool

    @classmethod
    def missing_for(cls, key: str, reason: str = "no data") -> "MacroLatest":
        m = cls(
            factor_key=key,
            value=None, previous_value=None, change=None, change_pct=None,
            trend="unknown", as_of=None, missing=True,
        )
        m._reason = reason  # type: ignore[attr-defined]
        return m


def _trend(change: float | None, eps: float = 0.0001) -> str:
    if change is None:
        return "unknown"
    if change > eps:
        return "up"
    if change < -eps:
        return "down"
    return "flat"


async def get_macro_latest(session: AsyncSession, key: str) -> MacroLatest:
    """Return the most recent macro_factors row for `key` plus the prior row.

    Returns MacroLatest.missing=True if no data exists for the key.
    """
    stmt = (
        select(MacroFactor.value, MacroFactor.date)
        .where(MacroFactor.factor_key == key)
        .order_by(MacroFactor.date.desc())
        .limit(2)
    )
    rows = (await session.execute(stmt)).all()
    if not rows:
        return MacroLatest.missing_for(key)

    latest_v, latest_d = float(rows[0][0]), rows[0][1]
    prev_v = float(rows[1][0]) if len(rows) > 1 else None
    change = (latest_v - prev_v) if prev_v is not None else None
    change_pct = (change / prev_v * 100.0) if (prev_v not in (None, 0.0)) else None

    return MacroLatest(
        factor_key=key,
        value=latest_v,
        previous_value=prev_v,
        change=change,
        change_pct=change_pct,
        trend=_trend(change),
        as_of=latest_d,
        missing=False,
    )


async def get_macro_latest_many(
    session: AsyncSession, keys: Iterable[str],
) -> dict[str, MacroLatest]:
    """Bulk-fetch latest values for many factor_keys."""
    out: dict[str, MacroLatest] = {}
    for k in keys:
        out[k] = await get_macro_latest(session, k)
    return out


async def get_macro_yoy_change(
    session: AsyncSession, key: str, lookback_days: int = 365,
) -> float | None:
    """Return YoY % change for a macro factor, or None if not enough data."""
    cutoff = date.today() - timedelta(days=lookback_days + 30)
    stmt = (
        select(MacroFactor.value, MacroFactor.date)
        .where(MacroFactor.factor_key == key, MacroFactor.date >= cutoff)
        .order_by(MacroFactor.date.asc())
    )
    rows = (await session.execute(stmt)).all()
    if len(rows) < 2:
        return None
    latest_v = float(rows[-1][0])
    target_date = rows[-1][1] - timedelta(days=lookback_days)
    # Find the row closest to target_date (search from start)
    base_v: float | None = None
    for v, d in rows:
        if d <= target_date:
            base_v = float(v)
        else:
            break
    if base_v is None or base_v == 0:
        return None
    return (latest_v - base_v) / base_v * 100.0


async def get_price_momentum(
    session: AsyncSession, symbol: str, lookback_days: int = 30,
) -> float | None:
    """Return % change in close price over the given lookback window."""
    cutoff = date.today() - timedelta(days=lookback_days + 14)
    stmt = (
        select(Price.close, Price.date)
        .where(Price.asset_symbol == symbol, Price.date >= cutoff)
        .order_by(Price.date.asc())
    )
    rows = (await session.execute(stmt)).all()
    if len(rows) < 2:
        return None
    latest = float(rows[-1][0])
    target_date = rows[-1][1] - timedelta(days=lookback_days)
    base: float | None = None
    for v, d in rows:
        if d <= target_date:
            base = float(v)
        else:
            break
    if base is None or base == 0:
        return None
    return (latest - base) / base * 100.0


async def get_price_latest(session: AsyncSession, symbol: str) -> dict | None:
    """Return latest price + 1-day change for an asset."""
    stmt = (
        select(Price.date, Price.close)
        .where(Price.asset_symbol == symbol)
        .order_by(Price.date.desc())
        .limit(2)
    )
    rows = (await session.execute(stmt)).all()
    if not rows:
        return None
    latest = float(rows[0][1])
    prev = float(rows[1][1]) if len(rows) > 1 else None
    change_pct = ((latest - prev) / prev * 100.0) if (prev not in (None, 0.0)) else None
    return {
        "symbol": symbol,
        "date": rows[0][0].isoformat(),
        "close": latest,
        "change_pct": change_pct,
    }


def _scale01(x: float, low: float, high: float) -> float:
    """Linearly map x∈[low, high] to [0, 1], clamped."""
    if high == low:
        return 0.5
    v = (x - low) / (high - low)
    return max(0.0, min(1.0, v))
