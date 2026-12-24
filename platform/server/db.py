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
CREATE TABLE IF NOT EXISTS custom_messages (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    uid          TEXT    NOT NULL UNIQUE,
    recipient    TEXT    NOT NULL,
    sender       TEXT    NOT NULL,
    subject      TEXT    NOT NULL,
    intro        TEXT    NOT NULL,
    body_text    TEXT    NOT NULL,
    body_html    TEXT    NOT NULL,
    raw_b64      TEXT    NOT NULL,
    attachments  TEXT    NOT NULL,
    size_bytes   INTEGER NOT NULL,
    seen         INTEGER NOT NULL DEFAULT 0,
    created_at   TEXT    NOT NULL
);
CREATE TABLE IF NOT EXISTS mail_tombstones (
    address    TEXT NOT NULL,
    message_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (address, message_id)
);
CREATE TABLE IF NOT EXISTS domain_stats (
    domain               TEXT PRIMARY KEY,
    successes            INTEGER NOT NULL DEFAULT 0,
    failures             INTEGER NOT NULL DEFAULT 0,
    consecutive_failures INTEGER NOT NULL DEFAULT 0,
    last_error           TEXT,
    last_success_at      TEXT,
    last_failure_at      TEXT,
    quarantine_until     TEXT
);
CREATE TABLE IF NOT EXISTS provider_credentials (
    provider   TEXT PRIMARY KEY,
    secret_enc TEXT NOT NULL,
    enabled    INTEGER NOT NULL DEFAULT 1,
    priority   INTEGER,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS provider_health (
    provider       TEXT PRIMARY KEY,
    status         TEXT NOT NULL,
    http_status    INTEGER,
    latency_ms     INTEGER,
    error          TEXT,
    failures       INTEGER NOT NULL DEFAULT 0,
    cooldown_until TEXT,
    last_checked   TEXT,
    last_success   TEXT,
    last_error_at  TEXT,
    detail         TEXT
);
CREATE TABLE IF NOT EXISTS provider_domains (
    provider   TEXT NOT NULL,
    domain     TEXT NOT NULL,
    active     INTEGER NOT NULL DEFAULT 1,
    checked_at TEXT NOT NULL,
    error      TEXT,
    PRIMARY KEY (provider, domain)
);
CREATE TABLE IF NOT EXISTS provider_events (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    provider    TEXT NOT NULL,
    kind        TEXT NOT NULL,
    http_status INTEGER,
    permanent   INTEGER NOT NULL DEFAULT 0,
    message     TEXT NOT NULL,
    created_at  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS outbound_messages (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    mailbox    TEXT NOT NULL,
    recipients TEXT NOT NULL,
    subject    TEXT NOT NULL,
    status     TEXT NOT NULL,
    smtp_code  INTEGER,
    error      TEXT,
    created_at TEXT NOT NULL,
    sent_at    TEXT
);
CREATE INDEX IF NOT EXISTS idx_deployments_target ON deployments(target, id DESC);
CREATE INDEX IF NOT EXISTS idx_custom_messages_recipient ON custom_messages(recipient, id DESC);
CREATE INDEX IF NOT EXISTS idx_provider_events_provider ON provider_events(provider, id DESC);
CREATE INDEX IF NOT EXISTS idx_outbound_messages_mailbox ON outbound_messages(mailbox, id DESC);
CREATE TABLE IF NOT EXISTS security_nonces (
    nonce      TEXT PRIMARY KEY,
    expires_at TEXT NOT NULL,
    used_at    TEXT
);
CREATE TABLE IF NOT EXISTS security_events (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    kind       TEXT NOT NULL,
    severity   TEXT NOT NULL,
    version    TEXT,
    install_id TEXT,
    ip_hash    TEXT,
    detail     TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_security_events_created ON security_events(id DESC);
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


def hide_message(address: str, message_id: str) -> None:
    conn = connect()
    with _lock:
        conn.execute(
            "INSERT OR IGNORE INTO mail_tombstones (address, message_id, created_at)"
            " VALUES (?, ?, datetime('now'))",
            (address, message_id),
        )
        conn.commit()


def hidden_message_ids(address: str) -> set[str]:
    conn = connect()
    with _lock:
        rows = conn.execute(
            "SELECT message_id FROM mail_tombstones WHERE address = ?", (address,)
        ).fetchall()
    return {str(row["message_id"]) for row in rows}


def clear_tombstones(address: str) -> None:
    conn = connect()
    with _lock:
        conn.execute("DELETE FROM mail_tombstones WHERE address = ?", (address,))
        conn.commit()


def record_domain_success(domain: str) -> None:
    conn = connect()
    with _lock:
        conn.execute(
            "INSERT INTO domain_stats (domain, successes, last_success_at)"
            " VALUES (?, 1, datetime('now'))"
            " ON CONFLICT(domain) DO UPDATE SET"
            " successes = successes + 1, consecutive_failures = 0,"
            " last_error = NULL, quarantine_until = NULL, last_success_at = datetime('now')",
            (domain,),
        )
        conn.commit()


def record_domain_failure(
    domain: str,
    error: str | None = None,
    *,
    quarantine_after: int = 3,
    quarantine_minutes: int = 30,
) -> None:
    conn = connect()
    with _lock:
        conn.execute(
            "INSERT INTO domain_stats"
            " (domain, failures, consecutive_failures, last_error, last_failure_at, quarantine_until)"
            " VALUES (?, 1, 1, ?, datetime('now'),"
            "  CASE WHEN 1 >= ? THEN datetime('now', ?) END)"
            " ON CONFLICT(domain) DO UPDATE SET"
            " failures = failures + 1,"
            " consecutive_failures = consecutive_failures + 1,"
            " last_error = excluded.last_error,"
            " last_failure_at = datetime('now'),"
            " quarantine_until = CASE"
            "   WHEN consecutive_failures + 1 >= ? THEN datetime('now', ?)"
            "   ELSE quarantine_until END",
            (
                domain,
                (error or "")[:240] or None,
                max(1, quarantine_after),
                f"+{max(1, quarantine_minutes)} minutes",
                max(1, quarantine_after),
                f"+{max(1, quarantine_minutes)} minutes",
            ),
        )
        conn.commit()


def domain_stats(domains: list[str]) -> dict[str, dict[str, Any]]:
    if not domains:
        return {}
    placeholders = ",".join("?" for _ in domains)
    conn = connect()
    with _lock:
        rows = conn.execute(
            f"SELECT * FROM domain_stats WHERE domain IN ({placeholders})", domains
        ).fetchall()
        now = conn.execute("SELECT datetime('now') AS now").fetchone()["now"]
    result: dict[str, dict[str, Any]] = {}
    for row in rows:
        item = dict(row)
        item["quarantined"] = bool(
            item.get("quarantine_until") and str(item["quarantine_until"]) > str(now)
        )
        result[str(item["domain"])] = item
    return result


def reset_domain_stats(domain: str | None = None) -> int:
    conn = connect()
    with _lock:
        if domain:
            cur = conn.execute("DELETE FROM domain_stats WHERE domain = ?", (domain,))
        else:
            cur = conn.execute("DELETE FROM domain_stats")
        conn.commit()
        return cur.rowcount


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


def _delete_expired_custom_messages(conn: sqlite3.Connection) -> None:
    conn.execute(
        "DELETE FROM custom_messages WHERE datetime(created_at) < datetime('now', ?)",
        (f"-{max(1, config.CUSTOM_MAIL_TTL_HOURS)} hours",),
    )


def save_custom_message(record: dict[str, Any]) -> bool:
    """Insert one inbound message; a duplicate Message-ID is a no-op."""
    conn = connect()
    with _lock:
        _delete_expired_custom_messages(conn)
        cur = conn.execute(
            "INSERT OR IGNORE INTO custom_messages"
            " (uid, recipient, sender, subject, intro, body_text, body_html, raw_b64,"
            "  attachments, size_bytes, seen, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?)",
            (
                record["uid"], record["recipient"], record["sender"], record["subject"],
                record["intro"], record["text"], record["html"], record["raw_b64"],
                record["attachments"], record["size_bytes"], record["created_at"],
            ),
        )
        conn.commit()
        return cur.rowcount > 0


def list_custom_messages(recipient: str, limit: int = 20) -> list[dict[str, Any]]:
    conn = connect()
    with _lock:
        _delete_expired_custom_messages(conn)
        rows = conn.execute(
            "SELECT id, recipient, sender, subject, intro, attachments, size_bytes, seen, created_at"
            " FROM custom_messages WHERE recipient = ? ORDER BY id DESC LIMIT ?",
            (recipient, max(1, min(limit, 100))),
        ).fetchall()
        return [dict(row) for row in rows]


def get_custom_message(recipient: str, message_id: int) -> dict[str, Any] | None:
    conn = connect()
    with _lock:
        return _row(
            conn.execute(
                "SELECT * FROM custom_messages WHERE recipient = ? AND id = ?",
                (recipient, message_id),
            ).fetchone()
        )


def mark_custom_message_seen(recipient: str, message_id: int) -> None:
    conn = connect()
    with _lock:
        conn.execute(
            "UPDATE custom_messages SET seen = 1 WHERE recipient = ? AND id = ?",
            (recipient, message_id),
        )
        conn.commit()


def delete_custom_message(recipient: str, message_id: int) -> None:
    conn = connect()
    with _lock:
        conn.execute(
            "DELETE FROM custom_messages WHERE recipient = ? AND id = ?",
            (recipient, message_id),
        )
        conn.commit()


def delete_custom_messages(recipient: str) -> None:
    conn = connect()
    with _lock:
        conn.execute("DELETE FROM custom_messages WHERE recipient = ?", (recipient,))
        conn.commit()


def save_outbound_message(mailbox: str, recipients: str, subject: str) -> int:
    conn = connect()
    with _lock:
        cur = conn.execute(
            "INSERT INTO outbound_messages (mailbox, recipients, subject, status, created_at)"
            " VALUES (?, ?, ?, 'queued', strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))",
            (mailbox, recipients, subject),
        )
        conn.commit()
        return int(cur.lastrowid)


def finish_outbound_message(
    message_id: int, status: str, *, smtp_code: int | None = None, error: str | None = None
) -> None:
    conn = connect()
    with _lock:
        conn.execute(
            "UPDATE outbound_messages SET status = ?, smtp_code = ?, error = ?,"
            " sent_at = CASE WHEN ? = 'sent' THEN strftime('%Y-%m-%dT%H:%M:%SZ', 'now') ELSE sent_at END"
            " WHERE id = ?",
            (status, smtp_code, (error or "")[:500] or None, status, message_id),
        )
        conn.commit()


def count_outbound_since(mailbox: str, hours: int) -> int:
    conn = connect()
    with _lock:
        row = conn.execute(
            "SELECT COUNT(*) AS total FROM outbound_messages"
            " WHERE mailbox = ? AND datetime(created_at) >= datetime('now', ?)",
            (mailbox, f"-{max(1, int(hours))} hours"),
        ).fetchone()
        return int(row["total"] if row else 0)


def list_outbound_messages(mailbox: str, limit: int = 20) -> list[dict[str, Any]]:
    conn = connect()
    with _lock:
        rows = conn.execute(
            "SELECT id, mailbox, recipients, subject, status, smtp_code, error, created_at, sent_at"
            " FROM outbound_messages WHERE mailbox = ? ORDER BY id DESC LIMIT ?",
            (mailbox, max(1, min(int(limit), 100))),
        ).fetchall()
        return [dict(row) for row in rows]


def custom_inbound_stats(domains: list[str]) -> dict[str, dict[str, Any]]:
    if not domains:
        return {}
    placeholders = ",".join("?" for _ in domains)
    conn = connect()
    with _lock:
        rows = conn.execute(
            "SELECT lower(substr(recipient, instr(recipient, '@') + 1)) AS domain,"
            " COUNT(*) AS total,"
            " SUM(CASE WHEN seen = 0 THEN 1 ELSE 0 END) AS unread,"
            " MAX(created_at) AS last_received_at"
            f" FROM custom_messages WHERE lower(substr(recipient, instr(recipient, '@') + 1)) IN ({placeholders})"
            " GROUP BY domain",
            tuple(domains),
        ).fetchall()
        return {row["domain"]: dict(row) for row in rows}


def set_provider_credential(
    provider: str,
    secret_enc: str,
    *,
    enabled: bool = True,
    priority: int | None = None,
) -> None:
    conn = connect()
    with _lock:
        conn.execute(
            "INSERT INTO provider_credentials (provider, secret_enc, enabled, priority, updated_at)"
            " VALUES (?, ?, ?, ?, datetime('now'))"
            " ON CONFLICT(provider) DO UPDATE SET secret_enc = excluded.secret_enc,"
            " enabled = excluded.enabled, priority = COALESCE(excluded.priority, provider_credentials.priority),"
            " updated_at = datetime('now')",
            (provider, secret_enc, 1 if enabled else 0, priority),
        )
        conn.commit()


def get_provider_credential(provider: str) -> dict[str, Any] | None:
    conn = connect()
    with _lock:
        return _row(
            conn.execute("SELECT * FROM provider_credentials WHERE provider = ?", (provider,)).fetchone()
        )


def list_provider_credentials() -> list[dict[str, Any]]:
    conn = connect()
    with _lock:
        return [
            dict(row)
            for row in conn.execute("SELECT * FROM provider_credentials ORDER BY provider").fetchall()
        ]


def delete_provider_credential(provider: str) -> int:
    conn = connect()
    with _lock:
        cur = conn.execute("DELETE FROM provider_credentials WHERE provider = ?", (provider,))
        conn.commit()
        return cur.rowcount


def set_provider_enabled(provider: str, enabled: bool) -> None:
    conn = connect()
    with _lock:
        conn.execute(
            "INSERT INTO provider_credentials (provider, secret_enc, enabled, priority, updated_at)"
            " VALUES (?, '', ?, NULL, datetime('now'))"
            " ON CONFLICT(provider) DO UPDATE SET enabled = excluded.enabled, updated_at = datetime('now')",
            (provider, 1 if enabled else 0),
        )
        conn.commit()


def record_provider_health(
    provider: str,
    status: str,
    *,
    http_status: int | None = None,
    latency_ms: int | None = None,
    error: str | None = None,
    failures: int | None = None,
    cooldown_until: str | None = None,
    detail: dict[str, Any] | None = None,
) -> None:
    import json

    conn = connect()
    with _lock:
        conn.execute(
            "INSERT INTO provider_health"
            " (provider, status, http_status, latency_ms, error, failures, cooldown_until,"
            "  last_checked, last_success, last_error_at, detail)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, datetime('now'),"
            "  CASE WHEN ? = 'healthy' THEN datetime('now') END,"
            "  CASE WHEN ? = 'healthy' THEN NULL ELSE datetime('now') END, ?)"
            " ON CONFLICT(provider) DO UPDATE SET"
            " status = excluded.status, http_status = excluded.http_status,"
            " latency_ms = excluded.latency_ms, error = excluded.error,"
            " failures = COALESCE(excluded.failures, provider_health.failures),"
            " cooldown_until = excluded.cooldown_until, last_checked = datetime('now'),"
            " last_success = CASE WHEN excluded.status = 'healthy' THEN datetime('now')"
            "   ELSE provider_health.last_success END,"
            " last_error_at = CASE WHEN excluded.status = 'healthy' THEN provider_health.last_error_at"
            "   ELSE datetime('now') END,"
            " detail = excluded.detail",
            (
                provider,
                status,
                http_status,
                latency_ms,
                error,
                failures if failures is not None else (0 if status == "healthy" else 1),
                cooldown_until,
                status,
                status,
                json.dumps(detail or {}, ensure_ascii=False),
            ),
        )
        conn.commit()


def provider_health_all() -> dict[str, dict[str, Any]]:
    import json

    conn = connect()
    with _lock:
        rows = conn.execute("SELECT * FROM provider_health").fetchall()
    result = {}
    for row in rows:
        item = dict(row)
        try:
            item["detail"] = json.loads(item.get("detail") or "{}")
        except (TypeError, ValueError):
            item["detail"] = {}
        result[str(item["provider"])] = item
    return result


def record_provider_event(
    provider: str,
    kind: str,
    message: str,
    *,
    http_status: int | None = None,
    permanent: bool = False,
) -> None:
    conn = connect()
    with _lock:
        conn.execute(
            "INSERT INTO provider_events (provider, kind, http_status, permanent, message, created_at)"
            " VALUES (?, ?, ?, ?, ?, datetime('now'))",
            (provider, kind[:40], http_status, 1 if permanent else 0, message[:500]),
        )
        conn.commit()


def provider_events(limit: int = 100, provider: str | None = None) -> list[dict[str, Any]]:
    conn = connect()
    with _lock:
        if provider:
            rows = conn.execute(
                "SELECT * FROM provider_events WHERE provider = ? ORDER BY id DESC LIMIT ?",
                (provider, max(1, min(limit, 1000))),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM provider_events ORDER BY id DESC LIMIT ?",
                (max(1, min(limit, 1000)),),
            ).fetchall()
    return [dict(row) for row in rows]


def replace_provider_domains(provider: str, domains: list[str], *, error: str | None = None) -> None:
    conn = connect()
    with _lock:
        conn.execute("DELETE FROM provider_domains WHERE provider = ?", (provider,))
        conn.executemany(
            "INSERT INTO provider_domains (provider, domain, active, checked_at, error)"
            " VALUES (?, ?, 1, datetime('now'), ?)",
            [(provider, domain, error) for domain in domains],
        )
        conn.commit()


def provider_domains_all() -> dict[str, list[dict[str, Any]]]:
    conn = connect()
    with _lock:
        rows = conn.execute("SELECT * FROM provider_domains ORDER BY provider, domain").fetchall()
    result: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        item = dict(row)
        result.setdefault(str(item["provider"]), []).append(item)
    return result


def save_security_nonce(nonce: str, ttl_seconds: int) -> None:
    conn = connect()
    with _lock:
        conn.execute("DELETE FROM security_nonces WHERE expires_at <= datetime('now')")
        conn.execute(
            "INSERT INTO security_nonces (nonce, expires_at) VALUES (?, datetime('now', ?))",
            (nonce, f"+{max(30, int(ttl_seconds))} seconds"),
        )
        conn.commit()


def consume_security_nonce(nonce: str) -> bool:
    conn = connect()
    with _lock:
        row = conn.execute(
            "SELECT nonce FROM security_nonces"
            " WHERE nonce = ? AND used_at IS NULL AND expires_at > datetime('now')",
            (nonce,),
        ).fetchone()
        if row is None:
            return False
        conn.execute("UPDATE security_nonces SET used_at = datetime('now') WHERE nonce = ?", (nonce,))
        conn.commit()
        return True


def add_security_event(event: dict[str, Any]) -> int:
    import json

    conn = connect()
    with _lock:
        conn.execute(
            "DELETE FROM security_events WHERE datetime(created_at) < datetime('now', ?)",
            (f"-{max(1, config.SECURITY_EVENT_RETENTION_DAYS)} days",),
        )
        cur = conn.execute(
            "INSERT INTO security_events"
            " (kind, severity, version, install_id, ip_hash, detail, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?, datetime('now'))",
            (
                event["kind"],
                event["severity"],
                event.get("version") or "",
                event.get("install_id") or "",
                event.get("ip_hash") or "",
                json.dumps(event.get("detail") or {}, ensure_ascii=False),
            ),
        )
        conn.commit()
        return int(cur.lastrowid)


def list_security_events(limit: int = 50) -> list[dict[str, Any]]:
    conn = connect()
    with _lock:
        rows = conn.execute(
            "SELECT id, kind, severity, version, install_id, ip_hash, detail, created_at"
            " FROM security_events ORDER BY id DESC LIMIT ?",
            (max(1, min(int(limit), 200)),),
        ).fetchall()
        return [dict(row) for row in rows]
