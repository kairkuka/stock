"""
Tests for factor-relation CRUD.

BTC and GOLD are seeded by startup.  Each test inserts its own factor-relation
rows as needed and the autouse clean_db fixture truncates between tests.
"""


_BTC_RELATION = {
    "asset_symbol": "BTC",
    "factor_key": "fed_rate",
    "relationship_type": "negative",
    "weight": "0.80",
    "lag_days": 3,
    "description": "Higher rates pressure risk assets",
}


async def test_list_factor_relations_by_asset(client, db):
    """GET /factor-relations?asset=BTC returns only BTC rows."""
    from app.models.factor_relation import FactorRelation
    from decimal import Decimal

    row = FactorRelation(
        asset_symbol="BTC",
        factor_key="market_sentiment",
        relationship_type="positive",
        weight=Decimal("0.60"),
        region_key="global",
    )
    db.add(row)
    await db.commit()

    resp = await client.get("/factor-relations?asset=BTC")
    assert resp.status_code == 200
    items = resp.json()
    assert len(items) >= 1
    assert all(i["asset_symbol"] == "BTC" for i in items)


async def test_create_factor_relation(client):
    """POST /factor-relations → 201 with created row."""
    resp = await client.post("/factor-relations", json=_BTC_RELATION)
    assert resp.status_code == 201
    body = resp.json()
    assert body["asset_symbol"] == "BTC"
    assert body["factor_key"] == "fed_rate"
    assert body["relationship_type"] == "negative"
    assert float(body["weight"]) == pytest.approx(0.80, abs=1e-4)


async def test_duplicate_relation_rejected(client):
    """Creating the same (asset, factor, region) twice → 409 Conflict."""
    await client.post("/factor-relations", json=_BTC_RELATION)
    resp2 = await client.post("/factor-relations", json=_BTC_RELATION)
    assert resp2.status_code == 409


async def test_invalid_weight_rejected(client):
    """Weight > 1 → 422 Unprocessable Entity."""
    bad = {**_BTC_RELATION, "weight": "1.50"}
    resp = await client.post("/factor-relations", json=bad)
    assert resp.status_code == 422


async def test_zero_weight_rejected(client):
    """Weight = 0 → 422 (must be > 0)."""
    bad = {**_BTC_RELATION, "weight": "0.00"}
    resp = await client.post("/factor-relations", json=bad)
    assert resp.status_code == 422


async def test_get_relations_for_asset(client):
    """GET /factor-relations/{symbol} returns rows for the asset."""
    await client.post("/factor-relations", json=_BTC_RELATION)
    resp = await client.get("/factor-relations/BTC")
    assert resp.status_code == 200
    assert isinstance(resp.json(), list)


async def test_get_relations_for_unknown_asset(client):
    """GET /factor-relations/UNKNOWN → 404."""
    resp = await client.get("/factor-relations/UNKNOWN")
    assert resp.status_code == 404


import pytest
