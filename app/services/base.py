"""Shared types, upsert logic, and retry helpers for all ingestion services."""

import logging
import time
from datetime import date
from decimal import Decimal
from typing import Any, Callable, TypeVar, TypedDict

from sqlalchemy import text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.macro_factor import MacroFactor
from app.models.price import Price

logger = logging.getLogger(__name__)

_T = TypeVar("_T")


def run_with_retry(
    fn: Callable[..., _T],
    *args: Any,
    label: str = "",
    max_attempts: int = 2,
    delay: float = 3.0,
) -> _T:
    """Run fn(*args) synchronously with up to max_attempts attempts.

    Intended for use inside ThreadPoolExecutor workers (yfinance calls).
    Logs a WARNING on the first failure and ERROR if all attempts fail.
    Raises the last exception when all attempts are exhausted.
    """
    last_exc: BaseException = RuntimeError("no attempts made")
    for attempt in range(1, max_attempts + 1):
        try:
            return fn(*args)
        except Exception as exc:
            last_exc = exc
            if attempt < max_attempts:
                logger.warning(
                    "[retry] %s attempt %d/%d failed: %s — retrying in %.0fs",
                    label or fn.__name__,
                    attempt,
                    max_attempts,
                    exc,
                    delay,
                )
                time.sleep(delay)
            else:
                logger.error(
                    "[retry] %s failed after %d attempt(s): %s",
                    label or fn.__name__,
                    max_attempts,
                    exc,
                )
    raise last_exc


class NormalizedPrice(TypedDict):
    asset_symbol: str
    date: str          # YYYY-MM-DD
    open: float
    high: float
    low: float
    close: float
    volume: float | None
    source: str


class NormalizedMacro(TypedDict):
    factor_key: str
    date: str          # YYYY-MM-DD
    value: float
    source: str


async def upsert_prices(session: AsyncSession, records: list[NormalizedPrice]) -> int:
    if not records:
        return 0

    rows = [
        {
            "asset_symbol": r["asset_symbol"],
            "date": date.fromisoformat(r["date"]),
            "open": Decimal(str(r["open"])),
            "high": Decimal(str(r["high"])),
            "low": Decimal(str(r["low"])),
            "close": Decimal(str(r["close"])),
            "volume": Decimal(str(r["volume"])) if r["volume"] is not None else None,
            "source": r["source"],
        }
        for r in records
    ]

    stmt = insert(Price).values(rows)
    stmt = stmt.on_conflict_do_update(
        constraint="uq_prices_asset_date_source",
        set_={
            "open": stmt.excluded.open,
            "high": stmt.excluded.high,
            "low": stmt.excluded.low,
            "close": stmt.excluded.close,
            "volume": stmt.excluded.volume,
        },
    )
    result = await session.execute(stmt)
    await session.commit()
    logger.info("Upserted %d price records", result.rowcount)
    return result.rowcount


async def upsert_macro(session: AsyncSession, records: list[NormalizedMacro]) -> int:
    if not records:
        return 0

    rows = [
        {
            "factor_key": r["factor_key"],
            "date": date.fromisoformat(r["date"]),
            "value": Decimal(str(r["value"])),
            "source": r["source"],
        }
        for r in records
    ]

    stmt = insert(MacroFactor).values(rows)
    stmt = stmt.on_conflict_do_update(
        constraint="uq_macro_factor_date_source",
        set_={"value": stmt.excluded.value},
    )
    result = await session.execute(stmt)
    await session.commit()
    logger.info("Upserted %d macro records", result.rowcount)
    return result.rowcount
