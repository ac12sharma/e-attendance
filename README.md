# e-Attendance

A small but complete full-stack **QR-based attendance system**. An admin opens a
session and projects an auto-rotating QR code; attendees scan it on their phones
and tap **Check in** / **Check out**; the admin watches attendance update live.

It runs with **zero setup** on SQLite, or against **MySQL** via the included
`docker-compose.yml`. Built to be read in an interview: clean layering, an
app-factory, typed models, and a test suite that covers every rejection path.

---

## Table of contents

- [The flow (screenshots)](#the-flow-screenshots)
- [Features](#features)
- [Tech stack](#tech-stack)
- [Quick start (SQLite, zero setup)](#quick-start-sqlite-zero-setup)
- [Running against MySQL](#running-against-mysql)
- [Configuration](#configuration)
- [Data model](#data-model)
- [How the QR / anti-replay works](#how-the-qr--anti-replay-works)
- [API reference](#api-reference)
- [Tests](#tests)
- [Project structure](#project-structure)
- [Architecture & trade-offs](#architecture--trade-offs)

---

## The flow (screenshots)

| 1. Admin opens a session | 2. Attendee scans & checks in | 3. Live roster updates |
|---|---|---|
| ![Admin console with QR](docs/01-console.png) | ![Phone scan page](docs/02-scan.png) | ![Live attendance roster](docs/03-console-live.png) |

The QR re-mints every minute (countdown under the code), so a photo of an old
code stops working — see [anti-replay](#how-the-qr--anti-replay-works).

---

## Features

- **Per-session QR generation** — each open session mints short-lived, signed
  QR tokens that rotate automatically on the display.
- **Scan validation for check-in / check-out** — a scan is recorded only if the
  token is genuine, fresh, the session is open, the user exists, and the event
  order is valid.
- **Protection against expired & duplicate scans** — short TTL + rotating QR
  defeats replay; a DB-level `UNIQUE` constraint makes a double check-in/out
  impossible even under a race.
- **Server-side sessions** — Flask signed-cookie sessions for two roles: an
  **admin** (password login) and a signed-in **attendee**.
- **Live admin view** — a per-session roster with in/out times and present /
  checked-out counts, polled in real time.
- **Two databases, one codebase** — SQLite by default, MySQL by setting one
  environment variable.

---

## Tech stack

| Layer    | Choice |
|----------|--------|
| Backend  | Flask 3 (app-factory + blueprints) |
| ORM      | SQLAlchemy 2.0 (typed `Mapped[...]` models) via Flask-SQLAlchemy |
| Database | MySQL 8 (PyMySQL driver) or SQLite fallback |
| QR       | `qrcode` (SVG output — no Pillow needed) |
| Signing  | `itsdangerous` (ships with Flask) |
| Frontend | Plain HTML / CSS / vanilla JS — no build step |
| Tests    | pytest |

---

## Quick start (SQLite, zero setup)

Requires Python 3.10+.

```bash
# 1. Create a virtualenv and install deps
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 2. Configure (copy the template; defaults work out of the box)
cp .env.example .env
# Generate a real secret key:
python -c "import secrets; print('SECRET_KEY=' + secrets.token_hex(32))"   # paste into .env

# 3. Run
flask --app wsgi run --debug
```

Open <http://127.0.0.1:5000> → sign in with the `ADMIN_PASSWORD` from your `.env`
(default `admin`) → start a session. Open the scan link (shown under the QR) in
another browser/phone to check in. The database file `attendance.db` is created
automatically.

> **Tip:** to demo on a phone on the same Wi-Fi, run
> `flask --app wsgi run --host 0.0.0.0` and the QR will encode your machine's LAN
> address.

---

## Running against MySQL

The app talks to MySQL by setting a single env var; everything else is identical.

```bash
# 1. Start MySQL
docker compose up -d            # waits healthy in ~10s

# 2. Point the app at it
export DATABASE_URL="mysql+pymysql://attendance:attendance@127.0.0.1:3306/attendance"

# 3. Run (tables are created on first boot)
flask --app wsgi run --debug
```

`docker-compose.yml` provisions MySQL 8 with the `attendance` database and user,
a named volume for persistence, and a healthcheck.

---

## Configuration

All configuration comes from environment variables (see `.env.example`). **No
secrets live in the code.**

| Variable          | Default                       | Purpose |
|-------------------|-------------------------------|---------|
| `SECRET_KEY`      | dev placeholder               | Signs session cookies **and** QR tokens. Set a real one in production. |
| `APP_ENV`         | `development`                 | Selects the config class: `development` / `testing` / `production`. |
| `DATABASE_URL`    | `sqlite:///attendance.db`     | SQLAlchemy DSN. Set to the MySQL DSN to switch databases. |
| `ADMIN_PASSWORD`  | `admin`                       | Password for the admin login. |
| `QR_TTL_SECONDS`  | `60`                          | How long a QR token is accepted; the display rotates before it lapses. |

---

## Data model

Three normalized tables. A composite `UNIQUE` constraint on `attendance_events`
is what makes duplicate scans impossible at the database layer, not just in app
code.

```mermaid
erDiagram
    users ||--o{ attendance_events : "generates"
    sessions ||--o{ attendance_events : "collects"
    users ||--o{ sessions : "creates (admin)"

    users {
        int id PK
        string name
        string email UK "unique, indexed"
        enum role "member | admin"
        datetime created_at
    }
    sessions {
        int id PK
        string title
        int created_by FK "users.id, ON DELETE SET NULL"
        datetime starts_at
        datetime expires_at
        bool is_active
        datetime created_at
    }
    attendance_events {
        int id PK
        int session_id FK "sessions.id, ON DELETE CASCADE"
        int user_id FK "users.id, ON DELETE CASCADE"
        enum event_type "check_in | check_out"
        datetime scanned_at
    }
```

**Why it's shaped this way**

- **`users`** — anyone who attends, plus admins. `email` is `UNIQUE` and indexed:
  it's the natural lookup key, and uniqueness lets attendee sign-in be idempotent
  (sign in again → same row, never a duplicate person).
- **`sessions`** — one attendance window (a class, meeting, shift). It's *open*
  while `is_active` is true and `starts_at ≤ now ≤ expires_at`. `created_by` uses
  `ON DELETE SET NULL` so deleting an admin doesn't erase the session's history.
  Composite index `(is_active, expires_at)` supports listing/filtering open
  sessions.
- **`attendance_events`** — one row per scan. The key constraints:
  - `UNIQUE (session_id, user_id, event_type)` — a user may check in **once** and
    check out **once** per session. A repeat scan violates this and is rejected.
    This is the authoritative duplicate guard; the app-level check just provides a
    friendlier message.
  - Indexes on `session_id` (admin roster) and `user_id` (a person's history).
  - `ON DELETE CASCADE` on both FKs — events are meaningless without their
    session/user, so they're cleaned up automatically.

The `check_out`-requires-a-prior-`check_in` rule is enforced in the service layer
(it's a sequencing rule, not something a single-row constraint can express).

---

## How the QR / anti-replay works

A QR code **never** contains a raw session id. It encodes a URL whose `token` is
an [`itsdangerous`](https://itsdangerous.palletsprojects.com/) **signed,
timestamped** value:

```
/scan?token=<base64(payload)>.<timestamp>.<HMAC signature>
       payload = {"sid": <session id>, "nonce": <random>}
```

This buys three things:

1. **Integrity** — the token can't be forged or edited without `SECRET_KEY`
   (a bad signature → `400 qr_invalid`).
2. **Freshness** — the embedded timestamp lets the server reject anything older
   than `QR_TTL_SECONDS` (→ `410 qr_expired`). The console re-mints the QR a beat
   before it lapses, so a photographed/screenshotted old code stops working.
3. **Uniqueness** — a random `nonce` makes every mint byte-for-byte distinct, so
   each rotation visibly changes.

On top of that, **duplicate protection is double-layered**: an app-level
pre-check returns a clear `409 duplicate_scan`, and the DB `UNIQUE` constraint is
the race-proof backstop if two identical scans land simultaneously.

| Failure                         | HTTP | `error` code      |
|---------------------------------|------|-------------------|
| Forged / tampered token         | 400  | `qr_invalid`      |
| Token older than TTL            | 410  | `qr_expired`      |
| Session closed / expired        | 409  | `session_closed`  |
| Already checked in/out          | 409  | `duplicate_scan`  |
| Check-out before check-in       | 409  | `invalid_order`   |
| Unknown user / not signed in    | 404 / 422 | `user_not_found` / `validation_error` |

---

## API reference

All API responses are JSON. Errors share the shape
`{"error": "<code>", "message": "<human text>"}`.

### Pages (HTML)

| Method | Path        | Description |
|--------|-------------|-------------|
| GET    | `/`         | Admin console (login, start session, QR, live roster) |
| GET    | `/scan`     | Attendee check-in/out page (reads `?token=`) |
| GET    | `/healthz`  | Health check → `{"status": "ok"}` |

### Auth & identity (server-side session)

| Method | Path                 | Auth   | Description |
|--------|----------------------|--------|-------------|
| POST   | `/api/admin/login`   | —      | Body `{password}` → sets admin session |
| POST   | `/api/admin/logout`  | —      | Clears admin session |
| GET    | `/api/admin/me`      | —      | `{is_admin: bool}` |
| POST   | `/api/me`            | —      | Body `{name,email}` → get-or-create attendee, sign in |
| GET    | `/api/me`            | —      | Current attendee, or `401` |
| POST   | `/api/me/logout`     | —      | Clears attendee session |

### Users

| Method | Path               | Auth | Description |
|--------|--------------------|------|-------------|
| POST   | `/api/users`       | —    | Register attendee (idempotent on email) |
| GET    | `/api/users`       | —    | List users |
| GET    | `/api/users/<id>`  | —    | Get one user |

### Sessions

| Method | Path                          | Auth  | Description |
|--------|-------------------------------|-------|-------------|
| POST   | `/api/sessions`               | admin | Body `{title, duration_minutes?, created_by?}` → open a session |
| GET    | `/api/sessions`               | admin | List sessions (newest first) |
| GET    | `/api/sessions/<id>`          | —     | Get one session |
| GET    | `/api/sessions/<id>/qr`       | admin | Mint a fresh QR `{token, scan_url, svg, expires_in}` |
| POST   | `/api/sessions/<id>/close`    | admin | Close a session (stops accepting scans) |

### Attendance

| Method | Path                                       | Auth  | Description |
|--------|--------------------------------------------|-------|-------------|
| POST   | `/api/attendance/scan`                     | —     | Body `{token, event_type, user_id?}` → record check-in/out |
| GET    | `/api/admin/sessions/<id>/attendance`      | admin | Per-session roster + present/checked-out counts |

**Example: record a check-in**

```bash
curl -X POST http://127.0.0.1:5000/api/attendance/scan \
  -H 'Content-Type: application/json' \
  -d '{"token":"<from the QR url>","event_type":"check_in","user_id":1}'
# 201 {"message":"check in recorded","event":{...}}
```

---

## Tests

```bash
pytest            # 35 tests, runs on an in-memory SQLite DB
```

Coverage spans the QR service (sign / verify / expire / forge / render) and every
endpoint, with explicit cases for each scan rejection path — forged token,
expired token, duplicate, wrong order, closed session, and missing identity.

---

## Project structure

```
.
├── app/
│   ├── __init__.py            # create_app() application factory
│   ├── config.py              # env-driven config classes
│   ├── extensions.py          # SQLAlchemy instance / declarative base
│   ├── models.py              # User, Session, AttendanceEvent (typed)
│   ├── api/                   # blueprints (one concern each)
│   │   ├── __init__.py        # register_blueprints()
│   │   ├── errors.py          # APIError + JSON error handlers
│   │   ├── auth.py            # admin + attendee sessions, admin_required
│   │   ├── users.py
│   │   ├── sessions.py
│   │   ├── attendance.py      # the scan endpoint
│   │   ├── admin.py           # roster view
│   │   └── pages.py           # HTML routes
│   ├── services/              # business logic, framework-agnostic
│   │   ├── qr_service.py      # token mint/verify + SVG
│   │   └── attendance_service.py
│   ├── templates/             # index.html (console), scan.html
│   └── static/                # css/js
├── tests/                     # pytest suite + fixtures
├── docs/                      # screenshots
├── docker-compose.yml         # MySQL 8
├── wsgi.py                    # entry point
├── requirements.txt
└── .env.example
```

---

## Architecture & trade-offs

- **App-factory + blueprints.** `create_app()` builds an isolated app, so tests
  spin up a fresh instance per test and there are no import-time side effects.
  Each blueprint owns one concern (sessions, attendance, admin, auth, pages).

- **Thin handlers, fat services.** HTTP handlers parse/validate input and shape
  responses; the real rules (scan validation, token signing) live in
  `app/services/` as plain functions that raise domain exceptions. That keeps the
  security-critical logic unit-testable without a web context.

- **Defense in depth on duplicates.** The app pre-checks for a friendly message
  *and* leans on a DB `UNIQUE` constraint as the source of truth. Either alone is
  weaker: app-only loses to races, DB-only gives a poor error.

- **Signed tokens over stored nonces.** Statelessly signed QR tokens avoid a
  server-side nonce table and its cleanup, at the cost of not being able to
  revoke a single token before its TTL. With a short TTL + rotation that window
  is small, which is the right trade for this use case.

- **Two databases.** Defaulting to SQLite makes the project clone-and-run;
  MySQL is one env var away. The schema is written to compile on both (explicit
  string lengths, portable enum/timestamp defaults).

**Known limitations / next steps** (good interview talking points):
- Flask's signed-cookie session is per-browser; a server-side session store
  (Flask-Session + Redis) would allow central revocation and scale across nodes.
- A migration tool (Alembic) would replace `create_all()` for real deployments.
- Attendee identity is self-asserted; production would bind it to SSO/OAuth.
- The roster polls on an interval; WebSockets/SSE would make it truly push-based.
- Rate-limiting the scan endpoint would harden it against brute-force token
  guessing (already mitigated by HMAC signing).
