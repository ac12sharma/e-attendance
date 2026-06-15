"""QR token minting / validation and SVG rendering.

A QR code never carries a raw session id. Instead it carries a *signed,
timestamped* token (via :mod:`itsdangerous`, which ships with Flask). That
gives two guarantees:

* **Integrity** — a token can't be forged or edited without the secret key.
* **Freshness** — every token embeds its issue time, so the server can reject
  anything older than ``QR_TTL_SECONDS``. Pair that with a display that
  re-mints the QR every few seconds and replaying an old photo of the code
  fails.

Duplicate *successful* scans are handled separately at the DB layer (the
UNIQUE constraint on ``attendance_events``); this module only handles the
"is this token genuine and current?" question.
"""

from __future__ import annotations

import io
import secrets

import qrcode
import qrcode.image.svg
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

# Namespacing salt so a QR token can never be confused with any other signed
# value that happens to use the same secret key.
_QR_SALT = "attendance-qr-v1"


class InvalidQRToken(Exception):
    """The token is malformed, forged, or signed with a different key."""


class ExpiredQRToken(Exception):
    """The token's signature is valid but it is older than the allowed TTL."""


def _serializer(secret_key: str) -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(secret_key, salt=_QR_SALT)


def make_qr_token(secret_key: str, session_id: int) -> str:
    """Mint a fresh signed token that resolves to ``session_id``.

    A random ``nonce`` guarantees every mint is byte-for-byte unique (the
    embedded timestamp only has 1-second resolution), so the displayed QR
    visibly changes on each rotation.
    """
    return _serializer(secret_key).dumps({"sid": session_id, "nonce": secrets.token_urlsafe(8)})


def read_qr_token(secret_key: str, token: str, max_age: int) -> int:
    """Validate ``token`` and return its session id.

    Raises:
        ExpiredQRToken: signature valid but older than ``max_age`` seconds.
        InvalidQRToken: signature invalid, malformed, or wrong shape.
    """
    try:
        payload = _serializer(secret_key).loads(token, max_age=max_age)
    except SignatureExpired as exc:
        raise ExpiredQRToken(str(exc)) from exc
    except BadSignature as exc:
        raise InvalidQRToken(str(exc)) from exc

    if not isinstance(payload, dict) or "sid" not in payload:
        raise InvalidQRToken("token payload missing session id")
    return int(payload["sid"])


def render_svg(data: str) -> str:
    """Render ``data`` (typically a scan URL) as an inline SVG QR code.

    SVG is used deliberately: it scales crisply and avoids a Pillow/native
    image dependency, keeping the zero-setup story intact.
    """
    img = qrcode.make(data, image_factory=qrcode.image.svg.SvgPathImage, box_size=10, border=2)
    buffer = io.BytesIO()
    img.save(buffer)
    return buffer.getvalue().decode("utf-8")
