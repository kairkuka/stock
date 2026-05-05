"""APScheduler background jobs for market data ingestion."""

import logging

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from app.services import (
    fetch_commodity_prices,
    fetch_crypto_prices,
    fetch_fx_rates,
    fetch_index_prices,
    fetch_macro_factors,
)

logger = logging.getLogger(__name__)


async def _run_crypto() -> None:
    try:
        n = await fetch_crypto_prices(days=1)
        logger.info("[scheduler] crypto job done — %d rows", n)
    except Exception:
        logger.exception("[scheduler] crypto job failed")


async def _run_daily() -> None:
    for name, fn in [
        ("commodity", fetch_commodity_prices),
        ("index", fetch_index_prices),
        ("fx", fetch_fx_rates),
        ("macro", fetch_macro_factors),
    ]:
        try:
            n = await fn()
            logger.info("[scheduler] %s job done — %d rows", name, n)
        except Exception:
            logger.exception("[scheduler] %s job failed", name)


def create_scheduler() -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler(timezone="UTC")

    scheduler.add_job(
        _run_crypto,
        trigger=IntervalTrigger(minutes=10),
        id="crypto_prices",
        name="Crypto price ingestion",
        replace_existing=True,
        max_instances=1,
    )

    scheduler.add_job(
        _run_daily,
        trigger=CronTrigger(hour=0, minute=5, timezone="UTC"),
        id="daily_ingestion",
        name="Daily commodity/index/fx/macro ingestion",
        replace_existing=True,
        max_instances=1,
    )

    return scheduler
