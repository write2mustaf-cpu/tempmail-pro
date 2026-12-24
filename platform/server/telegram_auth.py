"""Telegram Mini App initData verification and compact session tokens."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import sqlite3
import time
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl

from . import config

INIT_DATA_MAX_BYTES = 8192
DEFAULT_INIT_DATA_MAX_AGE = 86400
DEFAULT_SESSION_TTL = 30 * 24 * 60 * 60


class TelegramAuthError(ValueError):
    """A rejected initData or session token."""


def bot_token() -> str:
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if token:
        return token
    path = Path(config.STATE_DIR) / "telegram.env"
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.startswith("TELEGRAM_BOT_TOKEN="):
                return line.split("=", 1)[1].strip().strip("'\"")
    except OSError:
        pass
    return ""


def _session_secret() -> bytes:
    configured = (
        os.environ.get("TELEGRAM_SESSION_SECRET", "").strip()
        or os.environ.get("SECURITY_HASH_SECRET", "").strip()
    )
    if configured:
        return configured.encode("utf-8")
    token = bot_token()
    if not token:
        raise TelegramAuthError("Telegram authentication is not configured")
    return hmac.new(b"tempmailpro-telegram-session", token.encode("utf-8"), hashlib.sha256).digest()


def _b64encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def _b64decode(value: str) -> bytes:
    padding = "=" * (-len(value) % 4)
    return base64.urlsafe_b64decode(value + padding)


def _safe_user(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise TelegramAuthError("Telegram user payload is missing")
    try:
        user_id = int(raw.get("id") or 0)
    except (TypeError, ValueError) as exc:
        raise TelegramAuthError("Telegram user id is invalid") from exc
    if user_id <= 0:
        raise TelegramAuthError("Telegram user id is invalid")
    photo = str(raw.get("photo_url") or "").strip()
    if photo and not photo.startswith("https://"):
        photo = ""
    return {
        "id": user_id,
        "firstName": str(raw.get("first_name") or "")[:128],
        "lastName": str(raw.get("last_name") or "")[:128],
        "username": str(raw.get("username") or "")[:64],
        "languageCode": str(raw.get("language_code") or "")[:16],
        "isPremium": bool(raw.get("is_premium")),
        "photoUrl": photo[:512],
    }


def validate_init_data(
    init_data: str,
    *,
    token: str | None = None,
    max_age: int | None = None,
    now: int | None = None,
) -> dict[str, Any]:
    """Validate Telegram WebApp initData and return its safe user payload.

    Telegram signs initData with HMAC-SHA256 using a key derived from the bot
    token. The signature is checked before any field is trusted.
    """
    if not init_data or len(init_data) > INIT_DATA_MAX_BYTES:
        raise TelegramAuthError("Telegram initData is empty or too large")
    pairs = parse_qsl(init_data, keep_blank_values=True)
    fields = dict(pairs)
    if len(pairs) != len(fields):
        raise TelegramAuthError("Telegram initData contains duplicate fields")
    provided_hash = str(fields.pop("hash", "")).strip().lower()
    if not provided_hash:
        raise TelegramAuthError("Telegram initData hash is missing")
    token = (token if token is not None else bot_token()).strip()
    if not token:
        raise TelegramAuthError("Telegram authentication is not configured")
    check_string = "\n".join(f"{key}={value}" for key, value in sorted(fields.items()))
    secret = hmac.new(b"WebAppData", token.encode("utf-8"), hashlib.sha256).digest()
    expected_hash = hmac.new(secret, check_string.encode("utf-8"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected_hash, provided_hash):
        raise TelegramAuthError("Telegram initData signature is invalid")

    try:
        auth_date = int(fields.get("auth_date") or 0)
    except (TypeError, ValueError) as exc:
        raise TelegramAuthError("Telegram auth_date is invalid") from exc
    current = int(time.time()) if now is None else int(now)
    limit = DEFAULT_INIT_DATA_MAX_AGE if max_age is None else max(0, int(max_age))
    if auth_date <= 0 or auth_date > current + 60 or current - auth_date > limit:
        raise TelegramAuthError("Telegram initData is expired")

    try:
        raw_user = json.loads(fields.get("user") or "")
    except (TypeError, ValueError) as exc:
        raise TelegramAuthError("Telegram user payload is invalid") from exc
    user = _safe_user(raw_user)
    return {
        "user": user,
        "authDate": auth_date,
        "queryId": str(fields.get("query_id") or "")[:128],
    }


def issue_session(
    user: dict[str, Any],
    *,
    ttl: int | None = None,
    now: int | None = None,
) -> dict[str, Any]:
    current = int(time.time()) if now is None else int(now)
    lifetime = DEFAULT_SESSION_TTL if ttl is None else max(60, int(ttl))
    payload = {
        "sub": int(user["id"]),
        "iat": current,
        "exp": current + lifetime,
        "user": user,
    }
    body = _b64encode(
        json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    )
    signature = _b64encode(
        hmac.new(_session_secret(), body.encode("ascii"), hashlib.sha256).digest()
    )
    return {"token": f"{body}.{signature}", "expiresAt": payload["exp"]}


def verify_session(token: str, *, now: int | None = None) -> dict[str, Any]:
    if not token or len(token) > 4096:
        raise TelegramAuthError("Telegram session is missing")
    try:
        body, signature = token.split(".", 1)
    except ValueError as exc:
        raise TelegramAuthError("Telegram session is malformed") from exc
    expected = _b64encode(
        hmac.new(_session_secret(), body.encode("ascii"), hashlib.sha256).digest()
    )
    if not hmac.compare_digest(expected, signature):
        raise TelegramAuthError("Telegram session signature is invalid")
    try:
        payload = json.loads(_b64decode(body))
    except (ValueError, UnicodeDecodeError) as exc:
        raise TelegramAuthError("Telegram session payload is invalid") from exc
    current = int(time.time()) if now is None else int(now)
    if not isinstance(payload, dict) or int(payload.get("exp") or 0) <= current:
        raise TelegramAuthError("Telegram session is expired")
    user = _safe_user(payload.get("user"))
    if int(payload.get("sub") or 0) != user["id"]:
        raise TelegramAuthError("Telegram session subject is invalid")
    return {"user": user, "expiresAt": int(payload["exp"])}


def mask_phone(phone: str) -> str:
    if len(phone) <= 7:
        return phone
    return f"{phone[:3]}{'*' * (len(phone) - 5)}{phone[-2:]}"


def registration_for(user_id: int) -> dict[str, Any]:
    """Read the bot's registration state without importing the bot package."""
    path = Path(config.STATE_DIR) / "bot_users.db"
    if not path.exists():
        return {"registered": False}
    try:
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=2)
        conn.row_factory = sqlite3.Row
        try:
            row = conn.execute(
                "SELECT phone, registered_at, status, verified FROM bot_users "
                "WHERE telegram_user_id = ?",
                (int(user_id),),
            ).fetchone()
        finally:
            conn.close()
    except sqlite3.Error:
        return {"registered": False}
    if row is None or int(row["verified"] or 0) != 1 or row["status"] != "active":
        return {"registered": False}
    return {
        "registered": True,
        "phoneMasked": mask_phone(str(row["phone"] or "")),
        "registeredAt": row["registered_at"],
        "status": row["status"],
    }
