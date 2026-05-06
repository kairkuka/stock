"""Fetch FX rates: TwelveData (primary) → Frankfurter.app (fallback).

USDKZT: TwelveData supports USD/KZT. Frankfurter (ECB) does not publish KZT
rates, so USDKZT has no fallback — it is skipped and logged if TwelveData fails.
"""
from __future__ import annotations

import logging

from app.config import settings
from app.database import AsyncSessionLocal
from app.services.base import NormalizedPrice, upsert_prices
from app.services.commodity import SOURCE_TD, _fetch_with_fallback, _to_normalized
from app.services.providers.frankfurter import FrankfurterProvider
from app.services.providers.symbols import PRICE_SYMBOLS
from app.services.providers.twelve_data import TwelveDataProvider
from app.services.providers.validation import (
    IngestionResult,
    compute_confidence,
    validate_ohlcv,
)

logger = logging.getLogger(__name__)

SOURCE_FKFR = "frankfurter"

FX_ASSETS = ["EURUSD", "USDKZT"]


async def fetch_fx_rates(days: int = 7, dry_run: bool = False) -> int:
    tag = " [DRY-RUN]" if dry_run else ""
    logger.info("Fetching FX rates (days=%d)%s", days, tag)

    td   = TwelveDataProvider(settings.TWELVE_DATA_API_KEY)
    fkfr = FrankfurterProvider()
    result = IngestionResult(service="fx")
    all_records: list[NormalizedPrice] = []

    for symbol in FX_ASSETS:
        result.attempted.append(symbol)
        sym_map    = PRICE_SYMBOLS.get(symbol, {})
        td_ticker  = sym_map.get("twelve_data")
        fkfr_ticker = sym_map.get("frankfurter")  # None for USDKZT

        raw_rows, source, is_fallback = await _fetch_with_fallback(
            symbol=symbol,
            primary=(td, td_ticker, SOURCE_TD) if td_ticker else None,
            fallback=(fkfr, fkfr_ticker, SOURCE_FKFR) if fkfr_ticker else None,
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
        logger.info("[DRY-RUN] would upsert %d FX records (not written)", len(all_records))
        return len(all_records)

    async with AsyncSessionLocal() as session:
        return await upsert_prices(session, all_records)
