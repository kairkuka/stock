"""Tests for alert listing, mark-read, and read-all endpoints."""

from tests.conftest import make_alert


async def test_list_alerts_empty(client):
    """GET /alerts with no data → empty list."""
    resp = await client.get("/alerts")
    assert resp.status_code == 200
    assert resp.json() == []


async def test_list_alerts(client, db):
    """GET /alerts returns seeded alerts."""
    db.add(make_alert(severity="high"))
    db.add(make_alert(severity="medium", title="Another Alert"))
    await db.commit()

    resp = await client.get("/alerts")
    assert resp.status_code == 200
    assert len(resp.json()) == 2


async def test_list_alerts_unread_filter(client, db):
    """GET /alerts?unread=true returns only unread alerts."""
    db.add(make_alert(is_read=False, title="Unread"))
    db.add(make_alert(is_read=True, title="Already read"))
    await db.commit()

    resp = await client.get("/alerts?unread=true")
    assert resp.status_code == 200
    items = resp.json()
    assert len(items) == 1
    assert items[0]["title"] == "Unread"


async def test_mark_alert_read(client, db):
    """PATCH /alerts/{id}/read flips is_read to True."""
    alert = make_alert(is_read=False)
    db.add(alert)
    await db.commit()
    await db.refresh(alert)

    resp = await client.patch(f"/alerts/{alert.id}/read")
    assert resp.status_code == 200
    assert resp.json()["is_read"] is True


async def test_mark_alert_read_not_found(client):
    """PATCH on a non-existent alert id → 404."""
    import uuid
    resp = await client.patch(f"/alerts/{uuid.uuid4()}/read")
    assert resp.status_code == 404


async def test_mark_all_alerts_read(client, db):
    """PATCH /alerts/read-all returns the count of alerts marked read."""
    db.add(make_alert(is_read=False, title="A1"))
    db.add(make_alert(is_read=False, title="A2"))
    db.add(make_alert(is_read=True,  title="A3"))
    await db.commit()

    resp = await client.patch("/alerts/read-all")
    assert resp.status_code == 200
    body = resp.json()
    assert body["marked_read"] == 2


async def test_list_alerts_severity_filter(client, db):
    """GET /alerts?severity=critical returns only critical alerts."""
    db.add(make_alert(severity="critical", title="Critical"))
    db.add(make_alert(severity="low", title="Low"))
    await db.commit()

    resp = await client.get("/alerts?severity=critical")
    assert resp.status_code == 200
    items = resp.json()
    assert all(i["severity"] == "critical" for i in items)


async def test_list_alerts_invalid_severity(client):
    """GET /alerts?severity=bogus → 422."""
    resp = await client.get("/alerts?severity=bogus")
    assert resp.status_code == 422
