"""Uniform JSON error handling for the API.

Handlers raise :class:`APIError` (or a subclass) to short-circuit a request
with a clean ``{"error": ..., "message": ...}`` body and the right status
code, instead of scattering ``return jsonify(...), 4xx`` everywhere.
"""

from __future__ import annotations

from flask import Flask, jsonify
from werkzeug.exceptions import HTTPException


class APIError(Exception):
    """An expected, client-facing error with a status code and machine code."""

    def __init__(self, message: str, status: int = 400, code: str = "bad_request") -> None:
        super().__init__(message)
        self.message = message
        self.status = status
        self.code = code

    def to_response(self):
        return jsonify(error=self.code, message=self.message), self.status


def register_error_handlers(app: Flask) -> None:
    """Attach JSON error handlers to ``app``."""

    @app.errorhandler(APIError)
    def _handle_api_error(exc: APIError):
        return exc.to_response()

    @app.errorhandler(HTTPException)
    def _handle_http_error(exc: HTTPException):
        # Keep Flask's status codes but render them as JSON for API clients.
        return (
            jsonify(error=exc.name.lower().replace(" ", "_"), message=exc.description),
            exc.code or 500,
        )
