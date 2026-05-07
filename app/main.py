from app.middleware.logging_config import configure_logging

configure_logging()

import logging

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from slowapi.errors import RateLimitExceeded
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.config import settings
from app.limiter import limiter
from app.middleware.error_handlers import (
    http_exception_handler,
    rate_limit_handler,
    sqlalchemy_exception_handler,
    unhandled_exception_handler,
    validation_exception_handler,
)
from app.middleware.logging_middleware import RequestLoggingMiddleware
from app.routes.alerts import router as alerts_router
from app.routes.analyst import router as analyst_router
from app.routes.assets import router as assets_router
from app.routes.backtests import router as backtests_router
from app.routes.dashboard import router as dashboard_router
from app.routes.data_quality import router as data_quality_router
from app.routes.decision_notes import router as decision_notes_router
from app.routes.events import router as events_router
from app.routes.explanations import router as explanations_router
from app.routes.factor_relations import router as factor_relations_router
from app.routes.factors import router as factors_router
from app.routes.forecasts import router as forecasts_router
from app.routes.health import router as health_router
from app.routes.insights import router as insights_router
from app.routes.macro import router as macro_router
from app.routes.market_regimes import router as market_regimes_router
from app.routes.portfolios import router as portfolios_router
from app.routes.prices import router as prices_router
from app.routes.actions import router as actions_router
from app.routes.agents import router as agents_router
from app.routes.conviction import router as conviction_router
from app.routes.crypto import router as crypto_router
from app.routes.liquidity import router as liquidity_router
from app.routes.narrative import router as narrative_router
from app.routes.providers import router as providers_router
from app.routes.risk import router as risk_router
from app.routes.reviews import router as reviews_router
from app.routes.scenario import router as scenario_router
from app.scheduler import create_scheduler
from app.seed import seed_assets
from app.seed_factor_relations import seed_factor_relations
from app.seed_factors import seed_factors
from app.seed_regions import seed_regions

logger = logging.getLogger(__name__)

app = FastAPI(
    title="Market Intelligence API",
    description="Real-time market prices and macroeconomic data layer",
    version="1.0.0",
)

# ── State ──────────────────────────────────────────────────────────────────────
app.state.limiter = limiter

# ── Middleware ─────────────────────────────────────────────────────────────────
app.add_middleware(RequestLoggingMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Exception handlers ─────────────────────────────────────────────────────────
app.add_exception_handler(StarletteHTTPException, http_exception_handler)
app.add_exception_handler(RequestValidationError, validation_exception_handler)
app.add_exception_handler(RateLimitExceeded, rate_limit_handler)
app.add_exception_handler(SQLAlchemyError, sqlalchemy_exception_handler)
app.add_exception_handler(Exception, unhandled_exception_handler)

# ── Routers ────────────────────────────────────────────────────────────────────
app.include_router(health_router)
app.include_router(alerts_router)
app.include_router(assets_router)
app.include_router(dashboard_router)
app.include_router(prices_router)
app.include_router(macro_router)
app.include_router(factor_relations_router)
app.include_router(factors_router)
app.include_router(forecasts_router)
app.include_router(events_router)
app.include_router(explanations_router)
app.include_router(scenario_router)
app.include_router(market_regimes_router)
app.include_router(insights_router)
app.include_router(analyst_router)
app.include_router(backtests_router)
app.include_router(portfolios_router)
app.include_router(data_quality_router)
app.include_router(decision_notes_router)
app.include_router(reviews_router)
app.include_router(actions_router)
app.include_router(agents_router)
app.include_router(liquidity_router)
app.include_router(risk_router)
app.include_router(crypto_router)
app.include_router(conviction_router)
app.include_router(narrative_router)
app.include_router(providers_router)

_scheduler = create_scheduler()


@app.on_event("startup")
async def on_startup() -> None:
    logger.info("Seeding regions...")
    await seed_regions()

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

    if settings.DEMO_MODE:
        logger.info("DEMO_MODE enabled — checking if demo seed is needed...")
        try:
            from app.seed_demo import seed_demo
            await seed_demo()
        except Exception:
            logger.exception("Demo seed failed — continuing startup")

    logger.info("Starting scheduler...")
    _scheduler.start()
    logger.info("Scheduler started. Jobs: %s", [j.id for j in _scheduler.get_jobs()])


@app.on_event("shutdown")
async def on_shutdown() -> None:
    _scheduler.shutdown(wait=False)
    logger.info("Scheduler stopped.")
