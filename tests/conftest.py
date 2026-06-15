"""Shared pytest fixtures.

Each test gets a freshly built app on an in-memory SQLite database, so tests
are fully isolated and never touch disk or each other's data.
"""

from __future__ import annotations

import pytest
from flask import Flask
from flask.testing import FlaskClient

from app import create_app
from app.config import TestingConfig


@pytest.fixture
def app() -> Flask:
    """A fresh application bound to an in-memory DB (tables auto-created)."""
    return create_app(TestingConfig)


@pytest.fixture
def client(app: Flask) -> FlaskClient:
    """An anonymous client."""
    return app.test_client()


@pytest.fixture
def admin(app: Flask) -> FlaskClient:
    """A client already authenticated as admin (server-side session set)."""
    c = app.test_client()
    res = c.post("/api/admin/login", json={"password": TestingConfig.ADMIN_PASSWORD})
    assert res.status_code == 200
    return c


@pytest.fixture
def attendee(app: Flask) -> FlaskClient:
    """A client signed in as a regular attendee."""
    c = app.test_client()
    res = c.post("/api/me", json={"name": "Ada Lovelace", "email": "ada@example.com"})
    assert res.status_code == 200
    return c


@pytest.fixture
def open_session(admin: FlaskClient) -> dict:
    """An open session created by the admin fixture."""
    res = admin.post("/api/sessions", json={"title": "CS101", "duration_minutes": 30})
    assert res.status_code == 201
    return res.get_json()


def fresh_token(admin: FlaskClient, session_id: int) -> str:
    """Mint a current QR token for a session (admin-only endpoint)."""
    res = admin.get(f"/api/sessions/{session_id}/qr")
    assert res.status_code == 200
    return res.get_json()["token"]
