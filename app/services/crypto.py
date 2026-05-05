"""Fetch BTC and ETH prices from CoinGecko public API."""

import logging
from datetime import datetime, timezone

import httpx

from app.database import AsyncSessionLocal
from app.services.base import NormalizedPrice, upsert_prices

logger = logging.getLogger(__name__)

COINGECKO_API = "https://api.coingecko.com/api/v3"
COIN_MAP = {
    "BTC": "bitcoin",
    "ETH": "ethereum",
}
SOURCE = "coingecko"


async def _fetch_ohlc(client: httpx.AsyncClient, symbol: str, coin_id: str, days: int = 7) -> list[NormalizedPrice]:
    """Fetch OHLC candles. CoinGecko returns [timestamp, open, high, low, close]."""
    url = f"{COINGECKO_API}/coins/{coin_id}/ohlc"
    params = {"vs_currency": "usd", "days": str(days)}

    resp = await client.get(url, params=params, timeout=15)
    resp.raise_for_status()
    candles = resp.json()

    seen: dict[str, NormalizedPrice] = {}
    for ts_ms, o, h, l, c in candles:
        day = datetime.fromtimestamp(ts_ms / 1000, tz=timezone.utc).strftime("%Y-%m-%d")
        # keep the last candle per day (most recent intraday update)
        seen[day] = NormalizedPrice(
            asset_symbol=symbol,
            date=day,
            open=o,
            high=h,
            low=l,
            close=c,
            volume=None,  # CoinGecko OHLC endpoint does not provide volume
            source=SOURCE,
        )
    return list(seen.values())


async def fetch_crypto_prices(days: int = 7) -> int:
    """Fetch crypto prices and persist. Returns total rows upserted."""
    logger.info("Fetching crypto prices (last %d days)", days)
    all_records: list[NormalizedPrice] = []

    async with httpx.AsyncClient() as client:
        for symbol, coin_id in COIN_MAP.items():
            try:
                records = await _fetch_ohlc(client, symbol, coin_id, days)
                all_records.extend(records)
                logger.info("  %s: %d candles fetched", symbol, len(records))
            except Exception:
                logger.exception("Failed to fetch %s from CoinGecko", symbol)

    async with AsyncSessionLocal() as session:
        return await upsert_prices(session, all_records)
