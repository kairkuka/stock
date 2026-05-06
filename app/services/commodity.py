"""Fetch commodity prices: TwelveData (primary) → Alpha Vantage (fallback)."""
from __future__ import annotations

import logging
import time

from app.config import settings
from app.database import AsyncSessionLocal
from app.services.base import NormalizedPrice, upsert_prices
from app.services.providers.alpha_vantage import AlphaVantageProvider
from app.services.providers.base import OHLCVRow, PriceProvider
from app.services.providers.metrics import get_stats
from app.services.providers.rate_limiter import get_limiter
from app.services.providers.symbols import PRICE_SYMBOLS
from app.services.providers.twelve_data import TwelveDataProvider
from app.services.providers.validation import (
    IngestionResult,
    compute_confidence,
    validate_ohlcv,
)

logger = logging.getLogger(__name__)

SOURCE_TD = "twelve_data"
SOURCE_AV = "alpha_vantage"

COMMODITY_ASSETS = ["BRENT", "GOLD", "NATGAS", "COPPER"]


async def fetch_commodity_prices(days: int = 7, dry_run: bool = False) -> int:
    tag = " [DRY-RUN]" if dry_run else ""
    logger.info("Fetching commodity prices (days=%d)%s", days, tag)

    td = TwelveDataProvider(settings.TWELVE_DATA_API_KEY)
    av = AlphaVantageProvider(settings.ALPHA_VANTAGE_API_KEY)
    result = IngestionResult(service="commodity")
    all_records: list[NormalizedPrice] = []

    for symbol in COMMODITY_ASSETS:
        result.attempted.append(symbol)
        sym_map = PRICE_SYMBOLS.get(symbol, {})
        td_ticker = sym_map.get("twelve_data")
        av_ticker = sym_map.get("alpha_vantage")

        primary  = (td, td_ticker, SOURCE_TD) if td_ticker else None
        fallback = (av, av_ticker, SOURCE_AV) if av_ticker else None

        raw_rows, source, is_fallback = await _fetch_with_fallback(
            symbol=symbol, primary=primary, fallback=fallback, days=days,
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
        logger.info("[DRY-RUN] would upsert %d commodity records (not written)", len(all_records))
        return len(all_records)

    async with AsyncSessionLocal() as session:
        return await upsert_prices(session, all_records)


# ── Shared helpers (also imported by index.py and fx.py) ─────────────────────

async def _instrumented_fetch(
    provider: PriceProvider,
    symbol: str,
    ticker: str,
    days: int,
) -> list[OHLCVRow]:
    """Rate-limited, metrics-tracked wrapper around provider.fetch_ohlcv()."""
    await get_limiter(provider.name).acquire()
    t0 = time.monotonic()
    try:
        rows = await provider.fetch_ohlcv(symbol, ticker, days)
        latency_ms = (time.monotonic() - t0) * 1000
        stats = get_stats(provider.name)
        if rows:
            stats.record_success(latency_ms)
        else:
            stats.record_empty(latency_ms)
        return rows
    except Exception as exc:
        latency_ms = (time.monotonic() - t0) * 1000
        get_stats(provider.name).record_error(str(exc), latency_ms)
        raise


async def _fetch_with_fallback(
    *,
    symbol: str,
    primary: tuple | None,
    fallback: tuple | None,
    days: int,
) -> tuple[list[OHLCVRow] | None, str, bool]:
    """Try primary provider, then fallback.

    Returns (rows, source_name, is_fallback).
    rows is None when both providers fail or return empty.
    """
    if primary is not None:
        p_provider, p_ticker, p_source = primary
        try:
            rows = await _instrumented_fetch(p_provider, symbol, p_ticker, days)
            if rows:
                logger.info("  %s: %d rows from %s", symbol, len(rows), p_source)
                return rows, p_source, False
            logger.warning("  %s: empty from %s — trying fallback", symbol, p_source)
        except Exception as exc:
            logger.warning("  %s: %s failed (%s) — trying fallback", symbol, p_source, exc)

    if fallback is not None:
        f_provider, f_ticker, f_source = fallback
        try:
            rows = await _instrumented_fetch(f_provider, symbol, f_ticker, days)
            if rows:
                logger.info("  %s: %d rows from %s (fallback)", symbol, len(rows), f_source)
                return rows, f_source, True
            logger.error("  %s: empty from %s (fallback) — skipping", symbol, f_source)
        except Exception as exc:
            logger.error("  %s: %s (fallback) failed (%s) — skipping", symbol, f_source, exc)
    elif primary is not None:
        logger.error("  %s: primary failed and no fallback configured — skipping", symbol)

    return None, "", False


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
