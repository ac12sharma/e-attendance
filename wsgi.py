"""WSGI entry point.

Run locally with the Flask CLI::

    flask --app wsgi run --debug

or directly::

    python wsgi.py

Production servers (gunicorn, etc.) import the module-level ``app`` object.
"""

from __future__ import annotations

from dotenv import load_dotenv

# Load .env before the app factory reads os.environ.
load_dotenv()

from app import create_app  # noqa: E402  (must come after load_dotenv)

app = create_app()


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
