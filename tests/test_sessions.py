"""Endpoint tests for session lifecycle and QR issuance."""

from __future__ import annotations


def test_create_requires_admin(client):
    res = client.post("/api/sessions", json={"title": "X"})
    assert res.status_code == 401
    assert res.get_json()["error"] == "unauthorized"


def test_admin_can_create_session(admin):
    res = admin.post("/api/sessions", json={"title": "Standup", "duration_minutes": 15})
    assert res.status_code == 201
    body = res.get_json()
    assert body["title"] == "Standup"
    assert body["is_open"] is True


def test_create_validation(admin):
    assert admin.post("/api/sessions", json={"title": ""}).status_code == 422
    assert admin.post("/api/sessions", json={"title": "ok", "duration_minutes": 0}).status_code == 422


def test_qr_endpoint_returns_token_and_svg(admin, open_session):
    res = admin.get(f"/api/sessions/{open_session['id']}/qr")
    assert res.status_code == 200
    body = res.get_json()
    assert body["token"]
    assert "<svg" in body["svg"]
    assert body["scan_url"].endswith(body["token"])


def test_qr_requires_admin(client, admin, open_session):
    # Anonymous client cannot pull the projector QR.
    assert client.get(f"/api/sessions/{open_session['id']}/qr").status_code == 401


def test_qr_rotates_each_call(admin, open_session):
    t1 = admin.get(f"/api/sessions/{open_session['id']}/qr").get_json()["token"]
    t2 = admin.get(f"/api/sessions/{open_session['id']}/qr").get_json()["token"]
    assert t1 != t2  # fresh nonce/timestamp every poll


def test_closed_session_refuses_qr(admin, open_session):
    sid = open_session["id"]
    assert admin.post(f"/api/sessions/{sid}/close").status_code == 200
    res = admin.get(f"/api/sessions/{sid}/qr")
    assert res.status_code == 409
    assert res.get_json()["error"] == "session_closed"


def test_get_missing_session_404(admin):
    assert admin.get("/api/sessions/999").status_code == 404
