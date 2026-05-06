"""Fetch equity index prices: TwelveData (primary) → Alpha Vantage (fallback).

Alpha Vantage fallback uses ETF proxies (SPY → SP500, QQQ → NASDAQ) because
TIME_SERIES_DAILY does not support raw index symbols.
"""
from __future__ import annotations

import logging

from app.config import settings
from app.database import AsyncSessionLocal
from app.services.base import NormalizedPrice, upsert_prices
from app.services.commodity import SOURCE_AV, SOURCE_TD, _fetch_with_fallback, _to_normalized
from app.services.providers.alpha_vantage import AlphaVantageProvider
from app.services.providers.symbols import PRICE_SYMBOLS
from app.services.providers.twelve_data import TwelveDataProvider
from app.services.providers.validation import (
    IngestionResult,
    compute_confidence,
    validate_ohlcv,
)

logger = logging.getLogger(__name__)

INDEX_ASSETS = ["SP500", "NASDAQ"]


async def fetch_index_prices(days: int = 7, dry_run: bool = False) -> int:
    tag = " [DRY-RUN]" if dry_run else ""
    logger.info("Fetching index prices (days=%d)%s", days, tag)

    td = TwelveDataProvider(settings.TWELVE_DATA_API_KEY)
    av = AlphaVantageProvider(settings.ALPHA_VANTAGE_API_KEY)
    result = IngestionResult(service="index")
    all_records: list[NormalizedPrice] = []

    for symbol in INDEX_ASSETS:
        result.attempted.append(symbol)
        sym_map = PRICE_SYMBOLS.get(symbol, {})
        td_ticker = sym_map.get("twelve_data")
        av_ticker = sym_map.get("alpha_vantage")

        raw_rows, source, is_fallback = await _fetch_with_fallback(
            symbol=symbol,
            primary=(td, td_ticker, SOURCE_TD) if td_ticker else None,
            fallback=(av, av_ticker, SOURCE_AV) if av_ticker else None,
            days=days,
        )
        if raw_rows is None:
            result.record_failure(symbol)
            continue

        clean = validate_ohlcv(raw_rows, symbol)
        if not clean:
            logger.error("  %s: all rows dropped by validation — skipping", symbol)
            result.record_failure(symbol)
            continue

        conf = compute_confidence(source, len(raw_rows), len(clean))
        result.record_success(symbol, source, conf, len(clean))
        for row in clean:
            all_records.append(_to_normalized(symbol, row, source))

    result.log_summary(logger)

    if dry_run:
        logger.info("[DRY-RUN] would upsert %d index records (not written)", len(all_records))
        return len(all_records)

    async with AsyncSessionLocal() as session:
        return await upsert_prices(session, all_records)
