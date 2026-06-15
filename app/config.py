"""Application configuration.

All settings are read from environment variables so that nothing sensitive
lives in source control. Three named configs (development / testing /
production) are selected via the ``APP_ENV`` variable and resolved by
:func:`get_config`.
"""

from __future__ import annotations

import os
from pathlib import Path

# Repository root, used to anchor the default SQLite file.
BASE_DIR = Path(__file__).resolve().parent.parent


class Config:
    """Base config shared by every environment."""

    # Signs Flask session cookies *and* QR tokens. Must be set in production.
    SECRET_KEY: str = os.environ.get("SECRET_KEY", "dev-insecure-secret-change-me")

    # SQLAlchemy: default to a local SQLite file for zero-setup runs.
    # Set DATABASE_URL (e.g. the docker-compose MySQL DSN) to override.
    SQLALCHEMY_DATABASE_URI: str = os.environ.get(
        "DATABASE_URL", f"sqlite:///{BASE_DIR / 'attendance.db'}"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS: bool = False

    # Admin password for the server-side admin session.
    ADMIN_PASSWORD: str = os.environ.get("ADMIN_PASSWORD", "admin")

    # How long (seconds) a signed QR token is accepted after issue.
    QR_TTL_SECONDS: int = int(os.environ.get("QR_TTL_SECONDS", "60"))

    TESTING: bool = False
    DEBUG: bool = False


class DevelopmentConfig(Config):
    DEBUG = True


class TestingConfig(Config):
    TESTING = True
    # In-memory DB keeps tests fast and isolated; never touches disk.
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    # Short TTL so expiry tests don't have to wait long.
    QR_TTL_SECONDS = int(os.environ.get("QR_TTL_SECONDS", "2"))
    SECRET_KEY = "testing-secret"
    ADMIN_PASSWORD = "test-admin"


class ProductionConfig(Config):
    pass


_CONFIGS: dict[str, type[Config]] = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
}


def get_config(name: str | None = None) -> type[Config]:
    """Return the config class for ``name`` (defaults to ``$APP_ENV``)."""
    key = (name or os.environ.get("APP_ENV", "development")).lower()
    return _CONFIGS.get(key, DevelopmentConfig)
