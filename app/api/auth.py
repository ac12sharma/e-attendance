"""Server-side session auth for two roles.

Flask's ``session`` is a cookie signed (and tamper-proofed) with the app's
SECRET_KEY — the client can read it but cannot forge it. Two independent keys
live there:

* ``is_admin``    — set by a correct admin-password login; gates admin views.
* ``attendee_id`` — the signed-in attendee, so the scan page can omit a
  user_id and the server still knows who is scanning.

The :func:`admin_required` decorator is imported by any blueprint that needs
to protect a route.
"""

from __future__ import annotations

import hmac
from functools import wraps
from typing import Callable

from flask import Blueprint, current_app, jsonify, request, session
from sqlalchemy import select

from app.api.errors import APIError
from app.extensions import db
from app.models import Role, User

bp = Blueprint("auth", __name__, url_prefix="/api")


def is_admin() -> bool:
    """True if the current session is authenticated as admin."""
    return bool(session.get("is_admin"))


def admin_required(view: Callable) -> Callable:
    """Reject the request with 401 unless the session is an admin."""

    @wraps(view)
    def wrapper(*args, **kwargs):
        if not is_admin():
            raise APIError("admin authentication required", status=401, code="unauthorized")
        return view(*args, **kwargs)

    return wrapper


# --- Admin session -------------------------------------------------------

@bp.post("/admin/login")
def admin_login():
    """Authenticate as admin with the configured password."""
    data = request.get_json(silent=True) or {}
    supplied = data.get("password") or ""
    expected = current_app.config["ADMIN_PASSWORD"]
    # Constant-time comparison avoids leaking the password via timing.
    if not hmac.compare_digest(str(supplied), str(expected)):
        raise APIError("invalid password", status=401, code="unauthorized")
    session["is_admin"] = True
    session.permanent = True
    return jsonify({"is_admin": True})


@bp.post("/admin/logout")
def admin_logout():
    session.pop("is_admin", None)
    return jsonify({"is_admin": False})


@bp.get("/admin/me")
def admin_me():
    return jsonify({"is_admin": is_admin()})


# --- Attendee session ----------------------------------------------------

@bp.post("/me")
def attendee_sign_in():
    """Sign in (get-or-create) an attendee and store them in the session."""
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    email = (data.get("email") or "").strip().lower()
    if not name or not email:
        raise APIError("name and email are required", status=422, code="validation_error")

    user = db.session.scalar(select(User).where(User.email == email))
    if user is None:
        user = User(name=name, email=email, role=Role.MEMBER)
        db.session.add(user)
        db.session.commit()

    session["attendee_id"] = user.id
    session.permanent = True
    return jsonify(user.to_dict())


@bp.get("/me")
def attendee_me():
    """Return the signed-in attendee, or 401 if none."""
    attendee_id = session.get("attendee_id")
    user = db.session.get(User, attendee_id) if attendee_id else None
    if user is None:
        raise APIError("not signed in", status=401, code="unauthorized")
    return jsonify(user.to_dict())


@bp.post("/me/logout")
def attendee_sign_out():
    session.pop("attendee_id", None)
    return jsonify({"signed_in": False})
