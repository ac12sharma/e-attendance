"""HTML page routes (the thin server-rendered shell; data comes via the API)."""

from __future__ import annotations

from flask import Blueprint, render_template

bp = Blueprint("pages", __name__)


@bp.get("/")
def index() -> str:
    """Admin console: start a session, show the QR, watch live attendance."""
    return render_template("index.html")


@bp.get("/scan")
def scan() -> str:
    """Attendee page: sign in and check in / out (token comes in the URL)."""
    return render_template("scan.html")
