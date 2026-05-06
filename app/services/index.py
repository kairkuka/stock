"""Fetch equity index prices via TwelveData (primary) → Alpha Vantage (fallback).

Alpha Vantage fallback uses ETF proxies (SPY for S&P 500, QQQ for NASDAQ)
because Alpha Vantage's TIME_SERIES_DAILY does not support raw index symbols.
"""

from __future__ import annotations

import logging

from app.config import settings
from app.database import AsyncSessionLocal
from app.services.base import NormalizedPrice, upsert_prices
from app.services.commodity import _fetch_with_fallback, _to_normalized
from app.services.providers.alpha_vantage import AlphaVantageProvider
from app.services.providers.twelve_data import TwelveDataProvider

logger = logging.getLogger(__name__)

SOURCE_TD = "twelve_data"
SOURCE_AV = "alpha_vantage"

# symbol → (TwelveData ticker, Alpha Vantage ticker)
# AV uses ETF proxies for indices (SPX/IXIC are not available via TIME_SERIES_DAILY)
INDEX_MAP: dict[str, tuple[str, str]] = {
    "SP500":  ("SPX",  "SPY"),
    "NASDAQ": ("IXIC", "QQQ"),
}


async def fetch_index_prices(days: int = 7) -> int:
    logger.info("Fetching index prices (days=%d)", days)

    td = TwelveDataProvider(settings.TWELVE_DATA_API_KEY)
    av = AlphaVantageProvider(settings.ALPHA_VANTAGE_API_KEY)

    all_records: list[NormalizedPrice] = []
    errors = 0

    for symbol, (td_ticker, av_ticker) in INDEX_MAP.items():
        rows, source = await _fetch_with_fallback(
            symbol=symbol,
            primary=(td, td_ticker, SOURCE_TD),
            fallback=(av, av_ticker, SOURCE_AV),
            days=days,
        )
        if rows is None:
            errors += 1
            continue

        for row in rows:
            all_records.append(_to_normalized(symbol, row, source))

    logger.info(
        "Index ingestion complete — %d records, %d asset(s) failed",
        len(all_records), errors,
    )
    async with AsyncSessionLocal() as session:
        return await upsert_prices(session, all_records)
