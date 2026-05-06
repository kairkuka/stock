"""
Tests for the backtest service.

evaluate_due_forecasts() runs real SQL against the PostgreSQL test DB.
"""

from datetime import datetime, timezone, timedelta
from decimal import Decimal

from tests.conftest import make_forecast


async def _insert_price(db, asset_symbol: str, price_date, close: float = 52_000.0):
    from app.models.price import Price
    p = Price(
        asset_symbol=asset_symbol,
        date=price_date,
        open=Decimal(str(close * 0.99)),
        high=Decimal(str(close * 1.02)),
        low=Decimal(str(close * 0.98)),
        close=Decimal(str(close)),
        volume=Decimal("1000000"),
        source="test",
    )
    db.add(p)
    await db.commit()
    return p


async def test_evaluate_due_forecast(client, db):
    """
    A forecast whose horizon has elapsed AND a price row exists on the target
    date is evaluated and returns evaluated=1.
    """
    # Forecast generated 14 days ago with a 7-day horizon → target was 7 days ago
    past_gen = datetime.now(tz=timezone.utc) - timedelta(days=14)
    fc = make_forecast(
        asset_symbol="BTC",
        horizon_days=7,
        generated_at=past_gen,
        base_price=50_000.0,
    )
    db.add(fc)
    await db.commit()
    await db.refresh(fc)

    # Price for the target date (7 days after generation = 7 days ago)
    target_date = (past_gen + timedelta(days=7)).date()
    await _insert_price(db, "BTC", target_date, close=52_000.0)

    resp = await client.post("/backtests/evaluate-due")
    assert resp.status_code == 200
    body = resp.json()
    assert body["evaluated"] == 1
    assert body["skipped_no_price"] == 0


async def test_future_forecast_skipped(client, db):
    """
    A forecast whose horizon has NOT elapsed is not picked up by evaluate-due.
    """
    # Forecast generated 3 days ago with a 7-day horizon → still 4 days to go
    fc = make_forecast(
        asset_symbol="BTC",
        horizon_days=7,
        generated_at=datetime.now(tz=timezone.utc) - timedelta(days=3),
    )
    db.add(fc)
    await db.commit()

    resp = await client.post("/backtests/evaluate-due")
    assert resp.status_code == 200
    body = resp.json()
    assert body["evaluated"] == 0
    assert body["skipped_no_price"] == 0


async def test_evaluate_idempotent(client, db):
    """
    Calling evaluate-due twice for the same forecast evaluates it exactly once.
    """
    past_gen = datetime.now(tz=timezone.utc) - timedelta(days=14)
    fc = make_forecast(
        asset_symbol="BTC",
        horizon_days=7,
        generated_at=past_gen,
    )
    db.add(fc)
    await db.commit()
    await db.refresh(fc)

    target_date = (past_gen + timedelta(days=7)).date()
    await _insert_price(db, "BTC", target_date)

    # First call: evaluates the forecast
    r1 = await client.post("/backtests/evaluate-due")
    assert r1.json()["evaluated"] == 1

    # Second call: forecast already has an evaluation row → skipped
    r2 = await client.post("/backtests/evaluate-due")
    assert r2.json()["evaluated"] == 0


async def test_evaluate_skipped_no_price(client, db):
    """
    A due forecast with no matching price row is skipped (not errored).
    """
    past_gen = datetime.now(tz=timezone.utc) - timedelta(days=14)
    fc = make_forecast(
        asset_symbol="BTC",
        horizon_days=7,
        generated_at=past_gen,
    )
    db.add(fc)
    await db.commit()
    # No price inserted for the target date

    resp = await client.post("/backtests/evaluate-due")
    assert resp.status_code == 200
    body = resp.json()
    assert body["evaluated"] == 0
    assert body["skipped_no_price"] == 1


async def test_backtest_metrics_empty(client):
    """GET /backtests/metrics with no evaluations → zeros."""
    resp = await client.get("/backtests/metrics")
    assert resp.status_code == 200
    body = resp.json()
    assert body["total_evaluated"] == 0
    assert body["direction_accuracy"] is None
