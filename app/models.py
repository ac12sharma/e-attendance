"""Database models (SQLAlchemy 2.0 typed declarative style).

Schema overview (normalized, 3 tables)::

    users 1───< attendance_events >───1 sessions

* ``users``             — people who attend (and admins who run sessions).
* ``sessions``          — an attendance window (a class, meeting, shift...).
* ``attendance_events`` — one row per check-in / check-out scan.

A composite UNIQUE constraint on ``attendance_events`` is what makes
duplicate scans impossible at the database level rather than only in app code.
"""

from __future__ import annotations

import enum
from datetime import datetime, timezone

from sqlalchemy import (
    DateTime,
    Enum,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.extensions import db


def _utcnow() -> datetime:
    """Timezone-aware UTC now (Python-side default for inserts)."""
    return datetime.now(timezone.utc)


class Role(enum.Enum):
    """Authorization role for a user."""

    MEMBER = "member"
    ADMIN = "admin"


class EventType(enum.Enum):
    """Whether a scan recorded an arrival or a departure."""

    CHECK_IN = "check_in"
    CHECK_OUT = "check_out"


class User(db.Model):
    """A person who can be marked present, or an admin running sessions."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    # Unique + indexed: the natural lookup key for a person.
    email: Mapped[str] = mapped_column(String(255), nullable=False, unique=True, index=True)
    role: Mapped[Role] = mapped_column(Enum(Role), nullable=False, default=Role.MEMBER)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, server_default=func.now()
    )

    # Sessions this user created (admin); events this user generated.
    sessions: Mapped[list["Session"]] = relationship(back_populates="creator")
    events: Mapped[list["AttendanceEvent"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "email": self.email,
            "role": self.role.value,
            "created_at": _iso(self.created_at),
        }


class Session(db.Model):
    """An attendance window people scan into.

    A session is *active* between ``starts_at`` and ``expires_at`` while
    ``is_active`` is true. QR tokens minted for it are rejected once it closes.
    """

    __tablename__ = "sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    created_by: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    starts_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, server_default=func.now()
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    is_active: Mapped[bool] = mapped_column(nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, server_default=func.now()
    )

    creator: Mapped["User | None"] = relationship(back_populates="sessions")
    events: Mapped[list["AttendanceEvent"]] = relationship(
        back_populates="session", cascade="all, delete-orphan"
    )

    # Composite index: the admin view filters/sorts open sessions by expiry.
    __table_args__ = (Index("ix_sessions_active_expiry", "is_active", "expires_at"),)

    def is_open(self, now: datetime | None = None) -> bool:
        """True if the session currently accepts scans."""
        now = now or _utcnow()
        return self.is_active and _aware(self.starts_at) <= now <= _aware(self.expires_at)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "created_by": self.created_by,
            "starts_at": _iso(self.starts_at),
            "expires_at": _iso(self.expires_at),
            "is_active": self.is_active,
            "is_open": self.is_open(),
            "created_at": _iso(self.created_at),
        }


class AttendanceEvent(db.Model):
    """A single check-in or check-out scan."""

    __tablename__ = "attendance_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(
        ForeignKey("sessions.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    event_type: Mapped[EventType] = mapped_column(Enum(EventType), nullable=False)
    scanned_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, server_default=func.now()
    )

    session: Mapped["Session"] = relationship(back_populates="events")
    user: Mapped["User"] = relationship(back_populates="events")

    __table_args__ = (
        # The heart of duplicate-scan protection: a user may check in once and
        # check out once per session. A second identical scan violates this.
        UniqueConstraint("session_id", "user_id", "event_type", name="uq_event_per_user_session"),
        # Fast lookups for the admin attendance view (by session) and for a
        # user's own history (by user).
        Index("ix_events_session", "session_id"),
        Index("ix_events_user", "user_id"),
    )

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "session_id": self.session_id,
            "user_id": self.user_id,
            "event_type": self.event_type.value,
            "scanned_at": _iso(self.scanned_at),
        }


def _iso(value: datetime | None) -> str | None:
    """Serialize a datetime to an ISO-8601 string (assume UTC if naive)."""
    if value is None:
        return None
    return _aware(value).isoformat()


def _aware(value: datetime) -> datetime:
    """Coerce a possibly-naive datetime (e.g. from SQLite) to UTC-aware."""
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value
