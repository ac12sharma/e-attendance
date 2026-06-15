"""Endpoint tests for the scan flow — the security-critical path."""

from __future__ import annotations


def _token(admin, session_id):
    return admin.get(f"/api/sessions/{session_id}/qr").get_json()["token"]


def test_check_in_then_check_out(admin, attendee, open_session):
    sid = open_session["id"]
    token = _token(admin, sid)

    r1 = attendee.post("/api/attendance/scan", json={"token": token, "event_type": "check_in"})
    assert r1.status_code == 201
    assert r1.get_json()["event"]["event_type"] == "check_in"

    r2 = attendee.post("/api/attendance/scan", json={"token": token, "event_type": "check_out"})
    assert r2.status_code == 201
    assert r2.get_json()["event"]["event_type"] == "check_out"


def test_duplicate_check_in_is_rejected(admin, attendee, open_session):
    sid = open_session["id"]
    token = _token(admin, sid)
    attendee.post("/api/attendance/scan", json={"token": token, "event_type": "check_in"})
    dup = attendee.post("/api/attendance/scan", json={"token": token, "event_type": "check_in"})
    assert dup.status_code == 409
    assert dup.get_json()["error"] == "duplicate_scan"


def test_check_out_before_check_in_is_rejected(admin, client, open_session):
    sid = open_session["id"]
    token = _token(admin, sid)
    user = client.post("/api/users", json={"name": "Solo", "email": "solo@example.com"}).get_json()
    res = client.post(
        "/api/attendance/scan",
        json={"token": token, "event_type": "check_out", "user_id": user["id"]},
    )
    assert res.status_code == 409
    assert res.get_json()["error"] == "invalid_order"


def test_forged_token_is_rejected(admin, attendee, open_session):
    token = _token(admin, open_session["id"])
    res = attendee.post(
        "/api/attendance/scan", json={"token": token + "x", "event_type": "check_in"}
    )
    assert res.status_code == 400
    assert res.get_json()["error"] == "qr_invalid"


def test_expired_token_is_rejected(app, admin, attendee, open_session):
    token = _token(admin, open_session["id"])
    app.config["QR_TTL_SECONDS"] = -1  # make any token read as expired, no sleep
    res = attendee.post("/api/attendance/scan", json={"token": token, "event_type": "check_in"})
    assert res.status_code == 410
    assert res.get_json()["error"] == "qr_expired"


def test_scan_on_closed_session_is_rejected(admin, attendee, open_session):
    sid = open_session["id"]
    token = _token(admin, sid)
    admin.post(f"/api/sessions/{sid}/close")
    res = attendee.post("/api/attendance/scan", json={"token": token, "event_type": "check_in"})
    assert res.status_code == 409
    assert res.get_json()["error"] == "session_closed"


def test_scan_requires_identity(client, admin, open_session):
    # Anonymous client with no user_id and no signed-in attendee.
    token = _token(admin, open_session["id"])
    res = client.post("/api/attendance/scan", json={"token": token, "event_type": "check_in"})
    assert res.status_code == 422


def test_scan_bad_event_type(attendee, admin, open_session):
    token = _token(admin, open_session["id"])
    res = attendee.post("/api/attendance/scan", json={"token": token, "event_type": "teleport"})
    assert res.status_code == 422


def test_scan_with_explicit_user_id(admin, client, open_session):
    sid = open_session["id"]
    token = _token(admin, sid)
    user = client.post("/api/users", json={"name": "Exp", "email": "exp@example.com"}).get_json()
    res = client.post(
        "/api/attendance/scan",
        json={"token": token, "event_type": "check_in", "user_id": user["id"]},
    )
    assert res.status_code == 201
