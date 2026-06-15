"""API package wiring.

:func:`register_blueprints` is called by the app factory to attach every
blueprint and the shared error handlers. New feature blueprints are added
here as they land.
"""

from __future__ import annotations

from flask import Flask


def register_blueprints(app: Flask) -> None:
    from app.api.admin import bp as admin_bp
    from app.api.attendance import bp as attendance_bp
    from app.api.auth import bp as auth_bp
    from app.api.errors import register_error_handlers
    from app.api.pages import bp as pages_bp
    from app.api.sessions import bp as sessions_bp
    from app.api.users import bp as users_bp

    register_error_handlers(app)
    app.register_blueprint(pages_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(sessions_bp)
    app.register_blueprint(users_bp)
    app.register_blueprint(attendance_bp)
    app.register_blueprint(admin_bp)
