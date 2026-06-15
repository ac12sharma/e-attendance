"""Admin-only views over attendance records."""

from __future__ import annotations

from flask import Blueprint, jsonify
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.api.auth import admin_required
from app.api.errors import APIError
from app.extensions import db
from app.models import AttendanceEvent, EventType, Session

bp = Blueprint("admin", __name__, url_prefix="/api/admin")


@bp.get("/sessions/<int:session_id>/attendance")
@admin_required
def session_attendance(session_id: int):
    """Per-session roster: one row per attendee with their in/out times.

    Collapses the raw check-in / check-out events into a status the admin
    view can render directly.
    """
    session_row = db.session.get(Session, session_id)
    if session_row is None:
        raise APIError("session not found", status=404, code="not_found")

    events = db.session.scalars(
        select(AttendanceEvent)
        .where(AttendanceEvent.session_id == session_id)
        .order_by(AttendanceEvent.scanned_at)
        .options(selectinload(AttendanceEvent.user))
    ).all()

    roster: dict[int, dict] = {}
    for event in events:
        row = roster.setdefault(
            event.user_id,
            {"user": event.user.to_dict(), "check_in_at": None, "check_out_at": None},
        )
        # Reuse the model's serializer so the timestamp is UTC-aware (it adds
        # the +00:00 offset SQLite drops) and the browser converts it correctly.
        timestamp = event.to_dict()["scanned_at"]
        if event.event_type is EventType.CHECK_IN:
            row["check_in_at"] = timestamp
        else:
            row["check_out_at"] = timestamp

    for row in roster.values():
        row["status"] = "checked_out" if row["check_out_at"] else "checked_in"

    rows = sorted(roster.values(), key=lambda r: r["check_in_at"] or "")
    return jsonify(
        {
            "session": session_row.to_dict(),
            "roster": rows,
            "present": sum(1 for r in rows if r["status"] == "checked_in"),
            "checked_out": sum(1 for r in rows if r["status"] == "checked_out"),
            "total": len(rows),
        }
    )
