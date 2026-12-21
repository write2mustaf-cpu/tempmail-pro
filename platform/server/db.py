"""SQLite store for deployment records and platform settings."""
from __future__ import annotations

import sqlite3
import threading
from typing import Any

from . import config

_lock = threading.RLock()
_conn: sqlite3.Connection | None = None

SCHEMA = """
CREATE TABLE IF NOT EXISTS deployments (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    target        TEXT    NOT NULL,
    version       TEXT,
    status        TEXT    NOT NULL,
    stage         TEXT,
    started_at    TEXT    NOT NULL,
    finished_at   TEXT,
    public_url    TEXT,
    artifact_path TEXT,
    checksum      TEXT,
    size_bytes    INTEGER,
    detail        TEXT,
    log_path      TEXT
);
CREATE TABLE IF NOT EXISTS mail_sessions (
    address    TEXT PRIMARY KEY,
    provider   TEXT NOT NULL,
    secret     TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_deployments_target ON deployments(target, id DESC);
"""


def connect() -> sqlite3.Connection:
    global _conn
    with _lock:
        if _conn is None:
            config.ensure_dirs()
            _conn = sqlite3.connect(config.DB_PATH, check_same_thread=False)
            _conn.row_factory = sqlite3.Row
            _conn.executescript(SCHEMA)
            _conn.commit()
        return _conn


def _row(row: sqlite3.Row | None) -> dict[str, Any] | None:
    return dict(row) if row is not None else None


def create_deployment(target: str, version: str | None, log_path: str) -> int:
    conn = connect()
    with _lock:
        cur = conn.execute(
            "INSERT INTO deployments (target, version, status, stage, started_at, log_path)"
            " VALUES (?, ?, 'queued', 'queued', datetime('now'), ?)",
            (target, version, log_path),
        )
        conn.commit()
        return int(cur.lastrowid)


def update_deployment(deployment_id: int, **fields: Any) -> None:
    if not fields:
        return
    allowed = {
        "status", "stage", "finished_at", "public_url", "artifact_path",
        "checksum", "size_bytes", "detail", "version",
    }
    sets, values = [], []
    for key, value in fields.items():
        if key not in allowed:
            raise ValueError(f"unknown deployment field: {key}")
        sets.append(f"{key} = ?")
        values.append(value)
    values.append(deployment_id)
    conn = connect()
    with _lock:
        conn.execute(f"UPDATE deployments SET {', '.join(sets)} WHERE id = ?", values)
        conn.commit()


def get_deployment(deployment_id: int) -> dict[str, Any] | None:
    conn = connect()
    with _lock:
        return _row(conn.execute("SELECT * FROM deployments WHERE id = ?", (deployment_id,)).fetchone())


def latest_deployment(target: str) -> dict[str, Any] | None:
    conn = connect()
    with _lock:
        return _row(
            conn.execute(
                "SELECT * FROM deployments WHERE target = ? ORDER BY id DESC LIMIT 1", (target,)
            ).fetchone()
        )


def history(limit: int = 40) -> list[dict[str, Any]]:
    conn = connect()
    with _lock:
        rows = conn.execute(
            "SELECT * FROM deployments ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(row) for row in rows]


def mark_interrupted() -> int:
    """A restart cannot resume an in-flight build; report it instead of lying."""
    conn = connect()
    with _lock:
        cur = conn.execute(
            "UPDATE deployments SET status = 'failed', stage = 'interrupted',"
            " finished_at = datetime('now'), detail = 'platform restarted mid-deploy'"
            " WHERE status IN ('queued', 'running')"
        )
        conn.commit()
        return cur.rowcount


def save_mail_session(address: str, provider: str, secret: str) -> None:
    conn = connect()
    with _lock:
        conn.execute(
            "INSERT INTO mail_sessions (address, provider, secret, created_at)"
            " VALUES (?, ?, ?, datetime('now'))"
            " ON CONFLICT(address) DO UPDATE SET provider = excluded.provider, secret = excluded.secret",
            (address, provider, secret),
        )
        conn.commit()


def get_mail_session(address: str) -> dict[str, Any] | None:
    conn = connect()
    with _lock:
        return _row(conn.execute("SELECT * FROM mail_sessions WHERE address = ?", (address,)).fetchone())


def find_mail_session_by_secret(secret: str) -> dict[str, Any] | None:
    conn = connect()
    with _lock:
        return _row(conn.execute("SELECT * FROM mail_sessions WHERE secret = ?", (secret,)).fetchone())


def delete_mail_session_by_secret(secret: str) -> None:
    conn = connect()
    with _lock:
        conn.execute("DELETE FROM mail_sessions WHERE secret = ?", (secret,))
        conn.commit()


def set_log_path(deployment_id: int, path: str) -> None:
    conn = connect()
    with _lock:
        conn.execute("UPDATE deployments SET log_path = ? WHERE id = ?", (path, deployment_id))
        conn.commit()


def get_setting(key: str, default: str | None = None) -> str | None:
    conn = connect()
    with _lock:
        row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else default


def set_setting(key: str, value: str) -> None:
    conn = connect()
    with _lock:
        conn.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?)"
            " ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )
        conn.commit()
