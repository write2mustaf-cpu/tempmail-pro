"""SQLite state for settings, persistent watches, favorites, bans and errors."""
from __future__ import annotations

import json
import sqlite3
import time
from contextlib import closing
from pathlib import Path
from typing import Any, Iterable

DEFAULTS: dict[str, Any] = {
    "lang": "ar",
    "notifications": 1,
    "watch_interval": 15,
    "preferred_domain": "",
}

# Owner-controlled defaults. They live in the existing kv table so they survive
# restarts without a second configuration file.
GLOBAL_DEFAULTS: dict[str, Any] = {
    "maintenance": 0,
    "registration_open": 1,
    "max_accounts": 10,
    "default_watch_interval": 15,
    "allow_new_mailboxes": 1,
    "allow_watch": 1,
    "allow_attachments": 1,
    "allow_exports": 1,
    "allow_qr": 1,
    "allow_delete_account": 1,
    "error_alerts": 1,
    "broadcast_delay_ms": 60,
    "command_limit": 40,
    "callback_limit": 80,
    "force_enabled": 0,
    "force_channel": "",
    "force_channel_url": "",
    "force_channel_title": "",
    "force_channels": "[]",
    "referral_points": 25,
    "slot_cost": 100,
    "max_bonus_slots": 20,
    "invite_link_base": "",
}

BOOL_GLOBAL_KEYS = {
    "maintenance",
    "registration_open",
    "allow_new_mailboxes",
    "allow_watch",
    "allow_attachments",
    "allow_exports",
    "allow_qr",
    "allow_delete_account",
    "error_alerts",
    "force_enabled",
}

INT_GLOBAL_KEYS = {
    "max_accounts": (1, 100),
    "default_watch_interval": (5, 3600),
    "broadcast_delay_ms": (20, 1000),
    "command_limit": (5, 500),
    "callback_limit": (5, 1000),
    "referral_points": (1, 1000),
    "slot_cost": (1, 100000),
    "max_bonus_slots": (0, 100),
}


def _as_bool(value: Any, default: int = 0) -> int:
    if isinstance(value, bool):
        return 1 if value else 0
    if isinstance(value, (int, float)):
        return 1 if value else 0
    text = str(value or "").strip().casefold()
    if text in {"1", "true", "on", "yes", "enable", "enabled", "مفعل", "مفعّل"}:
        return 1
    if text in {"0", "false", "off", "no", "disable", "disabled", "متوقف", "ايقاف", "إيقاف"}:
        return 0
    return int(default)


def _normalize_global(key: str, value: Any) -> Any:
    if key not in GLOBAL_DEFAULTS:
        raise ValueError(f"unknown owner setting: {key}")
    if key in BOOL_GLOBAL_KEYS:
        return _as_bool(value, int(GLOBAL_DEFAULTS[key]))
    if key in INT_GLOBAL_KEYS:
        low, high = INT_GLOBAL_KEYS[key]
        try:
            return max(low, min(high, int(value)))
        except (TypeError, ValueError):
            return int(GLOBAL_DEFAULTS[key])
    if key == "force_channels":
        return str(value or "[]").strip()[:4000]
    return str(value or "").strip()[:300]


def _now() -> int:
    return int(time.time())


class BotStore:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS user_settings (
                    chat_id INTEGER PRIMARY KEY,
                    lang TEXT NOT NULL DEFAULT 'ar',
                    notifications INTEGER NOT NULL DEFAULT 1,
                    watch_interval INTEGER NOT NULL DEFAULT 15,
                    preferred_domain TEXT NOT NULL DEFAULT '',
                    updated_at INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS watches (
                    chat_id INTEGER PRIMARY KEY,
                    address TEXT NOT NULL,
                    enabled INTEGER NOT NULL DEFAULT 1,
                    interval INTEGER NOT NULL DEFAULT 15,
                    last_ids TEXT NOT NULL DEFAULT '[]',
                    last_check INTEGER NOT NULL DEFAULT 0,
                    updated_at INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS favorites (
                    chat_id INTEGER NOT NULL,
                    message_id TEXT NOT NULL,
                    address TEXT NOT NULL,
                    subject TEXT NOT NULL DEFAULT '',
                    created_at INTEGER NOT NULL,
                    PRIMARY KEY (chat_id, message_id)
                );
                CREATE TABLE IF NOT EXISTS bans (
                    user_id INTEGER PRIMARY KEY,
                    reason TEXT NOT NULL DEFAULT '',
                    created_at INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS kv (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    updated_at INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS errors (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    chat_id INTEGER NOT NULL DEFAULT 0,
                    user_id INTEGER NOT NULL DEFAULT 0,
                    kind TEXT NOT NULL DEFAULT '',
                    message TEXT NOT NULL,
                    created_at INTEGER NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_errors_created ON errors(created_at DESC);
                CREATE TABLE IF NOT EXISTS owner_audit (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    actor_id INTEGER NOT NULL DEFAULT 0,
                    action TEXT NOT NULL,
                    target TEXT NOT NULL DEFAULT '',
                    detail TEXT NOT NULL DEFAULT '',
                    created_at INTEGER NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_owner_audit_created ON owner_audit(created_at DESC);
                CREATE TABLE IF NOT EXISTS referrals (
                    invited_user_id INTEGER PRIMARY KEY,
                    inviter_user_id INTEGER NOT NULL,
                    points INTEGER NOT NULL,
                    created_at INTEGER NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_referrals_inviter ON referrals(inviter_user_id, created_at DESC);
                CREATE TABLE IF NOT EXISTS pending_referrals (
                    invited_user_id INTEGER PRIMARY KEY,
                    inviter_user_id INTEGER NOT NULL,
                    created_at INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS points (
                    user_id INTEGER PRIMARY KEY,
                    balance INTEGER NOT NULL DEFAULT 0,
                    earned INTEGER NOT NULL DEFAULT 0,
                    spent INTEGER NOT NULL DEFAULT 0,
                    bonus_slots INTEGER NOT NULL DEFAULT 0,
                    updated_at INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS point_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    delta INTEGER NOT NULL,
                    reason TEXT NOT NULL,
                    created_at INTEGER NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_point_events_user ON point_events(user_id, created_at DESC);
                """
            )
            conn.execute("PRAGMA user_version = 5")
            conn.commit()
        try:
            self.path.chmod(0o600)
        except OSError:
            pass

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, timeout=10)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout = 5000")
        conn.execute("PRAGMA journal_mode = WAL")
        return conn

    def settings(self, chat_id: int) -> dict[str, Any]:
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT lang, notifications, watch_interval, preferred_domain "
                "FROM user_settings WHERE chat_id = ?",
                (int(chat_id),),
            ).fetchone()
        if row is None:
            return dict(DEFAULTS)
        result = dict(DEFAULTS)
        result.update(dict(row))
        try:
            result["notifications"] = int(result["notifications"])
        except (TypeError, ValueError):
            result["notifications"] = 1
        try:
            result["watch_interval"] = max(5, min(3600, int(result["watch_interval"])))
        except (TypeError, ValueError):
            result["watch_interval"] = 15
        return result

    def set_setting(self, chat_id: int, key: str, value: Any) -> None:
        if key not in DEFAULTS:
            raise ValueError(f"unknown setting: {key}")
        if key == "lang":
            value = "en" if str(value).casefold().startswith("en") else "ar"
        elif key == "notifications":
            value = 1 if bool(value) else 0
        elif key == "watch_interval":
            value = max(5, min(3600, int(value)))
        else:
            value = str(value or "").strip().lower()[:253]
        current = self.settings(chat_id)
        current[key] = value
        with closing(self._connect()) as conn:
            conn.execute(
                "INSERT INTO user_settings(chat_id, lang, notifications, watch_interval, "
                "preferred_domain, updated_at) VALUES (?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(chat_id) DO UPDATE SET lang = excluded.lang, "
                "notifications = excluded.notifications, watch_interval = excluded.watch_interval, "
                "preferred_domain = excluded.preferred_domain, updated_at = excluded.updated_at",
                (
                    int(chat_id),
                    str(current["lang"]),
                    int(current["notifications"]),
                    int(current["watch_interval"]),
                    str(current["preferred_domain"]),
                    _now(),
                ),
            )
            conn.commit()

    def watch(self, chat_id: int) -> dict[str, Any] | None:
        with closing(self._connect()) as conn:
            row = conn.execute("SELECT * FROM watches WHERE chat_id = ?", (int(chat_id),)).fetchone()
        if row is None:
            return None
        item = dict(row)
        try:
            item["last_ids"] = [str(value) for value in json.loads(item.get("last_ids") or "[]")]
        except (TypeError, ValueError):
            item["last_ids"] = []
        item["enabled"] = bool(item["enabled"])
        try:
            item["interval"] = max(5, min(3600, int(item["interval"])))
        except (TypeError, ValueError):
            item["interval"] = 15
        return item

    def watch_set(
        self,
        chat_id: int,
        address: str,
        *,
        enabled: bool,
        interval: int = 15,
        last_ids: Iterable[str] | None = None,
    ) -> None:
        ids = [str(value) for value in (last_ids or [])][:300]
        with closing(self._connect()) as conn:
            conn.execute(
                "INSERT INTO watches(chat_id, address, enabled, interval, last_ids, last_check, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(chat_id) DO UPDATE SET address = excluded.address, "
                "enabled = excluded.enabled, interval = excluded.interval, "
                "last_ids = excluded.last_ids, last_check = excluded.last_check, "
                "updated_at = excluded.updated_at",
                (
                    int(chat_id),
                    str(address),
                    1 if enabled else 0,
                    max(5, min(3600, int(interval))),
                    json.dumps(ids, ensure_ascii=False),
                    _now(),
                    _now(),
                ),
            )
            conn.commit()

    def watch_ids(self, chat_id: int, ids: Iterable[str]) -> None:
        values = [str(value) for value in ids][:300]
        with closing(self._connect()) as conn:
            conn.execute(
                "UPDATE watches SET last_ids = ?, last_check = ?, updated_at = ? WHERE chat_id = ?",
                (json.dumps(values, ensure_ascii=False), _now(), _now(), int(chat_id)),
            )
            conn.commit()

    def watch_all(self) -> list[dict[str, Any]]:
        with closing(self._connect()) as conn:
            rows = conn.execute("SELECT * FROM watches WHERE enabled = 1").fetchall()
        watches = []
        for row in rows:
            if row["chat_id"] is None:
                continue
            item = self.watch(int(row["chat_id"]))
            if item is not None:
                watches.append(item)
        return watches

    def watch_delete(self, chat_id: int) -> None:
        with closing(self._connect()) as conn:
            conn.execute("DELETE FROM watches WHERE chat_id = ?", (int(chat_id),))
            conn.commit()

    def favorite_toggle(self, chat_id: int, message_id: str, address: str, subject: str) -> bool:
        key = (int(chat_id), str(message_id))
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT 1 FROM favorites WHERE chat_id = ? AND message_id = ?", key
            ).fetchone()
            if row:
                conn.execute(
                    "DELETE FROM favorites WHERE chat_id = ? AND message_id = ?", key
                )
                conn.commit()
                return False
            conn.execute(
                "INSERT INTO favorites(chat_id, message_id, address, subject, created_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (*key, str(address), str(subject)[:300], _now()),
            )
            conn.commit()
            return True

    def favorite(self, chat_id: int, message_id: str) -> bool:
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT 1 FROM favorites WHERE chat_id = ? AND message_id = ?",
                (int(chat_id), str(message_id)),
            ).fetchone()
        return row is not None

    def favorites(self, chat_id: int, limit: int = 20) -> list[dict[str, Any]]:
        with closing(self._connect()) as conn:
            rows = conn.execute(
                "SELECT message_id, address, subject, created_at FROM favorites "
                "WHERE chat_id = ? ORDER BY created_at DESC LIMIT ?",
                (int(chat_id), max(1, min(int(limit), 100))),
            ).fetchall()
        return [dict(row) for row in rows]

    def ban(self, user_id: int, reason: str = "") -> None:
        with closing(self._connect()) as conn:
            conn.execute(
                "INSERT INTO bans(user_id, reason, created_at) VALUES (?, ?, ?) "
                "ON CONFLICT(user_id) DO UPDATE SET reason = excluded.reason, created_at = excluded.created_at",
                (int(user_id), str(reason)[:300], _now()),
            )
            conn.commit()

    def unban(self, user_id: int) -> bool:
        with closing(self._connect()) as conn:
            cursor = conn.execute("DELETE FROM bans WHERE user_id = ?", (int(user_id),))
            conn.commit()
            return cursor.rowcount > 0

    def is_banned(self, user_id: int) -> bool:
        with closing(self._connect()) as conn:
            row = conn.execute("SELECT 1 FROM bans WHERE user_id = ?", (int(user_id),)).fetchone()
        return row is not None

    def banned_count(self) -> int:
        with closing(self._connect()) as conn:
            row = conn.execute("SELECT COUNT(*) FROM bans").fetchone()
        return int(row[0]) if row else 0

    def error(self, chat_id: int, user_id: int, kind: str, message: str) -> None:
        with closing(self._connect()) as conn:
            conn.execute(
                "INSERT INTO errors(chat_id, user_id, kind, message, created_at) VALUES (?, ?, ?, ?, ?)",
                (int(chat_id), int(user_id), str(kind)[:60], str(message)[:2000], _now()),
            )
            conn.execute(
                "DELETE FROM errors WHERE id NOT IN (SELECT id FROM errors ORDER BY id DESC LIMIT 2000)"
            )
            conn.commit()

    def errors(self, limit: int = 20) -> list[dict[str, Any]]:
        with closing(self._connect()) as conn:
            rows = conn.execute(
                "SELECT id, chat_id, user_id, kind, message, created_at FROM errors "
                "ORDER BY id DESC LIMIT ?",
                (max(1, min(int(limit), 100)),),
            ).fetchall()
        return [dict(row) for row in rows]

    def error_count(self) -> int:
        with closing(self._connect()) as conn:
            row = conn.execute("SELECT COUNT(*) FROM errors").fetchone()
        return int(row[0]) if row else 0

    def favorite_count(self) -> int:
        with closing(self._connect()) as conn:
            row = conn.execute("SELECT COUNT(*) FROM favorites").fetchone()
        return int(row[0]) if row else 0

    def kv_get(self, key: str, default: str = "") -> str:
        with closing(self._connect()) as conn:
            row = conn.execute("SELECT value FROM kv WHERE key = ?", (str(key),)).fetchone()
        return str(row["value"]) if row else default

    def kv_set(self, key: str, value: str) -> None:
        with closing(self._connect()) as conn:
            conn.execute(
                "INSERT INTO kv(key, value, updated_at) VALUES (?, ?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at",
                (str(key), str(value), _now()),
            )
            conn.commit()

    def global_settings(self) -> dict[str, Any]:
        result = dict(GLOBAL_DEFAULTS)
        with closing(self._connect()) as conn:
            rows = conn.execute(
                "SELECT key, value FROM kv WHERE key IN (%s)"
                % ",".join("?" for _ in GLOBAL_DEFAULTS),
                tuple(GLOBAL_DEFAULTS),
            ).fetchall()
        for row in rows:
            key = str(row["key"])
            try:
                result[key] = _normalize_global(key, row["value"])
            except (TypeError, ValueError):
                continue
        return result

    def global_value(self, key: str) -> Any:
        if key not in GLOBAL_DEFAULTS:
            raise ValueError(f"unknown owner setting: {key}")
        return self.global_settings()[key]

    def set_global_setting(self, key: str, value: Any) -> Any:
        normalized = _normalize_global(key, value)
        self.kv_set(key, str(normalized))
        return normalized

    def set_pending_referral(self, invited_user_id: int, inviter_user_id: int) -> None:
        invited = int(invited_user_id)
        inviter = int(inviter_user_id)
        if invited <= 0 or inviter <= 0 or invited == inviter:
            return
        with closing(self._connect()) as conn:
            conn.execute(
                "INSERT INTO pending_referrals(invited_user_id, inviter_user_id, created_at) "
                "VALUES (?, ?, ?) ON CONFLICT(invited_user_id) DO UPDATE SET "
                "inviter_user_id = excluded.inviter_user_id, created_at = excluded.created_at",
                (invited, inviter, _now()),
            )
            conn.commit()

    def pending_referral(self, invited_user_id: int) -> int:
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT inviter_user_id FROM pending_referrals WHERE invited_user_id = ?",
                (int(invited_user_id),),
            ).fetchone()
        return int(row["inviter_user_id"]) if row else 0

    def clear_pending_referral(self, invited_user_id: int) -> None:
        with closing(self._connect()) as conn:
            conn.execute(
                "DELETE FROM pending_referrals WHERE invited_user_id = ?",
                (int(invited_user_id),),
            )
            conn.commit()

    def points(self, user_id: int) -> dict[str, int]:
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT balance, earned, spent, bonus_slots FROM points WHERE user_id = ?",
                (int(user_id),),
            ).fetchone()
        if row is None:
            return {"balance": 0, "earned": 0, "spent": 0, "bonus_slots": 0}
        return {
            "balance": int(row["balance"]),
            "earned": int(row["earned"]),
            "spent": int(row["spent"]),
            "bonus_slots": int(row["bonus_slots"]),
        }

    def referral_count(self, user_id: int) -> int:
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT COUNT(*) FROM referrals WHERE inviter_user_id = ?",
                (int(user_id),),
            ).fetchone()
        return int(row[0]) if row else 0

    def credit_referral(self, invited_user_id: int, inviter_user_id: int, points: int) -> dict[str, int] | None:
        invited = int(invited_user_id)
        inviter = int(inviter_user_id)
        amount = int(points)
        if invited <= 0 or inviter <= 0 or invited == inviter or amount <= 0:
            return None
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            if conn.execute(
                "SELECT 1 FROM referrals WHERE invited_user_id = ?", (invited,)
            ).fetchone():
                conn.rollback()
                return None
            now = _now()
            conn.execute(
                "INSERT INTO referrals(invited_user_id, inviter_user_id, points, created_at) "
                "VALUES (?, ?, ?, ?)",
                (invited, inviter, amount, now),
            )
            conn.execute(
                "INSERT INTO points(user_id, balance, earned, spent, bonus_slots, updated_at) "
                "VALUES (?, ?, ?, 0, 0, ?) "
                "ON CONFLICT(user_id) DO UPDATE SET balance = balance + excluded.balance, "
                "earned = earned + excluded.earned, updated_at = excluded.updated_at",
                (inviter, amount, amount, now),
            )
            conn.execute(
                "INSERT INTO point_events(user_id, delta, reason, created_at) VALUES (?, ?, ?, ?)",
                (inviter, amount, f"referral:{invited}", now),
            )
            conn.commit()
        except sqlite3.IntegrityError:
            conn.rollback()
            return None
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
        return self.points(inviter)

    def redeem_slot(self, user_id: int, cost: int, max_bonus: int) -> dict[str, int] | None:
        user = int(user_id)
        price = int(cost)
        limit = int(max_bonus)
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT balance, bonus_slots FROM points WHERE user_id = ?", (user,)
            ).fetchone()
            if row is None or int(row["balance"]) < price or int(row["bonus_slots"]) >= limit:
                conn.rollback()
                return None
            now = _now()
            conn.execute(
                "UPDATE points SET balance = balance - ?, spent = spent + ?, "
                "bonus_slots = bonus_slots + 1, updated_at = ? WHERE user_id = ?",
                (price, price, now, user),
            )
            conn.execute(
                "INSERT INTO point_events(user_id, delta, reason, created_at) VALUES (?, ?, ?, ?)",
                (user, -price, "redeem:slot", now),
            )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
        return self.points(user)

    def reset_global_settings(self) -> None:
        with closing(self._connect()) as conn:
            conn.execute(
                "DELETE FROM kv WHERE key IN (%s)"
                % ",".join("?" for _ in GLOBAL_DEFAULTS),
                tuple(GLOBAL_DEFAULTS),
            )
            conn.commit()

    def audit(self, actor_id: int, action: str, target: str = "", detail: str = "") -> None:
        with closing(self._connect()) as conn:
            conn.execute(
                "INSERT INTO owner_audit(actor_id, action, target, detail, created_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (int(actor_id), str(action)[:80], str(target)[:120], str(detail)[:500], _now()),
            )
            conn.execute(
                "DELETE FROM owner_audit WHERE id NOT IN "
                "(SELECT id FROM owner_audit ORDER BY id DESC LIMIT 5000)"
            )
            conn.commit()

    def audits(self, limit: int = 20) -> list[dict[str, Any]]:
        with closing(self._connect()) as conn:
            rows = conn.execute(
                "SELECT id, actor_id, action, target, detail, created_at FROM owner_audit "
                "ORDER BY id DESC LIMIT ?",
                (max(1, min(int(limit), 100)),),
            ).fetchall()
        return [dict(row) for row in rows]

    def audit_count(self) -> int:
        with closing(self._connect()) as conn:
            row = conn.execute("SELECT COUNT(*) FROM owner_audit").fetchone()
        return int(row[0]) if row else 0

    def delete_user(self, chat_id: int, user_id: int) -> None:
        with closing(self._connect()) as conn:
            conn.execute("DELETE FROM user_settings WHERE chat_id=?", (int(chat_id),))
            conn.execute("DELETE FROM favorites WHERE chat_id=?", (int(chat_id),))
            conn.execute("DELETE FROM watches WHERE chat_id=?", (int(chat_id),))
            conn.execute("DELETE FROM errors WHERE chat_id=? OR user_id=?", (int(chat_id), int(user_id)))
            conn.execute("DELETE FROM bans WHERE user_id=?", (int(user_id),))
            conn.commit()

    def mailbox_count(self) -> int:
        # Sessions remain the source of truth; this count is filled by Bot.
        return int(self.kv_get("mailbox_count", "0") or 0)

    def set_mailbox_count(self, value: int) -> None:
        self.kv_set("mailbox_count", str(max(0, int(value))))
