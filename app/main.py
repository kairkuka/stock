import logging
import logging.config

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.routes.alerts import router as alerts_router
from app.routes.analyst import router as analyst_router
from app.routes.backtests import router as backtests_router
from app.routes.portfolios import router as portfolios_router
from app.routes.assets import router as assets_router
from app.routes.dashboard import router as dashboard_router
from app.routes.explanations import router as explanations_router
from app.routes.scenario import router as scenario_router
from app.routes.factor_relations import router as factor_relations_router
from app.routes.factors import router as factors_router
from app.routes.forecasts import router as forecasts_router
from app.routes.market_regimes import router as market_regimes_router
from app.routes.macro import router as macro_router
from app.routes.prices import router as prices_router
from app.scheduler import create_scheduler
from app.seed import seed_assets
from app.seed_factor_relations import seed_factor_relations
from app.seed_factors import seed_factors

logging.basicConfig(
    level=getattr(logging, settings.LOG_LEVEL, logging.INFO),
    format="%(asctime)s %(levelname)s %(name)s — %(message)s",
)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="Market Intelligence API",
    description="Real-time market prices and macroeconomic data layer",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(alerts_router)
app.include_router(assets_router)
app.include_router(dashboard_router)
app.include_router(prices_router)
app.include_router(macro_router)
app.include_router(factor_relations_router)
app.include_router(factors_router)
app.include_router(forecasts_router)
app.include_router(explanations_router)
app.include_router(scenario_router)
app.include_router(market_regimes_router)
app.include_router(analyst_router)
app.include_router(backtests_router)
app.include_router(portfolios_router)

_scheduler = create_scheduler()


@app.on_event("startup")
async def on_startup() -> None:
    logger.info("Seeding assets...")
    await seed_assets()

    logger.info("Seeding factor relations...")
    await seed_factor_relations()

    logger.info("Seeding factor library...")
    await seed_factors()

    logger.info("Seeding default portfolio user...")
    from app.database import AsyncSessionLocal
    from app.services.portfolio_service import seed_default_user
    async with AsyncSessionLocal() as session:
        await seed_default_user(session)

    logger.info("Starting scheduler...")
    _scheduler.start()
    logger.info("Scheduler started. Jobs: %s", [j.id for j in _scheduler.get_jobs()])


@app.on_event("shutdown")
async def on_shutdown() -> None:
    _scheduler.shutdown(wait=False)
    logger.info("Scheduler stopped.")


@app.get("/health", tags=["ops"])
async def health() -> dict:
    return {"status": "ok"}
