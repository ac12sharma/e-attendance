"""Attendance business logic: turn a scan into a validated event.

This is the security-critical path. A scan is only recorded if **all** of
these hold:

1. The QR token's signature is valid (not forged).            -> InvalidQRToken
2. The token is within its TTL (not a replayed old photo).    -> ExpiredQRToken
3. The session exists and is currently open.                  -> SessionNotOpen
4. The user exists.                                           -> UserNotFound
5. The event order makes sense (no check-out before check-in).-> InvalidEventOrder
6. It isn't a repeat of an event already recorded.            -> DuplicateScan

Rule 6 is enforced twice on purpose: a pre-check for a friendly message, and
the DB UNIQUE constraint as the race-proof backstop (two simultaneous scans
can both pass the pre-check; only one survives the insert).
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models import AttendanceEvent, EventType, Session, User
from app.services.qr_service import read_qr_token


class SessionNotOpen(Exception):
    """The session is closed, not yet started, or past its expiry."""


class SessionNotFound(Exception):
    """The token resolved to a session id that no longer exists."""


class UserNotFound(Exception):
    """No user matches the supplied id."""


class DuplicateScan(Exception):
    """This user already recorded this event type for this session."""


class InvalidEventOrder(Exception):
    """Tried to check out without a prior check-in."""


def record_scan(
    secret_key: str,
    ttl_seconds: int,
    token: str,
    user_id: int,
    event_type: EventType,
) -> AttendanceEvent:
    """Validate a scan end-to-end and persist the resulting event.

    Raises one of the module's exceptions (or the QR token exceptions) on any
    failed check; returns the created :class:`AttendanceEvent` on success.
    """
    # 1 & 2: signature + freshness (raises ExpiredQRToken / InvalidQRToken).
    session_id = read_qr_token(secret_key, token, max_age=ttl_seconds)

    # 3: session must exist and currently accept scans.
    session = db.session.get(Session, session_id)
    if session is None:
        raise SessionNotFound("session no longer exists")
    if not session.is_open():
        raise SessionNotOpen("session is closed or expired")

    # 4: user must exist.
    if db.session.get(User, user_id) is None:
        raise UserNotFound("user not found")

    # 5 & 6 (pre-check): inspect what's already recorded for this pair.
    existing = db.session.scalars(
        select(AttendanceEvent).where(
            AttendanceEvent.session_id == session_id,
            AttendanceEvent.user_id == user_id,
        )
    ).all()
    recorded = {e.event_type for e in existing}

    if event_type in recorded:
        raise DuplicateScan(f"already recorded {event_type.value} for this session")
    if event_type is EventType.CHECK_OUT and EventType.CHECK_IN not in recorded:
        raise InvalidEventOrder("must check in before checking out")

    event = AttendanceEvent(session_id=session_id, user_id=user_id, event_type=event_type)
    db.session.add(event)
    try:
        db.session.commit()
    except IntegrityError as exc:
        # 6 (backstop): lost a race against a concurrent identical scan.
        db.session.rollback()
        raise DuplicateScan("duplicate scan") from exc
    return event
