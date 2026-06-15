"""Endpoint tests for admin auth and the attendance roster view."""

from __future__ import annotations


def test_login_with_wrong_password(client):
    res = client.post("/api/admin/login", json={"password": "wrong"})
    assert res.status_code == 401


def test_login_sets_session(client):
    assert client.get("/api/admin/me").get_json()["is_admin"] is False
    client.post("/api/admin/login", json={"password": "test-admin"})
    assert client.get("/api/admin/me").get_json()["is_admin"] is True


def test_logout_clears_session(admin):
    assert admin.get("/api/admin/me").get_json()["is_admin"] is True
    admin.post("/api/admin/logout")
    assert admin.get("/api/admin/me").get_json()["is_admin"] is False


def test_roster_requires_admin(client, admin, open_session):
    assert client.get(f"/api/admin/sessions/{open_session['id']}/attendance").status_code == 401


def test_roster_reflects_scans(admin, attendee, open_session):
    sid = open_session["id"]
    token = admin.get(f"/api/sessions/{sid}/qr").get_json()["token"]
    attendee.post("/api/attendance/scan", json={"token": token, "event_type": "check_in"})

    res = admin.get(f"/api/admin/sessions/{sid}/attendance")
    assert res.status_code == 200
    body = res.get_json()
    assert body["present"] == 1
    assert body["checked_out"] == 0
    assert body["total"] == 1
    assert body["roster"][0]["status"] == "checked_in"
    assert body["roster"][0]["check_in_at"] is not None

    # After check-out the roster reflects the new status.
    attendee.post("/api/attendance/scan", json={"token": token, "event_type": "check_out"})
    body = admin.get(f"/api/admin/sessions/{sid}/attendance").get_json()
    assert body["present"] == 0
    assert body["checked_out"] == 1
    assert body["roster"][0]["status"] == "checked_out"


def test_attendee_sign_in_and_me(client):
    assert client.get("/api/me").status_code == 401
    res = client.post("/api/me", json={"name": "Ada", "email": "ada@example.com"})
    assert res.status_code == 200
    assert client.get("/api/me").get_json()["email"] == "ada@example.com"
