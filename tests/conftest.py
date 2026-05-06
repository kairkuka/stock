"""
Shared fixtures for the backend test suite.

Database strategy
─────────────────
• SYNC_DATABASE_URL / DATABASE_URL env vars are overridden at the very top of
  this file (before any app import) so that pydantic-settings picks up the test
  database when `app.config.Settings` is first instantiated.
• Tables are created once per session via `alembic upgrade head` (so that all
  named constraints like "uq_assets_symbol" are present exactly as production).
• After every test the autouse `clean_db` fixture truncates all tables; the
  next test's `client` fixture re-triggers the ASGI lifespan which re-seeds the
  base data (regions, assets, factors, default user).
• The APScheduler `.start()` is patched to a no-op so background jobs never
  fire during tests.

External-API isolation
──────────────────────
• `CACHE_ENABLED=false` so no Redis calls are made.
• OpenAI / yfinance are mocked per test file — not globally, so test files that
  don't touch those services remain free of unnecessary patches.
"""

import os

# ── Must be set BEFORE any app import ────────────────────────────────────────

_TEST_ASYNC_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+asyncpg://postgres:postgres@localhost:5432/market_intel_test",
)
_TEST_SYNC_URL = os.environ.get(
    "TEST_SYNC_DATABASE_URL",
    "postgresql+psycopg2://postgres:postgres@localhost:5432/market_intel_test",
)

os.environ.setdefault("DATABASE_URL", _TEST_ASYNC_URL)
os.environ.setdefault("SYNC_DATABASE_URL", _TEST_SYNC_URL)
os.environ["SCHEDULER_ENABLED"] = "false"
os.environ["CACHE_ENABLED"] = "false"
os.environ["LOG_FORMAT"] = "text"
os.environ["LOG_LEVEL"] = "WARNING"

# ── Now safe to import app code ───────────────────────────────────────────────

import uuid
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from unittest.mock import MagicMock, patch

import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

# Ensure all models are registered with Base.metadata
import app.models.action  # noqa: F401
import app.models.alert  # noqa: F401
import app.models.asset  # noqa: F401
import app.models.factor  # noqa: F401
import app.models.factor_relation  # noqa: F401
import app.models.forecast  # noqa: F401
import app.models.forecast_evaluation  # noqa: F401
import app.models.forecast_explanation  # noqa: F401
import app.models.market_regime  # noqa: F401
import app.models.portfolio  # noqa: F401
import app.models.portfolio_position  # noqa: F401
import app.models.price  # noqa: F401
import app.models.region  # noqa: F401
import app.models.user  # noqa: F401

from app.database import AsyncSessionLocal, engine as db_engine
import app.main as app_module
from app.main import app as fastapi_app

from app.models.alert import Alert
from app.models.asset import Asset
from app.models.factor import Factor
from app.models.factor_relation import FactorRelation
from app.models.forecast import Forecast
from app.models.forecast_explanation import ForecastExplanation
from app.models.portfolio import Portfolio
from app.models.portfolio_position import PortfolioPosition
from app.models.price import Price
from app.models.region import Region
from app.models.user import User
from app.services.portfolio_service import SEED_USER_ID, SEED_USER_EMAIL


# ── Session-scoped: migrate test DB once ─────────────────────────────────────

@pytest.fixture(scope="session")
def migrate_db():
    """Run alembic migrations once for the test session."""
    from alembic.config import Config
    from alembic import command

    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", _TEST_SYNC_URL)
    command.upgrade(cfg, "head")
    yield
    command.downgrade(cfg, "base")


# ── Autouse: truncate all tables after each test ──────────────────────────────

@pytest_asyncio.fixture(autouse=True)
async def clean_db(migrate_db):
    """Truncate every table after each test so the next starts with a clean slate."""
    yield
    async with db_engine.begin() as conn:
        await conn.execute(text(
            "TRUNCATE TABLE "
            "actions, "
            "portfolio_positions, portfolios, "
            "forecast_evaluations, forecast_explanations, forecasts, "
            "alerts, prices, market_regimes, "
            "factor_relations, factors, assets, users, regions "
            "RESTART IDENTITY CASCADE"
        ))


# ── Function-scoped: DB session for fixtures ─────────────────────────────────

@pytest_asyncio.fixture
async def db():
    """AsyncSession for inserting test-specific rows before a request."""
    async with AsyncSessionLocal() as session:
        yield session


# ── Function-scoped: HTTP client ─────────────────────────────────────────────

@pytest_asyncio.fixture
async def client():
    """
    httpx.AsyncClient backed by the FastAPI ASGI app.

    The ASGI lifespan startup seeds regions, assets, factors, and the default
    user.  APScheduler.start() is patched to a no-op.
    """
    with patch.object(app_module._scheduler, "start"), \
         patch.object(app_module._scheduler, "get_jobs", return_value=[]):
        async with AsyncClient(
            transport=ASGITransport(app=fastapi_app),
            base_url="http://test",
        ) as c:
            yield c


# ── Shared model factories ────────────────────────────────────────────────────

def make_forecast(
    asset_symbol: str = "BTC",
    horizon_days: int = 7,
    direction: str = "up",
    probability: float = 0.70,
    confidence: float = 0.80,
    generated_at: datetime | None = None,
    base_price: float = 50_000.0,
) -> Forecast:
    if generated_at is None:
        generated_at = datetime.now(tz=timezone.utc)
    return Forecast(
        asset_symbol=asset_symbol,
        horizon_days=horizon_days,
        direction=direction,
        probability=Decimal(str(probability)),
        confidence=Decimal(str(confidence)),
        expected_min_price=Decimal(str(base_price * 0.95)),
        expected_max_price=Decimal(str(base_price * 1.05)),
        base_price=Decimal(str(base_price)),
        confidence_breakdown={"momentum_signal": 0.7, "factor_signal": 0.8},
        region_key="global",
        generated_at=generated_at,
    )


def make_alert(
    asset_symbol: str = "BTC",
    alert_type: str = "forecast_probability_change",
    severity: str = "high",
    title: str = "Test Alert",
    message: str = "Probability changed significantly",
    is_read: bool = False,
) -> Alert:
    return Alert(
        asset_symbol=asset_symbol,
        alert_type=alert_type,
        severity=severity,
        title=title,
        message=message,
        alert_metadata={"delta": 0.15},
        is_read=is_read,
    )


def make_explanation(forecast_id: uuid.UUID, asset_symbol: str = "BTC") -> ForecastExplanation:
    return ForecastExplanation(
        forecast_id=forecast_id,
        asset_symbol=asset_symbol,
        summary="Bullish momentum with strong factor support.",
        key_drivers=[{"factor": "momentum", "contribution": 0.7}],
        risks=[{"factor": "volatility", "note": "elevated"}],
        confidence_notes=["Sufficient price history available"],
    )
