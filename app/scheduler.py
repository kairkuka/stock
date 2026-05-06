"""APScheduler background jobs for market data ingestion and forecasting."""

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

# All assets that have factor relations defined — forecasts generated daily.
_FORECAST_ASSETS = [
    "BTC", "ETH", "BRENT", "GOLD", "SP500", "NASDAQ",
    "USDKZT", "EURUSD", "US10Y", "FED_RATE",
]
_FORECAST_HORIZONS = [7, 30, 90]


async def _run_crypto() -> None:
    try:
        n = await fetch_crypto_prices(days=7)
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


async def _run_backtest_evaluation() -> None:
    from app.database import AsyncSessionLocal
    from app.services.backtest_service import evaluate_due_forecasts

    try:
        async with AsyncSessionLocal() as session:
            result = await evaluate_due_forecasts(session)
            logger.info(
                "[scheduler] backtest job done — evaluated=%d  skipped=%d",
                result["evaluated"], result["skipped_no_price"],
            )
    except Exception:
        logger.exception("[scheduler] backtest evaluation job failed")


async def _run_factor_alerts() -> None:
    from app.database import AsyncSessionLocal
    from app.services.alert_service import detect_factor_alerts

    try:
        async with AsyncSessionLocal() as session:
            n = await detect_factor_alerts(session)
            logger.info("[scheduler] factor alert job done — %d new alerts", n)
    except Exception:
        logger.exception("[scheduler] factor alert job failed")


async def _run_forecasts() -> None:
    # Deferred import to avoid circular deps at module load time.
    from app.database import AsyncSessionLocal
    from app.services.alert_service import detect_forecast_alerts
    from app.services.prediction import generate_forecast

    total = 0
    for symbol in _FORECAST_ASSETS:
        for horizon in _FORECAST_HORIZONS:
            try:
                async with AsyncSessionLocal() as session:
                    await generate_forecast(session, symbol, horizon)
                    total += 1
            except Exception:
                logger.exception("[scheduler] forecast failed for %s h=%dd", symbol, horizon)

    # Run forecast alert detection after all forecasts are generated.
    for symbol in _FORECAST_ASSETS:
        for horizon in _FORECAST_HORIZONS:
            try:
                async with AsyncSessionLocal() as session:
                    await detect_forecast_alerts(session, symbol, horizon)
            except Exception:
                logger.exception("[scheduler] alert detection failed for %s h=%dd", symbol, horizon)

    # Run action engine after all forecasts are generated.
    from app.services.action_service import generate_actions
    for symbol in _FORECAST_ASSETS:
        for horizon in _FORECAST_HORIZONS:
            try:
                async with AsyncSessionLocal() as session:
                    await generate_actions(session, asset_symbol=symbol, horizon_days=horizon)
            except Exception:
                logger.exception("[scheduler] action generation failed for %s h=%dd", symbol, horizon)

    logger.info("[scheduler] forecast job done — %d forecasts generated", total)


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

    scheduler.add_job(
        _run_forecasts,
        trigger=CronTrigger(hour=1, minute=0, timezone="UTC"),
        id="daily_forecasts",
        name="Daily forecast generation",
        replace_existing=True,
        max_instances=1,
    )

    scheduler.add_job(
        _run_factor_alerts,
        trigger=CronTrigger(hour=2, minute=0, timezone="UTC"),
        id="factor_alerts",
        name="Daily factor spike detection",
        replace_existing=True,
        max_instances=1,
    )

    scheduler.add_job(
        _run_backtest_evaluation,
        trigger=CronTrigger(hour=3, minute=0, timezone="UTC"),
        id="backtest_evaluation",
        name="Daily forecast backtest evaluation",
        replace_existing=True,
        max_instances=1,
    )

    return scheduler
