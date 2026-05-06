"""Fetch commodity prices via TwelveData (primary) → Alpha Vantage (fallback)."""

from __future__ import annotations

import logging

from app.config import settings
from app.database import AsyncSessionLocal
from app.services.base import NormalizedPrice, upsert_prices
from app.services.providers.alpha_vantage import AlphaVantageProvider
from app.services.providers.base import OHLCVRow
from app.services.providers.twelve_data import TwelveDataProvider

logger = logging.getLogger(__name__)

SOURCE_TD = "twelve_data"
SOURCE_AV = "alpha_vantage"

# symbol → (TwelveData ticker, Alpha Vantage ticker)
# AV commodity functions: BRENT, NATURAL_GAS, COPPER
# AV uses "XAU/USD" for gold (routed via FX_DAILY)
COMMODITY_MAP: dict[str, tuple[str, str]] = {
    "BRENT":  ("BZ",      "BRENT"),
    "GOLD":   ("XAU/USD", "XAU/USD"),
    "NATGAS": ("NG",      "NATURAL_GAS"),
    "COPPER": ("HG",      "COPPER"),
}


async def fetch_commodity_prices(days: int = 7) -> int:
    logger.info("Fetching commodity prices (days=%d)", days)

    td = TwelveDataProvider(settings.TWELVE_DATA_API_KEY)
    av = AlphaVantageProvider(settings.ALPHA_VANTAGE_API_KEY)

    all_records: list[NormalizedPrice] = []
    errors = 0

    for symbol, (td_ticker, av_ticker) in COMMODITY_MAP.items():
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
        "Commodity ingestion complete — %d records, %d asset(s) failed",
        len(all_records), errors,
    )
    async with AsyncSessionLocal() as session:
        return await upsert_prices(session, all_records)


# ── shared helpers ────────────────────────────────────────────────────────────

async def _fetch_with_fallback(
    *,
    symbol: str,
    primary: tuple,
    fallback: tuple,
    days: int,
) -> tuple[list[OHLCVRow] | None, str]:
    """Try primary provider, fall back on error or empty response.

    Returns (rows, source_name) or (None, '') if both fail.
    """
    p_provider, p_ticker, p_source = primary
    f_provider, f_ticker, f_source = fallback

    # Primary
    try:
        rows = await p_provider.fetch_ohlcv(symbol, p_ticker, days)
        if rows:
            logger.info("  %s: %d rows from %s", symbol, len(rows), p_source)
            return rows, p_source
        logger.warning("  %s: empty from %s — trying fallback", symbol, p_source)
    except Exception as exc:
        logger.warning("  %s: %s failed (%s) — trying fallback", symbol, p_source, exc)

    # Fallback
    try:
        rows = await f_provider.fetch_ohlcv(symbol, f_ticker, days)
        if rows:
            logger.info("  %s: %d rows from %s (fallback)", symbol, len(rows), f_source)
            return rows, f_source
        logger.error("  %s: empty from %s (fallback) — skipping", symbol, f_source)
    except Exception as exc:
        logger.error("  %s: %s (fallback) failed (%s) — skipping", symbol, f_source, exc)

    return None, ""


def _to_normalized(symbol: str, row: OHLCVRow, source: str) -> NormalizedPrice:
    return NormalizedPrice(
        asset_symbol=symbol,
        date=row["date"],
        open=row["open"],
        high=row["high"],
        low=row["low"],
        close=row["close"],
        volume=row["volume"],
        source=source,
    )
