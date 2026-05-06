"""
Tests for portfolio CRUD and risk analysis.

The seed_default_user fixture creates the default user (SEED_USER_ID) that the
portfolio endpoints implicitly use.  BTC and GOLD are seeded by startup.
"""

import pytest


# ── helpers ───────────────────────────────────────────────────────────────────

async def _create_portfolio(client, name: str = "Test Portfolio") -> dict:
    resp = await client.post("/portfolios", json={"name": name})
    assert resp.status_code == 201
    return resp.json()


async def _add_position(client, portfolio_id: str, symbol: str = "BTC",
                         qty: float = 0.5, avg_price: float = 50_000.0) -> dict:
    resp = await client.post(
        f"/portfolios/{portfolio_id}/positions",
        json={
            "asset_symbol": symbol,
            "quantity": qty,
            "avg_price": avg_price,
        },
    )
    return resp


# ── tests ──────────────────────────────────────────────────────────────────────

async def test_create_portfolio(client):
    """POST /portfolios → 201 with name and id."""
    resp = await client.post("/portfolios", json={"name": "My Portfolio"})
    assert resp.status_code == 201
    body = resp.json()
    assert body["name"] == "My Portfolio"
    assert "id" in body


async def test_list_portfolios(client):
    """GET /portfolios returns created portfolios."""
    await _create_portfolio(client, "Alpha")
    await _create_portfolio(client, "Beta")

    resp = await client.get("/portfolios")
    assert resp.status_code == 200
    names = {p["name"] for p in resp.json()}
    assert {"Alpha", "Beta"}.issubset(names)


async def test_add_position(client):
    """POST /portfolios/{id}/positions → 201 with position data."""
    p = await _create_portfolio(client)
    resp = await _add_position(client, p["id"], symbol="BTC", qty=1.0, avg_price=48_000.0)
    assert resp.status_code == 201
    pos = resp.json()
    assert pos["asset_symbol"] == "BTC"
    assert float(pos["quantity"]) == pytest.approx(1.0)
    assert float(pos["avg_price"]) == pytest.approx(48_000.0)


async def test_duplicate_position_rejected(client):
    """Adding the same asset to the same portfolio twice → 409 Conflict."""
    p = await _create_portfolio(client)
    r1 = await _add_position(client, p["id"], symbol="BTC")
    assert r1.status_code == 201

    r2 = await _add_position(client, p["id"], symbol="BTC")
    assert r2.status_code == 409


async def test_analysis_returns_risk(client):
    """GET /portfolios/{id}/analysis returns a valid risk level."""
    p = await _create_portfolio(client)
    await _add_position(client, p["id"], symbol="BTC", qty=1.0, avg_price=50_000.0)

    resp = await client.get(f"/portfolios/{p['id']}/analysis")
    assert resp.status_code == 200
    body = resp.json()
    assert body["risk_level"] in {"low", "medium", "high"}
    assert "positions" in body
    assert len(body["positions"]) == 1


async def test_delete_position(client):
    """DELETE /portfolios/{pid}/positions/{pos_id} → 204."""
    p = await _create_portfolio(client)
    pos_resp = await _add_position(client, p["id"], symbol="BTC")
    pos_id = pos_resp.json()["id"]

    del_resp = await client.delete(f"/portfolios/{p['id']}/positions/{pos_id}")
    assert del_resp.status_code == 204

    # Analysis should now show no positions
    analysis = await client.get(f"/portfolios/{p['id']}/analysis")
    assert len(analysis.json()["positions"]) == 0


async def test_portfolio_not_found(client):
    """GET /portfolios/{unknown}/analysis → 404."""
    import uuid
    resp = await client.get(f"/portfolios/{uuid.uuid4()}/analysis")
    assert resp.status_code == 404
