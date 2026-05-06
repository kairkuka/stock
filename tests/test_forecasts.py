"""
Tests for the forecast endpoints.

generate_explanation and detect_forecast_alerts are mocked so no OpenAI key
is required.  generate_forecast runs the real rule-based engine against the
test DB (BTC asset is seeded by startup; price history and factor relations are
absent, so a neutral low-confidence forecast is produced — the tests only
check shape and constraints).
"""

import uuid
from unittest.mock import AsyncMock, patch

import pytest

from tests.conftest import make_explanation


# ── helpers ───────────────────────────────────────────────────────────────────

def _mock_explanation(forecast_id):
    from app.models.forecast_explanation import ForecastExplanation
    return ForecastExplanation(
        id=uuid.uuid4(),
        forecast_id=forecast_id,
        asset_symbol="BTC",
        summary="Mock explanation",
        key_drivers=[],
        risks=[],
        confidence_notes=[],
    )


# ── tests ──────────────────────────────────────────────────────────────────────

async def test_generate_forecast_valid(client):
    """Valid asset + horizon → 201 with forecast and explanation fields."""
    with patch(
        "app.routes.forecasts.generate_explanation",
        new_callable=AsyncMock,
    ) as mock_exp, patch(
        "app.routes.forecasts.detect_forecast_alerts",
        new_callable=AsyncMock,
    ):
        mock_exp.side_effect = lambda db, forecast_id, **_: _mock_explanation(forecast_id)

        resp = await client.post(
            "/forecasts/generate",
            json={"asset_symbol": "BTC", "horizon_days": 7},
        )

    assert resp.status_code == 201
    body = resp.json()
    assert body["forecast"]["asset_symbol"] == "BTC"
    assert body["forecast"]["horizon_days"] == 7
    assert body["forecast"]["direction"] in {"up", "down", "neutral"}
    assert 0.0 <= float(body["forecast"]["probability"]) <= 1.0
    assert 0.0 <= float(body["forecast"]["confidence"]) <= 1.0
    assert body["explanation"]["summary"] == "Mock explanation"


async def test_generate_forecast_confidence_breakdown(client):
    """Forecast response must include a non-null confidence_breakdown dict."""
    with patch(
        "app.routes.forecasts.generate_explanation",
        new_callable=AsyncMock,
    ) as mock_exp, patch(
        "app.routes.forecasts.detect_forecast_alerts",
        new_callable=AsyncMock,
    ):
        mock_exp.side_effect = lambda db, fid, **_: _mock_explanation(fid)

        resp = await client.post(
            "/forecasts/generate",
            json={"asset_symbol": "BTC", "horizon_days": 30},
        )

    assert resp.status_code == 201
    breakdown = resp.json()["forecast"]["confidence_breakdown"]
    assert breakdown is not None
    assert isinstance(breakdown, dict)
    assert len(breakdown) > 0


async def test_generate_forecast_invalid_horizon(client):
    """Non-standard horizon → 422 Unprocessable Entity."""
    resp = await client.post(
        "/forecasts/generate",
        json={"asset_symbol": "BTC", "horizon_days": 14},
    )
    assert resp.status_code == 422


async def test_generate_forecast_unknown_asset(client):
    """Unknown asset symbol → 404."""
    with patch(
        "app.routes.forecasts.generate_explanation",
        new_callable=AsyncMock,
    ), patch(
        "app.routes.forecasts.detect_forecast_alerts",
        new_callable=AsyncMock,
    ):
        resp = await client.post(
            "/forecasts/generate",
            json={"asset_symbol": "UNKNOWN999", "horizon_days": 7},
        )

    assert resp.status_code == 404


async def test_generate_forecast_includes_explanation(client):
    """Response schema must include both forecast and explanation keys."""
    with patch(
        "app.routes.forecasts.generate_explanation",
        new_callable=AsyncMock,
    ) as mock_exp, patch(
        "app.routes.forecasts.detect_forecast_alerts",
        new_callable=AsyncMock,
    ):
        mock_exp.side_effect = lambda db, fid, **_: _mock_explanation(fid)

        resp = await client.post(
            "/forecasts/generate",
            json={"asset_symbol": "BTC", "horizon_days": 90},
        )

    assert resp.status_code == 201
    keys = set(resp.json().keys())
    assert {"forecast", "explanation"}.issubset(keys)


async def test_list_forecasts_empty(client):
    """List forecasts with no data → empty array."""
    resp = await client.get("/forecasts")
    assert resp.status_code == 200
    assert resp.json() == []


async def test_latest_forecast_not_found(client):
    """Latest forecast for unknown asset → 404."""
    resp = await client.get("/forecasts/latest?asset=GHOST&horizon_days=7")
    assert resp.status_code == 404
