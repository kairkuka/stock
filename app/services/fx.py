"""Fetch FX rates via yfinance."""

import asyncio
import logging
from concurrent.futures import ThreadPoolExecutor

import yfinance as yf

from app.database import AsyncSessionLocal
from app.services.base import NormalizedPrice, upsert_prices

logger = logging.getLogger(__name__)

FX_MAP = {
    "USDKZT": "USDKZT=X",
    "EURUSD": "EURUSD=X",
}
SOURCE = "yahoo_finance"
_executor = ThreadPoolExecutor(max_workers=4)


def _download_fx(yf_ticker: str, period: str) -> list[dict]:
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
            "volume": None,  # FX pairs have no meaningful volume on Yahoo
        })
    return rows


async def fetch_fx_rates(period: str = "7d") -> int:
    logger.info("Fetching FX rates (period=%s)", period)
    all_records: list[NormalizedPrice] = []
    loop = asyncio.get_event_loop()

    for symbol, ticker in FX_MAP.items():
        try:
            rows = await loop.run_in_executor(_executor, _download_fx, ticker, period)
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
            logger.exception("Failed to fetch FX %s", symbol)

    async with AsyncSessionLocal() as session:
        return await upsert_prices(session, all_records)
