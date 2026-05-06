"""Tests for GET /health, /health/db, /health/services."""


async def test_health_liveness(client):
    resp = await client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert "version" in body


async def test_health_db(client):
    resp = await client.get("/health/db")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert isinstance(body["latency_ms"], float)
    assert body["latency_ms"] >= 0


async def test_health_services(client):
    resp = await client.get("/health/services")
    # DB is up, so overall must be ok
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["db"]["status"] == "ok"
    assert "backend" in body["cache"]["backend"]  # "redis" or "memory" or "disabled"
