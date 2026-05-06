"""
Tests for the Action Engine.

Verifies:
- High-risk bearish forecast creates a 'reduce' action
- Strong conviction bullish forecast creates an 'increase' action
- Signal conflict (high disagreement) creates a 'wait' action
- Portfolio concentration creates a 'review' action
- Regime shift (risk_on → risk_off) creates a 'reduce' action
- GET /actions endpoint returns results and supports filtering
- Duplicate actions are not created within the dedup window
"""

import uuid
from datetime import datetime, timezone, timedelta
from decimal import Decimal

import pytest
import pytest_asyncio
from httpx import AsyncClient

from app.models.action import Action
from app.models.market_regime import MarketRegime, regime_label, regime_description
from app.models.portfolio import Portfolio
from app.models.portfolio_position import PortfolioPosition
from app.models.price import Price
from app.services.action_service import generate_actions


# ── helpers ───────────────────────────────────────────────────────────────────

def _make_regime(key: str, detected_at: datetime | None = None) -> MarketRegime:
    if detected_at is None:
        detected_at = datetime.now(tz=timezone.utc)
    return MarketRegime(
        regime_key=key,
        label=regime_label(key),
        description=regime_description(key),
        detected_at=detected_at,
        confidence=Decimal("0.80"),
        signals={"test": True},
    )


# ── Trigger 1: high-risk bearish forecast ─────────────────────────────────────

@pytest.mark.asyncio
async def test_high_risk_forecast_creates_reduce_action(db, client):
    from tests.conftest import make_forecast

    fc = make_forecast(direction="down", probability=0.65, confidence=0.35)
    db.add(fc)
    await db.commit()

    n = await generate_actions(db, asset_symbol="BTC", horizon_days=7)
    assert n >= 1

    result = await db.execute(
        __import__("sqlalchemy", fromlist=["select"]).select(Action)
        .where(Action.asset_symbol == "BTC", Action.action_type == "reduce")
    )
    actions = result.scalars().all()
    assert len(actions) >= 1
    a = actions[0]
    assert a.priority == "high"
    assert "BTC" in a.title
    assert a.rationale["trigger"] == "high_risk_forecast"
    assert a.rationale["confidence"] == pytest.approx(0.35, abs=0.01)


# ── Trigger 2: signal conflict ────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_signal_conflict_creates_wait_action(db, client):
    from tests.conftest import make_forecast
    from app.models.forecast import Forecast

    fc = make_forecast(direction="up", probability=0.60, confidence=0.55)
    # Inject high disagreement into confidence_breakdown
    fc.confidence_breakdown = {
        "momentum_signal": 0.7,
        "factor_signal": 0.3,
        "disagreement_score": 0.45,
    }
    db.add(fc)
    await db.commit()

    n = await generate_actions(db, asset_symbol="BTC", horizon_days=7)
    assert n >= 1

    from sqlalchemy import select
    result = await db.execute(
        select(Action)
        .where(Action.asset_symbol == "BTC", Action.action_type == "wait")
    )
    actions = result.scalars().all()
    assert len(actions) >= 1
    assert actions[0].rationale["trigger"] == "signal_conflict"


# ── Trigger 3: strong conviction ──────────────────────────────────────────────

@pytest.mark.asyncio
async def test_strong_conviction_creates_increase_action(db, client):
    from tests.conftest import make_forecast

    fc = make_forecast(direction="up", probability=0.80, confidence=0.75)
    db.add(fc)
    await db.commit()

    n = await generate_actions(db, asset_symbol="BTC", horizon_days=7)
    assert n >= 1

    from sqlalchemy import select
    result = await db.execute(
        select(Action)
        .where(Action.asset_symbol == "BTC", Action.action_type == "increase")
    )
    actions = result.scalars().all()
    assert len(actions) >= 1
    a = actions[0]
    assert a.priority == "medium"
    assert a.rationale["trigger"] == "strong_conviction"


# ── Trigger 4: portfolio concentration ────────────────────────────────────────

@pytest.mark.asyncio
async def test_concentration_creates_review_action(db, client):
    portfolio = Portfolio(name="Test Portfolio")
    db.add(portfolio)
    await db.flush()

    # BTC at 90% of portfolio
    pos_btc = PortfolioPosition(
        portfolio_id=portfolio.id,
        asset_symbol="BTC",
        quantity=Decimal("1.0"),
        avg_price=Decimal("60000.0"),
    )
    pos_eth = PortfolioPosition(
        portfolio_id=portfolio.id,
        asset_symbol="ETH",
        quantity=Decimal("1.0"),
        avg_price=Decimal("3000.0"),
    )
    # Add prices so weighting is computed from current price
    p_btc = Price(
        asset_symbol="BTC",
        date=datetime.now(tz=timezone.utc).date(),
        open=Decimal("60000"), high=Decimal("61000"),
        low=Decimal("59000"), close=Decimal("60000"), volume=1000,
    )
    p_eth = Price(
        asset_symbol="ETH",
        date=datetime.now(tz=timezone.utc).date(),
        open=Decimal("3000"), high=Decimal("3100"),
        low=Decimal("2900"), close=Decimal("3000"), volume=500,
    )
    db.add_all([pos_btc, pos_eth, p_btc, p_eth])
    await db.commit()

    n = await generate_actions(db, portfolio_id=portfolio.id)
    assert n >= 1

    from sqlalchemy import select
    result = await db.execute(
        select(Action)
        .where(Action.portfolio_id == portfolio.id, Action.action_type == "review")
    )
    actions = result.scalars().all()
    assert len(actions) >= 1
    a = actions[0]
    assert a.asset_symbol == "BTC"
    assert a.rationale["trigger"] == "portfolio_concentration"
    assert a.rationale["weight"] > 0.40


# ── Trigger 5: regime shift ───────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_regime_shift_creates_reduce_action(db, client):
    now = datetime.now(tz=timezone.utc)
    old_r = _make_regime("risk_on", detected_at=now - timedelta(hours=2))
    new_r = _make_regime("risk_off", detected_at=now)
    db.add_all([old_r, new_r])
    await db.commit()

    n = await generate_actions(db)
    assert n >= 1

    from sqlalchemy import select
    result = await db.execute(
        select(Action).where(Action.action_type == "reduce", Action.asset_symbol.is_(None))
    )
    actions = result.scalars().all()
    assert len(actions) >= 1
    a = actions[0]
    assert a.priority == "high"
    assert a.rationale["trigger"] == "regime_shift"
    assert a.rationale["old_regime_key"] == "risk_on"
    assert a.rationale["new_regime_key"] == "risk_off"


# ── Deduplication ─────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_no_duplicate_actions(db, client):
    from tests.conftest import make_forecast

    fc = make_forecast(direction="down", probability=0.65, confidence=0.35)
    db.add(fc)
    await db.commit()

    n1 = await generate_actions(db, asset_symbol="BTC", horizon_days=7)
    n2 = await generate_actions(db, asset_symbol="BTC", horizon_days=7)

    # Second call should create 0 new actions (same dedup key within window)
    assert n1 >= 1
    assert n2 == 0


# ── GET /actions endpoint ─────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_get_actions_endpoint(db, client: AsyncClient):
    action = Action(
        asset_symbol="BTC",
        portfolio_id=None,
        action_type="reduce",
        priority="high",
        title="Test action",
        message="Test message",
        rationale={"dedup_key": "test_key_unique_abc", "trigger": "test"},
    )
    db.add(action)
    await db.commit()

    resp = await client.get("/actions")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) >= 1
    assert any(d["action_type"] == "reduce" for d in data)


@pytest.mark.asyncio
async def test_get_actions_filter_by_asset(db, client: AsyncClient):
    a1 = Action(
        asset_symbol="BTC",
        portfolio_id=None,
        action_type="reduce",
        priority="high",
        title="BTC action",
        message="msg",
        rationale={"dedup_key": "btc_filter_test"},
    )
    a2 = Action(
        asset_symbol="ETH",
        portfolio_id=None,
        action_type="wait",
        priority="medium",
        title="ETH action",
        message="msg",
        rationale={"dedup_key": "eth_filter_test"},
    )
    db.add_all([a1, a2])
    await db.commit()

    resp = await client.get("/actions?asset=BTC")
    assert resp.status_code == 200
    data = resp.json()
    assert all(d["asset_symbol"] == "BTC" for d in data)
    assert len(data) == 1


@pytest.mark.asyncio
async def test_get_actions_invalid_type_returns_422(client: AsyncClient):
    resp = await client.get("/actions?action_type=invalid")
    assert resp.status_code == 422
