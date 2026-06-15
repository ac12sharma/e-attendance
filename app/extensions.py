"""Flask extension singletons.

Kept in their own module so the app factory and the models can both import the
same instances without creating circular imports.
"""

from __future__ import annotations

from sqlalchemy.orm import DeclarativeBase
from flask_sqlalchemy import SQLAlchemy


class Base(DeclarativeBase):
    """Project-wide declarative base (SQLAlchemy 2.0 typed style)."""


# Single SQLAlchemy instance shared across the app. Bound to an app inside the
# factory via ``db.init_app(app)``.
db = SQLAlchemy(model_class=Base)
