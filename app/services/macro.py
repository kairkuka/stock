"""Fetch macro factors.

US10Y is fetched from Yahoo Finance (^TNX).
FED_RATE uses a static schedule of FOMC decisions (authoritative, low-churn data).
INFLATION is mocked with recent CPI YoY readings.
"""

import asyncio
import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import date

import yfinance as yf

from app.database import AsyncSessionLocal
from app.services.base import NormalizedMacro, run_with_retry, upsert_macro

logger = logging.getLogger(__name__)

SOURCE_YF = "yahoo_finance"
SOURCE_FOMC = "fomc"
SOURCE_BLS = "bls_mock"

_executor = ThreadPoolExecutor(max_workers=2)

# FOMC effective fed funds rate schedule (upper bound, %)
_FED_RATE_SCHEDULE: list[tuple[str, float]] = [
    ("2022-03-17", 0.25),
    ("2022-05-05", 0.75),
    ("2022-06-16", 1.50),
    ("2022-07-28", 2.25),
    ("2022-09-22", 3.00),
    ("2022-11-03", 3.75),
    ("2022-12-15", 4.25),
    ("2023-02-02", 4.50),
    ("2023-03-23", 4.75),
    ("2023-05-04", 5.00),
    ("2023-07-27", 5.25),
    ("2023-11-02", 5.50),
    ("2024-09-19", 5.00),
    ("2024-11-07", 4.75),
    ("2024-12-19", 4.50),
    ("2025-01-29", 4.50),
    ("2025-03-20", 4.50),
]

# CPI YoY % mock data (monthly)
_INFLATION_SCHEDULE: list[tuple[str, float]] = [
    ("2024-01-01", 3.1),
    ("2024-02-01", 3.2),
    ("2024-03-01", 3.5),
    ("2024-04-01", 3.4),
    ("2024-05-01", 3.3),
    ("2024-06-01", 3.0),
    ("2024-07-01", 2.9),
    ("2024-08-01", 2.5),
    ("2024-09-01", 2.4),
    ("2024-10-01", 2.6),
    ("2024-11-01", 2.7),
    ("2024-12-01", 2.9),
    ("2025-01-01", 3.0),
    ("2025-02-01", 2.8),
    ("2025-03-01", 2.4),
]


def _download_us10y(period: str) -> list[dict]:
    ticker = yf.Ticker("^TNX")
    hist = ticker.history(period=period)
    rows = []
    for ts, row in hist.iterrows():
        rows.append({"date": ts.strftime("%Y-%m-%d"), "value": float(row["Close"])})
    return rows


async def fetch_macro_factors(period: str = "30d") -> int:
    logger.info("Fetching macro factors")
    records: list[NormalizedMacro] = []

    # US10Y from Yahoo Finance (with retry)
    loop = asyncio.get_event_loop()
    errors = 0
    try:
        rows = await loop.run_in_executor(
            _executor, run_with_retry, _download_us10y, period,
        )
        if not rows:
            logger.warning("  US10Y (^TNX): empty response from yfinance")
        else:
            logger.info("  US10Y (^TNX): %d rows fetched", len(rows))
        for row in rows:
            records.append(NormalizedMacro(factor_key="us10y", date=row["date"], value=row["value"], source=SOURCE_YF))
    except Exception:
        logger.exception("Failed to fetch US10Y after retries")
        errors += 1

    # FED_RATE from static schedule
    today = date.today().isoformat()
    fed_rows = [NormalizedMacro(factor_key="fed_rate", date=day, value=rate, source=SOURCE_FOMC)
                for day, rate in _FED_RATE_SCHEDULE if day <= today]
    records.extend(fed_rows)
    logger.info("  FED_RATE: %d rows loaded from schedule", len(fed_rows))

    # INFLATION from mock CPI data
    cpi_rows = [NormalizedMacro(factor_key="inflation", date=day, value=cpi, source=SOURCE_BLS)
                for day, cpi in _INFLATION_SCHEDULE if day <= today]
    records.extend(cpi_rows)
    logger.info("  INFLATION: %d rows loaded from mock", len(cpi_rows))

    logger.info(
        "Macro ingestion complete — %d records, %d source(s) failed",
        len(records), errors,
    )

    async with AsyncSessionLocal() as session:
        return await upsert_macro(session, records)
