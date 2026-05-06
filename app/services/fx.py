"""Fetch FX rates via TwelveData (primary) → Frankfurter.app (fallback).

USDKZT note:
  TwelveData supports USD/KZT if the account tier includes exotic FX.
  Frankfurter.app (ECB) does NOT publish KZT rates.
  If TwelveData also fails for USDKZT, the pair is skipped and logged clearly.
"""

from __future__ import annotations

import logging

from app.config import settings
from app.database import AsyncSessionLocal
from app.services.base import NormalizedPrice, upsert_prices
from app.services.commodity import _fetch_with_fallback, _to_normalized
from app.services.providers.frankfurter import FrankfurterProvider
from app.services.providers.twelve_data import TwelveDataProvider

logger = logging.getLogger(__name__)

SOURCE_TD   = "twelve_data"
SOURCE_FKFR = "frankfurter"

# symbol → (TwelveData ticker, Frankfurter ticker | None)
# None fallback = no Frankfurter support → skip on TwelveData failure
FX_MAP: dict[str, tuple[str, str | None]] = {
    "EURUSD": ("EUR/USD", "EUR/USD"),
    "USDKZT": ("USD/KZT", None),        # ECB does not publish KZT
}


async def fetch_fx_rates(days: int = 7) -> int:
    logger.info("Fetching FX rates (days=%d)", days)

    td   = TwelveDataProvider(settings.TWELVE_DATA_API_KEY)
    fkfr = FrankfurterProvider()

    all_records: list[NormalizedPrice] = []
    errors = 0

    for symbol, (td_ticker, fkfr_ticker) in FX_MAP.items():
        if fkfr_ticker is not None:
            rows, source = await _fetch_with_fallback(
                symbol=symbol,
                primary=(td, td_ticker, SOURCE_TD),
                fallback=(fkfr, fkfr_ticker, SOURCE_FKFR),
                days=days,
            )
        else:
            # No fallback available — try TwelveData only
            rows, source = None, ""
            try:
                rows = await td.fetch_ohlcv(symbol, td_ticker, days)
                if rows:
                    source = SOURCE_TD
                    logger.info("  %s: %d rows from %s", symbol, len(rows), SOURCE_TD)
                else:
                    logger.warning(
                        "  %s: empty from %s — no fallback available, skipping", symbol, SOURCE_TD
                    )
                    rows = None
            except Exception as exc:
                logger.error(
                    "  %s: %s failed (%s) — no fallback available, skipping",
                    symbol, SOURCE_TD, exc,
                )

        if rows is None:
            errors += 1
            continue

        for row in rows:
            all_records.append(_to_normalized(symbol, row, source))

    logger.info(
        "FX ingestion complete — %d records, %d asset(s) failed",
        len(all_records), errors,
    )
    async with AsyncSessionLocal() as session:
        return await upsert_prices(session, all_records)
