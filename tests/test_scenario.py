"""
Tests for the scenario simulation engine.

The scenario service is a pure rule-based computation with no external API
calls, so it runs against the test DB without any additional mocking.
BTC is seeded by the startup fixture.
"""


async def test_scenario_valid(client):
    """Valid request with a single override → 200 with baseline, scenario, delta."""
    resp = await client.post(
        "/scenario",
        json={
            "asset_symbol": "BTC",
            "horizon_days": 30,
            "overrides": {"fed_rate": 0.01},
            "region_key": "global",
        },
    )
    assert resp.status_code == 200
    body = resp.json()

    # Shape
    for key in ("baseline", "scenario", "delta", "applied_overrides"):
        assert key in body

    # Baseline and scenario must each have probability and confidence
    for side in ("baseline", "scenario"):
        assert 0.0 <= body[side]["probability"] <= 1.0
        assert 0.0 <= body[side]["confidence"] <= 1.0
        assert body[side]["direction"] in {"up", "down", "neutral"}

    # Delta shape
    assert "probability_change" in body["delta"]
    assert "confidence_change" in body["delta"]
    assert "direction_changed" in body["delta"]

    # Applied overrides must match what was sent
    assert body["applied_overrides"] == {"fed_rate": 0.01}


async def test_scenario_confidence_reduced_vs_baseline(client):
    """Scenario confidence must be lower than baseline (epistemic penalty)."""
    resp = await client.post(
        "/scenario",
        json={
            "asset_symbol": "BTC",
            "horizon_days": 7,
            "overrides": {"fed_rate": 0.05, "us10y": 0.02},
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["scenario"]["confidence"] <= body["baseline"]["confidence"]


async def test_scenario_empty_overrides_rejected(client):
    """Empty overrides dict → 422 (Pydantic validation)."""
    resp = await client.post(
        "/scenario",
        json={
            "asset_symbol": "BTC",
            "horizon_days": 30,
            "overrides": {},
        },
    )
    assert resp.status_code == 422


async def test_scenario_unknown_factor_rejected(client):
    """Unknown factor key → 422 (Pydantic validation)."""
    resp = await client.post(
        "/scenario",
        json={
            "asset_symbol": "BTC",
            "horizon_days": 7,
            "overrides": {"nonexistent_factor_xyz": 0.01},
        },
    )
    assert resp.status_code == 422


async def test_scenario_override_out_of_range(client):
    """Override value > ±50 % → 422."""
    resp = await client.post(
        "/scenario",
        json={
            "asset_symbol": "BTC",
            "horizon_days": 7,
            "overrides": {"fed_rate": 0.99},
        },
    )
    assert resp.status_code == 422


async def test_scenario_unknown_asset(client):
    """Unknown asset → 404 from the service."""
    resp = await client.post(
        "/scenario",
        json={
            "asset_symbol": "FAKECOIN",
            "horizon_days": 7,
            "overrides": {"fed_rate": 0.01},
        },
    )
    assert resp.status_code == 404
