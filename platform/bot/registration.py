"""SQLite-backed Telegram user registration and phone verification."""

from __future__ import annotations

import re
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

PHONE_RE = re.compile(r"^\+[1-9]\d{6,14}$")


class RegistrationError(ValueError):
    """A registration failure with a stable code for bot messages."""

    def __init__(self, message: str, code: str = "invalid") -> None:
        super().__init__(message)
        self.code = code


def normalize_phone(value: object) -> str:
    """Return a compact E.164 phone number or raise RegistrationError."""
    raw = str(value or "").strip()
    if not raw:
        raise RegistrationError("رقم الهاتف فارغ.", "phone_empty")
    cleaned = re.sub(r"[\s\-().]", "", raw)
    if cleaned.startswith("00"):
        cleaned = "+" + cleaned[2:]
    if not cleaned.startswith("+"):
        if cleaned.isdigit() and 7 <= len(cleaned) <= 15:
            cleaned = "+" + cleaned
        else:
            raise RegistrationError(
                "يجب إرسال الرقم بالصيغة الدولية مع رمز الدولة، مثل +201234567890.",
                "phone_international",
            )
    digits = cleaned[1:]
    if not digits.isdigit():
        raise RegistrationError("رقم الهاتف يحتوي على رموز غير صالحة.", "phone_characters")
    if not 7 <= len(digits) <= 15:
        raise RegistrationError("طول رقم الهاتف غير صالح.", "phone_length")
    if digits.startswith("0"):
        raise RegistrationError(
            "لا تبدأ الصيغة الدولية بصفر بعد رمز الدولة. أرسل الرقم بصيغة +CountryCode...",
            "phone_leading_zero",
        )
    phone = f"+{digits}"
    if not PHONE_RE.fullmatch(phone):
        raise RegistrationError("رقم الهاتف غير صالح.", "phone_shape")
    return phone


def mask_phone(phone: str) -> str:
    """Mask a stored phone number before showing it in Telegram."""
    if len(phone) <= 7:
        return phone
    return f"{phone[:3]}{'*' * (len(phone) - 5)}{phone[-2:]}"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class RegistrationStore:
    """Persistent registration records in SQLite.

    The database is intentionally separate from Telegram session data so a
    deleted registration does not leave a mailbox association behind.
    """

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS bot_users (
                    telegram_user_id INTEGER PRIMARY KEY,
                    chat_id INTEGER NOT NULL,
                    phone TEXT NOT NULL UNIQUE,
                    registered_at TEXT NOT NULL,
                    verified INTEGER NOT NULL DEFAULT 1,
                    status TEXT NOT NULL DEFAULT 'active',
                    updated_at TEXT NOT NULL
                )
                """
            )
            conn.commit()
        try:
            self.path.chmod(0o600)
        except OSError:
            pass

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, timeout=10)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout = 5000")
        return conn

    def get(self, user_id: int) -> dict[str, object] | None:
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT telegram_user_id, chat_id, phone, registered_at, verified, status, updated_at "
                "FROM bot_users WHERE telegram_user_id = ?",
                (int(user_id),),
            ).fetchone()
        return dict(row) if row else None

    def is_registered(self, user_id: int) -> bool:
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT 1 FROM bot_users "
                "WHERE telegram_user_id = ? AND verified = 1 AND status = 'active'",
                (int(user_id),),
            ).fetchone()
        return row is not None

    def register(self, user_id: int, chat_id: int, phone: object) -> dict[str, object]:
        normalized = normalize_phone(phone)
        now = utc_now()
        if self.get(user_id) is not None:
            raise RegistrationError("هذا الحساب مسجل بالفعل.", "already_registered")
        try:
            with closing(self._connect()) as conn:
                conn.execute(
                    "INSERT INTO bot_users "
                    "(telegram_user_id, chat_id, phone, registered_at, verified, status, updated_at) "
                    "VALUES (?, ?, ?, ?, 1, 'active', ?)",
                    (int(user_id), int(chat_id), normalized, now, now),
                )
                conn.commit()
        except sqlite3.IntegrityError as exc:
            if "phone" in str(exc).lower():
                raise RegistrationError(
                    "رقم الهاتف مرتبط بحساب آخر ولا يمكن تكراره.", "phone_in_use"
                ) from exc
            raise RegistrationError("هذا الحساب مسجل بالفعل.", "already_registered") from exc
        return self.get(user_id) or {}

    def update_phone(self, user_id: int, phone: object) -> dict[str, object]:
        normalized = normalize_phone(phone)
        if self.get(user_id) is None:
            raise RegistrationError("لا يوجد تسجيل لهذا الحساب.", "not_registered")
        try:
            with closing(self._connect()) as conn:
                conn.execute(
                    "UPDATE bot_users SET phone = ?, updated_at = ? "
                    "WHERE telegram_user_id = ?",
                    (normalized, utc_now(), int(user_id)),
                )
                conn.commit()
        except sqlite3.IntegrityError as exc:
            if "phone" in str(exc).lower():
                raise RegistrationError(
                    "رقم الهاتف مرتبط بحساب آخر ولا يمكن تكراره.", "phone_in_use"
                ) from exc
            raise RegistrationError("تعذر تحديث رقم الهاتف.", "update_failed") from exc
        return self.get(user_id) or {}

    def delete(self, user_id: int) -> bool:
        with closing(self._connect()) as conn:
            cursor = conn.execute(
                "DELETE FROM bot_users WHERE telegram_user_id = ?", (int(user_id),)
            )
            conn.commit()
            return cursor.rowcount > 0

    def chat_ids(self, limit: int = 200) -> list[int]:
        with closing(self._connect()) as conn:
            rows = conn.execute(
                "SELECT chat_id FROM bot_users "
                "WHERE verified = 1 AND status = 'active' "
                "ORDER BY updated_at DESC LIMIT ?",
                (max(1, min(int(limit), 1000)),),
            ).fetchall()
        return [int(row["chat_id"]) for row in rows]

    def count(self) -> int:
        with closing(self._connect()) as conn:
            row = conn.execute("SELECT COUNT(*) FROM bot_users").fetchone()
        return int(row[0]) if row else 0
