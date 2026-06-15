"""Attendance endpoints: the scan that records a check-in or check-out."""

from __future__ import annotations

from flask import Blueprint, current_app, jsonify, request, session

from app.api.errors import APIError
from app.models import EventType
from app.services import attendance_service as svc
from app.services.qr_service import ExpiredQRToken, InvalidQRToken

bp = Blueprint("attendance", __name__, url_prefix="/api/attendance")

# Map every domain failure to a (status, machine-code) pair for the client.
_ERROR_MAP: dict[type[Exception], tuple[int, str]] = {
    ExpiredQRToken: (410, "qr_expired"),
    InvalidQRToken: (400, "qr_invalid"),
    svc.SessionNotFound: (404, "not_found"),
    svc.SessionNotOpen: (409, "session_closed"),
    svc.UserNotFound: (404, "user_not_found"),
    svc.DuplicateScan: (409, "duplicate_scan"),
    svc.InvalidEventOrder: (409, "invalid_order"),
}


@bp.post("/scan")
def scan():
    """Record a check-in or check-out from a scanned QR token.

    Body: ``{"token": str, "event_type": "check_in"|"check_out", "user_id"?: int}``.
    ``user_id`` may be omitted if an attendee is signed in to the server-side
    session (see the scan page flow).
    """
    data = request.get_json(silent=True) or {}

    token = (data.get("token") or "").strip()
    if not token:
        raise APIError("token is required", status=422, code="validation_error")

    try:
        event_type = EventType(data.get("event_type"))
    except ValueError:
        raise APIError(
            "event_type must be 'check_in' or 'check_out'",
            status=422,
            code="validation_error",
        )

    # Identity comes from the request body or the signed-in attendee session.
    user_id = data.get("user_id") or session.get("attendee_id")
    if not user_id:
        raise APIError("user_id is required (or sign in first)", status=422, code="validation_error")

    try:
        event = svc.record_scan(
            secret_key=current_app.config["SECRET_KEY"],
            ttl_seconds=current_app.config["QR_TTL_SECONDS"],
            token=token,
            user_id=int(user_id),
            event_type=event_type,
        )
    except tuple(_ERROR_MAP) as exc:
        status, code = _ERROR_MAP[type(exc)]
        raise APIError(str(exc), status=status, code=code) from exc

    return (
        jsonify(
            {
                "message": f"{event_type.value.replace('_', ' ')} recorded",
                "event": event.to_dict(),
            }
        ),
        201,
    )
