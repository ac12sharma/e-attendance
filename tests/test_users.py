"""Endpoint tests for user registration and lookup."""

from __future__ import annotations


def test_create_user(client):
    res = client.post("/api/users", json={"name": "Grace Hopper", "email": "grace@example.com"})
    assert res.status_code == 201
    body = res.get_json()
    assert body["email"] == "grace@example.com"
    assert body["role"] == "member"


def test_create_user_is_idempotent_on_email(client):
    first = client.post("/api/users", json={"name": "Grace", "email": "grace@example.com"})
    second = client.post("/api/users", json={"name": "Grace H.", "email": "grace@example.com"})
    assert first.status_code == 201
    assert second.status_code == 200  # returns existing, not a duplicate
    assert first.get_json()["id"] == second.get_json()["id"]


def test_create_user_validation(client):
    res = client.post("/api/users", json={"name": "", "email": ""})
    assert res.status_code == 422
    assert res.get_json()["error"] == "validation_error"


def test_email_is_normalized_lowercase(client):
    res = client.post("/api/users", json={"name": "Mix", "email": "MiXeD@Example.com"})
    assert res.get_json()["email"] == "mixed@example.com"


def test_get_missing_user_404(client):
    assert client.get("/api/users/999").status_code == 404


def test_list_users(client):
    client.post("/api/users", json={"name": "A", "email": "a@example.com"})
    client.post("/api/users", json={"name": "B", "email": "b@example.com"})
    res = client.get("/api/users")
    assert res.status_code == 200
    assert len(res.get_json()) == 2
