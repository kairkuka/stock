"""Fetch equity index prices via yfinance."""

import asyncio
import logging
from concurrent.futures import ThreadPoolExecutor

import yfinance as yf

from app.database import AsyncSessionLocal
from app.services.base import NormalizedPrice, upsert_prices

logger = logging.getLogger(__name__)

INDEX_MAP = {
    "SP500": "^GSPC",
    "NASDAQ": "^IXIC",
}
SOURCE = "yahoo_finance"
_executor = ThreadPoolExecutor(max_workers=4)


def _download_index(yf_ticker: str, period: str) -> list[dict]:
    ticker = yf.Ticker(yf_ticker)
    hist = ticker.history(period=period)
    rows = []
    for ts, row in hist.iterrows():
        rows.append({
            "date": ts.strftime("%Y-%m-%d"),
            "open": float(row["Open"]),
            "high": float(row["High"]),
            "low": float(row["Low"]),
            "close": float(row["Close"]),
            "volume": float(row["Volume"]) if row["Volume"] and row["Volume"] > 0 else None,
        })
    return rows


async def fetch_index_prices(period: str = "7d") -> int:
    logger.info("Fetching index prices (period=%s)", period)
    all_records: list[NormalizedPrice] = []
    loop = asyncio.get_event_loop()

    for symbol, ticker in INDEX_MAP.items():
        try:
            rows = await loop.run_in_executor(_executor, _download_index, ticker, period)
            for row in rows:
                all_records.append(NormalizedPrice(
                    asset_symbol=symbol,
                    date=row["date"],
                    open=row["open"],
                    high=row["high"],
                    low=row["low"],
                    close=row["close"],
                    volume=row["volume"],
                    source=SOURCE,
                ))
            logger.info("  %s: %d rows fetched", symbol, len(rows))
        except Exception:
            logger.exception("Failed to fetch index %s", symbol)

    async with AsyncSessionLocal() as session:
        return await upsert_prices(session, all_records)
