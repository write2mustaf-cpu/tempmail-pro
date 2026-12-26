"""Telegram bot wired to the existing TempMail Pro platform services.

It uses the same public API as the website and Android client:
mailboxes come from /api/v1/mail, and status/link data from /api/v1/platform.
"""
from __future__ import annotations

import asyncio
import fcntl
import hashlib
import html
import json
import logging
import os
import re
import secrets
import sqlite3
import tempfile
import time
import urllib.parse
import zipfile
from pathlib import Path
from typing import Any, Awaitable, Callable

import httpx

from platform.bot import i18n
from platform.bot import menu as menu_tree
from platform.bot.provider import ProviderHub
from platform.bot.registration import (
    RegistrationError,
    RegistrationStore,
    mask_phone,
    utc_now,
)
from platform.bot.smart import (
    clip,
    detect_code,
    export_eml,
    message_text,
    sender as smart_sender,
    split_pages,
    strip_html,
    suspicious_url,
    unique_links,
)
from platform.bot.store import BotStore
from platform.bot.ui import (
    btn,
    inline,
    normalize_markup,
    reply,
)

ROOT = Path(__file__).resolve().parents[2]
STATE_DIR = ROOT / "platform" / "state"
ENV_FILE = STATE_DIR / "telegram.env"
SESSIONS_FILE = STATE_DIR / "telegram_sessions.json"
OFFSET_FILE = STATE_DIR / "telegram_offset.json"
PID_FILE = STATE_DIR / "telegram-bot.pid"
HEARTBEAT_FILE = STATE_DIR / "telegram-bot.heartbeat"
REGISTRATION_DB = STATE_DIR / "bot_users.db"
LOCK_FILE = STATE_DIR / "telegram-bot.lock"
DEFAULT_WEBAPP_URL = os.environ.get(
    "TELEGRAM_WEBAPP_URL",
    "https://write2mustaf-cpu.github.io/tempmail-pro/",
)

LOG = logging.getLogger("tempmailpro.bot")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)

ALIAS_RE = re.compile(r"^[a-zA-Z0-9._-]{3,24}$")
DOMAIN_RE = re.compile(
    r"^(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$"
)
PREFERRED_DOMAINS = ("tempm.email", "linshi.xyz", "euploading.com", "punkproof.com", "deltajohnsons.com", "mail.tm")
INBOX_PAGE_SIZE = 5
MESSAGE_CACHE_TTL = 60.0
MESSAGE_DETAIL_CACHE_TTL = 120.0
MAX_ACCOUNTS = 10
MAX_ACCOUNTS_CAP = 100
REFERRAL_POINTS = 25
SLOT_COST = 100
MAX_BONUS_SLOTS = 20
MAX_TOTAL_ACCOUNTS = MAX_ACCOUNTS_CAP + 100
MAX_UPLOAD_BYTES = 49 * 1024 * 1024
APK_VERSION_RE = re.compile(r"^[0-9A-Za-z][0-9A-Za-z._-]{0,31}$")
CHANNEL_RE = re.compile(r"^(@[A-Za-z0-9_]{4,64}|-100\d{6,})$")
CHANNEL_LINK_RE = re.compile(
    r"^(?:https?://)?(?:www\.)?(?:t\.me|telegram\.me)/([A-Za-z0-9_]{4,64})/?$",
    re.IGNORECASE,
)
CHANNEL_INVITE_RE = re.compile(
    r"^(?:https?://)?(?:www\.)?(?:t\.me|telegram\.me)/(?:\+|joinchat/)(.+)$",
    re.IGNORECASE,
)
BROADCAST_MAX_CHARS = 3500
RETRYABLE_STATUS = {408, 425, 429, 500, 502, 503, 504}
GET_ATTEMPTS = 3
TELEGRAM_ATTEMPTS = 3
TELEGRAM_RETRY_CODES = {429, 500, 502, 503, 504}
COMMAND_LIMIT = 40
CALLBACK_LIMIT = 80
UPDATE_TIMEOUT = 360
MAX_RATE_KEYS = 2048

REGISTRATION_KEYBOARD = {
    "keyboard": [[{"text": "📱 تسجيل رقم الهاتف", "request_contact": True, "style": "success"}]],
    "resize_keyboard": True,
    "is_persistent": True,
}

WELCOME_TEXT = i18n.t("ar", "welcome.register")
LOCK_TEXT = i18n.t("ar", "locked")


def load_env() -> None:
    """Load .env and the private bot env without adding a dotenv dependency."""
    for path in (ROOT / ".env", ENV_FILE):
        if not path.exists():
            continue
        for raw in path.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip("'").strip('"'))


def esc(value: Any) -> str:
    return html.escape(str(value or ""), quote=False)


def random_local() -> str:
    return "user" + "".join(secrets.choice("abcdefghijklmnopqrstuvwxyz0123456789") for _ in range(6))


def split_address(value: str) -> tuple[str, str | None]:
    """Return (local-part, domain), accepting a bare alias or a full address."""
    value = value.strip().lower().rstrip(".")
    if not value:
        raise ValueError("العنوان فارغ")
    if "@" not in value:
        if not ALIAS_RE.fullmatch(value):
            raise ValueError("الاسم يجب أن يكون 3-24 حرفًا/رقمًا أو . _ -")
        return value, None
    if value.count("@") != 1:
        raise ValueError("العنوان غير صالح")
    local, domain = value.split("@", 1)
    if not ALIAS_RE.fullmatch(local):
        raise ValueError("الاسم يجب أن يكون 3-24 حرفًا/رقمًا أو . _ -")
    if not DOMAIN_RE.fullmatch(domain):
        raise ValueError("النطاق غير صالح")
    return local, domain


def local_apk_path(version: str) -> Path | None:
    """Return a published APK only for a safe version and an existing file."""
    version = str(version or "").strip()
    if not APK_VERSION_RE.fullmatch(version):
        return None
    path = ROOT / "dist" / f"TempMailPro-{version}.apk"
    return path if path.is_file() else None


class RateLimiter:
    """Small in-process fixed-window limiter for chat actions."""

    def __init__(self, clock: Any = time.monotonic) -> None:
        self.clock = clock
        self._hits: dict[str, list[float]] = {}

    def _prune(self, now: float) -> None:
        if len(self._hits) <= MAX_RATE_KEYS:
            return
        cutoff = now - 3600
        for key, hits in list(self._hits.items()):
            if not hits or hits[-1] < cutoff:
                self._hits.pop(key, None)
        overflow = len(self._hits) - MAX_RATE_KEYS
        if overflow > 0:
            oldest = sorted(self._hits, key=lambda item: self._hits[item][-1])[:overflow]
            for key in oldest:
                self._hits.pop(key, None)

    def allow(self, key: str, limit: int, window: float) -> tuple[bool, int]:
        now = self.clock()
        hits = self._hits.setdefault(key, [])
        while hits and now - hits[0] >= window:
            hits.pop(0)
        if len(hits) >= limit:
            return False, max(1, int(window - (now - hits[0])))
        hits.append(now)
        self._prune(now)
        return True, 0


def members(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    if isinstance(payload, dict):
        for key in ("hydra:member", "member", "messages"):
            value = payload.get(key)
            if isinstance(value, list):
                return [item for item in value if isinstance(item, dict)]
    return []


class PlatformError(Exception):
    def __init__(self, message: str, status: int = 0) -> None:
        super().__init__(message)
        self.status = status


class Platform:
    def __init__(self, base_url: str) -> None:
        self.base_url = base_url.rstrip("/")
        self.client = httpx.AsyncClient(
            base_url=self.base_url,
            timeout=httpx.Timeout(45.0, connect=10.0),
            limits=httpx.Limits(max_connections=20, max_keepalive_connections=10),
            headers={"Accept": "application/json", "User-Agent": "TempMailPro-Telegram/2.1"},
        )

    async def close(self) -> None:
        await self.client.aclose()

    async def request(
        self,
        method: str,
        path: str,
        *,
        token: str | None = None,
        **kwargs: Any,
    ) -> Any:
        headers = dict(kwargs.pop("headers", {}))
        if token:
            headers["Authorization"] = f"Bearer {token}"
        attempts = GET_ATTEMPTS if method.upper() in {"GET", "HEAD"} else 1
        response = None
        for attempt in range(attempts):
            try:
                response = await self.client.request(method, path, headers=headers, **kwargs)
            except httpx.TransportError as exc:
                if attempt + 1 >= attempts:
                    raise PlatformError(f"تعذر الوصول إلى المنصة: {exc}", 0) from exc
                await asyncio.sleep(0.5 * (2**attempt))
                continue
            except httpx.HTTPError as exc:
                raise PlatformError(f"تعذر الوصول إلى المنصة: {exc}", 0) from exc
            if response.status_code in RETRYABLE_STATUS and attempt + 1 < attempts:
                await asyncio.sleep(0.5 * (2**attempt))
                continue
            break
        if response is None:
            raise PlatformError("تعذر الوصول إلى المنصة", 0)
        if response.status_code >= 400:
            detail = ""
            try:
                body = response.json()
                if isinstance(body, dict):
                    detail = body.get("detail") or body.get("error") or ""
                else:
                    detail = str(body)[:200]
            except ValueError:
                detail = response.text[:200]
            raise PlatformError(str(detail or f"HTTP {response.status_code}"), response.status_code)
        if response.status_code == 204 or not response.content:
            return None
        if "application/json" not in response.headers.get("content-type", ""):
            return response.text
        return response.json()

    async def info(self) -> dict[str, Any]:
        return await self.request("GET", "/api/v1/platform")

    async def deployments(self) -> dict[str, Any]:
        return await self.request("GET", "/api/v1/deployments")

    async def backend(self) -> dict[str, Any]:
        return await self.request("GET", "/api/v1/backend")

    async def release(self) -> dict[str, Any]:
        return await self.request("GET", "/api/v1/releases/latest")

    async def domains(self) -> list[str]:
        payload = await self.request("GET", "/api/v1/mail/domains?page=1")
        return [
            str(item.get("domain") if isinstance(item, dict) else item)
            for item in members(payload)
            if (item.get("domain") if isinstance(item, dict) else item)
        ]

    async def domain_records(self) -> list[dict[str, Any]]:
        payload = await self.request("GET", "/api/v1/mail/domains?page=1")
        return [item for item in members(payload) if isinstance(item, dict)]

    async def provider_catalog(self) -> dict[str, Any]:
        return await self.request("GET", "/api/v1/mail/providers/catalog")

    async def provider_health(self) -> dict[str, Any]:
        return await self.request("GET", "/api/v1/mail/domains/health")

    def admin_token(self) -> str:
        return os.environ.get("PLATFORM_ADMIN_TOKEN", "").strip()

    async def provider_enable(self, provider_id: str, enabled: bool) -> dict[str, Any]:
        token = self.admin_token()
        if not token:
            raise PlatformError("PLATFORM_ADMIN_TOKEN غير مضبوط", 503)
        return await self.request(
            "POST",
            f"/api/v1/mail/providers/{urllib.parse.quote(str(provider_id), safe='')}/enable",
            token=token,
            json={"enabled": bool(enabled)},
        )

    async def qr_svg(self, data: str) -> bytes:
        response = await self.client.get(
            "/api/v1/qr", params={"data": data}, timeout=httpx.Timeout(30.0, connect=10.0)
        )
        if response.status_code >= 400:
            raise PlatformError("تعذر إنشاء رمز QR", response.status_code)
        return response.content

    async def create_mailbox(
        self, alias: str | None, domain: str | None = None
    ) -> dict[str, str]:
        domains = await self.domains()
        if not domains:
            raise PlatformError("لا يوجد نطاق بريد متاح حاليًا", 502)
        local = (alias or random_local()).strip().lower()
        if not ALIAS_RE.fullmatch(local):
            raise PlatformError("الاسم يجب أن يكون 3-24 حرفًا/رقمًا أو . _ -", 422)
        domain = (domain or "").strip().lower().rstrip(".")
        if not domain:
            domain = next(
                (item for item in PREFERRED_DOMAINS if item in domains), secrets.choice(domains)
            )
        address = f"{local}@{domain}".lower()
        password = secrets.token_urlsafe(24)
        created = await self.request(
            "POST",
            "/api/v1/mail/accounts",
            json={"address": address, "password": password},
        )
        created = created if isinstance(created, dict) else {}
        address = str(created.get("address") or address).lower()
        token = await self.login(address, password)
        return {"address": address, "password": password, "token": token}

    async def login(self, address: str, password: str) -> str:
        session = await self.request(
            "POST",
            "/api/v1/mail/token",
            json={"address": address, "password": password},
        )
        session = session if isinstance(session, dict) else {}
        token = str(session.get("token") or "")
        if not token:
            raise PlatformError("تعذر إنشاء جلسة للصندوق", 502)
        return token

    async def messages(self, token: str) -> list[dict[str, Any]]:
        return members(await self.request("GET", "/api/v1/mail/messages", token=token))

    async def message(self, token: str, message_id: str) -> dict[str, Any]:
        return await self.request("GET", f"/api/v1/mail/messages/{urllib.parse.quote(str(message_id), safe='')}", token=token)

    async def attachment(self, token: str, url: str) -> tuple[bytes, str]:
        parsed = urllib.parse.urlsplit(url)
        if parsed.scheme not in {"http", "https"} or parsed.path != "/api/v1/attachment":
            raise PlatformError("رابط المرفق غير صالح", 400)
        response = None
        for attempt in range(GET_ATTEMPTS):
            try:
                response = await self.client.get(
                    parsed.path,
                    params=urllib.parse.parse_qs(parsed.query),
                    headers={"Authorization": f"Bearer {token}"},
                    timeout=httpx.Timeout(180.0, connect=10.0),
                )
            except httpx.TransportError as exc:
                if attempt + 1 >= GET_ATTEMPTS:
                    raise PlatformError(f"تعذر تنزيل المرفق: {exc}", 0) from exc
                await asyncio.sleep(0.5 * (2**attempt))
                continue
            if response.status_code in RETRYABLE_STATUS and attempt + 1 < GET_ATTEMPTS:
                await asyncio.sleep(0.5 * (2**attempt))
                continue
            break
        if response is None:
            raise PlatformError("تعذر تنزيل المرفق", 0)
        if response.status_code >= 400:
            detail = "تعذر تنزيل المرفق"
            try:
                body = response.json()
                if isinstance(body, dict):
                    detail = str(body.get("detail") or body.get("error") or detail)
            except ValueError:
                pass
            raise PlatformError(detail, response.status_code)
        return response.content, response.headers.get("content-type") or "application/octet-stream"

    async def mark_seen(self, token: str, message_id: str) -> None:
        await self.request(
            "PATCH", f"/api/v1/mail/messages/{urllib.parse.quote(str(message_id), safe='')}", token=token, json={"seen": True}
        )

    async def delete_message(self, token: str, message_id: str) -> None:
        await self.request("DELETE", f"/api/v1/mail/messages/{urllib.parse.quote(str(message_id), safe='')}", token=token)

    async def delete_mailbox(self, token: str, address: str) -> None:
        await self.request("DELETE", f"/api/v1/mail/accounts/{urllib.parse.quote(str(address), safe='')}", token=token)


class Sessions:
    """Per-chat mailbox collection with one active account.

    The on-disk format is versioned implicitly: a legacy single-mailbox entry is
    converted on read and rewritten in the collection format on the next write.
    """

    def __init__(self, path: Path) -> None:
        self.path = path
        self.lock = asyncio.Lock()

    @staticmethod
    def _mailbox(value: Any) -> dict[str, Any] | None:
        if not isinstance(value, dict):
            return None
        address = str(value.get("address") or "").strip().lower()
        token = str(value.get("token") or "").strip()
        if not address or not token:
            return None
        created = value.get("createdAt") or value.get("updatedAt") or int(time.time())
        try:
            created = int(created)
        except (TypeError, ValueError):
            created = int(time.time())
        return {
            "address": address,
            "password": str(value.get("password") or ""),
            "token": token,
            "label": str(value.get("label") or "")[:40],
            "pinned": bool(value.get("pinned")),
            "provider": str(value.get("provider") or "")[:40],
            "createdAt": created,
        }

    @classmethod
    def _entry(cls, value: Any) -> dict[str, Any] | None:
        if not isinstance(value, dict):
            return None
        if not isinstance(value.get("accounts"), dict):
            mailbox = cls._mailbox(value)
            if mailbox is None:
                return None
            try:
                updated = int(value.get("updatedAt") or mailbox["createdAt"])
            except (TypeError, ValueError):
                updated = int(time.time())
            return {
                "active": mailbox["address"],
                "accounts": {mailbox["address"]: mailbox},
                "updatedAt": updated,
            }
        accounts: dict[str, dict[str, Any]] = {}
        for item in value["accounts"].values():
            mailbox = cls._mailbox(item)
            if mailbox is not None:
                accounts[mailbox["address"]] = mailbox
        active = str(value.get("active") or "").strip().lower()
        if active not in accounts:
            active = next(iter(accounts), "")
        try:
            updated = int(value.get("updatedAt") or int(time.time()))
        except (TypeError, ValueError):
            updated = int(time.time())
        return {
            "active": active,
            "accounts": accounts,
            "updatedAt": updated,
        }

    @staticmethod
    def _order(accounts: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
        return sorted(
            accounts.values(),
            key=lambda item: (not item.get("pinned"), item["createdAt"], item["address"]),
        )

    @staticmethod
    def resolve(accounts: list[dict[str, Any]], query: str | int) -> dict[str, Any] | None:
        accounts = sorted(
            accounts,
            key=lambda item: (not item.get("pinned"), item.get("createdAt", 0), item["address"]),
        )
        value = str(query).strip().lower()
        if value.isdigit():
            index = int(value)
            if 1 <= index <= len(accounts):
                return accounts[index - 1]
            return None
        for item in accounts:
            if item["address"] == value:
                return item
        matches = [item for item in accounts if item["address"].startswith(value)]
        return matches[0] if len(matches) == 1 else None

    def _read(self) -> dict[str, Any]:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    def _write(self, data: dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        os.chmod(tmp, 0o600)
        tmp.replace(self.path)

    async def get(self, chat_id: int) -> dict[str, Any] | None:
        async with self.lock:
            entry = self._entry(self._read().get(str(chat_id)))
            if entry is None or not entry["active"]:
                return None
            mailbox = dict(entry["accounts"][entry["active"]])
            mailbox["accountCount"] = len(entry["accounts"])
            mailbox["updatedAt"] = entry["updatedAt"]
            return mailbox

    async def all(self, chat_id: int) -> list[dict[str, Any]]:
        async with self.lock:
            entry = self._entry(self._read().get(str(chat_id)))
            if entry is None:
                return []
            result = []
            for mailbox in self._order(entry["accounts"]):
                item = dict(mailbox)
                item["active"] = mailbox["address"] == entry["active"]
                item["updatedAt"] = entry["updatedAt"]
                result.append(item)
            return result

    async def put(
        self, chat_id: int, value: dict[str, Any], max_accounts: int | None = None
    ) -> dict[str, Any]:
        mailbox = self._mailbox(value)
        if mailbox is None:
            raise ValueError("بيانات الصندوق غير مكتملة")
        limit = max(1, min(MAX_TOTAL_ACCOUNTS, int(max_accounts or MAX_ACCOUNTS)))
        async with self.lock:
            data = self._read()
            entry = self._entry(data.get(str(chat_id))) or {
                "active": "",
                "accounts": {},
                "updatedAt": int(time.time()),
            }
            existing = entry["accounts"].get(mailbox["address"])
            if existing is not None:
                mailbox["createdAt"] = existing["createdAt"]
                mailbox["label"] = mailbox["label"] or existing.get("label", "")
                mailbox["pinned"] = mailbox["pinned"] or existing.get("pinned", False)
                mailbox["provider"] = mailbox["provider"] or existing.get("provider", "")
            elif len(entry["accounts"]) >= limit:
                raise ValueError(f"يمكنك حفظ {limit} صناديق كحد أقصى")
            now = int(time.time())
            entry["accounts"][mailbox["address"]] = mailbox
            if existing is None or not entry.get("active"):
                entry["active"] = mailbox["address"]
            entry["updatedAt"] = now
            data[str(chat_id)] = entry
            self._write(data)
            return mailbox

    async def update(self, chat_id: int, query: str | int, **changes: Any) -> dict[str, Any] | None:
        async with self.lock:
            data = self._read()
            entry = self._entry(data.get(str(chat_id)))
            if entry is None:
                return None
            selected = self.resolve(self._order(entry["accounts"]), query)
            if selected is None:
                return None
            mailbox = dict(entry["accounts"][selected["address"]])
            if "label" in changes:
                mailbox["label"] = str(changes["label"] or "")[:40]
            if "pinned" in changes:
                mailbox["pinned"] = bool(changes["pinned"])
            entry["accounts"][mailbox["address"]] = mailbox
            entry["updatedAt"] = int(time.time())
            data[str(chat_id)] = entry
            self._write(data)
            return mailbox

    async def count(self, chat_id: int) -> int:
        async with self.lock:
            entry = self._entry(self._read().get(str(chat_id)))
            return len(entry["accounts"]) if entry else 0

    async def total(self) -> int:
        async with self.lock:
            data = self._read()
        return sum(
            len(entry["accounts"])
            for value in data.values()
            if (entry := self._entry(value)) is not None
        )

    async def activate(self, chat_id: int, query: str | int) -> dict[str, Any] | None:
        async with self.lock:
            data = self._read()
            entry = self._entry(data.get(str(chat_id)))
            if entry is None:
                return None
            selected = self.resolve(self._order(entry["accounts"]), query)
            if selected is None:
                return None
            entry["active"] = selected["address"]
            entry["updatedAt"] = int(time.time())
            data[str(chat_id)] = entry
            self._write(data)
            result = dict(selected)
            result["accountCount"] = len(entry["accounts"])
            result["updatedAt"] = entry["updatedAt"]
            return result

    async def remove(self, chat_id: int, query: str | int) -> dict[str, Any] | None:
        async with self.lock:
            data = self._read()
            entry = self._entry(data.get(str(chat_id)))
            if entry is None:
                return None
            selected = self.resolve(self._order(entry["accounts"]), query)
            if selected is None:
                return None
            removed_active = selected["address"] == entry["active"]
            entry["accounts"].pop(selected["address"], None)
            if not entry["accounts"]:
                data.pop(str(chat_id), None)
                self._write(data)
                return None
            if removed_active:
                entry["active"] = self._order(entry["accounts"])[-1]["address"]
            entry["updatedAt"] = int(time.time())
            data[str(chat_id)] = entry
            self._write(data)
            result = dict(entry["accounts"][entry["active"]])
            result["accountCount"] = len(entry["accounts"])
            result["updatedAt"] = entry["updatedAt"]
            return result

    async def delete(self, chat_id: int) -> None:
        async with self.lock:
            data = self._read()
            data.pop(str(chat_id), None)
            self._write(data)


class OffsetStore:
    """Remember the last confirmed Telegram update so restarts do not replay it."""

    def __init__(self, path: Path = OFFSET_FILE) -> None:
        self.path = path

    def get(self) -> int:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            return max(0, int(data.get("offset", 0)))
        except (OSError, ValueError, TypeError, AttributeError):
            return 0

    def set(self, offset: int) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"offset": int(offset)}), encoding="utf-8")
        os.chmod(tmp, 0o600)
        tmp.replace(self.path)


class Telegram:
    def __init__(self, token: str) -> None:
        self.token = token
        self.client = httpx.AsyncClient(
            timeout=httpx.Timeout(70.0, connect=10.0),
            limits=httpx.Limits(max_connections=10, max_keepalive_connections=5),
        )
        self._send_gate = asyncio.Semaphore(8)
        self._chat_locks: dict[int, asyncio.Lock] = {}
        self._typing_tasks: set[asyncio.Task[Any]] = set()

    async def close(self) -> None:
        for task in list(self._typing_tasks):
            task.cancel()
        await self.client.aclose()

    def _redact(self, value: Any) -> str:
        text = str(value)
        return text.replace(self.token, "<telegram-token>") if self.token else text

    @staticmethod
    def _retry_delay(attempt: int, data: dict[str, Any]) -> float:
        params = data.get("parameters") if isinstance(data, dict) else {}
        raw = (params or {}).get("retry_after") if isinstance(params, dict) else None
        try:
            delay = float(raw)
        except (TypeError, ValueError):
            delay = 0.75 * (2**attempt)
        return min(30.0, max(1.0, delay))

    async def _post(
        self,
        method: str,
        *,
        json_payload: dict[str, Any] | None = None,
        data: dict[str, Any] | None = None,
        files: dict[str, Any] | None = None,
        timeout: httpx.Timeout | None = None,
    ) -> Any:
        url = f"https://api.telegram.org/bot{self.token}/{method}"
        for attempt in range(TELEGRAM_ATTEMPTS):
            kwargs: dict[str, Any] = {}
            if json_payload is not None:
                kwargs["json"] = json_payload
            if data is not None:
                kwargs["data"] = data
            if files is not None:
                kwargs["files"] = files
            if timeout is not None:
                kwargs["timeout"] = timeout
            try:
                async with self._send_gate:
                    response = await self.client.post(url, **kwargs)
            except httpx.TransportError as exc:
                raise RuntimeError(self._redact(f"تعذر الوصول إلى Telegram: {exc}")) from exc
            try:
                payload = response.json()
            except ValueError as exc:
                if response.status_code in TELEGRAM_RETRY_CODES and attempt + 1 < TELEGRAM_ATTEMPTS:
                    await asyncio.sleep(0.75 * (2**attempt))
                    continue
                raise RuntimeError(f"Telegram returned HTTP {response.status_code}") from exc
            if not isinstance(payload, dict):
                raise RuntimeError("Telegram returned an unexpected response")
            if payload.get("ok"):
                return payload.get("result")
            code = int(payload.get("error_code") or response.status_code or 0)
            if code in TELEGRAM_RETRY_CODES and attempt + 1 < TELEGRAM_ATTEMPTS:
                await asyncio.sleep(self._retry_delay(attempt, payload))
                continue
            raise RuntimeError(self._redact(str(payload.get("description") or "Telegram API error")))

    async def call(self, method: str, **payload: Any) -> Any:
        payload = {key: value for key, value in payload.items() if value is not None}
        if isinstance(payload.get("reply_markup"), dict):
            payload["reply_markup"] = normalize_markup(payload["reply_markup"])
        return await self._post(method, json_payload=payload)

    def _chat_lock(self, chat_id: int) -> asyncio.Lock:
        return self._chat_locks.setdefault(int(chat_id), asyncio.Lock())

    async def send(
        self,
        chat_id: int,
        text: str,
        *,
        reply_markup: dict[str, Any] | None = None,
    ) -> Any:
        async with self._chat_lock(chat_id):
            return await self.call(
                "sendMessage",
                chat_id=chat_id,
                text=clip(text, 3900),
                parse_mode="HTML",
                disable_web_page_preview=True,
                reply_markup=reply_markup,
            )

    async def edit(
        self,
        chat_id: int,
        message_id: int,
        text: str,
        *,
        reply_markup: dict[str, Any] | None = None,
    ) -> Any:
        async with self._chat_lock(chat_id):
            return await self.call(
                "editMessageText",
                chat_id=chat_id,
                message_id=message_id,
                text=clip(text, 3900),
                parse_mode="HTML",
                disable_web_page_preview=True,
                reply_markup=reply_markup,
            )

    async def answer(self, callback_id: str, text: str = "") -> None:
        try:
            await self.call("answerCallbackQuery", callback_query_id=callback_id, text=text[:180])
        except RuntimeError:
            pass

    async def typing(self, chat_id: int, action: str = "typing") -> None:
        async def send() -> None:
            try:
                await self.call("sendChatAction", chat_id=chat_id, action=action)
            except RuntimeError:
                pass

        task = asyncio.create_task(send())
        self._typing_tasks.add(task)
        task.add_done_callback(self._typing_tasks.discard)

    async def send_document(
        self,
        chat_id: int,
        path: Path,
        caption: str = "",
        mime: str = "application/vnd.android.package-archive",
    ) -> Any:
        for attempt in range(TELEGRAM_ATTEMPTS):
            with path.open("rb") as handle:
                try:
                    async with self._send_gate:
                        response = await self.client.post(
                            f"https://api.telegram.org/bot{self.token}/sendDocument",
                            data={
                                "chat_id": str(chat_id),
                                "caption": clip(caption, 900),
                                "parse_mode": "HTML",
                            },
                            files={
                                "document": (
                                    path.name,
                                    handle,
                                    mime,
                                )
                            },
                            timeout=httpx.Timeout(300.0, connect=10.0),
                        )
                except httpx.TransportError as exc:
                    raise RuntimeError(self._redact(f"تعذر الوصول إلى Telegram: {exc}")) from exc
            try:
                payload = response.json()
            except ValueError as exc:
                if response.status_code in TELEGRAM_RETRY_CODES and attempt + 1 < TELEGRAM_ATTEMPTS:
                    await asyncio.sleep(0.75 * (2**attempt))
                    continue
                raise RuntimeError(f"Telegram returned HTTP {response.status_code}") from exc
            if not isinstance(payload, dict):
                raise RuntimeError("Telegram returned an unexpected response")
            if payload.get("ok"):
                return payload.get("result")
            code = int(payload.get("error_code") or response.status_code or 0)
            if code in TELEGRAM_RETRY_CODES and attempt + 1 < TELEGRAM_ATTEMPTS:
                await asyncio.sleep(self._retry_delay(attempt, payload))
                continue
            raise RuntimeError(self._redact(str(payload.get("description") or "Telegram API error")))


class Bot:
    def __init__(
        self,
        telegram: Telegram,
        platform: Platform,
        sessions: Sessions,
        offset_store: OffsetStore | None = None,
        registration: RegistrationStore | None = None,
        store: BotStore | None = None,
    ) -> None:
        self.tg = telegram
        self.platform = platform
        self.sessions = sessions
        self.offset_store = offset_store or OffsetStore()
        self.registration = registration or RegistrationStore(REGISTRATION_DB)
        self.store = store or BotStore(Path(sessions.path).parent / "bot.db")
        self.provider = ProviderHub(platform)
        self.tasks: set[asyncio.Task[Any]] = set()
        self.watchers: dict[int, asyncio.Task[Any]] = {}
        self.filters: dict[int, dict[str, Any]] = {}
        self.pending: dict[int, dict[str, Any]] = {}
        self.pending_refs: dict[int, int] = {}
        self.bot_username = os.environ.get("TELEGRAM_BOT_USERNAME", "to6support13BOT").lstrip("@")
        self.menu_chats: set[int] = set()
        self.webapp_url = ""
        self.limiter = RateLimiter()
        self.message_cache: dict[int, tuple[float, list[dict[str, Any]]]] = {}
        self.message_detail_cache: dict[tuple[int, str, str], tuple[float, dict[str, Any]]] = {}
        self.message_refs: dict[int, dict[str, str]] = {}
        self.delete_targets: dict[int, str] = {}
        self._subscription_cache: dict[int, float] = {}
        self._last_error_alert: dict[str, float] = {}
        self._nav_context: dict[int, str] = {}
        self._new_inflight: set[int] = set()
        self.owner_ids = self._parse_owner_ids()

    def _spawn(self, coro: Awaitable[Any]) -> asyncio.Task[Any]:
        task = asyncio.create_task(coro)
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)
        return task

    @staticmethod
    def _parse_owner_ids() -> set[int]:
        raw = os.environ.get("TELEGRAM_OWNER_IDS") or os.environ.get("TELEGRAM_ADMIN_IDS") or ""
        result: set[int] = set()
        for item in re.split(r"[,;\s]+", raw):
            try:
                if item:
                    result.add(int(item))
            except ValueError:
                continue
        return result

    def _lang(self, chat_id: int) -> str:
        try:
            return i18n.normalize_lang(self.store.settings(chat_id).get("lang"))
        except Exception:
            return "ar"

    def t(self, chat_id: int, key: str, **kwargs: Any) -> str:
        return i18n.t(self._lang(chat_id), key, **kwargs)

    @staticmethod
    def _plain_label(value: str) -> str:
        return re.sub(r"<[^>]+>", "", value).strip()

    def _crumb(self, chat_id: int, node_id: str) -> str:
        labels = [self._plain_label(self.t(chat_id, key)) for key in menu_tree.breadcrumb_keys(node_id)]
        return " › ".join(label for label in labels if label)

    def _nav_rows(self, chat_id: int, node_id: str) -> list[list[dict[str, Any]]]:
        parent = menu_tree.nav_parent(node_id)
        if not parent:
            return []
        row = [btn(self.t(chat_id, "menu.back"), menu_tree.callback_for_node(parent))]
        if menu_tree.depth(node_id) >= 2:
            row.append(btn(self.t(chat_id, "menu.home"), menu_tree.callback_for_node("home")))
        return [row]

    def _decorate(
        self,
        chat_id: int,
        text: str,
        reply_markup: dict[str, Any] | None,
        node_id: str | None,
    ) -> tuple[str, dict[str, Any] | None]:
        if not node_id or not isinstance(reply_markup, dict) or "inline_keyboard" not in reply_markup:
            return text, reply_markup
        crumb = self._crumb(chat_id, node_id)
        if crumb:
            text = f"{crumb}\n\n{text}"
        rows = [list(row) for row in reply_markup.get("inline_keyboard", []) if isinstance(row, list)]
        existing = {
            str(button.get("callback_data") or "")
            for row in rows
            for button in row
            if isinstance(button, dict)
        }
        for row in self._nav_rows(chat_id, node_id):
            if not any(str(button.get("callback_data") or "") in existing for button in row):
                rows.append(row)
        return text, inline(rows)

    async def _node_body(self, chat_id: int, node_id: str) -> str:
        body_keys = {
            "home": "menu.home.body",
            "mail": "menu.mail.body",
            "account": "menu.account.body",
            "services": "menu.services.body",
            "owner": "menu.owner.body",
            "owner:settings": "menu.owner.settings.body",
            "owner:security": "menu.owner.security.body",
            "owner:system": "menu.owner.system.body",
        }
        body_key = body_keys.get(node_id, "")
        body = self.t(chat_id, body_key) if body_key in i18n.STRINGS.get(self._lang(chat_id), {}) else ""
        if node_id == "home":
            body = f"{self.t(chat_id, 'welcome')}\n\n{body}".strip()
        if node_id == "owner":
            body = f"{await self._owner_stats_body(chat_id)}\n\n{body}".strip()
        return body

    async def show_node(
        self,
        chat_id: int,
        user_id: int,
        node_id: str,
        message_id: int | None = None,
        notice: str = "",
    ) -> None:
        node = menu_tree.node(node_id)
        if node is None:
            await self.show_home(chat_id, user_id, message_id)
            return
        if node.owner_only and not self._is_owner(user_id):
            await self._send_or_edit(chat_id, message_id, self.t(chat_id, "owner.only"), decorate=False)
            return
        self._nav_context[chat_id] = node_id
        rows: list[list[dict[str, Any]]] = []
        for row in node.rows:
            built = [
                btn(self.t(chat_id, entry.label), entry.target, style=entry.style)
                for entry in row
                if not entry.owner_only or self._is_owner(user_id)
            ]
            if built:
                rows.append(built)
        rows.extend(self._nav_rows(chat_id, node_id))
        body = await self._node_body(chat_id, node_id)
        text = self._crumb(chat_id, node_id)
        if body:
            text = f"{text}\n\n{body}" if text else body
        if notice:
            text = f"{text}\n\n{notice}" if text else notice
        await self._send_or_edit(chat_id, message_id, text, reply_markup=inline(rows), decorate=False)

    async def show_home(
        self,
        chat_id: int,
        user_id: int,
        message_id: int | None = None,
        notice: str = "",
    ) -> None:
        await self.show_node(chat_id, user_id, "home", message_id, notice=notice)

    async def _expired(self, chat_id: int, user_id: int, message_id: int | None) -> None:
        await self.show_home(chat_id, user_id, message_id, notice=self.t(chat_id, "menu.expired"))

    def _is_owner(self, user_id: int) -> bool:
        return int(user_id) in self.owner_ids

    async def _require_owner(self, chat_id: int, user_id: int) -> bool:
        if self._is_owner(user_id):
            return True
        await self._send(chat_id, self.t(chat_id, "owner.only"))
        return False

    def _global(self) -> dict[str, Any]:
        try:
            return self.store.global_settings()
        except Exception:
            LOG.exception("could not read owner settings")
            return {}

    def _enabled(self, key: str) -> bool:
        try:
            return bool(self.store.global_value(key))
        except Exception:
            LOG.exception("could not read owner setting %s", key)
            return True

    def _setting_int(self, key: str, default: int, low: int, high: int) -> int:
        try:
            return max(low, min(high, int(self.store.global_value(key))))
        except Exception:
            return default

    def _referral_points(self) -> int:
        return self._setting_int("referral_points", REFERRAL_POINTS, 1, 1000)

    def _slot_cost(self) -> int:
        return self._setting_int("slot_cost", SLOT_COST, 1, 100000)

    def _max_bonus_slots(self) -> int:
        return self._setting_int("max_bonus_slots", MAX_BONUS_SLOTS, 0, 100)

    def _base_max_accounts(self) -> int:
        try:
            return max(1, min(MAX_ACCOUNTS_CAP, int(self.store.global_value("max_accounts"))))
        except Exception:
            return MAX_ACCOUNTS

    def _max_accounts(self, user_id: int | None = None) -> int:
        limit = self._base_max_accounts()
        if user_id:
            try:
                limit += int(self.store.points(int(user_id)).get("bonus_slots", 0))
            except Exception:
                LOG.exception("could not read bonus slots user=%s", user_id)
        return max(1, min(MAX_TOTAL_ACCOUNTS, limit))

    def _feature_allowed(self, key: str, user_id: int) -> bool:
        return self._is_owner(user_id) or self._enabled(key)

    async def _deny_feature(self, chat_id: int, user_id: int, key: str) -> bool:
        if self._feature_allowed(key, user_id):
            return False
        await self._send(chat_id, self.t(chat_id, "feature.disabled"))
        return True

    def _audit(self, actor_id: int, action: str, target: str = "", detail: str = "") -> None:
        try:
            self.store.audit(actor_id, action, target, detail)
        except Exception:
            LOG.exception("could not write owner audit entry")
        LOG.info("owner audit actor=%s action=%s target=%s", actor_id, action, target)

    async def _connect(self) -> dict[str, Any]:
        for attempt in range(5):
            try:
                return await self.tg.call("getMe")
            except RuntimeError as exc:
                if attempt == 4:
                    raise
                delay = min(30, 2**attempt)
                LOG.warning("Telegram getMe failed; retrying in %ss: %s", delay, exc)
                await asyncio.sleep(delay)
        raise RuntimeError("Telegram connection failed")

    def _heartbeat(self) -> None:
        try:
            HEARTBEAT_FILE.write_text(str(int(time.time())), encoding="utf-8")
        except OSError:
            LOG.warning("could not write bot heartbeat")

    async def run(self) -> None:
        me = await self._connect()
        self.bot_username = str(me.get("username") or self.bot_username).lstrip("@")
        LOG.info("Telegram bot @%s connected", me.get("username"))
        try:
            await self.configure()
        except Exception:
            LOG.exception("bot configuration failed; polling will continue")
        try:
            await self.provider.start()
        except Exception:
            LOG.exception("provider health loop failed to start")
        await self.resume_watches()
        offset = self.offset_store.get()
        failures = 0
        while True:
            self._heartbeat()
            try:
                updates = await self.tg.call(
                    "getUpdates",
                    offset=offset,
                    timeout=30,
                    allowed_updates=["message", "callback_query"],
                )
                failures = 0
                for update in updates or []:
                    offset = max(offset, int(update.get("update_id", 0)) + 1)
                    try:
                        await asyncio.wait_for(self.dispatch(update), timeout=UPDATE_TIMEOUT)
                    except asyncio.TimeoutError:
                        LOG.warning("update %s timed out", update.get("update_id"))
                        await self._report_update_error(update)
                    except Exception:
                        LOG.exception("failed to handle update %s", update.get("update_id"))
                        await self._report_update_error(update)
                    try:
                        self.offset_store.set(offset)
                    except OSError as exc:
                        LOG.warning("could not persist update offset: %s", exc)
            except Exception as exc:
                failures += 1
                delay = min(60, 4 * (2 ** min(failures - 1, 4)))
                LOG.warning("polling failed (%s); retrying in %ss: %s", failures, delay, exc)
                self._heartbeat()
                await asyncio.sleep(delay)

    async def configure(self) -> None:
        commands = [
            {"command": "start", "description": "بدء البوت والقائمة"},
            {"command": "new", "description": "إنشاء صندوق بريد جديد"},
            {"command": "messages", "description": "عرض الرسائل"},
            {"command": "unread", "description": "عرض غير المقروء فقط"},
            {"command": "search", "description": "البحث داخل الرسائل"},
            {"command": "read", "description": "قراءة رسالة برقمها"},
            {"command": "attachments", "description": "مرفقات رسالة"},
            {"command": "readall", "description": "تعليم كل الرسائل كمقروءة"},
            {"command": "delete", "description": "حذف رسالة برقمها"},
            {"command": "clear", "description": "حذف كل رسائل الصندوق بعد تأكيد"},
            {"command": "accounts", "description": "إدارة الصناديق المحفوظة"},
            {"command": "switch", "description": "تبديل الصندوق النشط"},
            {"command": "remove", "description": "حذف صندوق محفوظ"},
            {"command": "domains", "description": "النطاقات المتاحة"},
            {"command": "watch", "description": "مراقبة وصول رسالة جديدة"},
            {"command": "cancel", "description": "إيقاف المراقبة"},
            {"command": "status", "description": "حالة الخدمات"},
            {"command": "backend", "description": "صحة الخدمة الخلفية"},
            {"command": "versions", "description": "الإصدارات المنشورة"},
            {"command": "site", "description": "رابط الموقع"},
            {"command": "apk", "description": "رابط تطبيق Android"},
            {"command": "apkfile", "description": "إرسال ملف APK عبر تلغرام"},
            {"command": "request", "description": "طلب تطبيق معدل أو خاص"},
            {"command": "profile", "description": "ملخص حسابي وصناديقي"},
            {"command": "settings", "description": "الإعدادات واللغة"},
            {"command": "favorites", "description": "الرسائل المفضلة"},
            {"command": "qr", "description": "رمز QR للعنوان"},
            {"command": "export", "description": "تصدير بياناتي ورسائلي كملف JSON"},
            {"command": "deleteaccount", "description": "حذف حسابي وبياناتي"},
            {"command": "owner", "description": "لوحة المالك"},
            {"command": "ownersettings", "description": "إعدادات المالك"},
            {"command": "safety", "description": "الأمان والتحكم"},
            {"command": "audit", "description": "سجل عمليات الإدارة"},
            {"command": "maintenance", "description": "تشغيل أو إيقاف الصيانة"},
            {"command": "registration", "description": "فتح أو إغلاق التسجيل"},
            {"command": "maxaccounts", "description": "حد الصناديق لكل مستخدم"},
            {"command": "invitesettings", "description": "إعدادات رابط الدعوة والنقاط"},
            {"command": "help", "description": "المساعدة"},
        ]
        english = [
            ("start", "Start the bot and menu"),
            ("new", "Create a new inbox"),
            ("messages", "Show messages"),
            ("unread", "Show unread messages"),
            ("search", "Search messages"),
            ("read", "Read a message"),
            ("attachments", "Message attachments"),
            ("readall", "Mark every message as read"),
            ("delete", "Delete a message"),
            ("clear", "Delete all inbox messages after confirmation"),
            ("accounts", "Manage saved inboxes"),
            ("switch", "Switch the active inbox"),
            ("remove", "Delete a saved inbox"),
            ("domains", "Available domains"),
            ("watch", "Watch for a new message"),
            ("cancel", "Stop watching"),
            ("status", "Service status"),
            ("backend", "Backend health"),
            ("versions", "Published versions"),
            ("site", "Website link"),
            ("apk", "Android app link"),
            ("apkfile", "Send the APK as a document"),
            ("request", "Request a modified or custom app"),
            ("profile", "My account summary"),
            ("settings", "Settings and language"),
            ("favorites", "Favorite messages"),
            ("qr", "Address QR code"),
            ("export", "Export my data as JSON"),
            ("deleteaccount", "Delete my account and data"),
            ("owner", "Owner panel"),
            ("ownersettings", "Owner settings"),
            ("safety", "Safety controls"),
            ("audit", "Owner audit log"),
            ("maintenance", "Turn maintenance on or off"),
            ("registration", "Open or close registration"),
            ("maxaccounts", "Inbox limit per user"),
            ("invitesettings", "Invite link and points settings"),
            ("help", "Help"),
        ]
        try:
            await self.tg.call("setMyCommands", commands=commands)
            await self.tg.call("setMyCommands", commands=commands, language_code="ar")
            await self.tg.call(
                "setMyCommands",
                commands=[{"command": name, "description": text} for name, text in english],
                language_code="en",
            )
        except RuntimeError as exc:
            LOG.warning("setMyCommands failed: %s", exc)
        await self.configure_menu_button()

    async def configure_menu_button(self) -> None:
        url = os.environ.get("TELEGRAM_WEBAPP_URL", "").strip()
        if not url:
            try:
                info = await self.platform.info()
                url = str((info.get("site") or {}).get("url") or "").strip()
            except Exception as exc:
                LOG.warning("could not resolve Telegram WebApp URL: %s", exc)
        if not url:
            url = DEFAULT_WEBAPP_URL
        if not url.startswith("https://") or len(url) > 512:
            LOG.warning("Telegram WebApp URL is missing or not HTTPS: %r", url)
            return
        self.webapp_url = url
        try:
            await self.tg.call(
                "setChatMenuButton",
                menu_button={"type": "web_app", "text": "OPEN", "web_app": {"url": url}},
            )
            LOG.info("Telegram OPEN menu button configured: %s", url)
        except RuntimeError as exc:
            LOG.warning("setChatMenuButton failed: %s", exc)
        try:
            chat_ids = self.registration.chat_ids()
        except Exception:
            LOG.exception("could not load chats for menu-button pinning")
            return
        for chat_id in chat_ids:
            await self.ensure_menu_button(chat_id)

    async def ensure_menu_button(self, chat_id: int) -> None:
        if not self.webapp_url or not chat_id or chat_id in self.menu_chats:
            return
        try:
            await self.tg.call(
                "setChatMenuButton",
                chat_id=chat_id,
                menu_button={"type": "web_app", "text": "OPEN", "web_app": {"url": self.webapp_url}},
            )
            self.menu_chats.add(chat_id)
        except RuntimeError as exc:
            LOG.warning("per-chat setChatMenuButton failed chat=%s: %s", chat_id, exc)

    async def dispatch(self, update: dict[str, Any]) -> None:
        message = update.get("message") or {}
        callback = update.get("callback_query") or {}
        user = message.get("from") or callback.get("from") or {}
        user_id = int(user.get("id") or 0)
        callback_message = callback.get("message") or {}
        source_chat = message.get("chat") or callback_message.get("chat") or {}
        chat_id = int(source_chat.get("id") or user_id)
        chat_type = str(source_chat.get("type") or "private")
        if not user_id:
            return
        if chat_type != "private":
            if message:
                await self._send(chat_id, self.t(chat_id, "private_only"))
            elif callback.get("id"):
                await self.tg.answer(str(callback["id"]), self.t(chat_id, "private_only"))
            return
        if chat_id and user_id != chat_id:
            return
        if chat_id:
            await self.ensure_menu_button(chat_id)
        if self.store.is_banned(user_id):
            await self._send(chat_id, self.t(chat_id, "banned"))
            return
        if not self._is_owner(user_id) and self._enabled("maintenance"):
            await self._send(chat_id, self.t(chat_id, "maintenance.active"), reply_markup=None)
            return
        try:
            registered = self.registration.is_registered(user_id)
        except Exception:
            LOG.exception("registration lookup failed user=%s", user_id)
            if chat_id:
                await self._send(chat_id, "⚠️ تعذر التحقق من حالة التسجيل. حاول لاحقاً.", reply_markup=REGISTRATION_KEYBOARD)
            return
        if not registered:
            self._capture_referral(message, chat_id)
            if not await self._subscription_ok(chat_id, user_id):
                return
            await self.on_unregistered(message, callback, user_id, chat_id)
            return
        if not await self._subscription_ok(chat_id, user_id):
            return
        if message:
            await self.on_message(message)
        elif callback:
            await self.on_callback(callback)

    @staticmethod
    def _update_chat_id(update: dict[str, Any]) -> int:
        message = update.get("message") or {}
        callback = update.get("callback_query") or {}
        callback_message = callback.get("message") or {}
        source = message.get("chat") or callback_message.get("chat") or {}
        user = message.get("from") or callback.get("from") or {}
        return int(source.get("id") or user.get("id") or 0)

    async def _report_update_error(self, update: dict[str, Any]) -> None:
        chat_id = self._update_chat_id(update)
        if not chat_id:
            return
        try:
            await self._send(chat_id, "⚠️ حدث خطأ غير متوقع أثناء تنفيذ الطلب. حاول مرة أخرى.")
        except Exception:
            LOG.exception("failed to report update error chat=%s", chat_id)
        user = (update.get("message") or {}).get("from") or (update.get("callback_query") or {}).get("from") or {}
        await self._report_error(chat_id, int(user.get("id") or 0), "update", "unhandled update")

    @staticmethod
    def _normalize_channel(value: str) -> str:
        raw = value.strip()
        if not raw:
            return ""
        if CHANNEL_INVITE_RE.fullmatch(raw):
            raise ValueError("روابط الدعوة الخاصة غير مدعومة. أضف البوت مشرفاً وأرسل معرف القناة أو رابطها العام.")
        link = CHANNEL_LINK_RE.fullmatch(raw)
        if link:
            return f"@{link.group(1)}"
        if raw.startswith("@"):
            return raw
        if re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{4,63}", raw):
            return f"@{raw}"
        return raw

    async def _validate_forced_channel(self, channel: str) -> tuple[str, str, str]:
        try:
            chat = await self.tg.call("getChat", chat_id=channel)
        except RuntimeError as exc:
            raise ValueError(
                "تعذر العثور على القناة. تأكد أن البوت عضو فيها وأن المعرف صحيح."
            ) from exc
        if not isinstance(chat, dict) or chat.get("type") != "channel":
            raise ValueError("المعرف المحدد ليس قناة. أرسل معرف قناة وليس مجموعة أو حساباً شخصياً.")
        try:
            me = await self.tg.call("getMe")
            member = await self.tg.call(
                "getChatMember", chat_id=channel, user_id=int(me.get("id") or 0)
            )
        except RuntimeError as exc:
            raise ValueError(
                "تعذر التحقق من صلاحيات البوت. أضف البوت مشرفاً في القناة ثم أعد المحاولة."
            ) from exc
        status = str((member or {}).get("status") or "")
        if status not in {"administrator", "creator"}:
            raise ValueError(
                "البوت ليس مشرفاً في القناة. أضفه مشرفاً (مع صلاحية دعوة المستخدمين) ثم أعد المحاولة."
            )
        username = str(chat.get("username") or "").strip()
        url = f"https://t.me/{username}" if username else str(chat.get("invite_link") or "").strip()
        if not url:
            try:
                invite = await self.tg.call(
                    "createChatInviteLink", chat_id=channel, name="TempMail Pro"
                )
            except RuntimeError as exc:
                raise ValueError(
                    "القناة خاصة ولا يمكن إنشاء رابط دعوة لها. امنح البوت صلاحية دعوة المستخدمين."
                ) from exc
            url = str((invite or {}).get("invite_link") or "").strip()
        if not url:
            raise ValueError("تعذر إنشاء رابط اشتراك للقناة. تحقق من إعدادات القناة وصلاحيات البوت.")
        title = str(chat.get("title") or channel).strip() or channel
        return channel, url, title

    def _forced_channels(self) -> list[dict[str, str]]:
        raw = self.store.kv_get("force_channels", "[]")
        items: list[dict[str, str]] = []
        try:
            data = json.loads(raw)
        except (TypeError, ValueError):
            data = []
        if isinstance(data, list):
            for entry in data:
                if isinstance(entry, str):
                    entry = {"id": entry}
                if not isinstance(entry, dict):
                    continue
                channel = str(entry.get("id") or "").strip()
                if not channel:
                    continue
                items.append(
                    {
                        "id": channel,
                        "url": str(entry.get("url") or "").strip(),
                        "title": str(entry.get("title") or channel).strip() or channel,
                    }
                )
        if not items:
            legacy = self.store.kv_get("force_channel", "").strip()
            if legacy:
                items.append(
                    {
                        "id": legacy,
                        "url": self.store.kv_get("force_channel_url", "").strip(),
                        "title": self.store.kv_get("force_channel_title", "").strip() or legacy,
                    }
                )
        result: list[dict[str, str]] = []
        seen: set[str] = set()
        for item in items:
            key = item["id"].casefold()
            if key in seen:
                continue
            seen.add(key)
            result.append(item)
        return result

    def _save_channels(self, channels: list[dict[str, str]]) -> None:
        cleaned: list[dict[str, str]] = []
        seen: set[str] = set()
        for item in channels:
            channel = str(item.get("id") or "").strip()
            if not channel or channel.casefold() in seen:
                continue
            seen.add(channel.casefold())
            cleaned.append(
                {
                    "id": channel,
                    "url": str(item.get("url") or "").strip(),
                    "title": str(item.get("title") or channel).strip() or channel,
                }
            )
        self.store.set_global_setting("force_channels", json.dumps(cleaned, ensure_ascii=False))
        if cleaned:
            primary = cleaned[0]
            self.store.set_global_setting("force_channel", primary["id"])
            self.store.set_global_setting("force_channel_url", primary["url"])
            self.store.set_global_setting("force_channel_title", primary["title"])
            self.store.set_global_setting("force_enabled", 1)
        else:
            self.store.set_global_setting("force_channel", "")
            self.store.set_global_setting("force_channel_url", "")
            self.store.set_global_setting("force_channel_title", "")
            self.store.set_global_setting("force_enabled", 0)
        self._subscription_cache.clear()

    async def _subscription_ok(self, chat_id: int, user_id: int) -> bool:
        if self._is_owner(user_id):
            return True
        if self.store.kv_get("force_enabled", "0") != "1":
            return True
        channels = self._forced_channels()
        if not channels:
            return True
        now = time.monotonic()
        cached = self._subscription_cache.get(user_id)
        if cached is not None and now - cached < 60:
            return True
        missing: list[dict[str, str]] = []
        for item in channels:
            channel = item["id"]
            try:
                member = await self.tg.call("getChatMember", chat_id=channel, user_id=user_id)
            except RuntimeError as exc:
                LOG.warning(
                    "forced subscription check failed channel=%s user=%s: %s",
                    channel,
                    user_id,
                    exc,
                )
                continue
            member = member if isinstance(member, dict) else {}
            status = str(member.get("status") or "")
            allowed = status in {"creator", "administrator", "member"} or bool(member.get("is_member"))
            if not allowed:
                missing.append(item)
        if not missing:
            if len(self._subscription_cache) >= MAX_RATE_KEYS:
                self._subscription_cache.clear()
            self._subscription_cache[user_id] = now
            return True
        lines = [
            "📢 <b>اشتراك إجباري</b>",
            "اشترك في القنوات التالية ثم أعد المحاولة:",
        ]
        rows: list[list[dict[str, Any]]] = []
        for item in missing:
            title = item.get("title") or item["id"]
            lines.append(f"• <b>{esc(title)}</b>")
            if item.get("url"):
                rows.append([btn(f"📢 {title[:40]}", url=item["url"], style="success")])
        await self._send(chat_id, "\n".join(lines), reply_markup=inline(rows))
        return False

    def _capture_referral(self, message: dict[str, Any], chat_id: int) -> None:
        text = str(message.get("text") or "").strip()
        if not text.startswith("/start"):
            return
        parts = text.split(maxsplit=1)
        if len(parts) < 2:
            return
        match = re.fullmatch(r"ref[_-](\d{1,20})", parts[1].strip().lower())
        if not match:
            return
        referrer = int(match.group(1))
        if referrer > 0 and referrer != chat_id:
            self.pending_refs[chat_id] = referrer
            try:
                self.store.set_pending_referral(chat_id, referrer)
            except Exception:
                LOG.exception("could not persist pending referral user=%s", chat_id)

    async def _credit_referral(self, chat_id: int, invited_id: int, inviter_id: int) -> None:
        self.pending_refs.pop(invited_id, None)
        try:
            self.store.clear_pending_referral(invited_id)
        except Exception:
            LOG.exception("could not clear pending referral user=%s", invited_id)
        if inviter_id == invited_id:
            return
        try:
            if not self.registration.is_registered(inviter_id) or self.store.is_banned(inviter_id):
                return
        except Exception:
            LOG.exception("referral eligibility check failed inviter=%s", inviter_id)
            return
        credited = self.store.credit_referral(invited_id, inviter_id, self._referral_points())
        if not credited:
            return
        inviter = self.registration.get(inviter_id) or {}
        target = int(inviter.get("chat_id") or 0)
        if not target:
            return
        try:
            await self._send(
                target,
                self.t(
                    target,
                    "invite.credited",
                    points=self._referral_points(),
                    balance=credited["balance"],
                ),
            )
        except Exception:
            LOG.exception("could not notify inviter=%s", inviter_id)

    async def on_unregistered(
        self,
        message: dict[str, Any],
        callback: dict[str, Any],
        user_id: int,
        chat_id: int,
    ) -> None:
        if not chat_id:
            return
        if message:
            self._capture_referral(message, chat_id)
        if not self._is_owner(user_id) and not self._enabled("registration_open"):
            if callback.get("id"):
                await self.tg.answer(str(callback["id"]))
            await self._send(chat_id, self.t(chat_id, "registration.closed"))
            return
        contact = message.get("contact")
        if isinstance(contact, dict):
            await self.register_contact(chat_id, user_id, contact)
            return
        text = (message.get("text") or "").strip()
        if callback.get("id"):
            await self.tg.answer(str(callback["id"]))
        register_words = {"📱 تسجيل رقم الهاتف", "📱 Register phone number", "register", "تسجيل"}
        payload = text.split(maxsplit=1)[-1].strip().lower() if text.startswith("/start") else ""
        if payload in {
            "request",
            "app",
            "appreq",
            "request_mod",
            "request-mod",
            "mod",
            "request_custom",
            "request-custom",
            "custom",
        }:
            self.pending[chat_id] = {"action": "after_register", "next": payload}
        if text.startswith("/start") or text.startswith("/register") or text in register_words:
            await self._send(chat_id, self.t(chat_id, "welcome.register"), reply_markup=REGISTRATION_KEYBOARD)
        else:
            await self._send(chat_id, self.t(chat_id, "locked"), reply_markup=REGISTRATION_KEYBOARD)

    async def register_contact(self, chat_id: int, user_id: int, contact: dict[str, Any]) -> None:
        if not self._is_owner(user_id) and not self._enabled("registration_open"):
            await self._send(chat_id, self.t(chat_id, "registration.closed"))
            return
        if not await self._rate_limited(chat_id, "register", 5, 600):
            return
        try:
            owner_id = int(contact.get("user_id") or 0)
        except (TypeError, ValueError):
            owner_id = 0
        if self.registration.get(user_id) is not None:
            await self._send(chat_id, self.t(chat_id, "already_registered"), reply_markup=None)
            return
        if owner_id != int(user_id):
            await self._send(
                chat_id,
                "⚠️ يجب مشاركة رقم هاتفك الشخصي من زر Telegram، وليس رقم شخص آخر.",
                reply_markup=REGISTRATION_KEYBOARD,
            )
            return
        try:
            record = self.registration.register(user_id, chat_id, contact.get("phone_number"))
        except RegistrationError as exc:
            await self._send(chat_id, f"⚠️ {esc(exc)}", reply_markup=REGISTRATION_KEYBOARD)
            return
        except Exception:
            LOG.exception("registration failed user=%s", user_id)
            await self._send(chat_id, "⚠️ تعذر إتمام التسجيل. حاول لاحقاً.", reply_markup=REGISTRATION_KEYBOARD)
            return
        await self._send(chat_id, self.t(chat_id, "registered"))
        referrer = self.pending_refs.pop(chat_id, None)
        if not referrer:
            try:
                referrer = self.store.pending_referral(user_id)
            except Exception:
                LOG.exception("could not read pending referral user=%s", user_id)
        if referrer:
            await self._credit_referral(chat_id, user_id, referrer)
        pending = self.pending.pop(chat_id, None) or {}
        if pending.get("action") == "after_register":
            await self.start_request_payload(chat_id, str(pending.get("next") or ""))
        else:
            await self.start(chat_id)
        LOG.info("registered user=%s phone=%s", user_id, mask_phone(str(record.get("phone") or "")))

    async def on_message(self, message: dict[str, Any]) -> None:
        text = (message.get("text") or "").strip()
        chat_id = int((message.get("chat") or {}).get("id") or 0)
        user = message.get("from") or {}
        user_id = int(user.get("id") or 0)
        if not chat_id:
            return
        contact = message.get("contact")
        if isinstance(contact, dict):
            await self.register_contact(chat_id, user_id, contact)
            return
        if not text:
            return
        pending = self.pending.get(chat_id)
        if pending and text.strip().lower() in {"/cancel", "cancel", "إلغاء", "الغاء"}:
            self.pending.pop(chat_id, None)
            await self._send(chat_id, "✅ تم الإلغاء.", reply_markup=None)
            return
        if pending:
            action = str(pending.get("action") or "")
            if action == "search":
                self.pending.pop(chat_id, None)
                await self.show_messages(chat_id, 0, query=text[:80])
                return
            if action == "label":
                self.pending.pop(chat_id, None)
                await self.sessions.update(chat_id, pending.get("address") or pending.get("index", ""), label=text[:40])
                await self.accounts(chat_id, pending.get("message_id"))
                return
            if action == "appreq":
                await self.app_request_input(chat_id, user, text)
                return
            if action == "broadcast":
                self.pending.pop(chat_id, None)
                await self.broadcast(chat_id, user_id, text)
                return
            if action == "broadcast_confirm":
                await self._send(chat_id, "📣 استخدم زر التأكيد أو الإلغاء أعلاه.")
                return
            if action == "ban":
                self.pending.pop(chat_id, None)
                await self.ban(chat_id, user_id, text)
                return
            if action == "channel":
                self.pending.pop(chat_id, None)
                await self.set_channel(chat_id, user_id, text)
                return
            if action == "invite_link":
                self.pending.pop(chat_id, None)
                await self.set_invite_link(chat_id, user_id, text)
                return
            if action == "unban":
                self.pending.pop(chat_id, None)
                await self.unban(chat_id, user_id, text)
                return
        if text.startswith("/"):
            command, _, rest = text.partition(" ")
            command = command.split("@", 1)[0].lstrip("/").lower()
            LOG.info("message chat=%s user=%s command=%s", chat_id, user_id, command)
            await self.command(chat_id, user, command, rest.strip())
            return
        labels = {
            "📥 صندوق جديد": "new",
            "📨 الرسائل": "messages",
            "📋 الحسابات": "accounts",
            "🌐 النطاقات": "domains",
            "🌐 الموقع": "site",
            "📱 التطبيق": "apk",
            "🩺 الحالة": "status",
            "👤 حسابي": "profile",
            "📝 طلب تطبيق": "request",
            "⏹ إيقاف": "cancel",
            "🔄 تحديث": "messages",
            "📥 New inbox": "new",
            "📨 Messages": "messages",
            "📋 Accounts": "accounts",
            "🌐 Domains": "domains",
            "🌐 Website": "site",
            "📱 App": "apk",
            "🩺 Status": "status",
            "👤 My account": "profile",
            "📝 Request app": "request",
            "⏹ Stop": "cancel",
            "🔄 Refresh": "messages",
            # Stale keyboards from older builds are replaced on the next tap.
            "🔐 الخصوصية": "menu",
            "📱 رقمي": "menu",
            "🔐 Privacy": "menu",
            "📱 My number": "menu",
        }
        command = labels.get(text)
        if command:
            if text in {"🔐 الخصوصية", "📱 رقمي", "🔐 Privacy", "📱 My number"}:
                await self._send(chat_id, "تم تحديث القائمة.", reply_markup=None)
                await self.start(chat_id)
                return
            await self.command(chat_id, user, command, "")
            return
        await self._send(chat_id, "استخدم الأزرار أو أرسل /help.", reply_markup=None)

    async def command(self, chat_id: int, user: dict[str, Any], command: str, rest: str) -> None:
        try:
            command_limit = int(self.store.global_value("command_limit"))
        except Exception:
            command_limit = COMMAND_LIMIT
        if not await self._rate_limited(chat_id, "commands", command_limit, 60):
            return
        user_id = int(user.get("id") or 0)
        self._nav_context[chat_id] = menu_tree.page_for_command(command) or "home"
        if command in {"start", "menu"}:
            if command == "start" and rest.strip():
                await self.start_request_payload(chat_id, rest.strip().lower())
            else:
                await self.start(chat_id)
        elif command == "help":
            await self.help(chat_id)
        elif command == "id":
            await self._send(chat_id, f"🆔 <b>بياناتك</b>\nChat ID: <code>{chat_id}</code>\nUser ID: <code>{user_id}</code>")
        elif command == "status":
            await self.status(chat_id)
        elif command == "site":
            await self.site(chat_id)
        elif command == "apk":
            await self.apk(chat_id)
        elif command == "apkfile":
            await self.apk_file(chat_id)
        elif command == "request":
            await self.start_app_request(chat_id)
        elif command == "backend":
            await self.backend(chat_id)
        elif command in {"new", "mail"}:
            await self.new_mailbox(chat_id, rest or None)
        elif command == "inbox":
            await self.inbox(chat_id)
        elif command == "messages":
            try:
                page = max(0, int(rest) - 1) if rest else 0
            except ValueError:
                page = 0
            await self.show_messages(chat_id, page)
        elif command == "unread":
            await self.show_messages(chat_id, 0, unread=True)
        elif command == "search":
            if rest:
                await self.show_messages(chat_id, 0, query=rest[:80])
            else:
                self.pending[chat_id] = {"action": "search"}
                await self._send(chat_id, "🔎 أرسل كلمة البحث الآن.")
        elif command == "read":
            await self.read(chat_id, rest)
        elif command == "attachments":
            await self.attachments(chat_id, rest)
        elif command == "readall":
            await self.read_all(chat_id)
        elif command == "delete":
            await self.delete(chat_id, rest)
        elif command == "clear":
            await self.clear(chat_id, rest)
        elif command == "deleteaccount":
            await self.delete_account(chat_id, user_id, rest)
        elif command == "profile":
            await self.profile(chat_id, user_id)
        elif command in {"invite", "points", "referral"}:
            await self.invite_view(chat_id, user_id)
        elif command == "settings":
            await self.settings(chat_id)
        elif command == "favorites":
            await self.favorites(chat_id)
        elif command == "qr":
            await self.qr(chat_id)
        elif command == "export":
            await self.export_data(chat_id, user_id)
        elif command == "accounts":
            await self.accounts(chat_id)
        elif command == "switch":
            await self.switch_account(chat_id, rest)
        elif command == "remove":
            await self.confirm_remove_account(chat_id, rest)
        elif command == "domains":
            await self.domains(chat_id)
        elif command == "watch":
            await self.watch(chat_id, rest)
        elif command == "cancel":
            await self.cancel(chat_id)
        elif command == "versions":
            await self.versions(chat_id)
        elif command == "owner":
            await self.owner_panel(chat_id, user_id)
        elif command in {"ownersettings", "config"}:
            await self.owner_settings(chat_id, user_id)
        elif command in {"invitesettings", "refsettings"}:
            if not await self._require_owner(chat_id, user_id):
                return
            await self.owner_settings(chat_id, user_id, section="invite")
        elif command == "safety":
            await self.owner_safety(chat_id, user_id)
        elif command == "audit":
            await self.owner_audit(chat_id, user_id)
        elif command == "maintenance":
            if not await self._require_owner(chat_id, user_id):
                return
            value = rest.strip().casefold()
            if value in {"on", "1", "true", "enable", "تشغيل", "مفعل"}:
                self.store.set_global_setting("maintenance", 1)
                self._audit(user_id, "maintenance", "on")
                await self._send(chat_id, "🚧 وضع الصيانة مفعّل. المالك فقط يستطيع استخدام البوت.")
            elif value in {"off", "0", "false", "disable", "إيقاف", "ايقاف"}:
                self.store.set_global_setting("maintenance", 0)
                self._audit(user_id, "maintenance", "off")
                await self._send(chat_id, "✅ وضع الصيانة متوقف.")
            else:
                state = "مفعّل" if self._enabled("maintenance") else "متوقف"
                await self._send(chat_id, f"🚧 وضع الصيانة: <b>{state}</b>\nأرسل <code>/maintenance on</code> أو <code>/maintenance off</code>.")
        elif command == "registration":
            if not await self._require_owner(chat_id, user_id):
                return
            value = rest.strip().casefold()
            if value in {"on", "1", "true", "open", "فتح", "مفتوح"}:
                self.store.set_global_setting("registration_open", 1)
                self._audit(user_id, "registration", "open")
                await self._send(chat_id, "📝 التسجيل مفتوح الآن.")
            elif value in {"off", "0", "false", "closed", "إغلاق", "اغلاق", "مغلق"}:
                self.store.set_global_setting("registration_open", 0)
                self._audit(user_id, "registration", "closed")
                await self._send(chat_id, "🔒 التسجيل مغلق الآن. المستخدمون الحاليون يبقون قادرين على استخدام البوت.")
            else:
                state = "مفتوح" if self._enabled("registration_open") else "مغلق"
                await self._send(chat_id, f"📝 التسجيل: <b>{state}</b>\nأرسل <code>/registration on</code> أو <code>/registration off</code>.")
        elif command == "maxaccounts":
            if not await self._require_owner(chat_id, user_id):
                return
            if not rest.strip():
                await self._send(chat_id, f"👥 حد الصناديق الحالي: <b>{self._max_accounts()}</b>\nأرسل <code>/maxaccounts 20</code> (1–100).")
                return
            try:
                value = int(rest.strip())
            except ValueError:
                await self._send(chat_id, "⚠️ أرسل رقمًا بين 1 و100.")
                return
            try:
                value = int(self.store.set_global_setting("max_accounts", value))
            except ValueError:
                await self._send(chat_id, "⚠️ أرسل رقمًا بين 1 و100.")
                return
            self._audit(user_id, "max_accounts", str(value))
            await self._send(chat_id, f"👥 حد الصناديق لكل مستخدم: <b>{value}</b>.")
        elif command == "broadcast":
            if not await self._require_owner(chat_id, user_id):
                return
            if not rest:
                self.pending[chat_id] = {"action": "broadcast"}
                await self._send(chat_id, "📣 أرسل نص الإذاعة الآن.")
            else:
                await self.broadcast(chat_id, user_id, rest)
        elif command == "ban":
            if not await self._require_owner(chat_id, user_id):
                return
            if rest:
                await self.ban(chat_id, user_id, rest)
            else:
                self.pending[chat_id] = {"action": "ban"}
                await self._send(chat_id, "🚫 أرسل ID المستخدم لحظره.")
        elif command == "unban":
            if await self._require_owner(chat_id, user_id):
                if rest:
                    await self.unban(chat_id, user_id, rest)
                else:
                    self.pending[chat_id] = {"action": "unban"}
                    await self._send(chat_id, "✅ أرسل ID المستخدم لفك الحظر.")
        elif command in {"setchannel", "addchannel"}:
            if not await self._require_owner(chat_id, user_id):
                return
            if command == "setchannel" and rest.strip().lower() in {"off", "none", "0", "-"}:
                await self.set_channel(chat_id, user_id, "")
            elif rest:
                await self.set_channel(chat_id, user_id, rest)
            else:
                self.pending[chat_id] = {"action": "channel"}
                await self._send(
                    chat_id,
                    "📢 أرسل @channel أو رابط https://t.me/channel أو -100...\n"
                    "تأكد أن البوت مشرف في القناة. لإيقاف الكل أرسل /setchannel off.",
                )
        elif command == "delchannel":
            if not await self._require_owner(chat_id, user_id):
                return
            if rest:
                await self.remove_channel(chat_id, user_id, rest)
            else:
                await self._send(chat_id, "🗑 أرسل <code>/delchannel @channel</code> لحذف قناة.")
        elif command == "channels":
            if await self._require_owner(chat_id, user_id):
                await self.owner_safety(chat_id, user_id)
        elif command == "providers":
            if await self._require_owner(chat_id, user_id):
                await self.owner_providers(chat_id, user_id)
        elif command == "backup":
            if await self._require_owner(chat_id, user_id):
                await self.backup(chat_id, user_id)
        elif command == "errors":
            if await self._require_owner(chat_id, user_id):
                await self.owner_errors(chat_id, user_id)
        else:
            await self._send(chat_id, "أمر غير معروف. أرسل /help.", reply_markup=None)

    async def start(self, chat_id: int, message_id: int | None = None) -> None:
        self._nav_context[chat_id] = "home"
        if message_id is None:
            await self._send(
                chat_id,
                self.t(chat_id, "menu.keyboard_removed"),
                reply_markup={"remove_keyboard": True},
            )
        await self.show_home(chat_id, chat_id, message_id)

    async def help(self, chat_id: int) -> None:
        text = (
            f"{self.t(chat_id, 'help.title')}\n\n"
            "<b>الصناديق</b>\n"
            "/new [name@domain] · /accounts · /switch · /remove · /domains\n\n"
            "<b>الرسائل</b>\n"
            "/messages [page] · /unread · /search query · /read id\n"
            "/attachments id · /readall · /delete id · /clear\n\n"
            "<b>المتابعة</b>\n"
            "/watch [seconds] · /cancel · /favorites · /qr · /settings\n\n"
            "<b>الحساب</b>\n"
            "/profile · /invite · /points · /export · /deleteaccount\n\n"
            "<b>الخدمة</b>\n"
            "/status · /backend · /versions · /site · /apk · /apkfile · /id\n\n"
            "<b>الطلبات</b>\n"
            "/request · طلب تطبيق معدّل أو خاص\n\n"
            "<b>المالك</b>\n"
            "/owner · /ownersettings · /safety · /audit · /maintenance · /registration · /maxaccounts\n"
            "/invitesettings · /refsettings\n"
            "/broadcast · /ban · /unban · /providers · /errors · /backup\n"
            "/setchannel · /addchannel · /delchannel · /channels\n\n"
            "كل الأوامر تعمل بالعربية، والبحث يشمل الموضوع والمرسل والرمز."
        )
        await self._send(
            chat_id,
            text,
            reply_markup=inline(
                [
                    [btn(self.t(chat_id, "menu.new"), "new", style="success")],
                    [btn(self.t(chat_id, "menu.messages"), "messages:0"), btn(self.t(chat_id, "menu.domains"), "domains")],
                    [btn(self.t(chat_id, "menu.settings"), "settings"), btn(self.t(chat_id, "menu.status"), "status")],
                ]
            ),
        )

    async def _link(self, chat_id: int, label: str, url: Any, message_id: int | None = None) -> None:
        value = str(url or "").strip()
        if not value:
            await self._send_or_edit(chat_id, message_id, "⚠️ الرابط غير متاح حاليًا.")
            return
        await self._send_or_edit(
            chat_id,
            message_id,
            f"{label}\n<code>{esc(value)}</code>",
            reply_markup=inline([[btn("🌐 فتح الرابط", url=value)]]),
        )

    async def _send(
        self,
        chat_id: int,
        text: str,
        *,
        reply_markup: dict[str, Any] | None = None,
    ) -> Any:
        return await self.tg.send(
            chat_id,
            i18n.translate_text(self._lang(chat_id), text),
            reply_markup=i18n.localize_markup(self._lang(chat_id), reply_markup),
        )

    async def _progress(self, chat_id: int, message_id: int | None, text: str = "") -> None:
        if not message_id:
            return
        try:
            await self.tg.edit(
                chat_id,
                message_id,
                text or self.t(chat_id, "common.loading"),
                reply_markup=inline([]),
            )
        except RuntimeError:
            pass

    async def _send_or_edit(
        self,
        chat_id: int,
        message_id: int | None,
        text: str,
        reply_markup: dict[str, Any] | None = None,
        *,
        decorate: bool = True,
    ) -> None:
        text = i18n.translate_text(self._lang(chat_id), text)
        reply_markup = i18n.localize_markup(self._lang(chat_id), reply_markup)
        if decorate:
            text, reply_markup = self._decorate(chat_id, text, reply_markup, self._nav_context.get(chat_id))
        if message_id:
            try:
                await self.tg.edit(chat_id, message_id, text, reply_markup=reply_markup)
                return
            except RuntimeError as exc:
                if "not modified" in str(exc).lower():
                    return
        await self._send(chat_id, text, reply_markup=reply_markup)

    async def status(self, chat_id: int, message_id: int | None = None) -> None:
        await self.tg.typing(chat_id)
        try:
            info = await self.platform.info()
            deployments = await self.platform.deployments()
            snapshot = self.provider.snapshot()
        except PlatformError as exc:
            await self._send_or_edit(chat_id, message_id, f"⚠️ تعذر قراءة الحالة: {esc(exc)}")
            return
        info = info if isinstance(info, dict) else {}
        deployments = deployments if isinstance(deployments, dict) else {}
        site = info.get("site") if isinstance(info.get("site"), dict) else {}
        android = info.get("android") if isinstance(info.get("android"), dict) else {}
        backend = info.get("backend") if isinstance(info.get("backend"), dict) else {}
        targets = deployments.get("targets") if isinstance(deployments.get("targets"), dict) else {}
        lines = [
            self.t(chat_id, "status.title"),
            f"الموقع: <code>{esc(site.get('url'))}</code>",
            f"إصدار الموقع: <code>{esc(site.get('activeVersion') or '—')}</code>",
            f"إصدار Android: <code>{esc(android.get('activeVersion') or '—')}</code>",
            f"الخلفية: <b>{esc(backend.get('status') or '—')}</b> / {esc(backend.get('health') or '—')}",
            f"المزوّدون الأصحاء: <b>{snapshot['healthy']}/{snapshot['total']}</b>",
        ]
        for target, label in (("web", "الموقع"), ("android", "Android"), ("backend", "الخلفية")):
            item = targets.get(target) if isinstance(targets.get(target), dict) else {}
            lines.append(f"{label}: {esc(item.get('status') or '—')} (#{esc(item.get('id') or '—')})")
        await self._send_or_edit(
            chat_id,
            message_id,
            "\n".join(lines),
            reply_markup=inline(
                [
                    [btn(self.t(chat_id, "menu.refresh"), "status"), btn(self.t(chat_id, "menu.domains"), "domains")],
                    [btn(self.t(chat_id, "menu.site"), "site"), btn(self.t(chat_id, "menu.accounts"), "accounts")],
                ]
            ),
        )

    async def site(self, chat_id: int, message_id: int | None = None) -> None:
        try:
            info = await self.platform.info()
        except PlatformError as exc:
            await self._send_or_edit(chat_id, message_id, f"⚠️ {esc(exc)}")
            return
        info = info if isinstance(info, dict) else {}
        url = info.get("site", {}).get("url") if isinstance(info.get("site"), dict) else None
        url = url or info.get("publicBaseUrl")
        await self._link(chat_id, "🌐 <b>الموقع</b>", url, message_id)

    async def apk(self, chat_id: int, message_id: int | None = None) -> None:
        try:
            info = await self.platform.info()
        except PlatformError as exc:
            await self._send_or_edit(chat_id, message_id, f"⚠️ {esc(exc)}")
            return
        info = info if isinstance(info, dict) else {}
        android = info.get("android") if isinstance(info.get("android"), dict) else {}
        url = str(android.get("url") or "").strip()
        version = str(android.get("activeVersion") or "—")
        if not url:
            await self._send_or_edit(chat_id, message_id, "⚠️ رابط التطبيق غير متاح حاليًا.")
            return
        await self._send_or_edit(
            chat_id,
            message_id,
            f"📱 <b>تطبيق Android</b>\nالإصدار: <code>{esc(version)}</code>\n<code>{esc(url)}</code>",
            reply_markup=inline(
                [
                    [btn("🌐 فتح الرابط", url=url)],
                    [btn("📥 إرسال ملف APK", "apkfile", style="success")],
                ]
            ),
        )

    async def apk_file(self, chat_id: int) -> None:
        if not await self._rate_limited(chat_id, "apkfile", 1, 30):
            return
        try:
            release = await self.platform.release()
        except PlatformError as exc:
            await self._send(chat_id, f"⚠️ تعذر قراءة إصدار التطبيق: {esc(exc)}")
            return
        release = release if isinstance(release, dict) else {}
        version = str(release.get("versionName") or "").strip()
        path = local_apk_path(version)
        if path is None:
            await self._send(chat_id, "⚠️ ملف APK لهذا الإصدار غير موجود على خادم البوت.")
            return
        size = path.stat().st_size
        if size > MAX_UPLOAD_BYTES:
            await self._send(chat_id, "⚠️ حجم الملف أكبر من حد تيليجرام؛ استخدم رابط التحميل.")
            return
        await self.tg.typing(chat_id, "upload_document")
        caption = f"📱 <b>TempMail Pro {esc(version)}</b>\nالحجم: {size / (1024 * 1024):.1f} MB"
        try:
            await self.tg.send_document(chat_id, path, caption)
        except RuntimeError as exc:
            await self._send(chat_id, f"⚠️ تعذر إرسال الملف: {esc(exc)}")

    async def start_request_payload(self, chat_id: int, payload: str) -> None:
        payload = payload.strip().lower()
        if payload in {"request", "app", "appreq"}:
            await self.start_app_request(chat_id)
        elif payload in {"request_mod", "request-mod", "mod"}:
            await self.begin_app_request(chat_id, "mod")
        elif payload in {"request_custom", "request-custom", "custom"}:
            await self.begin_app_request(chat_id, "custom")
        else:
            await self.start(chat_id)

    async def start_app_request(self, chat_id: int, message_id: int | None = None) -> None:
        if not await self._rate_limited(chat_id, "app_request", 5, 3600):
            return
        self.pending.pop(chat_id, None)
        rows = [
            [btn(self.t(chat_id, "request.mod"), "appreq:type:mod")],
            [btn(self.t(chat_id, "request.custom"), "appreq:type:custom", style="success")],
            [btn(self.t(chat_id, "request.cancel"), "appreq:cancel", style="danger")],
        ]
        await self._send_or_edit(
            chat_id,
            message_id,
            self.t(chat_id, "request.choose"),
            reply_markup=inline(rows),
        )

    async def begin_app_request(self, chat_id: int, kind: str, message_id: int | None = None) -> None:
        kind = "mod" if kind == "mod" else "custom"
        self.pending[chat_id] = {"action": "appreq", "kind": kind, "step": "name", "data": {}}
        await self._send_or_edit(
            chat_id,
            message_id,
            self.t(chat_id, "request.name"),
            reply_markup=inline([[btn(self.t(chat_id, "request.cancel"), "appreq:cancel", style="danger")]]),
        )

    async def app_request_input(self, chat_id: int, user: dict[str, Any], text: str) -> None:
        pending = self.pending.get(chat_id) or {}
        step = str(pending.get("step") or "")
        data = pending.setdefault("data", {})
        clean = text.strip()
        skipped = clean.casefold() in {"-", "skip", "تخطي", "لا", "none"}
        if step == "name":
            if len(clean) < 2:
                await self._send(chat_id, self.t(chat_id, "request.too_short"))
                return
            data["name"] = clean[:120]
            pending["step"] = "link"
            self.pending[chat_id] = pending
            await self._send(chat_id, self.t(chat_id, "request.link"))
            return
        if step == "link":
            data["link"] = "" if skipped else clean[:500]
            pending["step"] = "details"
            self.pending[chat_id] = pending
            await self._send(chat_id, self.t(chat_id, "request.details"))
            return
        if step == "details":
            if len(clean) < 5:
                await self._send(chat_id, self.t(chat_id, "request.too_short"))
                return
            data["details"] = clean[:1500]
            pending["step"] = "meta"
            self.pending[chat_id] = pending
            await self._send(chat_id, self.t(chat_id, "request.meta"))
            return
        if step == "meta":
            data["meta"] = "" if skipped else clean[:300]
            data["kind"] = str(pending.get("kind") or "custom")
            self.pending.pop(chat_id, None)
            await self.submit_app_request(chat_id, user, data)
            return
        self.pending.pop(chat_id, None)
        await self._send(chat_id, self.t(chat_id, "request.name"))

    async def submit_app_request(self, chat_id: int, user: dict[str, Any], data: dict[str, Any]) -> None:
        request_id = secrets.token_hex(3).upper()
        user_id = int(user.get("id") or 0)
        user_name = " ".join(
            part for part in (str(user.get("first_name") or ""), str(user.get("last_name") or "")) if part
        ).strip() or "مستخدم"
        username = str(user.get("username") or "").strip()
        username_text = f" (@{esc(username)})" if username else ""
        kind = "mod" if data.get("kind") == "mod" else "custom"
        kind_label = "تعديل تطبيق موجود" if kind == "mod" else "تطبيق خاص من الصفر"
        message = (
            "📝 <b>طلب تطبيق جديد</b>\n"
            f"🆔 <b>رقم الطلب:</b> <code>{request_id}</code>\n"
            f"👤 <b>المستخدم:</b> {esc(user_name)}{username_text}\n"
            f"🆔 <b>User ID:</b> <code>{user_id}</code>\n"
            f"🧩 <b>النوع:</b> {kind_label}\n\n"
            f"📱 <b>التطبيق/الفكرة:</b>\n{esc(data.get('name'))}\n\n"
            f"🔗 <b>الرابط/المصدر:</b>\n<code>{esc(data.get('link') or '—')}</code>\n\n"
            f"🛠 <b>المطلوب:</b>\n{esc(data.get('details'))}\n\n"
            f"💰 <b>الموعد/الميزانية:</b>\n{esc(data.get('meta') or '—')}\n\n"
            f"🕒 <b>الوقت:</b> {time.strftime('%Y-%m-%d %H:%M')}"
        )
        try:
            self.store.kv_set(
                f"appreq:{request_id}",
                json.dumps(
                    {
                        "request_id": request_id,
                        "user_id": user_id,
                        "username": username,
                        "kind": kind,
                        "name": data.get("name"),
                        "link": data.get("link"),
                        "details": data.get("details"),
                        "meta": data.get("meta"),
                    },
                    ensure_ascii=False,
                ),
            )
        except Exception:
            LOG.exception("failed to persist app request %s", request_id)
        owners = sorted(self.owner_ids)
        if not owners:
            LOG.warning("app request %s has no owner recipient", request_id)
            await self._send(chat_id, self.t(chat_id, "request.no_owner"))
            return
        delivered = 0
        for owner in owners:
            try:
                await self._send(owner, message)
                delivered += 1
            except Exception:
                LOG.exception("failed to send app request %s to owner %s", request_id, owner)
        if delivered:
            await self._send(
                chat_id,
                self.t(chat_id, "request.sent", request_id=request_id),
                reply_markup=None,
            )
        else:
            await self._send(chat_id, self.t(chat_id, "request.no_owner"), reply_markup=None)

    async def backend(self, chat_id: int) -> None:
        try:
            backend = await self.platform.backend()
        except PlatformError as exc:
            await self._send(chat_id, f"⚠️ {esc(exc)}")
            return
        backend = backend if isinstance(backend, dict) else {}
        await self._send(
            chat_id,
            "🩺 <b>الخدمة الخلفية</b>\n"
            f"الحالة: <b>{esc(backend.get('status'))}</b>\n"
            f"الصحة: {esc(backend.get('health'))}\n"
            f"الصورة: <code>{esc(backend.get('image'))}</code>\n"
            f"الرابط: <code>{esc(backend.get('publicUrl'))}</code>",
        )

    async def versions(self, chat_id: int) -> None:
        try:
            info = await self.platform.info()
        except PlatformError as exc:
            await self._send(chat_id, f"⚠️ {esc(exc)}")
            return
        info = info if isinstance(info, dict) else {}
        web = info.get("site") if isinstance(info.get("site"), dict) else {}
        android = info.get("android") if isinstance(info.get("android"), dict) else {}
        await self._send(
            chat_id,
            "📦 <b>الإصدارات</b>\n"
            f"الموقع النشط: <code>{esc(web.get('activeVersion') or '—')}</code>\n"
            f"إصدارات الموقع: <code>{esc(', '.join(map(str, web.get('versions') or [])) or '—')}</code>\n"
            f"Android النشط: <code>{esc(android.get('activeVersion') or '—')}</code>\n"
            f"إصدارات APK: <code>{esc(', '.join(map(str, android.get('versions') or [])) or '—')}</code>",
        )

    async def _rate_limited(self, chat_id: int, action: str, limit: int, window: float) -> bool:
        allowed, retry = self.limiter.allow(f"{action}:{chat_id}", limit, window)
        if not allowed:
            await self._send(chat_id, f"⏳ محاولات كثيرة. انتظر {retry} ثانية ثم أعد المحاولة.")
        return allowed

    async def _renew_session(self, chat_id: int, session: dict[str, Any]) -> dict[str, Any] | None:
        address = str(session.get("address") or "")
        password = str(session.get("password") or "")
        if not address or not password:
            return None
        try:
            token = await self.platform.login(address, password)
        except PlatformError:
            return None
        session["token"] = token
        try:
            await self.sessions.put(chat_id, session, max_accounts=self._max_accounts(chat_id))
        except ValueError:
            return None
        return session

    async def _mailbox_call(
        self,
        chat_id: int,
        session: dict[str, Any],
        call: Callable[[str], Awaitable[Any]],
    ) -> Any:
        try:
            return await call(str(session["token"]))
        except PlatformError as exc:
            if exc.status != 401:
                raise
            renewed = await self._renew_session(chat_id, session)
            if renewed is None:
                raise
            return await call(str(renewed["token"]))

    async def profile(self, chat_id: int, user_id: int, message_id: int | None = None) -> None:
        record = self.registration.get(user_id)
        accounts = await self.sessions.all(chat_id)
        points = self.store.points(user_id)
        active = next((item for item in accounts if item.get("active")), None)
        await self.tg.typing(chat_id)
        unread = "—"
        if active is not None:
            cached = self.message_cache.get(chat_id)
            if not cached or time.monotonic() - cached[0] >= MESSAGE_CACHE_TTL:
                await self._progress(chat_id, message_id)
            try:
                items = await self._fetch_messages(chat_id, active)
                unread = str(sum(1 for item in items if isinstance(item, dict) and not item.get("seen")))
            except (PlatformError, RuntimeError):
                unread = "تعذر الجلب"
        lines = [
            "👤 <b>ملف حسابي</b>" if self._lang(chat_id) == "ar" else "👤 <b>My account</b>",
            f"Telegram ID: <code>{user_id}</code>",
            f"الهاتف: <code>{esc(mask_phone(str((record or {}).get('phone') or '—')))}</code>",
            f"تاريخ التسجيل: <code>{esc((record or {}).get('registered_at') or '—')}</code>",
            f"حالة الحساب: <b>{esc((record or {}).get('status') or '—')}</b>",
            f"الصناديق المحفوظة: <b>{len(accounts)}</b> / {self._max_accounts(user_id)}",
            f"نقاط الدعوات: <b>{points['balance']}</b> · "
            f"صناديق إضافية: <b>+{points['bonus_slots']}</b>",
        ]
        if active is not None:
            lines += [
                f"الصندوق النشط: <code>{esc(active.get('address'))}</code>",
                f"غير المقروء: <b>{esc(unread)}</b>",
            ]
        else:
            lines.append("لا يوجد صندوق نشط بعد.")
        rows = [
            [btn(self.t(chat_id, "menu.new"), "new", style="success"), btn(self.t(chat_id, "menu.messages"), "messages:0")],
            [btn(self.t(chat_id, "menu.settings"), "settings"), btn(self.t(chat_id, "menu.favorites"), "favs")],
            [btn(self.t(chat_id, "menu.qr"), "qr"), btn("📤 تصدير بياناتي", "export")],
        ]
        if self._is_owner(user_id):
            rows.append([btn(self.t(chat_id, "menu.owner"), "owner", style="success")])
        rows.insert(0, [btn(self.t(chat_id, "menu.invite"), "invite", style="success")])
        await self._send_or_edit(chat_id, message_id, "\n".join(lines), reply_markup=inline(rows))

    def _invite_base(self) -> str:
        try:
            base = str(self.store.global_value("invite_link_base") or "").strip()
        except Exception:
            base = ""
        if base and re.match(r"^https?://", base, re.I):
            return base
        username = (self.bot_username or "to6support13BOT").lstrip("@")
        return f"https://t.me/{username}?start=ref_"

    def _invite_link(self, user_id: int) -> str:
        base = self._invite_base()
        if base.endswith(("ref_", "ref=")):
            return f"{base}{int(user_id)}"
        separator = "&" if "?" in base else "?"
        return f"{base}{separator}start=ref_{int(user_id)}"

    @staticmethod
    def _share_invite_link(link: str) -> str:
        text = "جرّب TempMail Pro واحصل على بريد مؤقت عربي سريع، وافتح صناديق إضافية عبر نقاط الدعوات."
        return (
            "https://t.me/share/url?url="
            + urllib.parse.quote(link, safe="")
            + "&text="
            + urllib.parse.quote(text, safe="")
        )

    async def invite_view(
        self,
        chat_id: int,
        user_id: int,
        message_id: int | None = None,
        notice: str = "",
    ) -> None:
        points = self.store.points(user_id)
        count = self.store.referral_count(user_id)
        link = self._invite_link(user_id)
        balance = int(points["balance"])
        bonus = int(points["bonus_slots"])
        base = self._base_max_accounts()
        limit = self._max_accounts(user_id)
        text = self.t(chat_id, "invite.title") + "\n\n" + self.t(
            chat_id,
            "invite.body",
            balance=balance,
            count=count,
            bonus=bonus,
            max_bonus=self._max_bonus_slots(),
            base=base,
            limit=limit,
            reward=self._referral_points(),
            cost=self._slot_cost(),
            link=link,
        )
        if notice:
            text += f"\n\n{notice}"
        rows = [
            [
                btn(self.t(chat_id, "invite.copy"), copy_text=link, style="success"),
                btn(self.t(chat_id, "invite.share"), url=self._share_invite_link(link), style="success"),
            ]
        ]
        if bonus >= self._max_bonus_slots():
            rows.append([btn(self.t(chat_id, "invite.max"), "ref:info")])
        elif balance >= self._slot_cost():
            rows.append(
                [btn(self.t(chat_id, "invite.redeem", cost=self._slot_cost()), "ref:redeem", style="success")]
            )
        else:
            rows.append(
                [btn(self.t(chat_id, "invite.need", need=self._slot_cost() - balance), "ref:info")]
            )
        rows.append(
            [
                btn(self.t(chat_id, "menu.profile"), "profile"),
                btn(self.t(chat_id, "menu.home"), "menu"),
            ]
        )
        await self._send_or_edit(chat_id, message_id, text, reply_markup=inline(rows))

    async def redeem_slots(self, chat_id: int, user_id: int, message_id: int | None = None) -> None:
        if not await self._rate_limited(chat_id, "redeem", 3, 60):
            return
        current = self.store.points(user_id)
        if int(current["bonus_slots"]) >= self._max_bonus_slots():
            await self.invite_view(
                chat_id,
                user_id,
                message_id,
                notice=self.t(chat_id, "invite.maxed", max_bonus=self._max_bonus_slots()),
            )
            return
        if int(current["balance"]) < self._slot_cost():
            await self.invite_view(
                chat_id,
                user_id,
                message_id,
                notice=self.t(
                    chat_id,
                    "invite.insufficient",
                    need=self._slot_cost() - int(current["balance"]),
                ),
            )
            return
        result = self.store.redeem_slot(user_id, self._slot_cost(), self._max_bonus_slots())
        if result is None:
            await self.invite_view(
                chat_id,
                user_id,
                message_id,
                notice=self.t(chat_id, "invite.insufficient", need=self._slot_cost()),
            )
            return
        await self.invite_view(
            chat_id,
            user_id,
            message_id,
            notice=self.t(
                chat_id,
                "invite.redeemed",
                cost=self._slot_cost(),
                bonus=result["bonus_slots"],
            ),
        )

    async def export_data(self, chat_id: int, user_id: int) -> None:
        if await self._deny_feature(chat_id, user_id, "allow_exports"):
            return
        if not await self._rate_limited(chat_id, "export", 2, 600):
            return
        session = await self.sessions.get(chat_id)
        if session is None:
            await self._send(chat_id, "ℹ️ لا يوجد صندوق نشط لتصديره. أنشئ صندوقاً أولاً عبر /new.", reply_markup=None)
            return
        try:
            items = await self._mailbox_call(chat_id, session, self.platform.messages)
        except (PlatformError, RuntimeError) as exc:
            await self._send(chat_id, f"⚠️ تعذر جلب الرسائل للتصدير: {esc(exc)}")
            return
        record = self.registration.get(user_id) or {}
        accounts = await self.sessions.all(chat_id)
        exported = {
            "exportedAt": utc_now(),
            "account": {
                "telegramUserId": user_id,
                "phone": record.get("phone"),
                "registeredAt": record.get("registered_at"),
                "status": record.get("status"),
            },
            "mailbox": {"address": session.get("address"), "createdAt": session.get("createdAt")},
            "accounts": [{"address": item.get("address"), "active": bool(item.get("active")), "label": item.get("label")} for item in accounts],
            "messageCount": len(items),
            "truncated": len(items) > 200,
            "messages": [
                {
                    "id": item.get("id"),
                    "subject": item.get("subject"),
                    "from": item.get("from"),
                    "seen": item.get("seen"),
                    "createdAt": item.get("createdAt"),
                    "intro": item.get("intro"),
                }
                for item in items[:200]
                if isinstance(item, dict)
            ],
        }
        safe_address = re.sub(r"[^A-Za-z0-9._-]", "_", str(session.get("address") or "mailbox"))
        handle = tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".json", prefix="tempmail-export-", delete=False)
        try:
            with handle:
                json.dump(exported, handle, ensure_ascii=False, indent=2)
            path = Path(handle.name)
            await self.tg.send_document(chat_id, path, caption=self.t(chat_id, "export.data_caption", address=esc(safe_address)), mime="application/json")
        finally:
            try:
                Path(handle.name).unlink(missing_ok=True)
            except OSError:
                pass

    async def delete_account(self, chat_id: int, user_id: int, rest: str = "", via_callback: int | None = None) -> None:
        if await self._deny_feature(chat_id, user_id, "allow_delete_account"):
            return
        if rest.strip().lower() != "confirm":
            await self._send_or_edit(
                chat_id,
                via_callback,
                "🗑 <b>حذف الحساب والبيانات</b>\n\n"
                "سيتم حذف تسجيل رقم الهاتف وجميع الصناديق المحفوظة نهائياً.\n"
                "أرسل <code>/deleteaccount confirm</code> للتأكيد.",
                reply_markup=inline(
                    [
                        [btn("🗑 نعم، احذف حسابي", "reg:delete:confirm", style="danger")],
                        [btn("⬅️ إلغاء", "menu")],
                    ]
                ),
            )
            return
        await self._delete_account_data(chat_id, user_id)

    async def _delete_account_data(self, chat_id: int, user_id: int) -> None:
        if await self._deny_feature(chat_id, user_id, "allow_delete_account"):
            return
        for item in await self.sessions.all(chat_id):
            token = str(item.get("token") or "")
            address = str(item.get("address") or "")
            if token and address:
                try:
                    await self.platform.delete_mailbox(token, address)
                except Exception:
                    LOG.warning("provider mailbox cleanup failed for %s", address)
        self.registration.delete(user_id)
        await self.sessions.delete(chat_id)
        self.filters.pop(chat_id, None)
        self.pending.pop(chat_id, None)
        self.message_cache.pop(chat_id, None)
        self.message_refs.pop(chat_id, None)
        self.delete_targets.pop(chat_id, None)
        self._subscription_cache.pop(user_id, None)
        watcher = self.watchers.pop(chat_id, None)
        if watcher:
            watcher.cancel()
        try:
            self.store.delete_user(chat_id, user_id)
        except Exception:
            LOG.exception("could not delete local bot data chat=%s", chat_id)
        await self._send(
            chat_id,
            "✅ <b>تم حذف حسابك وبياناتك بنجاح.</b>\n\n"
            "لم يعد رقم هاتفك أو صناديقك محفوظة في البوت. يمكنك التسجيل من جديد عند الحاجة.",
            reply_markup=REGISTRATION_KEYBOARD,
        )

    async def new_mailbox(
        self,
        chat_id: int,
        rest: str | None,
        domain: str | None = None,
        message_id: int | None = None,
    ) -> None:
        if chat_id in self._new_inflight:
            await self._send_or_edit(chat_id, message_id, "⏳ يتم إنشاء صندوق بالفعل، انتظر لحظة.")
            return
        self._new_inflight.add(chat_id)
        try:
            await self._new_mailbox_impl(chat_id, rest, domain, message_id)
        finally:
            self._new_inflight.discard(chat_id)

    async def mailbox_view(
        self,
        chat_id: int,
        message_id: int | None = None,
        notice: str = "",
    ) -> None:
        session = await self.sessions.get(chat_id)
        if not session:
            await self._send_or_edit(
                chat_id,
                message_id,
                self.t(chat_id, "common.no_mailbox"),
                reply_markup=inline([[btn(self.t(chat_id, "menu.new"), "new", style="success")]]),
            )
            return
        address = str(session.get("address") or "")
        lines = [
            self.t(chat_id, "menu.mailbox"),
            f"<code>{esc(address)}</code>",
            self.t(chat_id, "new.hint"),
        ]
        if notice:
            lines += ["", notice]
        rows = [
            [
                btn(self.t(chat_id, "menu.copy_address"), copy_text=address, style="success"),
                btn(self.t(chat_id, "menu.refresh_mailbox"), "mbox:refresh"),
            ],
            [
                btn(self.t(chat_id, "menu.messages"), "messages:0"),
                btn(self.t(chat_id, "menu.delete_mailbox"), "mbox:delete", style="danger"),
            ],
        ]
        await self._send_or_edit(chat_id, message_id, "\n".join(lines), reply_markup=inline(rows))

    async def _new_mailbox_impl(
        self,
        chat_id: int,
        rest: str | None,
        domain: str | None = None,
        message_id: int | None = None,
    ) -> None:
        if await self._deny_feature(chat_id, chat_id, "allow_new_mailboxes"):
            return
        if not await self._rate_limited(chat_id, "new", 5, 600):
            return
        local: str | None = None
        requested_domain: str | None = domain
        if rest:
            try:
                local, requested_domain = split_address(rest)
            except ValueError as exc:
                await self._send(chat_id, f"⚠️ {esc(exc)}")
                return
        accounts = await self.sessions.all(chat_id)
        limit = self._max_accounts(chat_id)
        if len(accounts) >= limit:
            existing = {item["address"] for item in accounts}
            candidate = f"{local}@{requested_domain}".lower() if local and requested_domain else ""
            if candidate not in existing:
                await self._send(chat_id, f"⚠️ وصلت إلى الحد الأقصى ({limit}) من الصناديق. احذف صندوقًا من /accounts أولًا.")
                return
        await self._progress(chat_id, message_id)
        await self.tg.typing(chat_id)
        preferred = str(self.store.settings(chat_id).get("preferred_domain") or "")
        try:
            mailbox = await self.provider.create_mailbox(local, requested_domain, preferred)
        except Exception as exc:
            await self._send_or_edit(chat_id, message_id, f"⚠️ تعذر إنشاء الصندوق: {esc(exc)}")
            return
        try:
            await self.sessions.put(chat_id, mailbox, max_accounts=limit)
        except ValueError as exc:
            await self._send(chat_id, f"⚠️ {esc(exc)}")
            return
        self.filters.pop(chat_id, None)
        self.message_cache.pop(chat_id, None)
        self.message_refs.pop(chat_id, None)
        await self.mailbox_view(chat_id, message_id, notice=self.t(chat_id, "new.title"))

    async def inbox(self, chat_id: int) -> None:
        session = await self.sessions.get(chat_id)
        if not session:
            await self._send(chat_id, self.t(chat_id, "common.no_mailbox"), reply_markup=inline([[btn(self.t(chat_id, "menu.new"), "new", style="success")]]))
            return
        await self._send(
            chat_id,
            "📬 <b>صندوقك الحالي</b>\n"
            f"<code>{esc(session.get('address'))}</code>\n"
            f"الصناديق المحفوظة: <b>{esc(session.get('accountCount') or 1)}</b>",
            reply_markup=inline(
                [
                    [btn(self.t(chat_id, "menu.messages"), "messages:0")],
                    [btn(self.t(chat_id, "menu.accounts"), "accounts"), btn("🔄 صندوق جديد", "new", style="success")],
                ]
            ),
        )

    async def accounts(self, chat_id: int, message_id: int | None = None, page: int = 0) -> None:
        self.delete_targets.pop(chat_id, None)
        accounts = await self.sessions.all(chat_id)
        if not accounts:
            await self._send_or_edit(
                chat_id,
                message_id,
                f"{self.t(chat_id, 'accounts.title')}\n{self.t(chat_id, 'accounts.empty')}",
                reply_markup=inline([[btn(self.t(chat_id, "menu.new"), "new", style="success")]]),
            )
            return
        accounts = sorted(accounts, key=lambda item: (not item.get("pinned"), item["createdAt"], item["address"]))
        active = next((item for item in accounts if item.get("active")), None)
        page_size = 3
        total_pages = max(1, (len(accounts) + page_size - 1) // page_size)
        page = max(0, min(page, total_pages - 1))
        start = page * page_size
        page_items = accounts[start : start + page_size]
        lines = [
            self.t(chat_id, "accounts.title"),
            f"{self.t(chat_id, 'accounts.active')}: <code>{esc(active.get('address') if active else '—')}</code>",
            self.t(chat_id, "messages.page", page=page + 1, pages=total_pages),
            "",
        ]
        rows: list[list[dict[str, Any]]] = []
        for offset, item in enumerate(page_items, start + 1):
            mark = "✅" if item.get("active") else ("📌" if item.get("pinned") else "▫️")
            label = item.get("label") or item["address"]
            lines.append(f"{mark} <code>{esc(item['address'])}</code>" + (f" — {esc(item.get('label'))}" if item.get("label") else ""))
            rows.append(
                [
                    btn(f"{mark} {label[:24]}", f"acct:{offset}", style="success" if item.get("active") else "primary"),
                    btn(self.t(chat_id, "menu.manage_account"), f"acctmenu:{offset}"),
                ]
            )
        if total_pages > 1:
            rows.append(
                [
                    btn("⬅️ السابق", f"acctpage:{max(0, page - 1)}"),
                    btn("التالي ➡️", f"acctpage:{min(total_pages - 1, page + 1)}"),
                ]
            )
        rows.append(
            [
                btn(self.t(chat_id, "menu.new"), "new", style="success"),
                btn(self.t(chat_id, "menu.messages"), "messages:0"),
            ]
        )
        await self._send_or_edit(chat_id, message_id, "\n".join(lines), reply_markup=inline(rows))

    async def account_menu(self, chat_id: int, query: str, message_id: int | None = None) -> None:
        accounts = await self.sessions.all(chat_id)
        resolved = Sessions.resolve(accounts, query)
        if resolved is None:
            await self._send_or_edit(chat_id, message_id, "⚠️ الصندوق غير موجود.")
            return
        index = next((pos for pos, item in enumerate(accounts, 1) if item["address"] == resolved["address"]), 0)
        if not index:
            await self._send_or_edit(chat_id, message_id, "⚠️ الصندوق غير موجود.")
            return
        mark = "✅" if resolved.get("active") else ("📌" if resolved.get("pinned") else "▫️")
        lines = [
            "⚙️ <b>إدارة الصندوق</b>",
            f"<code>{esc(resolved['address'])}</code>",
            f"الحالة: {mark}" + (f" — {esc(resolved.get('label'))}" if resolved.get("label") else ""),
        ]
        rows = [
            [
                btn(self.t(chat_id, "menu.account_label"), f"acctlabel:{index}"),
                btn(
                    self.t(chat_id, "menu.account_unpin") if resolved.get("pinned") else self.t(chat_id, "menu.account_pin"),
                    f"acctpin:{index}",
                ),
            ],
            [
                btn("✅ تفعيل", f"acct:{index}", style="success"),
                btn(self.t(chat_id, "menu.account_delete"), f"acctdel:{index}", style="danger"),
            ],
            [btn(self.t(chat_id, "menu.accounts"), "accounts")],
        ]
        await self._send_or_edit(chat_id, message_id, "\n".join(lines), reply_markup=inline(rows))

    async def switch_account(self, chat_id: int, query: str, message_id: int | None = None) -> None:
        if not query:
            await self.accounts(chat_id, message_id)
            return
        selected = await self.sessions.activate(chat_id, query)
        if selected is None:
            await self._send_or_edit(chat_id, message_id, "⚠️ لم أجد هذا الصندوق. استخدم رقمه في /accounts أو العنوان الكامل.")
            return
        self.filters.pop(chat_id, None)
        self.message_cache.pop(chat_id, None)
        self.message_refs.pop(chat_id, None)
        await self.mailbox_view(chat_id, message_id, notice=f"✅ تم تبديل الصندوق النشط: <code>{esc(selected['address'])}</code>")

    async def rename_account(self, chat_id: int, index: str, message_id: int | None = None) -> None:
        accounts = await self.sessions.all(chat_id)
        resolved = Sessions.resolve(accounts, index)
        if resolved is None:
            await self._send_or_edit(chat_id, message_id, "⚠️ الصندوق غير موجود.")
            return
        self.pending[chat_id] = {"action": "label", "address": resolved["address"], "message_id": message_id}
        await self._send_or_edit(chat_id, message_id, "🏷 أرسل اسماً قصيراً لهذا الصندوق (حتى 40 حرفاً).")

    async def pin_account(self, chat_id: int, index: str, message_id: int | None = None) -> None:
        accounts = await self.sessions.all(chat_id)
        resolved = Sessions.resolve(accounts, index)
        if resolved is None:
            await self._send_or_edit(chat_id, message_id, "⚠️ الصندوق غير موجود.")
            return
        await self.sessions.update(chat_id, resolved["address"], pinned=not resolved.get("pinned"))
        await self.accounts(chat_id, message_id)

    async def confirm_remove_account(self, chat_id: int, query: str, message_id: int | None = None) -> None:
        accounts = await self.sessions.all(chat_id)
        if not accounts:
            await self._send(chat_id, "لا توجد صناديق محفوظة.")
            return
        if not query:
            session = await self.sessions.get(chat_id)
            query = str(session.get("address")) if session else ""
        resolved = Sessions.resolve(accounts, query)
        if resolved is None:
            await self._send(chat_id, "⚠️ لم أجد هذا الصندوق. استخدم /accounts.")
            return
        ordered = sorted(accounts, key=lambda item: (not item.get("pinned"), item.get("createdAt", 0), item["address"]))
        index = ordered.index(resolved) + 1
        self.delete_targets[chat_id] = resolved["address"]
        await self._send_or_edit(
            chat_id,
            message_id,
            "⚠️ <b>تأكيد الحذف</b>\n"
            f"سيتم حذف الصندوق <code>{esc(resolved['address'])}</code> من البوت ومن المزود إن أمكن.\n"
            "لا يمكن التراجع.",
            reply_markup=inline(
                [
                    [btn("🗑 نعم، احذف", f"acctdelok:{index}", style="danger")],
                    [btn("↩️ إلغاء", "accounts")],
                ]
            ),
        )

    async def _delete_account(self, chat_id: int, index: str, message_id: int | None = None) -> None:
        accounts = await self.sessions.all(chat_id)
        target = self.delete_targets.pop(chat_id, "")
        resolved = Sessions.resolve(accounts, target or index)
        if resolved is None:
            await self._send_or_edit(chat_id, message_id, "⚠️ الصندوق غير موجود.")
            return
        note = ""
        try:
            await self.platform.delete_mailbox(resolved["token"], resolved["address"])
        except Exception as exc:
            note = f"\n⚠️ تعذر حذفه من المزود: {esc(exc)}"
        await self.sessions.remove(chat_id, resolved["address"])
        self.filters.pop(chat_id, None)
        self.message_cache.pop(chat_id, None)
        self.message_refs.pop(chat_id, None)
        watch = self.store.watch(chat_id)
        if watch and watch.get("address") == resolved["address"]:
            await self.cancel_watch(chat_id, notify=False)
        current = await self.sessions.get(chat_id)
        suffix = f"\nالصندوق النشط الآن: <code>{esc(current['address'])}</code>" if current else "\nلا توجد صناديق متبقية."
        await self._send_or_edit(
            chat_id,
            message_id,
            f"🗑 <b>تم حذف الصندوق</b>\n<code>{esc(resolved['address'])}</code>{note}{suffix}",
            reply_markup=inline([[btn(self.t(chat_id, "menu.accounts"), "accounts")]]),
        )


    @staticmethod
    def _sender(value: Any) -> tuple[str, str]:
        return smart_sender(value)

    async def show_messages(
        self,
        chat_id: int,
        page: int = 0,
        *,
        query: str = "",
        unread: bool = False,
        message_id: int | None = None,
    ) -> None:
        query = query.strip()[:80]
        self.filters[chat_id] = {"query": query, "unread": unread}
        await self.messages(chat_id, page, message_id)

    def _message_ref(self, chat_id: int, message_id: Any) -> str:
        value = str(message_id or "")
        if not value:
            return ""
        if len(value) <= 40:
            return value
        refs = self.message_refs.setdefault(chat_id, {})
        for token, stored in refs.items():
            if stored == value:
                return token
        token = secrets.token_hex(4)
        while token in refs:
            token = secrets.token_hex(4)
        refs[token] = value
        if len(refs) > 400:
            for key in list(refs)[:100]:
                refs.pop(key, None)
        return token

    def _message_id(self, chat_id: int, token: str) -> str:
        value = str(token or "")
        return self.message_refs.get(chat_id, {}).get(value, value)

    async def _fetch_messages(self, chat_id: int, session: dict[str, Any]) -> list[dict[str, Any]]:
        cached = self.message_cache.get(chat_id)
        if cached and time.monotonic() - cached[0] < MESSAGE_CACHE_TTL:
            return cached[1]
        items = await self._mailbox_call(chat_id, session, self.platform.messages)
        self.message_cache[chat_id] = (time.monotonic(), items)
        return items

    async def _fetch_message_detail(
        self,
        chat_id: int,
        session: dict[str, Any],
        message_id: str,
        *,
        refresh: bool = False,
    ) -> dict[str, Any]:
        key = (chat_id, str(session.get("address") or ""), message_id)
        cached = self.message_detail_cache.get(key)
        if not refresh and cached and time.monotonic() - cached[0] < MESSAGE_DETAIL_CACHE_TTL:
            return cached[1]
        message = await self._mailbox_call(
            chat_id, session, lambda token: self.platform.message(token, message_id)
        )
        message = message if isinstance(message, dict) else {}
        self.message_detail_cache[key] = (time.monotonic(), message)
        return message

    def _mark_cached_seen(self, chat_id: int, message_id: str) -> None:
        cached = self.message_cache.get(chat_id)
        if not cached:
            return
        for item in cached[1]:
            if isinstance(item, dict) and str(item.get("id") or "") == message_id:
                item["seen"] = True

    async def _mark_seen_bg(
        self, chat_id: int, session: dict[str, Any], message_id: str
    ) -> None:
        try:
            await self._mailbox_call(
                chat_id, session, lambda token: self.platform.mark_seen(token, message_id)
            )
        except (PlatformError, RuntimeError) as exc:
            LOG.warning("mark_seen failed chat=%s message=%s: %s", chat_id, message_id, exc)

    async def messages(self, chat_id: int, page: int = 0, message_id: int | None = None) -> None:
        session = await self.sessions.get(chat_id)
        if not session:
            await self._send_or_edit(
                chat_id,
                message_id,
                self.t(chat_id, "common.no_mailbox"),
                reply_markup=inline([[btn(self.t(chat_id, "menu.new"), "new", style="success")]]),
            )
            return
        cached = self.message_cache.get(chat_id)
        if not cached or time.monotonic() - cached[0] >= MESSAGE_CACHE_TTL:
            await self._progress(chat_id, message_id)
        await self.tg.typing(chat_id)
        try:
            items = await self._fetch_messages(chat_id, session)
        except PlatformError as exc:
            if exc.status == 401:
                await self.sessions.remove(chat_id, session["address"])
                self.message_cache.pop(chat_id, None)
                self.message_refs.pop(chat_id, None)
                self.filters.pop(chat_id, None)
                await self._send_or_edit(
                    chat_id,
                    message_id,
                    "انتهت جلسة الصندوق. أنشئ صندوقًا جديدًا أو اختر حسابًا آخر.",
                    reply_markup=inline(
                        [
                            [btn(self.t(chat_id, "menu.new"), "new", style="success")],
                            [btn(self.t(chat_id, "menu.accounts"), "accounts")],
                        ]
                    ),
                )
            else:
                await self._send_or_edit(chat_id, message_id, f"⚠️ تعذر جلب الرسائل: {esc(exc)}")
            return

        items = [item for item in items if isinstance(item, dict) and item.get("id")]
        filter_state = self.filters.get(chat_id) or {}
        query = str(filter_state.get("query") or "").strip()
        unread_only = bool(filter_state.get("unread"))
        needle = query.casefold()

        def matches(item: dict[str, Any]) -> bool:
            if unread_only and item.get("seen"):
                return False
            if not needle:
                return True
            address, name = self._sender(item.get("from"))
            haystack = " ".join(
                str(value or "")
                for value in (
                    item.get("subject"),
                    item.get("intro"),
                    address,
                    name,
                    detect_code(item.get("subject"), item.get("intro")),
                )
            ).casefold()
            return needle in haystack

        visible = [item for item in items if matches(item)]
        total_pages = max(1, (len(visible) + INBOX_PAGE_SIZE - 1) // INBOX_PAGE_SIZE)
        page = max(0, min(page, total_pages - 1))
        start = page * INBOX_PAGE_SIZE
        page_items = visible[start : start + INBOX_PAGE_SIZE]
        unread = sum(1 for item in items if not item.get("seen"))
        title = self.t(chat_id, "messages.title")
        if query:
            title = self.t(chat_id, "messages.search", query=esc(query))
        elif unread_only:
            title = self.t(chat_id, "messages.unread")
        header = [
            title,
            f"<code>{esc(session['address'])}</code>",
            self.t(chat_id, "messages.total", total=len(items), visible=len(visible), unread=unread),
        ]
        if not items:
            await self._send_or_edit(
                chat_id,
                message_id,
                "\n".join(header) + f"\n\n{self.t(chat_id, 'messages.empty')}",
                reply_markup=inline(
                    [
                        [btn(self.t(chat_id, "menu.refresh"), "messages:0")],
                        [btn(self.t(chat_id, "menu.watch"), "watch", style="success")],
                        [btn(self.t(chat_id, "menu.new"), "new", style="success"), btn(self.t(chat_id, "menu.accounts"), "accounts")],
                    ]
                ),
            )
            return
        if not visible:
            empty = self.t(chat_id, "messages.no_unread") if unread_only else self.t(chat_id, "messages.no_results")
            await self._send_or_edit(
                chat_id,
                message_id,
                "\n".join(header) + f"\n\n{empty}",
                reply_markup=inline(
                    [
                        [btn(self.t(chat_id, "menu.refresh"), "messages:0")],
                        [btn("📨 كل الرسائل", "messages_all")],
                        [btn(self.t(chat_id, "menu.accounts"), "accounts")],
                    ]
                ),
            )
            return

        lines = header + ["", self.t(chat_id, "messages.page", page=page + 1, pages=total_pages), ""]
        rows: list[list[dict[str, Any]]] = []
        for item in page_items:
            subject = str(item.get("subject") or "(بدون موضوع)")
            address, name = self._sender(item.get("from"))
            icon = "⚪" if item.get("seen") else "🔵"
            code = detect_code(subject, item.get("intro"))
            lines.append(f"{icon} <b>{esc(subject)}</b>")
            if address or name:
                lines.append(f"   {esc(name or address)} <code>{esc(address)}</code>")
            if code:
                lines.append(f"   🔑 <code>{esc(code)}</code>")
            rows.append([btn(f"{icon} {subject[:32]}", f"read:{self._message_ref(chat_id, item.get('id'))}")])
        if total_pages > 1:
            rows.append(
                [
                    btn("⬅️ السابق", f"messages:{max(0, page - 1)}"),
                    btn("التالي ➡️", f"messages:{min(total_pages - 1, page + 1)}"),
                ]
            )
        rows.append([btn(self.t(chat_id, "menu.inbox_options"), "mbox:options", style="success")])
        await self._send_or_edit(chat_id, message_id, "\n".join(lines), reply_markup=inline(rows))

    async def mailbox_options(self, chat_id: int, message_id: int | None = None) -> None:
        rows = [
            [
                btn("📨 كل الرسائل", "messages_all"),
                btn(self.t(chat_id, "menu.refresh"), "messages:0"),
            ],
            [
                btn(self.t(chat_id, "menu.watch"), "watch", style="success"),
                btn(self.t(chat_id, "menu.accounts"), "accounts"),
            ],
            [btn("✅ تعليم الكل مقروء", "readall", style="success")],
        ]
        await self._send_or_edit(
            chat_id,
            message_id,
            self.t(chat_id, "menu.inbox_options"),
            reply_markup=inline(rows),
        )

    async def read_all(self, chat_id: int, via_callback: int | None = None) -> None:
        if not await self._rate_limited(chat_id, "readall", 1, 45):
            return
        session = await self.sessions.get(chat_id)
        if not session:
            await self._send_or_edit(chat_id, via_callback, "لا يوجد صندوق بعد. أرسل /new.")
            return
        await self.tg.typing(chat_id)
        try:
            items = await self._mailbox_call(chat_id, session, self.platform.messages)
        except PlatformError as exc:
            await self._send_or_edit(chat_id, via_callback, f"⚠️ تعذر جلب الرسائل: {esc(exc)}")
            return
        unread = [item for item in items if isinstance(item, dict) and not item.get("seen") and item.get("id")]
        if not unread:
            await self._send_or_edit(
                chat_id,
                via_callback,
                "✅ لا توجد رسائل غير مقروءة.",
                reply_markup=inline([[btn(self.t(chat_id, "menu.messages"), "messages:0")]]),
            )
            return
        batch = unread[:100]
        updated = 0
        failed = 0
        for item in batch:
            try:
                await self._mailbox_call(chat_id, session, lambda token: self.platform.mark_seen(token, str(item["id"])))
                updated += 1
            except PlatformError:
                failed += 1
        self.message_cache.pop(chat_id, None)
        lines = [f"✅ <b>تم تعليم {updated} رسالة كمقروءة</b>"]
        if failed:
            lines.append(f"⚠️ تعذر تحديث {failed} رسالة.")
        if len(unread) > len(batch):
            lines.append(f"بقي {len(unread) - len(batch)} رسالة؛ أعد المحاولة لاحقاً.")
        await self._send_or_edit(
            chat_id,
            via_callback,
            "\n".join(lines),
            reply_markup=inline(
                [
                    [btn(self.t(chat_id, "menu.messages"), "messages:0")],
                    [btn("🔵 غير المقروء", "unread")],
                ]
            ),
        )

    async def read(self, chat_id: int, message_id: str, via_callback: int | None = None, page: int = 0) -> None:
        message_id = (message_id or "").strip()
        if not message_id:
            await self._send(chat_id, "أرسل: <code>/read MESSAGE_ID</code>")
            return
        session = await self.sessions.get(chat_id)
        if not session:
            await self._send(chat_id, "لا يوجد صندوق بعد. أرسل /new.")
            return
        key = (chat_id, str(session.get("address") or ""), message_id)
        cached = self.message_detail_cache.get(key)
        if not cached or time.monotonic() - cached[0] >= MESSAGE_DETAIL_CACHE_TTL:
            await self._progress(chat_id, via_callback)
        await self.tg.typing(chat_id)
        try:
            message = await self._fetch_message_detail(chat_id, session, message_id)
        except PlatformError as exc:
            await self._send_or_edit(chat_id, via_callback, f"⚠️ تعذر قراءة الرسالة: {esc(exc)}")
            return
        if not message.get("seen"):
            message["seen"] = True
            self._mark_cached_seen(chat_id, message_id)
            self._spawn(self._mark_seen_bg(chat_id, session, message_id))
        sender_address, sender_name = self._sender(message.get("from"))
        body = message_text(message)
        code = detect_code(body, message.get("subject"), message.get("intro"))
        attachments = message.get("attachments") or []
        links = unique_links(body, message.get("html"))
        pages = split_pages(body or self.t(chat_id, "read.no_body"))
        page = max(0, min(page, len(pages) - 1))
        lines = [
            f"📖 <b>{esc(message.get('subject') or '(بدون موضوع)')}</b>",
            self.t(chat_id, "read.from", name=esc(sender_name or ""), address=esc(sender_address)),
        ]
        if code:
            lines.append(self.t(chat_id, "read.code", code=esc(code)))
        if isinstance(attachments, list) and attachments:
            lines.append(self.t(chat_id, "read.attachments", count=len(attachments)))
        if links:
            lines.append(f"\n{self.t(chat_id, 'read.links')}")
            for link in links[:5]:
                suspicious, reason = suspicious_url(link)
                try:
                    parsed = urllib.parse.urlsplit(link)
                    host = parsed.hostname or link
                except ValueError:
                    host = link
                lines.append(f"{'⚠️' if suspicious else '🔗'} <code>{esc(host)}</code>" + (f" — {esc(reason)}" if suspicious else ""))
        lines += ["", esc(clip(pages[page], 2800))]
        if len(pages) > 1:
            lines.append(f"\nالصفحة <b>{page + 1}/{len(pages)}</b>")
        message_ref = self._message_ref(chat_id, message_id)
        rows: list[list[dict[str, Any]]] = []
        if code:
            rows.append([btn(self.t(chat_id, "menu.copy") + " " + code, copy_text=code, style="success")])
        if len(pages) > 1:
            rows.append(
                [
                    btn("⬅️ السابق", f"read:{message_ref}:{max(0, page - 1)}"),
                    btn("التالي ➡️", f"read:{message_ref}:{min(len(pages) - 1, page + 1)}"),
                ]
            )
        link_buttons: list[dict[str, Any]] = []
        link_limit = 1 if attachments else 2
        for link in links[:link_limit]:
            suspicious, _ = suspicious_url(link)
            try:
                host = urllib.parse.urlsplit(link).hostname or link
            except ValueError:
                host = link
            link_buttons.append(btn(f"{'⚠️' if suspicious else '🔗'} {host}"[:60], url=link, style="danger" if suspicious else "primary"))
        rows.extend(link_buttons[index : index + 2] for index in range(0, len(link_buttons), 2))
        if isinstance(attachments, list) and attachments:
            rows.append([btn(f"📎 عرض المرفقات ({len(attachments)})", f"attlist:{message_ref}", style="success")])
        favorite = self.store.favorite(chat_id, message_id)
        rows.append(
            [
                btn(self.t(chat_id, "read.favorite") if favorite else self.t(chat_id, "read.not_favorite"), f"fav:{message_ref}", style="success"),
                btn(self.t(chat_id, "menu.export"), f"exportmsg:{message_ref}"),
            ]
        )
        rows.append([btn(self.t(chat_id, "menu.delete"), f"delete:{message_ref}", style="danger")])
        await self._send_or_edit(chat_id, via_callback, "\n".join(lines), reply_markup=inline(rows))

    async def attachments(
        self,
        chat_id: int,
        message_id: str,
        via_callback: int | None = None,
        page: int = 0,
    ) -> None:
        message_id = (message_id or "").strip()
        if not message_id:
            await self._send(chat_id, "أرسل: <code>/attachments MESSAGE_ID</code>")
            return
        session = await self.sessions.get(chat_id)
        if not session:
            await self._send(chat_id, "لا يوجد صندوق بعد. أرسل /new.")
            return
        favorite = next(
            (item for item in self.store.favorites(chat_id, 100) if str(item.get("message_id")) == message_id),
            None,
        )
        if favorite and str(favorite.get("address") or "") != str(session.get("address") or ""):
            switched = await self.sessions.activate(chat_id, str(favorite.get("address") or ""))
            if switched is not None:
                session = switched
                self.message_cache.pop(chat_id, None)
                self.message_refs.pop(chat_id, None)
        try:
            message = await self._fetch_message_detail(chat_id, session, message_id)
        except PlatformError as exc:
            await self._send_or_edit(chat_id, via_callback, f"⚠️ {esc(exc)}")
            return
        message_ref = self._message_ref(chat_id, message_id)
        items = message.get("attachments")
        items = items if isinstance(items, list) else []
        if not items:
            await self._send_or_edit(
                chat_id,
                via_callback,
                "📎 لا توجد مرفقات في هذه الرسالة.",
                reply_markup=inline([[btn("⬅️ الرسالة", f"read:{message_ref}")]]),
            )
            return
        page_size = 6
        total_pages = max(1, (len(items) + page_size - 1) // page_size)
        page = max(0, min(page, total_pages - 1))
        start = page * page_size
        buttons: list[dict[str, Any]] = []
        for index, item in enumerate(items[start : start + page_size], start):
            if not isinstance(item, dict):
                continue
            filename = Path(str(item.get("filename") or "attachment")).name
            if filename in {"", ".", ".."}:
                filename = "attachment"
            size = item.get("size")
            label = f"📎 {filename[:30]}"
            if isinstance(size, int) and size > 0:
                label += f" ({size / 1024:.0f} KB)"
            buttons.append(btn(label, f"att:{message_ref}:{index}", style="success"))
        rows = [buttons[index : index + 2] for index in range(0, len(buttons), 2)]
        if total_pages > 1:
            rows.append(
                [
                    btn("⬅️ السابق", f"attpage:{message_ref}:{max(0, page - 1)}"),
                    btn("التالي ➡️", f"attpage:{message_ref}:{min(total_pages - 1, page + 1)}"),
                ]
            )
        rows.append([btn("⬅️ الرسالة", f"read:{message_ref}")])
        await self._send_or_edit(
            chat_id,
            via_callback,
            f"📎 <b>مرفقات الرسالة</b>\nالعدد: <b>{len(items)}</b> · "
            + self.t(chat_id, "messages.page", page=page + 1, pages=total_pages),
            reply_markup=inline(rows),
        )

    async def clear(self, chat_id: int, rest: str = "", via_callback: int | None = None) -> None:
        if rest.strip().lower() != "confirm":
            await self._send_or_edit(
                chat_id,
                via_callback,
                "🗑 <b>حذف كل رسائل الصندوق</b>\nلا يمكن التراجع. الصندوق نفسه يبقى محفوظًا.\n\nأرسل <code>/clear confirm</code> للتأكيد.",
                reply_markup=inline(
                    [
                        [btn("🗑 نعم، احذف الكل", "clear:confirm", style="danger")],
                        [btn("⬅️ إلغاء", "messages:0")],
                    ]
                ),
            )
            return
        if not await self._rate_limited(chat_id, "clear", 1, 120):
            return
        session = await self.sessions.get(chat_id)
        if not session:
            await self._send_or_edit(chat_id, via_callback, "لا يوجد صندوق بعد. أرسل /new.")
            return
        await self.tg.typing(chat_id)
        try:
            items = await self._mailbox_call(chat_id, session, self.platform.messages)
        except PlatformError as exc:
            await self._send_or_edit(chat_id, via_callback, f"⚠️ تعذر جلب الرسائل: {esc(exc)}")
            return
        batch = [item for item in items if isinstance(item, dict) and item.get("id")][:100]
        deleted = 0
        failed = 0
        for item in batch:
            try:
                await self._mailbox_call(chat_id, session, lambda token: self.platform.delete_message(token, str(item["id"])))
                deleted += 1
            except PlatformError:
                failed += 1
        self.message_cache.pop(chat_id, None)
        self.message_refs.pop(chat_id, None)
        lines = [f"🗑 <b>تم حذف {deleted} رسالة</b>"]
        if failed:
            lines.append(f"⚠️ تعذر حذف {failed} رسالة.")
        if len(items) > len(batch):
            lines.append(f"بقي {len(items) - len(batch)} رسالة؛ أعد التنفيذ لاحقاً.")
        await self._send_or_edit(
            chat_id,
            via_callback,
            "\n".join(lines),
            reply_markup=inline(
                [
                    [btn(self.t(chat_id, "menu.messages"), "messages:0")],
                    [btn(self.t(chat_id, "menu.accounts"), "accounts")],
                ]
            ),
        )

    async def watch(self, chat_id: int, rest: str = "", message_id: int | None = None) -> None:
        if await self._deny_feature(chat_id, chat_id, "allow_watch"):
            return
        session = await self.sessions.get(chat_id)
        if not session:
            await self._send_or_edit(chat_id, message_id, "لا يوجد صندوق للمراقبة. أنشئ صندوقًا أولًا.")
            return
        if not await self._rate_limited(chat_id, "watch", 1, 5):
            return
        settings = self.store.settings(chat_id)
        interval = int(settings.get("watch_interval") or 15)
        if interval == 15:
            try:
                interval = int(self.store.global_value("default_watch_interval"))
            except Exception:
                pass
        if rest.strip():
            try:
                interval = max(5, min(3600, int(rest.strip())))
                self.store.set_setting(chat_id, "watch_interval", interval)
            except ValueError:
                pass
        try:
            items = await self._mailbox_call(chat_id, session, self.platform.messages)
        except PlatformError as exc:
            await self._send_or_edit(chat_id, message_id, f"⚠️ تعذر بدء المراقبة: {esc(exc)}")
            return
        baseline = [str(item.get("id")) for item in items if item.get("id")]
        self.store.watch_set(chat_id, session["address"], enabled=True, interval=interval, last_ids=baseline)
        previous = self.watchers.pop(chat_id, None)
        if previous:
            previous.cancel()
        task = asyncio.create_task(self._watch_loop(chat_id, session["address"], interval))
        self.tasks.add(task)
        self.watchers[chat_id] = task
        task.add_done_callback(self.tasks.discard)
        await self._send_or_edit(
            chat_id,
            message_id,
            self.t(chat_id, "watch.enabled", address=esc(session["address"]), seconds=interval),
            reply_markup=inline(
                [
                    [btn(self.t(chat_id, "menu.watch_off"), "watchoff", style="danger")],
                    [btn(self.t(chat_id, "menu.messages"), "messages:0")],
                ]
            ),
        )

    async def _watch_loop(self, chat_id: int, address: str, interval: int) -> None:
        failures = 0
        try:
            while True:
                watch = self.store.watch(chat_id)
                if not watch or not watch.get("enabled") or watch.get("address") != address:
                    return
                await asyncio.sleep(max(5, min(3600, int(watch.get("interval") or interval))))
                if not self._enabled("allow_watch"):
                    return
                session = await self.sessions.get(chat_id)
                if not session or session.get("address") != address:
                    return
                try:
                    items = await self._mailbox_call(chat_id, session, self.platform.messages)
                    failures = 0
                except PlatformError as exc:
                    failures += 1
                    if exc.status == 401:
                        self.store.watch_set(chat_id, address, enabled=False, interval=interval)
                        return
                    await asyncio.sleep(min(300, 10 * failures))
                    continue
                known = set(watch.get("last_ids") or [])
                fresh = [
                    item
                    for item in items
                    if isinstance(item, dict) and item.get("id") and str(item.get("id")) not in known
                ]
                current_ids = [str(item.get("id")) for item in items if isinstance(item, dict) and item.get("id")]
                if fresh:
                    self.store.watch_ids(chat_id, current_ids + [str(item.get("id")) for item in fresh])
                    if int(self.store.settings(chat_id).get("notifications") or 0):
                        for item in fresh[:3]:
                            try:
                                await self._notify_new(chat_id, session, item)
                            except Exception:
                                LOG.exception("watch notification failed chat=%s", chat_id)
                else:
                    self.store.watch_ids(chat_id, current_ids)
        except asyncio.CancelledError:
            raise
        except Exception:
            LOG.exception("watch loop failed chat=%s", chat_id)
            await self._report_error(chat_id, 0, "watch", "watch loop failed")
        finally:
            if self.watchers.get(chat_id) is asyncio.current_task():
                self.watchers.pop(chat_id, None)

    async def _notify_new(self, chat_id: int, session: dict[str, Any], item: dict[str, Any]) -> None:
        message_id = str(item.get("id") or "")
        detail: dict[str, Any] = {}
        try:
            detail = await self._mailbox_call(chat_id, session, lambda token: self.platform.message(token, message_id))
        except PlatformError:
            detail = item
        detail = detail if isinstance(detail, dict) else item
        subject = str(detail.get("subject") or item.get("subject") or "(بدون موضوع)")
        sender_address, sender_name = self._sender(detail.get("from") or item.get("from"))
        body = message_text(detail)
        code = detect_code(body, subject, detail.get("intro") or item.get("intro"))
        lines = [
            self.t(chat_id, "watch.new"),
            f"<b>{esc(subject)}</b>",
            self.t(chat_id, "read.from", name=esc(sender_name or ""), address=esc(sender_address)),
        ]
        if code:
            lines.append(self.t(chat_id, "read.code", code=esc(code)))
        rows = [[btn(self.t(chat_id, "menu.messages"), f"read:{self._message_ref(chat_id, message_id)}", style="success")]]
        if code:
            rows.insert(0, [btn(self.t(chat_id, "menu.copy") + " " + code, copy_text=code, style="success")])
        await self._send(chat_id, "\n".join(lines), reply_markup=inline(rows))

    async def cancel_watch(self, chat_id: int, notify: bool = True) -> None:
        task = self.watchers.pop(chat_id, None)
        watch = self.store.watch(chat_id)
        if watch:
            self.store.watch_set(chat_id, watch["address"], enabled=False, interval=watch.get("interval", 15), last_ids=watch.get("last_ids") or [])
        if task:
            task.cancel()
        if notify:
            await self._send(chat_id, self.t(chat_id, "watch.disabled"), reply_markup=None)

    async def cancel(self, chat_id: int) -> None:
        self.pending.pop(chat_id, None)
        if self.store.watch(chat_id) or self.watchers.get(chat_id):
            await self.cancel_watch(chat_id)
        else:
            await self._send(chat_id, self.t(chat_id, "watch.none"), reply_markup=None)

    async def resume_watches(self) -> None:
        if not self._enabled("allow_watch"):
            LOG.info("persistent watches are disabled by the owner")
            return
        for watch in self.store.watch_all():
            chat_id = int(watch["chat_id"])
            if chat_id in self.watchers:
                continue
            task = asyncio.create_task(self._watch_loop(chat_id, str(watch["address"]), int(watch.get("interval") or 15)))
            self.tasks.add(task)
            task.add_done_callback(self.tasks.discard)
            self.watchers[chat_id] = task
            task.add_done_callback(self.tasks.discard)
        if self.watchers:
            LOG.info("resumed %s persistent watches", len(self.watchers))

    async def domains(self, chat_id: int, message_id: int | None = None, page: int = 0) -> None:
        try:
            names = self.provider.domain_names()
            if not names:
                await self._progress(chat_id, message_id)
                names = await self.platform.domains()
        except Exception as exc:
            await self._send_or_edit(chat_id, message_id, f"⚠️ تعذر جلب النطاقات: {esc(exc)}")
            return
        if not names:
            await self._send_or_edit(chat_id, message_id, "⚠️ لا يوجد نطاق متاح حاليًا.")
            return
        page_size = 5
        total_pages = max(1, (len(names) + page_size - 1) // page_size)
        page = max(0, min(page, total_pages - 1))
        start = page * page_size
        page_names = names[start : start + page_size]
        buttons = [
            btn(domain[:40], f"newdom:{start + index}", style="success")
            for index, domain in enumerate(page_names, 1)
        ]
        rows = [buttons[index : index + 2] for index in range(0, len(buttons), 2)]
        if total_pages > 1:
            rows.append(
                [
                    btn("⬅️ السابق", f"dompage:{max(0, page - 1)}"),
                    btn("التالي ➡️", f"dompage:{min(total_pages - 1, page + 1)}"),
                ]
            )
        rows.append([btn("🎲 عنوان عشوائي", "new", style="success")])
        await self._send_or_edit(
            chat_id,
            message_id,
            f"{self.t(chat_id, 'domains.title')}\n"
            "اضغط على نطاق لإنشاء عنوان عشوائي عليه، أو استخدم:\n"
            "<code>/new name@domain</code>\n\n"
            + "\n".join(f"• <code>{esc(domain)}</code>" for domain in page_names)
            + f"\n\n{self.t(chat_id, 'messages.page', page=page + 1, pages=total_pages)}",
            reply_markup=inline(rows),
        )

    async def settings(self, chat_id: int, message_id: int | None = None, page: int = 0) -> None:
        settings = self.store.settings(chat_id)
        language = "العربية" if settings["lang"] == "ar" else "English"
        state = self.t(chat_id, "settings.on") if settings["notifications"] else self.t(chat_id, "settings.off")
        domain = settings.get("preferred_domain") or "—"
        page = 1 if int(page or 0) >= 1 else 0
        lines = [
            self.t(chat_id, "settings.title"),
            self.t(chat_id, "settings.language", language=language),
            self.t(chat_id, "settings.notifications", state=state),
            self.t(chat_id, "settings.interval", seconds=settings["watch_interval"]),
            self.t(chat_id, "settings.domain", domain=esc(domain)),
            "",
            self.t(chat_id, "messages.page", page=page + 1, pages=2),
        ]
        rows: list[list[dict[str, Any]]] = []
        if page == 0:
            rows.append(
                [
                    btn("🇸🇦 العربية", "lang:ar", style="success" if settings["lang"] == "ar" else "primary"),
                    btn("🇬🇧 English", "lang:en", style="success" if settings["lang"] == "en" else "primary"),
                ]
            )
            rows.append(
                [
                    btn(self.t(chat_id, "settings.on"), "notif:1", style="success" if settings["notifications"] else "primary"),
                    btn(self.t(chat_id, "settings.off"), "notif:0", style="danger" if not settings["notifications"] else "primary"),
                ]
            )
            rows.append([btn("15s", "interval:15"), btn("30s", "interval:30")])
        else:
            rows.append([btn("60s", "interval:60"), btn("120s", "interval:120")])
            try:
                names = self.provider.domain_names() or await self.platform.domains()
            except Exception:
                names = []
            domain_buttons = [
                btn(f"🌐 {name[:24]}", f"prefdom:{index}", style="success" if name == domain else "primary")
                for index, name in enumerate(names[:3], 1)
            ]
            rows.extend(domain_buttons[index : index + 2] for index in range(0, len(domain_buttons), 2))
            rows.append([btn("🎲 تلقائي", "prefdom:0", style="success" if not settings.get("preferred_domain") else "primary")])
        rows.append(
            [
                btn("⬅️ السابق", f"settings:{max(0, page - 1)}"),
                btn("التالي ➡️", f"settings:{min(1, page + 1)}"),
            ]
        )
        await self._send_or_edit(chat_id, message_id, "\n".join(lines), reply_markup=inline(rows))

    async def favorites(self, chat_id: int, message_id: int | None = None, page: int = 0) -> None:
        items = self.store.favorites(chat_id)
        if not items:
            await self._send_or_edit(chat_id, message_id, self.t(chat_id, "favorites.empty"), reply_markup=inline([[btn(self.t(chat_id, "menu.messages"), "messages:0")]]))
            return
        page_size = 6
        total_pages = max(1, (len(items) + page_size - 1) // page_size)
        page = max(0, min(page, total_pages - 1))
        start = page * page_size
        page_items = items[start : start + page_size]
        lines = [self.t(chat_id, "favorites.title"), self.t(chat_id, "messages.page", page=page + 1, pages=total_pages), ""]
        buttons: list[dict[str, Any]] = []
        for item in page_items:
            subject = str(item.get("subject") or "(بدون موضوع)")
            lines.append(f"⭐ <b>{esc(subject)}</b>\n<code>{esc(item.get('address'))}</code>")
            buttons.append(
                btn(f"⭐ {subject[:26]}", f"read:{self._message_ref(chat_id, item['message_id'])}", style="success")
            )
        rows = [buttons[index : index + 2] for index in range(0, len(buttons), 2)]
        if total_pages > 1:
            rows.append(
                [
                    btn("⬅️ السابق", f"favpage:{max(0, page - 1)}"),
                    btn("التالي ➡️", f"favpage:{min(total_pages - 1, page + 1)}"),
                ]
            )
        await self._send_or_edit(chat_id, message_id, "\n".join(lines), reply_markup=inline(rows))

    async def toggle_favorite(self, chat_id: int, message_id: str) -> None:
        session = await self.sessions.get(chat_id)
        if not session:
            await self._send(chat_id, "لا يوجد صندوق بعد.")
            return
        try:
            message = await self._fetch_message_detail(chat_id, session, message_id)
        except PlatformError as exc:
            await self._send(chat_id, f"⚠️ {esc(exc)}")
            return
        added = self.store.favorite_toggle(chat_id, message_id, session["address"], str(message.get("subject") or ""))
        await self._send(chat_id, "⭐ أضيفت للمفضلة." if added else "🗑 أزيلت من المفضلة.")

    async def export_message(self, chat_id: int, message_id: str) -> None:
        if await self._deny_feature(chat_id, chat_id, "allow_exports"):
            return
        if not await self._rate_limited(chat_id, "exportmsg", 3, 60):
            return
        session = await self.sessions.get(chat_id)
        if not session:
            await self._send(chat_id, "لا يوجد صندوق بعد.")
            return
        try:
            message = await self._fetch_message_detail(chat_id, session, message_id)
        except PlatformError as exc:
            await self._send(chat_id, f"⚠️ {esc(exc)}")
            return
        subject = str(message.get("subject") or "message")
        safe = re.sub(r"[^A-Za-z0-9._-]", "_", subject)[:40] or "message"
        handle = tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".eml", prefix="tempmail-message-", delete=False)
        try:
            with handle:
                handle.write(export_eml(message, str(session["address"])))
            await self.tg.send_document(
                chat_id,
                Path(handle.name),
                caption=self.t(chat_id, "export.caption", subject=esc(subject)),
                mime="message/rfc822",
            )
        finally:
            try:
                Path(handle.name).unlink(missing_ok=True)
            except OSError:
                pass

    async def qr(self, chat_id: int, message_id: int | None = None) -> None:
        if await self._deny_feature(chat_id, chat_id, "allow_qr"):
            return
        session = await self.sessions.get(chat_id)
        if not session:
            await self._send_or_edit(chat_id, message_id, self.t(chat_id, "common.no_mailbox"))
            return
        try:
            content = await self.platform.qr_svg(str(session["address"]))
        except PlatformError as exc:
            await self._send_or_edit(chat_id, message_id, f"⚠️ {esc(exc)}")
            return
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "tempmail-qr.svg"
            path.write_bytes(content)
            try:
                await self.tg.send_document(chat_id, path, self.t(chat_id, "qr.caption", address=esc(session["address"])), mime="image/svg+xml")
            except RuntimeError as exc:
                await self._send(chat_id, f"⚠️ تعذر إرسال QR: {esc(exc)}")

    async def attachment(self, chat_id: int, message_id: str, index: str, via_callback: int | None = None) -> None:
        if await self._deny_feature(chat_id, chat_id, "allow_attachments"):
            return
        if not await self._rate_limited(chat_id, "attachment", 3, 60):
            return
        try:
            position = int(index)
        except ValueError:
            await self._send_or_edit(chat_id, via_callback, "⚠️ رقم المرفق غير صالح.")
            return
        session = await self.sessions.get(chat_id)
        if not session:
            await self._send(chat_id, "لا يوجد صندوق بعد.")
            return
        try:
            message = await self._fetch_message_detail(chat_id, session, message_id)
        except PlatformError as exc:
            await self._send_or_edit(chat_id, via_callback, f"⚠️ {esc(exc)}")
            return
        items = message.get("attachments")
        items = items if isinstance(items, list) else []
        if position < 0 or position >= len(items) or not isinstance(items[position], dict):
            await self._send_or_edit(chat_id, via_callback, "⚠️ المرفق غير موجود.")
            return
        item = items[position]
        size = item.get("size")
        if isinstance(size, int) and size > MAX_UPLOAD_BYTES:
            await self._send_or_edit(chat_id, via_callback, "⚠️ المرفق أكبر من حد تيليجرام.")
            return
        url = str(item.get("downloadUrl") or "").strip()
        if not url:
            await self._send_or_edit(chat_id, via_callback, "⚠️ رابط المرفق غير متاح.")
            return
        await self.tg.typing(chat_id, "upload_document")
        try:
            content, media_type = await self._mailbox_call(chat_id, session, lambda token: self.platform.attachment(token, url))
        except PlatformError as exc:
            await self._send_or_edit(chat_id, via_callback, f"⚠️ {esc(exc)}")
            return
        if len(content) > MAX_UPLOAD_BYTES:
            await self._send_or_edit(chat_id, via_callback, "⚠️ المرفق أكبر من حد تيليجرام.")
            return
        filename = Path(str(item.get("filename") or "attachment")).name
        if filename in {"", ".", ".."}:
            filename = "attachment"
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / filename
            path.write_bytes(content)
            try:
                await self.tg.send_document(chat_id, path, f"📎 <b>{esc(filename)}</b>", mime=str(item.get("contentType") or media_type))
            except RuntimeError as exc:
                await self._send(chat_id, f"⚠️ تعذر إرسال المرفق: {esc(exc)}")

    async def delete(
        self,
        chat_id: int,
        message_id: str,
        via_callback: int | None = None,
        *,
        confirmed: bool = False,
    ) -> None:
        message_id = (message_id or "").strip()
        if not message_id:
            await self._send(chat_id, "أرسل: <code>/delete MESSAGE_ID</code>")
            return
        session = await self.sessions.get(chat_id)
        if not session:
            await self._send(chat_id, "لا يوجد صندوق بعد.")
            return
        message_ref = self._message_ref(chat_id, message_id)
        if not confirmed:
            await self._send_or_edit(
                chat_id,
                via_callback,
                self.t(chat_id, "menu.delete_confirm"),
                reply_markup=inline(
                    [
                        [
                            btn(self.t(chat_id, "menu.confirm_delete"), f"delok:{message_ref}", style="danger"),
                            btn(self.t(chat_id, "menu.cancel_delete"), "messages:0"),
                        ]
                    ]
                ),
            )
            return
        try:
            await self._mailbox_call(chat_id, session, lambda token: self.platform.delete_message(token, message_id))
        except PlatformError as exc:
            await self._send(chat_id, f"⚠️ تعذر الحذف: {esc(exc)}")
            return
        self.message_cache.pop(chat_id, None)
        await self._send_or_edit(
            chat_id,
            via_callback,
            "🗑 تم حذف الرسالة.",
            reply_markup=inline([[btn(self.t(chat_id, "menu.messages"), "messages:0")]]),
        )

    async def _owner_stats_body(self, chat_id: int) -> str:
        snapshot = self.provider.snapshot()
        try:
            users = self.registration.count()
            mailboxes = await self.sessions.total()
        except Exception:
            users, mailboxes = 0, 0
        cfg = self._global()
        return "\n".join(
            [
                self.t(chat_id, "owner.title"),
                self.t(
                    chat_id,
                    "owner.stats",
                    users=users,
                    banned=self.store.banned_count(),
                    mailboxes=mailboxes,
                    favorites=self.store.favorite_count(),
                    errors=self.store.error_count(),
                    healthy=snapshot["healthy"],
                ),
                f"🚧 الصيانة: <b>{'مفعّلة' if cfg.get('maintenance') else 'متوقفة'}</b>"
                f" · 📝 التسجيل: <b>{'مفتوح' if cfg.get('registration_open') else 'مغلق'}</b>",
                f"👥 حد الصناديق: <b>{cfg.get('max_accounts')}</b>"
                f" · ⏱ المراقبة الافتراضية: <b>{cfg.get('default_watch_interval')}s</b>",
                f"📜 سجل الإدارة: <b>{self.store.audit_count()}</b>",
            ]
        )

    async def owner_panel(self, chat_id: int, user_id: int, message_id: int | None = None) -> None:
        await self.show_node(chat_id, user_id, "owner", message_id)

    async def owner_settings(
        self,
        chat_id: int,
        user_id: int,
        message_id: int | None = None,
        section: str = "status",
    ) -> None:
        if not await self._require_owner(chat_id, user_id):
            return
        section = section if section in {"status", "accounts", "watch", "rates", "features_mail", "features_access", "invite", "delay"} else "status"
        self._nav_context[chat_id] = f"page:owner:settings:{section}"
        cfg = self._global()

        def state(key: str) -> str:
            return "✅ مفعّل" if cfg.get(key) else "⛔ موقوف"

        def toggle(key: str, label: str) -> dict[str, Any]:
            return btn(
                f"{label}: {state(key)}",
                f"owner:set:{key}:{0 if cfg.get(key) else 1}",
                style="danger" if cfg.get(key) else "success",
            )

        def choices(key: str, values: tuple[int, ...], suffix: str = "") -> list[list[dict[str, Any]]]:
            buttons = [
                btn(
                    f"{value}{suffix}",
                    f"owner:set:{key}:{value}",
                    style="success" if int(cfg.get(key) or 0) == value else "primary",
                )
                for value in values
            ]
            return [buttons[index : index + 2] for index in range(0, len(buttons), 2)]

        lines = ["⚙️ <b>إعدادات المالك</b>", ""]
        rows: list[list[dict[str, Any]]] = []
        if section == "status":
            lines += [
                "تحكّم في توفر البوت والتسجيل.",
                "",
                f"🚧 الصيانة: <b>{'مفعّلة' if cfg.get('maintenance') else 'متوقفة'}</b>",
                f"📝 التسجيل: <b>{'مفتوح' if cfg.get('registration_open') else 'مغلق'}</b>",
            ]
            rows = [[toggle("maintenance", "🚧 الصيانة"), toggle("registration_open", "📝 التسجيل")]]
        elif section == "accounts":
            lines += ["حد الصناديق المحفوظة لكل مستخدم.", "", f"الحالي: <b>{cfg.get('max_accounts')}</b>"]
            rows = choices("max_accounts", (5, 10, 20, 50, 100))
        elif section == "watch":
            lines += ["مدة المراقبة الافتراضية عند عدم اختيار المستخدم.", "", f"الحالي: <b>{cfg.get('default_watch_interval')}s</b>"]
            rows = choices("default_watch_interval", (15, 30, 60, 120), "s")
        elif section == "rates":
            lines += [
                "حدود المعدل في الدقيقة.",
                "",
                f"الأوامر: <b>{cfg.get('command_limit')}</b> · الاستدعاءات: <b>{cfg.get('callback_limit')}</b>",
            ]
            rows = choices("command_limit", (20, 40, 80)) + choices("callback_limit", (40, 80, 160))
        elif section == "features_mail":
            lines += ["ميزات إنشاء الصناديق والمراقبة والمرفقات."]
            rows = [[toggle("allow_new_mailboxes", "📥 الصناديق")], [toggle("allow_watch", "🔔 المراقبة"), toggle("allow_attachments", "📎 المرفقات")]]
        elif section == "features_access":
            lines += ["ميزات الوصول والتصدير والحذف والتنبيهات."]
            rows = [
                [toggle("allow_exports", "📤 التصدير"), toggle("allow_qr", "🔳 QR")],
                [toggle("allow_delete_account", "🗑 حذف الحساب"), toggle("error_alerts", "⚠️ التنبيهات")],
            ]
        elif section == "invite":
            lines += [
                self.t(
                    chat_id,
                    "owner.invite.body",
                    points=cfg.get("referral_points"),
                    cost=cfg.get("slot_cost"),
                    max_bonus=cfg.get("max_bonus_slots"),
                    link=self._invite_base(),
                )
            ]
            rows = (
                choices("referral_points", (10, 25, 50, 100), " نقطة")
                + choices("slot_cost", (50, 100, 200, 500), " نقطة")
                + choices("max_bonus_slots", (5, 10, 20, 50), " صندوق")
                + [
                    [btn(self.t(chat_id, "owner.invite.edit"), "owner:invitelink", style="success")],
                    [
                        btn(self.t(chat_id, "owner.invite.reset"), "owner:resetinvitelink"),
                        btn(self.t(chat_id, "owner.invite.preview"), "invite"),
                    ],
                ]
            )
        else:
            lines += ["سرعة الإرسال الجماعي.", "", f"الحالي: <b>{cfg.get('broadcast_delay_ms')}ms</b>"]
            rows = choices("broadcast_delay_ms", (50, 100, 250), "ms")
        await self._send_or_edit(chat_id, message_id, "\n".join(lines), reply_markup=inline(rows))

    async def set_owner_setting(
        self, chat_id: int, user_id: int, key: str, value: str, message_id: int | None = None
    ) -> None:
        if not await self._require_owner(chat_id, user_id):
            return
        try:
            old = self.store.global_value(key)
            new = self.store.set_global_setting(key, value)
        except ValueError:
            await self._send(chat_id, "⚠️ إعداد غير معروف.")
            return
        self._audit(user_id, "setting", key, f"{old} -> {new}")
        if key == "allow_watch" and not new:
            for task in list(self.watchers.values()):
                task.cancel()
            self.watchers.clear()
        await self.owner_settings(chat_id, user_id, message_id, menu_tree.owner_section_for_key(key))

    async def set_invite_link(self, chat_id: int, user_id: int, raw: str) -> None:
        if not await self._require_owner(chat_id, user_id):
            return
        value = raw.strip()
        if value.casefold() in {"off", "default", "reset", "-", "0"}:
            old = self.store.global_value("invite_link_base")
            self.store.set_global_setting("invite_link_base", "")
            self._audit(user_id, "invite_link", "reset", str(old))
            await self.owner_settings(chat_id, user_id, section="invite")
            await self._send(chat_id, self.t(chat_id, "owner.invite.reset_done"))
            return
        if not re.match(r"^https?://[^\s]+$", value, re.I):
            self.pending[chat_id] = {"action": "invite_link"}
            await self._send(chat_id, self.t(chat_id, "owner.invite.invalid") + "\n\n" + self.t(chat_id, "owner.invite.prompt"))
            return
        old = self.store.global_value("invite_link_base")
        new = self.store.set_global_setting("invite_link_base", value[:300])
        self._audit(user_id, "invite_link", "set", f"{old} -> {new}")
        await self.owner_settings(chat_id, user_id, section="invite")
        await self._send(chat_id, self.t(chat_id, "owner.invite.saved"))

    async def owner_safety(self, chat_id: int, user_id: int, message_id: int | None = None) -> None:
        if not await self._require_owner(chat_id, user_id):
            return
        cfg = self._global()
        channels = self._forced_channels()
        channel_state = "مفعّلة" if cfg.get("force_enabled") else "موقوفة"
        lines = [
            "🛡 <b>الأمان والتحكم</b>",
            "",
            f"👑 عدد المالكين: <b>{len(self.owner_ids)}</b>",
            f"🔑 رمز الإدارة في البيئة: <b>{'مضبوط' if os.environ.get('PLATFORM_ADMIN_TOKEN') else 'غير مضبوط'}</b>",
            f"📢 قنوات الاشتراك الإجباري: <b>{len(channels)}</b> — <b>{channel_state}</b>",
        ]
        if channels:
            for item in channels:
                line = f"• <b>{esc(item['title'])}</b>"
                if item.get("url"):
                    line += f" · <a href=\"{esc(item['url'])}\">رابط</a>"
                lines.append(line)
        else:
            lines.append("لا توجد قنوات مضافة.")
        lines += [
            f"🚫 المحظورون: <b>{self.store.banned_count()}</b>",
            f"📜 عمليات الإدارة المسجلة: <b>{self.store.audit_count()}</b>",
            f"🔢 حدود المعدل: أوامر <b>{cfg.get('command_limit')}</b> · استدعاءات <b>{cfg.get('callback_limit')}</b>",
        ]
        rows = [[btn("➕ إضافة قناة اشتراك", "owner:channel", style="success")]]
        for index, item in enumerate(channels[:5]):
            rows.append(
                [
                    btn(
                        f"🗑 حذف {item['title'][:24]}",
                        f"owner:chdel:{index}",
                        style="danger",
                    )
                ]
            )
        rows += [
            [btn("🚫 حظر مستخدم", "owner:ban", style="danger"), btn("✅ فك حظر", "owner:unban", style="success")],
            [btn("📜 سجل الإدارة", "owner:audit"), btn("💾 نسخة احتياطية", "owner:backup")],
            [btn("🔌 المزوّدون", "owner:providers"), btn("⚠️ الأخطاء", "owner:errors")],
        ]
        await self._send_or_edit(chat_id, message_id, "\n".join(lines), reply_markup=inline(rows))

    async def owner_audit(self, chat_id: int, user_id: int, message_id: int | None = None) -> None:
        if not await self._require_owner(chat_id, user_id):
            return
        rows = self.store.audits(20)
        if not rows:
            await self._send_or_edit(chat_id, message_id, "📜 لا توجد عمليات إدارة مسجلة بعد.", reply_markup=inline([]))
            return
        lines = ["📜 <b>سجل الإدارة</b>", ""]
        for row in rows:
            stamp = time.strftime("%Y-%m-%d %H:%M", time.localtime(int(row["created_at"])))
            detail = str(row.get("detail") or "")
            lines.append(
                f"<code>{row['id']}</code> {esc(stamp)} · <b>{esc(row['action'])}</b>"
                f" · <code>{esc(row.get('target') or '—')}</code>"
                + (f"\n{esc(detail[:180])}" if detail else "")
            )
        await self._send_or_edit(
            chat_id,
            message_id,
            "\n".join(lines),
            reply_markup=inline([[btn("🔄 تحديث", "owner:audit")]]),
        )

    async def owner_reset(
        self,
        chat_id: int,
        user_id: int,
        confirm: bool = False,
        message_id: int | None = None,
    ) -> None:
        if not await self._require_owner(chat_id, user_id):
            return
        if not confirm:
            await self._send_or_edit(
                chat_id,
                message_id,
                "♻️ <b>استعادة الإعدادات الافتراضية</b>\n\n"
                "سيتم إرجاع الصيانة والتسجيل وحدود الصناديق والميزات إلى القيم الأصلية.\n"
                "هل أنت متأكد؟",
                reply_markup=inline(
                    [
                        [btn("✅ نعم، استعد الافتراضي", "owner:reset:confirm", style="danger")],
                        [btn("⬅️ إلغاء", "owner:system")],
                    ]
                ),
            )
            return
        self.store.reset_global_settings()
        self._subscription_cache.clear()
        self._audit(user_id, "reset", "all_settings")
        await self._send_or_edit(chat_id, message_id, "✅ تمت استعادة الإعدادات الافتراضية.")
        await self.owner_settings(chat_id, user_id, message_id)

    async def broadcast(self, chat_id: int, user_id: int, text: str) -> None:
        if not await self._require_owner(chat_id, user_id):
            return
        text = text.strip()
        if not text:
            await self._send(chat_id, "⚠️ نص الإذاعة فارغ.")
            return
        if len(text) > BROADCAST_MAX_CHARS:
            await self._send(chat_id, f"⚠️ النص أطول من {BROADCAST_MAX_CHARS} حرف.")
            return
        if not await self._rate_limited(chat_id, "broadcast", 2, 300):
            return
        chat_ids = [item for item in self.registration.chat_ids(limit=1000) if not self.store.is_banned(item)]
        self.pending[chat_id] = {"action": "broadcast_confirm", "text": text, "count": len(chat_ids)}
        preview = text[:700] + ("…" if len(text) > 700 else "")
        await self._send(
            chat_id,
            "📣 <b>تأكيد الإذاعة</b>\n\n"
            f"المستلمون: <b>{len(chat_ids)}</b>\n"
            f"الطول: <b>{len(text)}</b> حرف\n\n"
            f"<blockquote>{esc(preview)}</blockquote>",
            reply_markup=inline(
                [
                    [btn(f"✅ إرسال إلى {len(chat_ids)}", "owner:broadcast:send", style="success")],
                    [btn("❌ إلغاء", "owner:broadcast:cancel", style="danger")],
                ]
            ),
        )

    async def _broadcast_start(self, chat_id: int, user_id: int, text: str) -> None:
        chat_ids = [item for item in self.registration.chat_ids(limit=1000) if not self.store.is_banned(item)]
        status = await self._send(chat_id, self.t(chat_id, "owner.broadcast_started", count=len(chat_ids)))
        status_id = int(status.get("message_id") or 0) if isinstance(status, dict) else 0
        self._audit(user_id, "broadcast", f"{len(chat_ids)} users", text[:120])
        task = asyncio.create_task(self._broadcast_worker(chat_id, status_id, chat_ids, text))
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)

    async def _broadcast_worker(self, owner_chat: int, status_id: int, chat_ids: list[int], text: str) -> None:
        done = 0
        failed = 0
        total = len(chat_ids)
        try:
            delay = max(20, min(1000, int(self.store.global_value("broadcast_delay_ms")))) / 1000
        except Exception:
            delay = 0.06
        for chat_id in chat_ids:
            try:
                await self._send(chat_id, text)
                done += 1
            except Exception:
                failed += 1
            await asyncio.sleep(delay)
            if done % 20 == 0 and status_id:
                try:
                    await self.tg.edit(
                        owner_chat,
                        status_id,
                        self.t(owner_chat, "owner.broadcast_progress", done=done, total=total, failed=failed),
                    )
                except RuntimeError:
                    pass
        if status_id:
            try:
                await self.tg.edit(owner_chat, status_id, self.t(owner_chat, "owner.broadcast_done", done=done, total=total, failed=failed))
            except RuntimeError:
                pass

    async def ban(self, chat_id: int, user_id: int, rest: str) -> None:
        if not await self._require_owner(chat_id, user_id):
            return
        parts = rest.split(maxsplit=1)
        try:
            target = int(parts[0])
        except (ValueError, IndexError):
            await self._send(chat_id, "⚠️ أرسل: /ban USER_ID [reason]")
            return
        if target <= 0:
            await self._send(chat_id, "⚠️ معرف المستخدم غير صالح.")
            return
        if target in self.owner_ids:
            self._audit(user_id, "ban_denied", str(target), "owner target")
            await self._send(chat_id, "⛔ لا يمكن حظر مالك البوت.")
            return
        reason = parts[1] if len(parts) > 1 else ""
        self.store.ban(target, reason)
        self.store.watch_delete(target)
        watcher = self.watchers.pop(target, None)
        if watcher:
            watcher.cancel()
        self._audit(user_id, "ban", str(target), reason[:120])
        await self._send(chat_id, f"🚫 تم حظر <code>{target}</code>.")

    async def unban(self, chat_id: int, user_id: int, rest: str) -> None:
        if not await self._require_owner(chat_id, user_id):
            return
        try:
            target = int(rest.strip())
        except ValueError:
            await self._send(chat_id, "⚠️ أرسل: /unban USER_ID")
            return
        removed = self.store.unban(target)
        self._audit(user_id, "unban", str(target), "removed" if removed else "not_banned")
        await self._send(chat_id, f"✅ تم فك الحظر عن <code>{target}</code>." if removed else "ℹ️ المستخدم غير محظور.")

    async def owner_errors(self, chat_id: int, user_id: int, message_id: int | None = None) -> None:
        if not await self._require_owner(chat_id, user_id):
            return
        rows = self.store.errors(20)
        if not rows:
            await self._send_or_edit(chat_id, message_id, self.t(chat_id, "errors.empty"), reply_markup=inline([]))
            return
        lines = [self.t(chat_id, "owner.errors"), ""]
        for row in rows:
            stamp = time.strftime("%Y-%m-%d %H:%M", time.localtime(int(row["created_at"])))
            lines.append(f"<code>{row['id']}</code> {esc(stamp)} · {esc(row['kind'])}\n{esc(row['message'][:220])}")
        await self._send_or_edit(chat_id, message_id, "\n".join(lines), reply_markup=inline([]))

    async def owner_providers(
        self,
        chat_id: int,
        user_id: int,
        message_id: int | None = None,
        page: int = 0,
    ) -> None:
        if not await self._require_owner(chat_id, user_id):
            return
        snapshot = self.provider.snapshot()
        if not snapshot["providers"]:
            await self.provider.refresh()
            snapshot = self.provider.snapshot()
        providers = [item for item in snapshot["providers"] if isinstance(item, dict) and str(item.get("id") or item.get("provider") or "")]
        if not providers:
            await self._send_or_edit(chat_id, message_id, "🔌 لا يوجد مزوّدون.", reply_markup=inline([]))
            return
        page_size = 6
        total_pages = max(1, (len(providers) + page_size - 1) // page_size)
        page = max(0, min(page, total_pages - 1))
        start = page * page_size
        page_items = providers[start : start + page_size]
        lines = [self.t(chat_id, "owner.providers"), self.t(chat_id, "messages.page", page=page + 1, pages=total_pages), ""]
        buttons: list[dict[str, Any]] = []
        for item in page_items:
            provider_id = str(item.get("id") or item.get("provider") or "")
            health = item.get("health") if isinstance(item.get("health"), dict) else {}
            status = str(health.get("status") or item.get("status") or ("active" if item.get("active") else "unknown"))
            enabled = bool(item.get("enabled", item.get("active", True)))
            lines.append(f"• <code>{esc(provider_id)}</code> — {esc(status)}")
            buttons.append(
                btn(
                    f"{provider_id[:24]}",
                    f"owner:prov:{provider_id}:{0 if enabled else 1}",
                    style="danger" if enabled else "success",
                )
            )
        rows = [buttons[index : index + 2] for index in range(0, len(buttons), 2)]
        if total_pages > 1:
            rows.append(
                [
                    btn("⬅️ السابق", f"provpage:{max(0, page - 1)}"),
                    btn("التالي ➡️", f"provpage:{min(total_pages - 1, page + 1)}"),
                ]
            )
        await self._send_or_edit(chat_id, message_id, "\n".join(lines), reply_markup=inline(rows))

    async def toggle_provider(
        self,
        chat_id: int,
        user_id: int,
        provider_id: str,
        enabled: bool,
        message_id: int | None = None,
    ) -> None:
        if not await self._require_owner(chat_id, user_id):
            return
        try:
            await self.provider.toggle(provider_id, enabled)
            self._audit(user_id, "provider", provider_id, "enabled" if enabled else "disabled")
            await self.owner_providers(chat_id, user_id, message_id)
        except PlatformError as exc:
            await self._send(chat_id, f"⚠️ تعذر تغيير المزود: {esc(exc)}")

    async def set_channel(self, chat_id: int, user_id: int, value: str) -> None:
        if not await self._require_owner(chat_id, user_id):
            return
        value = value.strip()
        if not value or value.casefold() in {"off", "0", "disable", "إيقاف", "ايقاف"}:
            self._save_channels([])
            self._audit(user_id, "channel", "", "disabled")
            await self._send(chat_id, "📢 أُوقف الاشتراك الإجباري وحُذفت كل القنوات.")
            return
        if value.casefold().startswith("remove "):
            await self.remove_channel(chat_id, user_id, value.split(maxsplit=1)[1])
            return
        try:
            normalized = self._normalize_channel(value)
        except ValueError as exc:
            await self._send(chat_id, f"⚠️ {esc(exc)}")
            return
        if not CHANNEL_RE.fullmatch(normalized):
            await self._send(
                chat_id,
                "⚠️ أرسل معرف قناة صالحًا مثل <code>@mychannel</code> أو رابط "
                "<code>https://t.me/mychannel</code> أو <code>-1001234567890</code>.",
            )
            return
        try:
            channel, url, title = await self._validate_forced_channel(normalized)
        except ValueError as exc:
            await self._send(chat_id, f"⚠️ تعذر تفعيل الاشتراك الإجباري: {esc(exc)}")
            return
        channels = self._forced_channels()
        updated = False
        for index, item in enumerate(channels):
            if item["id"].casefold() == channel.casefold():
                channels[index] = {"id": channel, "url": url, "title": title}
                updated = True
                break
        if not updated:
            channels.append({"id": channel, "url": url, "title": title})
        self._save_channels(channels)
        self._audit(user_id, "channel", channel, f"added; url={url}; total={len(channels)}")
        lines = [
            f"📢 {'حُدثت' if updated else 'أُضيفت'} قناة الاشتراك: <b>{esc(title)}</b>.",
            f"القنوات المفعّلة: <b>{len(channels)}</b>",
        ]
        for item in channels:
            lines.append(f"• {esc(item['title'])}")
        lines.append(f"🔗 <a href=\"{esc(url)}\">رابط الاشتراك</a>")
        await self._send(
            chat_id,
            "\n".join(lines),
            reply_markup=inline([[btn("📢 فتح القناة", url=url, style="success")]]),
        )

    async def remove_channel(
        self,
        chat_id: int,
        user_id: int,
        value: str,
        message_id: int | None = None,
    ) -> None:
        if not await self._require_owner(chat_id, user_id):
            return
        try:
            normalized = self._normalize_channel(value)
        except ValueError as exc:
            await self._send(chat_id, f"⚠️ {esc(exc)}")
            return
        channels = self._forced_channels()
        remaining = [item for item in channels if item["id"].casefold() != normalized.casefold()]
        if len(remaining) == len(channels):
            await self._send(chat_id, f"⚠️ القناة <code>{esc(normalized)}</code> غير مضافة.")
            return
        self._save_channels(remaining)
        self._audit(user_id, "channel", normalized, f"removed; total={len(remaining)}")
        await self._send_or_edit(
            chat_id,
            message_id,
            f"🗑 حُذفت القناة <code>{esc(normalized)}</code>.\n"
            f"القنوات المتبقية: <b>{len(remaining)}</b>",
            reply_markup=inline([[btn("🛡 الأمان", "owner:safety")]]),
        )

    async def backup(self, chat_id: int, user_id: int) -> None:
        if not await self._require_owner(chat_id, user_id):
            return
        files = [self.store.path, self.registration.path, self.sessions.path, self.offset_store.path]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "tempmail-pro-backup.zip"
            manifest: dict[str, Any] = {"createdAt": utc_now(), "files": []}
            with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
                for file in files:
                    try:
                        if not file.exists():
                            continue
                        data = file.read_bytes()
                        if file.suffix == ".db":
                            snapshot = Path(tmp) / f"snapshot-{file.name}"
                            source = sqlite3.connect(f"file:{file}?mode=ro", uri=True)
                            target = sqlite3.connect(snapshot)
                            try:
                                source.backup(target)
                            finally:
                                target.close()
                                source.close()
                            data = snapshot.read_bytes()
                            snapshot.unlink(missing_ok=True)
                        archive.writestr(file.name, data)
                        manifest["files"].append(
                            {
                                "name": file.name,
                                "size": len(data),
                                "sha256": hashlib.sha256(data).hexdigest(),
                            }
                        )
                    except (OSError, sqlite3.Error):
                        LOG.warning("backup skipped %s", file)
                        continue
                manifest["totalBytes"] = sum(item["size"] for item in manifest["files"])
                archive.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
            self._audit(user_id, "backup", f"{len(manifest['files'])} files", f"{manifest['totalBytes']} bytes")
            try:
                await self.tg.send_document(chat_id, path, "💾 نسخة احتياطية موثّقة من بيانات البوت", mime="application/zip")
            except RuntimeError as exc:
                await self._send(chat_id, f"⚠️ تعذر إرسال النسخة: {esc(exc)}")

    async def _report_error(self, chat_id: int, user_id: int, kind: str, message: str) -> None:
        try:
            self.store.error(chat_id, user_id, kind, message)
        except Exception:
            LOG.exception("could not persist error")
        if not self._enabled("error_alerts"):
            return
        now = time.monotonic()
        if now - self._last_error_alert.get(kind, 0.0) < 60:
            return
        if len(self._last_error_alert) > 100:
            self._last_error_alert.clear()
        self._last_error_alert[kind] = now
        for owner_id in self.owner_ids:
            try:
                await self._send(
                    owner_id,
                    f"⚠️ <b>خطأ في البوت</b>\nالنوع: <code>{esc(kind)}</code>\n"
                    f"المحادثة: <code>{chat_id}</code> · المستخدم: <code>{user_id}</code>\n"
                    f"<code>{esc(message[:900])}</code>",
                )
            except Exception:
                continue

    async def on_callback(self, callback: dict[str, Any]) -> None:
        callback_id = callback.get("id")
        data = str(callback.get("data") or "")
        message = callback.get("message") or {}
        chat = message.get("chat") or {}
        chat_id = int(chat.get("id") or 0)
        message_id = int(message.get("message_id") or 0)
        user = callback.get("from") or {}
        user_id = int(user.get("id") or 0)
        LOG.info("callback chat=%s user=%s data=%s", chat_id, user_id, data)
        if callback_id:
            self._spawn(self.tg.answer(callback_id))
        if not chat_id:
            return
        if str(chat.get("type") or "private") != "private" or user_id != chat_id:
            await self._send(chat_id, self.t(chat_id, "private_only"))
            return
        try:
            callback_limit = int(self.store.global_value("callback_limit"))
        except Exception:
            callback_limit = CALLBACK_LIMIT
        if not await self._rate_limited(chat_id, "callbacks", callback_limit, 60):
            return
        if data.startswith("owner") and not self._is_owner(user_id):
            await self._send(chat_id, self.t(chat_id, "owner.only"))
            return
        node_id = menu_tree.node_from_callback(data)
        if data.startswith("m:"):
            if node_id:
                await self.show_node(chat_id, user_id, node_id, message_id)
            else:
                await self._expired(chat_id, user_id, message_id)
            return
        self._nav_context[chat_id] = menu_tree.page_for_callback(data) or self._nav_context.get(chat_id, "home")
        try:
            if data in {"menu", "start"}:
                await self.start(chat_id, message_id)
            elif data == "new":
                await self.new_mailbox(chat_id, None, message_id=message_id)
            elif data == "mbox:refresh":
                self.message_cache.pop(chat_id, None)
                await self.mailbox_view(chat_id, message_id)
            elif data == "mbox:delete":
                await self.confirm_remove_account(chat_id, "", message_id)
            elif data == "accounts":
                await self.accounts(chat_id, message_id)
            elif data == "domains":
                await self.domains(chat_id, message_id)
            elif data == "messages":
                await self.messages(chat_id, 0, message_id)
            elif data == "mbox:options":
                await self.mailbox_options(chat_id, message_id)
            elif data == "messages_all":
                self.filters.pop(chat_id, None)
                await self.messages(chat_id, 0, message_id)
            elif data == "unread":
                await self.show_messages(chat_id, 0, unread=True, message_id=message_id)
            elif data == "readall":
                await self.read_all(chat_id, message_id)
            elif data == "clear:confirm":
                await self.clear(chat_id, "confirm", message_id)
            elif data == "profile":
                await self.profile(chat_id, user_id, message_id)
            elif data == "invite":
                await self.invite_view(chat_id, user_id, message_id)
            elif data == "ref:redeem":
                await self.redeem_slots(chat_id, user_id, message_id)
            elif data == "ref:info":
                current = self.store.points(user_id)
                if int(current["bonus_slots"]) >= self._max_bonus_slots():
                    notice = self.t(chat_id, "invite.maxed", max_bonus=self._max_bonus_slots())
                else:
                    notice = self.t(
                        chat_id,
                        "invite.insufficient",
                        need=max(0, self._slot_cost() - int(current["balance"])),
                    )
                await self.invite_view(chat_id, user_id, message_id, notice=notice)
            elif data == "settings":
                await self.settings(chat_id, message_id)
            elif data.startswith("settings:"):
                try:
                    page = int(data.split(":", 1)[1])
                except ValueError:
                    page = 0
                await self.settings(chat_id, message_id, page)
            elif data == "favs":
                await self.favorites(chat_id, message_id)
            elif data.startswith("favpage:"):
                try:
                    page = int(data.split(":", 1)[1])
                except ValueError:
                    page = 0
                await self.favorites(chat_id, message_id, page)
            elif data == "qr":
                await self.qr(chat_id, message_id)
            elif data == "export":
                await self.export_data(chat_id, user_id)
            elif data == "watch":
                await self.watch(chat_id, "", message_id)
            elif data == "watchoff":
                await self.cancel_watch(chat_id)
            elif data == "cancel":
                await self.cancel(chat_id)
            elif data == "site":
                await self.site(chat_id, message_id)
            elif data == "apk":
                await self.apk(chat_id, message_id)
            elif data == "apkfile":
                await self.apk_file(chat_id)
            elif data == "appreq":
                await self.start_app_request(chat_id, message_id)
            elif data.startswith("appreq:type:"):
                await self.begin_app_request(chat_id, data.rsplit(":", 1)[1], message_id)
            elif data == "appreq:cancel":
                self.pending.pop(chat_id, None)
                await self._send(chat_id, self.t(chat_id, "common.cancelled"), reply_markup=None)
            elif data == "status":
                await self.status(chat_id, message_id)
            elif data == "reg:delete":
                await self.delete_account(chat_id, user_id, "", message_id)
            elif data == "reg:delete:confirm":
                await self._delete_account_data(chat_id, user_id)
            elif data.startswith("lang:"):
                self.store.set_setting(chat_id, "lang", data.split(":", 1)[1])
                await self.settings(chat_id, message_id, 0)
            elif data.startswith("notif:"):
                self.store.set_setting(chat_id, "notifications", data.split(":", 1)[1] == "1")
                await self.settings(chat_id, message_id, 0)
            elif data.startswith("interval:"):
                try:
                    interval = int(data.split(":", 1)[1])
                    self.store.set_setting(chat_id, "watch_interval", interval)
                except ValueError:
                    interval = 15
                await self.settings(chat_id, message_id, 1 if interval >= 60 else 0)
            elif data.startswith("prefdom:"):
                raw = data.split(":", 1)[1]
                try:
                    if raw == "0":
                        self.store.set_setting(chat_id, "preferred_domain", "")
                    else:
                        index = int(raw)
                        names = self.provider.domain_names() or await self.platform.domains()
                        if index < 1 or index > len(names):
                            raise IndexError(index)
                        self.store.set_setting(chat_id, "preferred_domain", names[index - 1])
                except (PlatformError, ValueError, IndexError):
                    await self._send(chat_id, "⚠️ النطاق غير متاح.")
                await self.settings(chat_id, message_id, 1)
            elif data.startswith("messages:"):
                try:
                    page = int(data.split(":", 1)[1])
                except ValueError:
                    page = 0
                await self.messages(chat_id, page, message_id)
            elif data.startswith("read:"):
                parts = data.split(":")
                page = 0
                if len(parts) > 2:
                    try:
                        page = int(parts[2])
                    except ValueError:
                        page = 0
                await self.read(chat_id, self._message_id(chat_id, parts[1]), message_id, page)
            elif data.startswith("attlist:"):
                await self.attachments(chat_id, self._message_id(chat_id, data.split(":", 1)[1]), message_id)
            elif data.startswith("attpage:"):
                parts = data.split(":", 2)
                try:
                    page = int(parts[2])
                except (IndexError, ValueError):
                    page = 0
                await self.attachments(chat_id, self._message_id(chat_id, parts[1]), message_id, page)
            elif data.startswith("att:"):
                parts = data.split(":", 2)
                if len(parts) == 3:
                    await self.attachment(chat_id, self._message_id(chat_id, parts[1]), parts[2], message_id)
            elif data.startswith("delete:"):
                await self.delete(chat_id, self._message_id(chat_id, data.split(":", 1)[1]), message_id)
            elif data.startswith("delok:"):
                await self.delete(
                    chat_id,
                    self._message_id(chat_id, data.split(":", 1)[1]),
                    message_id,
                    confirmed=True,
                )
            elif data.startswith("fav:"):
                await self.toggle_favorite(chat_id, self._message_id(chat_id, data.split(":", 1)[1]))
            elif data.startswith("exportmsg:"):
                await self.export_message(chat_id, self._message_id(chat_id, data.split(":", 1)[1]))
            elif data.startswith("acctpage:"):
                try:
                    page = int(data.split(":", 1)[1])
                except ValueError:
                    page = 0
                await self.accounts(chat_id, message_id, page)
            elif data.startswith("acctmenu:"):
                await self.account_menu(chat_id, data.split(":", 1)[1], message_id)
            elif data.startswith("acctlabel:"):
                await self.rename_account(chat_id, data.split(":", 1)[1], message_id)
            elif data.startswith("acctpin:"):
                await self.pin_account(chat_id, data.split(":", 1)[1], message_id)
            elif data.startswith("acct:"):
                await self.switch_account(chat_id, data.split(":", 1)[1], message_id)
            elif data.startswith("acctdel:"):
                await self.confirm_remove_account(chat_id, data.split(":", 1)[1], message_id)
            elif data.startswith("acctdelok:"):
                await self._delete_account(chat_id, data.split(":", 1)[1], message_id)
            elif data.startswith("dompage:"):
                try:
                    page = int(data.split(":", 1)[1])
                except ValueError:
                    page = 0
                await self.domains(chat_id, message_id, page)
            elif data.startswith("newdom:"):
                index = data.split(":", 1)[1]
                try:
                    position = int(index)
                    names = self.provider.domain_names() or await self.platform.domains()
                    if position < 1 or position > len(names):
                        raise IndexError(position)
                    domain = names[position - 1]
                except (PlatformError, ValueError, IndexError):
                    await self._send_or_edit(chat_id, message_id, "⚠️ النطاق غير متاح.")
                else:
                    await self.new_mailbox(chat_id, None, domain=domain, message_id=message_id)
            elif data == "owner":
                await self.show_node(chat_id, user_id, "owner", message_id)
            elif data == "owner:stats":
                await self.owner_panel(chat_id, user_id, message_id)
            elif data == "owner:settings":
                await self.show_node(chat_id, user_id, "owner:settings", message_id)
            elif data.startswith("owner:setpage:"):
                section = data.split(":", 2)[2]
                await self.owner_settings(chat_id, user_id, message_id, section)
            elif data == "owner:safety":
                await self.owner_safety(chat_id, user_id, message_id)
            elif data == "owner:audit":
                await self.owner_audit(chat_id, user_id, message_id)
            elif data == "owner:reset":
                await self.owner_reset(chat_id, user_id, message_id=message_id)
            elif data == "owner:reset:confirm":
                await self.owner_reset(chat_id, user_id, confirm=True, message_id=message_id)
            elif data == "owner:noop":
                await self.show_node(chat_id, user_id, "owner:settings", message_id)
            elif data.startswith("owner:set:"):
                parts = data.split(":", 3)
                if len(parts) == 4:
                    await self.set_owner_setting(chat_id, user_id, parts[2], parts[3], message_id)
            elif data == "owner:broadcast:send":
                if await self._require_owner(chat_id, user_id):
                    pending = self.pending.pop(chat_id, None) or {}
                    text = str(pending.get("text") or "") if pending.get("action") == "broadcast_confirm" else ""
                    if not text:
                        await self._send(chat_id, "⚠️ لا توجد إذاعة معلقة. أرسل /broadcast من جديد.")
                    else:
                        await self._broadcast_start(chat_id, user_id, text)
            elif data == "owner:broadcast:cancel":
                self.pending.pop(chat_id, None)
                await self._send(chat_id, "✅ أُلغيت الإذاعة.", reply_markup=None)
            elif data == "owner:broadcast":
                if await self._require_owner(chat_id, user_id):
                    self.pending[chat_id] = {"action": "broadcast"}
                    await self._send_or_edit(chat_id, message_id, "📣 أرسل نص الإذاعة الآن.")
            elif data == "owner:ban":
                if await self._require_owner(chat_id, user_id):
                    self.pending[chat_id] = {"action": "ban"}
                    await self._send_or_edit(chat_id, message_id, "🚫 أرسل ID المستخدم لحظره.")
            elif data == "owner:unban":
                if await self._require_owner(chat_id, user_id):
                    self.pending[chat_id] = {"action": "unban"}
                    await self._send_or_edit(chat_id, message_id, "✅ أرسل ID المستخدم لفك الحظر.")
            elif data == "owner:errors":
                await self.owner_errors(chat_id, user_id, message_id)
            elif data == "owner:providers":
                await self.owner_providers(chat_id, user_id, message_id)
            elif data == "owner:backup":
                await self.backup(chat_id, user_id)
            elif data == "owner:channel":
                if await self._require_owner(chat_id, user_id):
                    self.pending[chat_id] = {"action": "channel"}
                    await self._send_or_edit(
                        chat_id,
                        message_id,
                        "📢 أرسل @channel أو رابط https://t.me/channel أو -100... لإضافتها.\n"
                        "أضف البوت مشرفاً في القناة أولاً. لإيقاف الكل أرسل off.",
                    )
            elif data == "owner:invitelink":
                if await self._require_owner(chat_id, user_id):
                    self.pending[chat_id] = {"action": "invite_link"}
                    await self._send_or_edit(
                        chat_id, message_id, self.t(chat_id, "owner.invite.prompt")
                    )
            elif data == "owner:resetinvitelink":
                if await self._require_owner(chat_id, user_id):
                    old = self.store.global_value("invite_link_base")
                    self.store.set_global_setting("invite_link_base", "")
                    self._audit(user_id, "invite_link", "reset", str(old))
                    await self.owner_settings(chat_id, user_id, message_id, "invite")
                    await self._send(chat_id, self.t(chat_id, "owner.invite.reset_done"))
            elif data.startswith("owner:chdel:"):
                if await self._require_owner(chat_id, user_id):
                    try:
                        index = int(data.split(":", 2)[2])
                    except ValueError:
                        index = -1
                    channels = self._forced_channels()
                    if 0 <= index < len(channels):
                        await self.remove_channel(
                            chat_id, user_id, channels[index]["id"], message_id
                        )
                    else:
                        await self._send(chat_id, "⚠️ القناة غير موجودة. حدّث الصفحة.")
            elif data.startswith("provpage:"):
                try:
                    page = int(data.split(":", 1)[1])
                except ValueError:
                    page = 0
                await self.owner_providers(chat_id, user_id, message_id, page)
            elif data.startswith("owner:prov:"):
                parts = data.split(":")
                if len(parts) >= 5:
                    await self.toggle_provider(chat_id, user_id, parts[3], parts[4] == "1", message_id)
            else:
                await self._expired(chat_id, user_id, message_id)
        except Exception:
            LOG.exception("callback failed: %s", data)
            await self._report_error(chat_id, user_id, "callback", data)
            await self._send(chat_id, "⚠️ حدث خطأ أثناء تنفيذ العملية.")




def acquire_instance_lock() -> Any:
    LOCK_FILE.parent.mkdir(parents=True, exist_ok=True)
    handle = LOCK_FILE.open("w")
    os.chmod(LOCK_FILE, 0o600)
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError as exc:
        handle.close()
        raise SystemExit("another Telegram bot instance is already running") from exc
    return handle


async def main() -> None:
    load_env()
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        raise SystemExit("TELEGRAM_BOT_TOKEN is required")
    lock = acquire_instance_lock()
    PID_FILE.write_text(str(os.getpid()), encoding="utf-8")
    os.chmod(PID_FILE, 0o600)
    platform_url = os.environ.get("PLATFORM_INTERNAL_URL", "http://127.0.0.1:12000").strip()
    sessions = Sessions(SESSIONS_FILE)
    telegram = Telegram(token)
    platform = Platform(platform_url)
    registration = RegistrationStore(REGISTRATION_DB)
    bot = Bot(telegram, platform, sessions, OffsetStore(), registration)
    try:
        await bot.run()
    finally:
        await telegram.close()
        await platform.close()
        try:
            if PID_FILE.read_text(encoding="utf-8").strip() == str(os.getpid()):
                PID_FILE.unlink()
        except OSError:
            pass
        lock.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
