"""Unit tests for the QR signing/validation service (no HTTP layer)."""

from __future__ import annotations

import pytest

from app.services.qr_service import (
    ExpiredQRToken,
    InvalidQRToken,
    make_qr_token,
    read_qr_token,
    render_svg,
)

KEY = "unit-test-secret"


def test_token_roundtrips_to_session_id():
    token = make_qr_token(KEY, 7)
    assert read_qr_token(KEY, token, max_age=60) == 7


def test_forged_token_is_rejected():
    token = make_qr_token(KEY, 7)
    with pytest.raises(InvalidQRToken):
        read_qr_token("a-different-key", token, max_age=60)


def test_tampered_token_is_rejected():
    token = make_qr_token(KEY, 7)
    with pytest.raises(InvalidQRToken):
        read_qr_token(KEY, token + "tampered", max_age=60)


def test_expired_token_is_rejected():
    token = make_qr_token(KEY, 7)
    # Negative max_age forces "too old" without sleeping in the test.
    with pytest.raises(ExpiredQRToken):
        read_qr_token(KEY, token, max_age=-1)


def test_garbage_token_is_invalid():
    with pytest.raises(InvalidQRToken):
        read_qr_token(KEY, "not-a-real-token", max_age=60)


def test_render_svg_returns_svg_markup():
    svg = render_svg("https://example.com/scan?token=abc")
    assert "<svg" in svg
    assert svg.strip().endswith("</svg>")
