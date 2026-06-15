"""Application factory.

The app is assembled by :func:`create_app` rather than as a module-level
global. This keeps configuration explicit, makes testing trivial (each test
can build an isolated app), and avoids import-time side effects.
"""

from __future__ import annotations

from flask import Flask

from app.config import Config, get_config
from app.extensions import db


def create_app(config: type[Config] | None = None) -> Flask:
    """Build and configure a Flask application instance.

    Args:
        config: Optional config class. Defaults to the one selected by
            ``$APP_ENV`` (see :func:`app.config.get_config`).
    """
    app = Flask(__name__)
    app.config.from_object(config or get_config())

    # --- Extensions ---
    db.init_app(app)

    # --- Models must be imported before create_all so metadata is populated.
    from app import models  # noqa: F401

    with app.app_context():
        db.create_all()

    # --- Blueprints ---
    from app.api import register_blueprints

    register_blueprints(app)

    # --- Health check ---
    @app.get("/healthz")
    def healthz() -> dict[str, str]:
        return {"status": "ok"}

    return app
