"""Seed initial asset definitions. Safe to run multiple times (upsert)."""

import asyncio
import logging

from sqlalchemy.dialects.postgresql import insert

from app.database import AsyncSessionLocal
from app.models.asset import Asset

logger = logging.getLogger(__name__)

ASSETS = [
    {"symbol": "BTC",    "name": "Bitcoin",               "type": "crypto"},
    {"symbol": "ETH",    "name": "Ethereum",              "type": "crypto"},
    {"symbol": "BRENT",  "name": "Brent Crude Oil",       "type": "commodity"},
    {"symbol": "GOLD",   "name": "Gold",                  "type": "commodity"},
    {"symbol": "NATGAS", "name": "Natural Gas",           "type": "commodity"},
    {"symbol": "COPPER", "name": "Copper",                "type": "commodity"},
    {"symbol": "SP500",  "name": "S&P 500",               "type": "index"},
    {"symbol": "NASDAQ", "name": "NASDAQ Composite",      "type": "index"},
    {"symbol": "USDKZT", "name": "USD / Kazakhstan Tenge","type": "fx"},
    {"symbol": "EURUSD", "name": "Euro / US Dollar",      "type": "fx"},
    {"symbol": "US10Y",  "name": "US 10-Year Treasury",   "type": "macro"},
    {"symbol": "FED_RATE","name": "Fed Funds Rate",       "type": "macro"},
]


async def seed_assets() -> None:
    async with AsyncSessionLocal() as session:
        stmt = insert(Asset).values(ASSETS)
        stmt = stmt.on_conflict_do_nothing(constraint="uq_assets_symbol")
        await session.execute(stmt)
        await session.commit()
        logger.info("Seeded %d assets", len(ASSETS))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(seed_assets())
