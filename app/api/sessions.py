"""Session endpoints: create attendance windows and serve rotating QR codes."""

from __future__ import annotations

from datetime import timedelta

from flask import Blueprint, current_app, jsonify, request
from sqlalchemy import select

from app.api.auth import admin_required
from app.api.errors import APIError
from app.extensions import db
from app.models import Session, User, _utcnow
from app.services import qr_service

bp = Blueprint("sessions", __name__, url_prefix="/api/sessions")


@bp.post("")
@admin_required
def create_session():
    """Open a new attendance session.

    Body: ``{"title": str, "duration_minutes"?: int, "created_by"?: int}``.
    """
    data = request.get_json(silent=True) or {}
    title = (data.get("title") or "").strip()
    if not title:
        raise APIError("title is required", status=422, code="validation_error")

    try:
        duration = int(data.get("duration_minutes", 60))
    except (TypeError, ValueError):
        raise APIError("duration_minutes must be an integer", status=422, code="validation_error")
    if duration <= 0:
        raise APIError("duration_minutes must be positive", status=422, code="validation_error")

    created_by = data.get("created_by")
    if created_by is not None and db.session.get(User, created_by) is None:
        raise APIError("created_by user not found", status=422, code="validation_error")

    now = _utcnow()
    session = Session(
        title=title,
        created_by=created_by,
        starts_at=now,
        expires_at=now + timedelta(minutes=duration),
        is_active=True,
    )
    db.session.add(session)
    db.session.commit()
    return jsonify(session.to_dict()), 201


@bp.get("")
@admin_required
def list_sessions():
    """List sessions, newest first."""
    sessions = db.session.scalars(select(Session).order_by(Session.created_at.desc())).all()
    return jsonify([s.to_dict() for s in sessions])


@bp.get("/<int:session_id>")
def get_session(session_id: int):
    """Fetch a single session."""
    session = _get_session_or_404(session_id)
    return jsonify(session.to_dict())


@bp.get("/<int:session_id>/qr")
@admin_required
def get_session_qr(session_id: int):
    """Mint a fresh, short-lived QR for the session.

    The display polls this endpoint to rotate the QR before it expires, which
    is what defeats replay of a stale photographed code. Returns the signed
    token, the scan URL it encodes, an inline SVG, and the TTL in seconds.
    """
    session = _get_session_or_404(session_id)
    if not session.is_open():
        raise APIError("session is closed or expired", status=409, code="session_closed")

    ttl: int = current_app.config["QR_TTL_SECONDS"]
    token = qr_service.make_qr_token(current_app.config["SECRET_KEY"], session.id)
    # Built from the request host (not url_for) so the QR endpoint is
    # self-contained and the encoded URL works from a phone on the same LAN.
    scan_url = f"{request.host_url.rstrip('/')}/scan?token={token}"
    return jsonify(
        {
            "session_id": session.id,
            "token": token,
            "scan_url": scan_url,
            "expires_in": ttl,
            "svg": qr_service.render_svg(scan_url),
        }
    )


@bp.post("/<int:session_id>/close")
@admin_required
def close_session(session_id: int):
    """Close a session so no further scans are accepted."""
    session = _get_session_or_404(session_id)
    session.is_active = False
    db.session.commit()
    return jsonify(session.to_dict())


def _get_session_or_404(session_id: int) -> Session:
    session = db.session.get(Session, session_id)
    if session is None:
        raise APIError("session not found", status=404, code="not_found")
    return session
