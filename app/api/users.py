"""User endpoints: register attendees and list them."""

from __future__ import annotations

from flask import Blueprint, jsonify, request
from sqlalchemy import select

from app.api.errors import APIError
from app.extensions import db
from app.models import Role, User

bp = Blueprint("users", __name__, url_prefix="/api/users")


@bp.post("")
def create_user():
    """Register an attendee, or return the existing one for that email.

    Idempotent on email so the scan page can "log in" a returning attendee
    without erroring on a duplicate.
    """
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    email = (data.get("email") or "").strip().lower()
    if not name or not email:
        raise APIError("name and email are required", status=422, code="validation_error")

    existing = db.session.scalar(select(User).where(User.email == email))
    if existing is not None:
        return jsonify(existing.to_dict()), 200

    role = Role.ADMIN if data.get("role") == "admin" else Role.MEMBER
    user = User(name=name, email=email, role=role)
    db.session.add(user)
    db.session.commit()
    return jsonify(user.to_dict()), 201


@bp.get("")
def list_users():
    """List all registered users."""
    users = db.session.scalars(select(User).order_by(User.name)).all()
    return jsonify([u.to_dict() for u in users])


@bp.get("/<int:user_id>")
def get_user(user_id: int):
    """Fetch a single user by id."""
    user = db.session.get(User, user_id)
    if user is None:
        raise APIError("user not found", status=404, code="not_found")
    return jsonify(user.to_dict())
