"""
USAJobs Hire Solutions — Flask API
===================================
Endpoints consumed by admin.html and index.html (config.js API_BASE_URL):

  Public
  ──────
  POST   /api/submit                   Save a contact form submission
  GET    /api/config                   Return live contact details for the site

  Admin (require X-Admin-Token header)
  ──────────────────────────────────────
  POST   /api/admin/login              Verify password → return token
  GET    /api/admin/submissions        List all submissions (newest first)
  POST   /api/admin/submissions/<id>/read   Mark one submission as read
  DELETE /api/admin/submissions/<id>   Hard-delete one submission
  GET    /api/admin/config             Return all site_config key/value pairs
  POST   /api/admin/config             Upsert one or more site_config keys

Deploy
──────
  Render  → set Start Command to:  gunicorn app:app
  Railway → Procfile already present; no extra steps needed
  Local   → python app.py  (debug mode, port 5000)

Environment variables (set in Render / Railway dashboard)
──────────────────────────────────────────────────────────
  ADMIN_PASSWORD   Password checked on POST /api/admin/login   (default: admin123)
  ALLOWED_ORIGIN   Your Hostinger URL for CORS, e.g. https://yourdomain.com
                   Use * during development to allow everything.
                   (default: *)
"""

import os
import sqlite3
import hashlib
import threading
from datetime import datetime, timezone
from flask import Flask, request, jsonify, g
from flask_cors import CORS

# ── App setup ─────────────────────────────────────────────────────────────────

app = Flask(__name__)

# CORS: allow your Hostinger frontend to call this API.
# Set ALLOWED_ORIGIN env var to your exact domain in production,
# e.g. "https://usajobshiresolutions.com"
ALLOWED_ORIGIN = os.environ.get("ALLOWED_ORIGIN", "*")
CORS(app, resources={r"/api/*": {"origins": ALLOWED_ORIGIN}})

# ── Config ────────────────────────────────────────────────────────────────────

ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "admin123")

# Render / Railway give each container an ephemeral filesystem.
# The DB is placed in /tmp so it always exists and survives restarts
# within the same container session. For a persistent DB, mount a
# Render Disk or switch to PostgreSQL (see README).
DB_PATH = os.environ.get("DB_PATH", "/tmp/usajobs.db")

# ── Database ──────────────────────────────────────────────────────────────────

_db_init_lock = threading.Lock()

def init_db():
    """Create tables and seed default config rows (idempotent)."""
    with _db_init_lock:
        con = sqlite3.connect(DB_PATH)
        con.executescript("""
            PRAGMA journal_mode=WAL;

            CREATE TABLE IF NOT EXISTS submissions (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                name        TEXT    NOT NULL,
                email       TEXT    NOT NULL,
                phone       TEXT    DEFAULT '',
                jobs        TEXT    DEFAULT '',
                service     TEXT    DEFAULT '',
                message     TEXT    DEFAULT '',
                ip          TEXT    DEFAULT '',
                is_read     INTEGER DEFAULT 0,
                created_at  TEXT    NOT NULL
            );

            CREATE TABLE IF NOT EXISTS site_config (
                key   TEXT PRIMARY KEY,
                value TEXT NOT NULL DEFAULT ''
            );

            INSERT OR IGNORE INTO site_config(key, value) VALUES
                ('contact_email',   'info@usajobshiresolutions.com'),
                ('contact_phone',   '+1854 256 3766'),
                ('contact_wa',      'https://wa.me/18542563766'),
                ('contact_address', 'California, USA'),
                ('intake_form_url', 'https://docs.google.com/forms/d/e/1FAIpQLSdTTaYiupVAR7glH73jhDPRCbtvyxTJf-u_pXE2C-CA9GHTIA/viewform?usp=publish-editor');
        """)
        con.commit()
        con.close()


def get_db():
    """Return a per-request SQLite connection stored on Flask's g object."""
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row   # rows behave like dicts
    return g.db


@app.teardown_appcontext
def close_db(_exc=None):
    db = g.pop("db", None)
    if db:
        db.close()


# ── Auth helpers ──────────────────────────────────────────────────────────────

def _make_token(password: str) -> str:
    """Deterministic token: SHA-256 of the password.
    Simple and stateless — no session table needed."""
    return hashlib.sha256(password.encode()).hexdigest()


def _valid_token(req) -> bool:
    """Read X-Admin-Token header and compare to expected value."""
    provided = req.headers.get("X-Admin-Token", "")
    return provided == _make_token(ADMIN_PASSWORD)


def require_admin(fn):
    """Decorator: reject requests without a valid admin token."""
    from functools import wraps

    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not _valid_token(request):
            return jsonify({"ok": False, "error": "Unauthorized"}), 401
        return fn(*args, **kwargs)

    return wrapper


# ── Utility ───────────────────────────────────────────────────────────────────

def now_iso() -> str:
    """UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def row_to_dict(row) -> dict:
    return dict(row) if row else {}


# ── Public endpoints ──────────────────────────────────────────────────────────

@app.route("/api/submit", methods=["POST"])
def submit():
    """
    Receive a contact form submission from index.html.

    Expected JSON body:
        name     string  required
        email    string  required
        phone    string  optional
        jobs     string  optional
        service  string  optional
        message  string  optional

    Returns: { ok: true } or { ok: false, error: "..." }
    """
    data = request.get_json(silent=True) or {}

    name    = str(data.get("name",    "")).strip()
    email   = str(data.get("email",   "")).strip()
    phone   = str(data.get("phone",   "")).strip()
    jobs    = str(data.get("jobs",    "")).strip()
    service = str(data.get("service", "")).strip()
    message = str(data.get("message", "")).strip()

    if not name or not email:
        return jsonify({"ok": False, "error": "Name and email are required."}), 400

    # Minimal email sanity check (no heavy regex needed here)
    if "@" not in email or "." not in email.split("@")[-1]:
        return jsonify({"ok": False, "error": "Please enter a valid email address."}), 400

    ip = request.headers.get("X-Forwarded-For", request.remote_addr or "")
    # X-Forwarded-For can be a comma-separated list; take the first
    ip = ip.split(",")[0].strip()

    db = get_db()
    db.execute(
        """INSERT INTO submissions (name, email, phone, jobs, service, message, ip, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (name, email, phone, jobs, service, message, ip, now_iso()),
    )
    db.commit()
    return jsonify({"ok": True, "message": "Submission received."})


@app.route("/api/config", methods=["GET"])
def public_config():
    """
    Return live contact details for the site frontend.
    Called by index.html when API_BASE_URL is set so contact
    details stay in sync with whatever the admin last saved.
    """
    rows = get_db().execute("SELECT key, value FROM site_config").fetchall()
    return jsonify({r["key"]: r["value"] for r in rows})


# ── Admin endpoints ───────────────────────────────────────────────────────────

@app.route("/api/admin/login", methods=["POST"])
def admin_login():
    """
    Verify the admin password.

    Body: { password: "..." }
    Returns: { ok: true, token: "..." } or { ok: false, error: "..." }

    The token is the SHA-256 hash of the password.  admin.html stores
    it in memory and sends it back as the X-Admin-Token header on
    every subsequent admin request.
    """
    data = request.get_json(silent=True) or {}
    pw   = str(data.get("password", ""))

    if pw == ADMIN_PASSWORD:
        return jsonify({"ok": True, "token": _make_token(pw)})

    return jsonify({"ok": False, "error": "Incorrect password."}), 401


@app.route("/api/admin/submissions", methods=["GET"])
@require_admin
def list_submissions():
    """
    Return all submissions, newest first.

    Response: JSON array of submission objects matching the shape
    admin.html's renderTable() expects:
        id, name, email, phone, jobs, service, message,
        ip, is_read, created_at
    """
    rows = get_db().execute(
        "SELECT * FROM submissions ORDER BY id DESC"
    ).fetchall()
    return jsonify([row_to_dict(r) for r in rows])


@app.route("/api/admin/submissions/<int:sid>/read", methods=["POST"])
@require_admin
def mark_read(sid: int):
    """Mark a single submission as read (is_read = 1)."""
    db = get_db()
    db.execute("UPDATE submissions SET is_read = 1 WHERE id = ?", (sid,))
    db.commit()
    return jsonify({"ok": True})


@app.route("/api/admin/submissions/<int:sid>", methods=["DELETE"])
@require_admin
def delete_submission(sid: int):
    """Hard-delete a single submission."""
    db = get_db()
    db.execute("DELETE FROM submissions WHERE id = ?", (sid,))
    db.commit()
    return jsonify({"ok": True})


@app.route("/api/admin/config", methods=["GET"])
@require_admin
def admin_get_config():
    """Return all site_config rows as a flat key/value dict."""
    rows = get_db().execute("SELECT key, value FROM site_config").fetchall()
    return jsonify({r["key"]: r["value"] for r in rows})


@app.route("/api/admin/config", methods=["POST"])
@require_admin
def admin_save_config():
    """
    Upsert one or more site_config keys.

    Body: { contact_email: "...", contact_phone: "...", ... }
    Any subset of keys is accepted — only the keys present in the
    body are updated; other keys are left unchanged.
    """
    data = request.get_json(silent=True) or {}
    if not data:
        return jsonify({"ok": False, "error": "Empty body."}), 400

    db = get_db()
    for key, value in data.items():
        db.execute(
            """INSERT INTO site_config (key, value) VALUES (?, ?)
               ON CONFLICT(key) DO UPDATE SET value = excluded.value""",
            (str(key), str(value)),
        )
    db.commit()
    return jsonify({"ok": True})


# ── Health-check (Render / Railway use this to confirm the app is up) ─────────

@app.route("/", methods=["GET"])
@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok", "service": "USAJobs Hire Solutions API"})


# ── Startup ───────────────────────────────────────────────────────────────────

init_db()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
