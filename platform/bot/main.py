"""Telegram bot wired to the existing TempMail Pro platform services.

It uses the same public API as the website and Android client:
mailboxes come from /api/v1/mail, and status/link data from /api/v1/platform.
"""
from __future__ import annotations

import asyncio
import fcntl
import html
import json
import logging
import os
import re
import secrets
import tempfile
import time
import urllib.parse
from pathlib import Path
from typing import Any, Awaitable, Callable

import httpx

from platform.bot.registration import (
    RegistrationError,
    RegistrationStore,
    mask_phone,
    utc_now,
)

ROOT = Path(__file__).resolve().parents[2]
STATE_DIR = ROOT / "platform" / "state"
ENV_FILE = STATE_DIR / "telegram.env"
SESSIONS_FILE = STATE_DIR / "telegram_sessions.json"
OFFSET_FILE = STATE_DIR / "telegram_offset.json"
PID_FILE = STATE_DIR / "telegram-bot.pid"
REGISTRATION_DB = STATE_DIR / "bot_users.db"
LOCK_FILE = STATE_DIR / "telegram-bot.lock"
DEFAULT_WEBAPP_URL = (
    "https://work-1-vhmserxphhsemrey.prod-runtime.all-hands.dev/site/"
)

LOG = logging.getLogger("tempmailpro.bot")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)

CODE_RE = re.compile(
    r"(?i)(?:code|otp|pin|verification|verify|passcode|رمز|كود|التحقق|تحقق)[^0-9]{0,24}(\d{4,8})"
    r"|\b(\d{6})\b"
)
ALIAS_RE = re.compile(r"^[a-zA-Z0-9._-]{3,24}$")
DOMAIN_RE = re.compile(
    r"^(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$"
)
PREFERRED_DOMAINS = ("euploading.com", "punkproof.com", "deltajohnsons.com", "mail.tm")
INBOX_PAGE_SIZE = 8
MAX_ACCOUNTS = 10
MAX_UPLOAD_BYTES = 49 * 1024 * 1024
APK_VERSION_RE = re.compile(r"^[0-9A-Za-z][0-9A-Za-z._-]{0,31}$")
RETRYABLE_STATUS = {408, 425, 429, 500, 502, 503, 504}
GET_ATTEMPTS = 3
TELEGRAM_ATTEMPTS = 3
TELEGRAM_RETRY_CODES = {429, 500, 502, 503, 504}
COMMAND_LIMIT = 40
CALLBACK_LIMIT = 80
UPDATE_TIMEOUT = 360
MAX_RATE_KEYS = 2048

MAIN_KEYBOARD = {
    "keyboard": [
        [{"text": "📥 صندوق جديد"}, {"text": "📨 الرسائل"}],
        [{"text": "📋 الحسابات"}, {"text": "🌐 النطاقات"}],
        [{"text": "🌐 الموقع"}, {"text": "📱 التطبيق"}, {"text": "🩺 الحالة"}],
        [{"text": "👤 حسابي"}, {"text": "📱 رقمي"}, {"text": "🔐 الخصوصية"}],
    ],
    "resize_keyboard": True,
    "is_persistent": True,
}

REGISTRATION_KEYBOARD = {
    "keyboard": [[{"text": "📱 تسجيل رقم الهاتف", "request_contact": True}]],
    "resize_keyboard": True,
    "is_persistent": True,
}

PHONE_UPDATE_KEYBOARD = {
    "keyboard": [[{"text": "📱 تحديث رقم الهاتف", "request_contact": True}]],
    "resize_keyboard": True,
    "is_persistent": True,
}

WELCOME_TEXT = (
    "مرحباً بك في البوت 👋\n\n"
    "لاستخدام خدمات البوت، يجب عليك تسجيل رقم هاتفك أولاً لتفعيل حسابك."
)
LOCK_TEXT = (
    "🔒 <b>الوصول مقفل</b>\n\n"
    "يجب تسجيل رقم هاتفك أولاً لاستخدام أي وظيفة في البوت.\n"
    "اضغط الزر أدناه لمشاركة رقمك بشكل آمن عبر Telegram."
)


def load_env() -> None:
    """Load the private bot environment without adding a dotenv dependency."""
    if not ENV_FILE.exists():
        return
    for raw in ENV_FILE.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip("'").strip('"'))


def esc(value: Any) -> str:
    return html.escape(str(value or ""), quote=False)


def clip(value: str, limit: int = 3200) -> str:
    value = value.strip()
    if len(value) <= limit:
        return value
    return value[: limit - 1] + "…"


def strip_html(value: Any) -> str:
    if isinstance(value, list):
        value = " ".join(str(item) for item in value)
    text = str(value or "")
    text = re.sub(r"(?is)<(script|style).*?</\1>", " ", text)
    text = re.sub(r"(?s)<[^>]+>", " ", text)
    return re.sub(r"[ \t]+", " ", html.unescape(text)).strip()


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


def detect_code(*values: Any) -> str | None:
    text = " ".join(strip_html(value) for value in values if value)
    match = CODE_RE.search(text)
    if not match:
        return None
    return match.group(1) or match.group(2)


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
                detail = body.get("detail") or body.get("error") or ""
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
        if domain and domain not in domains:
            raise PlatformError("النطاق غير متاح حاليًا", 422)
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
        address = str(created.get("address") or address).lower()
        token = await self.login(address, password)
        return {"address": address, "password": password, "token": token}

    async def login(self, address: str, password: str) -> str:
        session = await self.request(
            "POST",
            "/api/v1/mail/token",
            json={"address": address, "password": password},
        )
        token = str(session.get("token") or "")
        if not token:
            raise PlatformError("تعذر إنشاء جلسة للصندوق", 502)
        return token

    async def messages(self, token: str) -> list[dict[str, Any]]:
        return members(await self.request("GET", "/api/v1/mail/messages", token=token))

    async def message(self, token: str, message_id: str) -> dict[str, Any]:
        return await self.request("GET", f"/api/v1/mail/messages/{message_id}", token=token)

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
                detail = str(body.get("detail") or body.get("error") or detail)
            except ValueError:
                pass
            raise PlatformError(detail, response.status_code)
        return response.content, response.headers.get("content-type") or "application/octet-stream"

    async def mark_seen(self, token: str, message_id: str) -> None:
        await self.request(
            "PATCH", f"/api/v1/mail/messages/{message_id}", token=token, json={"seen": True}
        )

    async def delete_message(self, token: str, message_id: str) -> None:
        await self.request("DELETE", f"/api/v1/mail/messages/{message_id}", token=token)

    async def delete_mailbox(self, token: str, address: str) -> None:
        await self.request("DELETE", f"/api/v1/mail/accounts/{address}", token=token)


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
            return {
                "active": mailbox["address"],
                "accounts": {mailbox["address"]: mailbox},
                "updatedAt": int(value.get("updatedAt") or mailbox["createdAt"]),
            }
        accounts: dict[str, dict[str, Any]] = {}
        for item in value["accounts"].values():
            mailbox = cls._mailbox(item)
            if mailbox is not None:
                accounts[mailbox["address"]] = mailbox
        active = str(value.get("active") or "").strip().lower()
        if active not in accounts:
            active = next(iter(accounts), "")
        return {
            "active": active,
            "accounts": accounts,
            "updatedAt": int(value.get("updatedAt") or int(time.time())),
        }

    @staticmethod
    def _order(accounts: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
        return sorted(accounts.values(), key=lambda item: (item["createdAt"], item["address"]))

    @staticmethod
    def resolve(accounts: list[dict[str, Any]], query: str | int) -> dict[str, Any] | None:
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
            return json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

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

    async def put(self, chat_id: int, value: dict[str, Any]) -> dict[str, Any]:
        mailbox = self._mailbox(value)
        if mailbox is None:
            raise ValueError("بيانات الصندوق غير مكتملة")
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
            elif len(entry["accounts"]) >= MAX_ACCOUNTS:
                raise ValueError(f"يمكنك حفظ {MAX_ACCOUNTS} صناديق كحد أقصى")
            now = int(time.time())
            entry["accounts"][mailbox["address"]] = mailbox
            entry["active"] = mailbox["address"]
            entry["updatedAt"] = now
            data[str(chat_id)] = entry
            self._write(data)
            return mailbox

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

    async def close(self) -> None:
        await self.client.aclose()

    def _redact(self, value: Any) -> str:
        text = str(value)
        return text.replace(self.token, "<telegram-token>") if self.token else text

    @staticmethod
    def _retry_delay(attempt: int, data: dict[str, Any]) -> float:
        raw = (data.get("parameters") or {}).get("retry_after")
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
            if payload.get("ok"):
                return payload.get("result")
            code = int(payload.get("error_code") or response.status_code or 0)
            if code in TELEGRAM_RETRY_CODES and attempt + 1 < TELEGRAM_ATTEMPTS:
                await asyncio.sleep(self._retry_delay(attempt, payload))
                continue
            raise RuntimeError(self._redact(str(payload.get("description") or "Telegram API error")))

    async def call(self, method: str, **payload: Any) -> Any:
        payload = {key: value for key, value in payload.items() if value is not None}
        return await self._post(method, json_payload=payload)

    async def send(
        self,
        chat_id: int,
        text: str,
        *,
        reply_markup: dict[str, Any] | None = None,
    ) -> Any:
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
        try:
            await self.call("sendChatAction", chat_id=chat_id, action=action)
        except RuntimeError:
            pass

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
    ) -> None:
        self.tg = telegram
        self.platform = platform
        self.sessions = sessions
        self.offset_store = offset_store or OffsetStore()
        self.registration = registration or RegistrationStore(REGISTRATION_DB)
        self.tasks: set[asyncio.Task[Any]] = set()
        self.watchers: dict[int, asyncio.Task[Any]] = {}
        self.filters: dict[int, dict[str, Any]] = {}
        self.pending_phone_updates: set[int] = set()
        self.menu_chats: set[int] = set()
        self.webapp_url = ""
        self.limiter = RateLimiter()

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

    async def run(self) -> None:
        me = await self._connect()
        LOG.info("Telegram bot @%s connected", me.get("username"))
        try:
            await self.configure()
        except Exception:
            LOG.exception("bot configuration failed; polling will continue")
        offset = self.offset_store.get()
        failures = 0
        while True:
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
            {"command": "phone", "description": "تحديث رقم الهاتف المسجل"},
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
            {"command": "privacy", "description": "سياسة الخصوصية وبياناتي"},
            {"command": "deleteaccount", "description": "حذف حسابي وبياناتي"},
            {"command": "profile", "description": "ملخص حسابي وصناديقي"},
            {"command": "export", "description": "تصدير بياناتي ورسائلي كملف JSON"},
            {"command": "help", "description": "المساعدة"},
        ]
        try:
            await self.tg.call("setMyCommands", commands=commands)
        except RuntimeError as exc:
            LOG.warning("setMyCommands failed: %s", exc)
        await self.configure_menu_button()

    async def configure_menu_button(self) -> None:
        """Install the official Telegram OPEN mini-app button for private chats."""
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
                menu_button={
                    "type": "web_app",
                    "text": "OPEN",
                    "web_app": {"url": url},
                },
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
        """Pin the WebApp button per chat as a fallback for client overrides."""
        if not self.webapp_url or not chat_id or chat_id in self.menu_chats:
            return
        try:
            await self.tg.call(
                "setChatMenuButton",
                chat_id=chat_id,
                menu_button={
                    "type": "web_app",
                    "text": "OPEN",
                    "web_app": {"url": self.webapp_url},
                },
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
        if not user_id:
            return
        if (source_chat.get("type") == "private") and chat_id:
            await self.ensure_menu_button(chat_id)
        try:
            registered = self.registration.is_registered(user_id)
        except Exception:
            LOG.exception("registration lookup failed user=%s", user_id)
            if chat_id:
                await self.tg.send(
                    chat_id,
                    "⚠️ تعذر التحقق من حالة التسجيل. حاول لاحقاً.",
                    reply_markup=REGISTRATION_KEYBOARD,
                )
            return
        if not registered:
            await self.on_unregistered(message, callback, user_id, chat_id)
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
            await self.tg.send(
                chat_id,
                "⚠️ حدث خطأ غير متوقع أثناء تنفيذ الطلب. حاول مرة أخرى.",
            )
        except Exception:
            LOG.exception("failed to report update error chat=%s", chat_id)

    async def on_unregistered(
        self,
        message: dict[str, Any],
        callback: dict[str, Any],
        user_id: int,
        chat_id: int,
    ) -> None:
        if not chat_id:
            return
        contact = message.get("contact")
        if isinstance(contact, dict):
            await self.register_contact(chat_id, user_id, contact)
            return
        text = (message.get("text") or "").strip()
        if callback.get("id"):
            await self.tg.answer(str(callback["id"]))
        if text.startswith("/start") or text.startswith("/register") or text == "📱 تسجيل رقم الهاتف":
            await self.tg.send(
                chat_id,
                WELCOME_TEXT,
                reply_markup=REGISTRATION_KEYBOARD,
            )
        elif text.startswith("/privacy"):
            await self.privacy(chat_id, user_id)
        else:
            await self.tg.send(
                chat_id,
                LOCK_TEXT,
                reply_markup=REGISTRATION_KEYBOARD,
            )

    async def register_contact(
        self,
        chat_id: int,
        user_id: int,
        contact: dict[str, Any],
    ) -> None:
        if not await self._rate_limited(chat_id, "register", 5, 600):
            return
        try:
            owner_id = int(contact.get("user_id") or 0)
        except (TypeError, ValueError):
            owner_id = 0
        LOG.info(
            "contact chat=%s user=%s has_owner=%s owner_match=%s",
            chat_id,
            user_id,
            bool(owner_id),
            owner_id == int(user_id),
        )
        update = user_id in self.pending_phone_updates
        keyboard = PHONE_UPDATE_KEYBOARD if update else REGISTRATION_KEYBOARD
        if not update and self.registration.get(user_id) is not None:
            await self.tg.send(
                chat_id,
                "ℹ️ حسابك مسجل بالفعل. استخدم /phone لتحديث رقم الهاتف.",
                reply_markup=MAIN_KEYBOARD,
            )
            return
        if owner_id != int(user_id):
            await self.tg.send(
                chat_id,
                "⚠️ يجب مشاركة رقم هاتفك الشخصي من زر Telegram، وليس رقم شخص آخر.",
                reply_markup=keyboard,
            )
            return
        try:
            if update:
                record = self.registration.update_phone(user_id, contact.get("phone_number"))
            else:
                record = self.registration.register(
                    user_id, chat_id, contact.get("phone_number")
                )
        except RegistrationError as exc:
            await self.tg.send(chat_id, f"⚠️ {esc(exc)}", reply_markup=keyboard)
            return
        except Exception:
            LOG.exception("registration failed user=%s", user_id)
            await self.tg.send(
                chat_id,
                "⚠️ تعذر إتمام التسجيل. حاول لاحقاً.",
                reply_markup=keyboard,
            )
            return
        phone = str(record.get("phone") or "")
        self.pending_phone_updates.discard(user_id)
        if update:
            await self.tg.send(
                chat_id,
                "✅ <b>تم تحديث رقم هاتفك بنجاح!</b>\n\n"
                f"الرقم المسجل: <code>{esc(mask_phone(phone))}</code>",
                reply_markup=MAIN_KEYBOARD,
            )
            return
        await self.tg.send(
            chat_id,
            "✅ <b>تم تسجيل رقم هاتفك بنجاح!</b>\n\n"
            "أهلاً بك، أصبح بإمكانك الآن استخدام جميع خدمات البوت.",
        )
        await self.start(chat_id)

    async def phone(self, chat_id: int, user_id: int) -> None:
        record = self.registration.get(user_id)
        if record is None:
            await self.tg.send(chat_id, WELCOME_TEXT, reply_markup=REGISTRATION_KEYBOARD)
            return
        self.pending_phone_updates.add(user_id)
        await self.tg.send(
            chat_id,
            "📱 <b>تحديث رقم الهاتف</b>\n\n"
            f"الرقم الحالي: <code>{esc(mask_phone(str(record.get('phone') or '')))}</code>\n"
            "اضغط الزر أدناه لمشاركة رقمك الجديد عبر Telegram.",
            reply_markup=PHONE_UPDATE_KEYBOARD,
        )

    async def privacy(self, chat_id: int, user_id: int) -> None:
        record = self.registration.get(user_id)
        lines = [
            "🔐 <b>سياسة الخصوصية</b>",
            "",
            "يحفظ البوت: معرّف Telegram، رقم الهاتف بصيغته الدولية، تاريخ التسجيل، "
            "حالة التحقق، وحالة الحساب.",
            "لا تُشارك بياناتك مع أطراف ثالثة، وتُستخدم فقط لتفعيل الوصول إلى خدمات البوت.",
            "يمكنك تحديث رقمك أو حذف حسابك وبياناتك في أي وقت.",
        ]
        rows = []
        if record is not None:
            lines += [
                "",
                "بياناتك الحالية:",
                f"Telegram ID: <code>{user_id}</code>",
                f"الهاتف: <code>{esc(mask_phone(str(record.get('phone') or '')))}</code>",
                f"تاريخ التسجيل: <code>{esc(record.get('registered_at'))}</code>",
            ]
            rows.append([{"text": "📱 تحديث رقم الهاتف", "callback_data": "reg:phone"}])
            rows.append([{"text": "🗑 حذف حسابي وبياناتي", "callback_data": "reg:delete"}])
        await self.tg.send(
            chat_id,
            "\n".join(lines),
            reply_markup={"inline_keyboard": rows} if rows else REGISTRATION_KEYBOARD,
        )


    async def profile(self, chat_id: int, user_id: int) -> None:
        record = self.registration.get(user_id)
        accounts = await self.sessions.all(chat_id)
        active = next((item for item in accounts if item.get("active")), None)
        await self.tg.typing(chat_id)
        unread = "—"
        if active is not None:
            try:
                items = await self._mailbox_call(
                    chat_id, active, lambda token: self.platform.messages(token)
                )
                unread = str(sum(1 for item in items if not item.get("seen")))
            except (PlatformError, RuntimeError):
                unread = "تعذر الجلب"
        lines = [
            "👤 <b>ملف حسابي</b>",
            f"Telegram ID: <code>{user_id}</code>",
            f"الهاتف: <code>{esc(mask_phone(str((record or {}).get('phone') or '—')))}</code>",
            f"تاريخ التسجيل: <code>{esc((record or {}).get('registered_at') or '—')}</code>",
            f"حالة الحساب: <b>{esc((record or {}).get('status') or '—')}</b>",
            f"الصناديق المحفوظة: <b>{len(accounts)}</b> / {MAX_ACCOUNTS}",
        ]
        if active is not None:
            lines += [
                f"الصندوق النشط: <code>{esc(active.get('address'))}</code>",
                f"غير المقروء: <b>{esc(unread)}</b>",
            ]
        else:
            lines.append("لا يوجد صندوق نشط بعد.")
        rows = [
            [
                {"text": "📥 صندوق جديد", "callback_data": "new"},
                {"text": "📨 الرسائل", "callback_data": "messages:0"},
            ],
            [
                {"text": "📤 تصدير بياناتي", "callback_data": "export"},
                {"text": "🔐 الخصوصية", "callback_data": "privacy"},
            ],
        ]
        await self.tg.send(chat_id, "\n".join(lines), reply_markup={"inline_keyboard": rows})

    async def export_data(self, chat_id: int, user_id: int) -> None:
        if not await self._rate_limited(chat_id, "export", 2, 600):
            return
        session = await self.sessions.get(chat_id)
        if session is None:
            await self.tg.send(
                chat_id,
                "ℹ️ لا يوجد صندوق نشط لتصديره. أنشئ صندوقاً أولاً عبر /new.",
                reply_markup=MAIN_KEYBOARD,
            )
            return
        try:
            items = await self._mailbox_call(
                chat_id, session, lambda token: self.platform.messages(token)
            )
        except (PlatformError, RuntimeError) as exc:
            await self.tg.send(chat_id, f"⚠️ تعذر جلب الرسائل للتصدير: {esc(exc)}")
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
            "mailbox": {
                "address": session.get("address"),
                "createdAt": session.get("createdAt"),
            },
            "accounts": [
                {"address": item.get("address"), "active": bool(item.get("active"))}
                for item in accounts
            ],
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
            ],
        }
        safe_address = re.sub(r"[^A-Za-z0-9._-]", "_", str(session.get("address") or "mailbox"))
        handle = tempfile.NamedTemporaryFile(
            "w",
            encoding="utf-8",
            suffix=".json",
            prefix="tempmail-export-",
            delete=False,
        )
        try:
            with handle:
                json.dump(exported, handle, ensure_ascii=False, indent=2)
            path = Path(handle.name)
            await self.tg.send_document(
                chat_id,
                path,
                caption=f"📤 تصدير بيانات <code>{esc(safe_address)}</code>",
                mime="application/json",
            )
        finally:
            try:
                Path(handle.name).unlink(missing_ok=True)
            except OSError:
                pass

    async def delete_account(
        self,
        chat_id: int,
        user_id: int,
        rest: str = "",
        via_callback: int | None = None,
    ) -> None:
        if rest.strip().lower() != "confirm":
            await self._send_or_edit(
                chat_id,
                via_callback,
                "🗑 <b>حذف الحساب والبيانات</b>\n\n"
                "سيتم حذف تسجيل رقم الهاتف وجميع الصناديق المحفوظة نهائياً.\n"
                "أرسل <code>/deleteaccount confirm</code> للتأكيد.",
                reply_markup={
                    "inline_keyboard": [
                        [{"text": "🗑 نعم، احذف حسابي", "callback_data": "reg:delete:confirm"}],
                        [{"text": "⬅️ إلغاء", "callback_data": "menu"}],
                    ]
                },
            )
            return
        await self._delete_account_data(chat_id, user_id)

    async def _delete_account_data(self, chat_id: int, user_id: int) -> None:
        self.registration.delete(user_id)
        self.pending_phone_updates.discard(user_id)
        await self.sessions.delete(chat_id)
        self.filters.pop(chat_id, None)
        watcher = self.watchers.pop(chat_id, None)
        if watcher:
            watcher.cancel()
        await self.tg.send(
            chat_id,
            "✅ <b>تم حذف حسابك وبياناتك بنجاح.</b>\n\n"
            "لم يعد رقم هاتفك أو صناديقك محفوظة في البوت. "
            "يمكنك التسجيل من جديد عند الحاجة.",
            reply_markup=REGISTRATION_KEYBOARD,
        )

    async def on_message(self, message: dict[str, Any]) -> None:
        text = (message.get("text") or "").strip()
        chat = message.get("chat") or {}
        chat_id = int(chat.get("id") or 0)
        user = message.get("from") or {}
        if not chat_id:
            return
        contact = message.get("contact")
        if isinstance(contact, dict):
            await self.register_contact(chat_id, int(user.get("id") or 0), contact)
            return
        if not text:
            return

        if text.startswith("/"):
            command, _, rest = text.partition(" ")
            command = command.split("@", 1)[0].lstrip("/").lower()
            LOG.info("message chat=%s user=%s command=%s", chat_id, user.get("id"), command)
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
            "⏹ إيقاف": "cancel",
            "🔄 تحديث": "messages",
            "👤 حسابي": "profile",
            "📱 رقمي": "phone",
            "🔐 الخصوصية": "privacy",
        }
        command = labels.get(text)
        if command:
            await self.command(chat_id, user, command, "")
            return
        await self.tg.send(chat_id, "استخدم الأزرار أو أرسل /help.", reply_markup=MAIN_KEYBOARD)

    async def command(self, chat_id: int, user: dict[str, Any], command: str, rest: str) -> None:
        if not await self._rate_limited(chat_id, "commands", COMMAND_LIMIT, 60):
            return
        if command in {"start", "menu"}:
            await self.start(chat_id)
        elif command == "help":
            await self.help(chat_id)
        elif command == "id":
            await self.tg.send(
                chat_id,
                "🆔 <b>بياناتك</b>\n"
                f"Chat ID: <code>{chat_id}</code>\n"
                f"User ID: <code>{esc(user.get('id'))}</code>\n"
                f"Username: @{esc(user.get('username') or '—')}",
            )
        elif command == "status":
            await self.status(chat_id)
        elif command == "site":
            await self.site(chat_id)
        elif command == "apk":
            await self.apk(chat_id)
        elif command == "apkfile":
            await self.apk_file(chat_id)
        elif command == "backend":
            await self.backend(chat_id)
        elif command in {"new", "mail"}:
            await self.new_mailbox(chat_id, rest or None)
        elif command == "inbox":
            await self.inbox(chat_id)
        elif command == "messages":
            page = 0
            if rest:
                try:
                    page = max(0, int(rest) - 1)
                except ValueError:
                    await self.tg.send(chat_id, "أرسل: <code>/messages [رقم الصفحة]</code>")
                    return
            await self.show_messages(chat_id, page)
        elif command == "unread":
            await self.show_messages(chat_id, 0, unread=True)
        elif command == "search":
            if not rest.strip():
                await self.tg.send(chat_id, "أرسل: <code>/search كلمة البحث</code>")
                return
            await self.show_messages(chat_id, 0, query=rest.strip()[:80])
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
        elif command == "phone":
            await self.phone(chat_id, int(user.get("id") or 0))
        elif command == "privacy":
            await self.privacy(chat_id, int(user.get("id") or 0))
        elif command == "deleteaccount":
            await self.delete_account(chat_id, int(user.get("id") or 0), rest)
        elif command == "profile":
            await self.profile(chat_id, int(user.get("id") or 0))
        elif command == "export":
            await self.export_data(chat_id, int(user.get("id") or 0))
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
        elif command in {"admin", "deploy", "logs", "backendlogs"}:
            await self.tg.send(
                chat_id,
                "ℹ️ أُزيل قسم الإدارة من البوت. النشر والإدارة من لوحة الويب فقط.",
                reply_markup=MAIN_KEYBOARD,
            )
        else:
            await self.tg.send(chat_id, "أمر غير معروف. أرسل /help.", reply_markup=MAIN_KEYBOARD)

    async def start(self, chat_id: int) -> None:
        self.pending_phone_updates.discard(chat_id)
        await self.tg.send(
            chat_id,
            "👋 <b>TempMail Pro</b>\n"
            "بوت الصندوق المؤقت، مرتبط بنفس خدمات الموقع والتطبيق.\n\n"
            "• <b>صندوق جديد</b> — عنوان بريد مؤقت، ويمكنك حفظ عدة صناديق.\n"
            "• <b>الرسائل</b> — الوارد، رموز التحقق، والتنقل بين الصفحات.\n"
            "• <b>البحث وغير المقروء</b> — /search كلمة و /unread.\n"
            "• <b>الحسابات</b> — التبديل بين الصناديق أو حذفها.\n"
            "• <b>مراقبة</b> — ينبّهك البوت عند وصول رسالة جديدة.\n"
            "• <b>تعليم الكل مقروء</b> — /readall.\n\n"
            "استخدم الأزرار أدناه أو /help.",
            reply_markup=self._menu_markup(chat_id),
        )
        await self.tg.send(chat_id, "⌨️ القائمة السريعة جاهزة.", reply_markup=MAIN_KEYBOARD)

    async def help(self, chat_id: int) -> None:
        await self.tg.send(
            chat_id,
            "🧭 <b>أوامر TempMail Pro</b>\n\n"
            "<b>الصناديق</b>\n"
            "/new [name@domain] · /accounts · /switch · /remove · /domains\n\n"
            "<b>الرسائل</b>\n"
            "/messages [page] · /unread · /search query · /read id\n"
            "/attachments id · /readall · /delete id · /clear\n\n"
            "<b>المتابعة</b>\n"
            "/watch [ثواني] · /cancel\n\n"
            "<b>الحساب</b>\n"
            "/profile · /phone · /privacy · /export · /deleteaccount\n\n"
            "<b>الخدمة</b>\n"
            "/status · /backend · /versions · /site · /apk · /apkfile · /id\n\n"
            "كل الأوامر تعمل بالعربية، والبحث يشمل الموضوع والمرسل والرمز.",
            reply_markup={
                "inline_keyboard": [
                    [{"text": "📥 صندوق جديد", "callback_data": "new"}],
                    [{"text": "📨 الرسائل", "callback_data": "messages:0"}, {"text": "🌐 النطاقات", "callback_data": "domains"}],
                    [{"text": "🩺 الحالة", "callback_data": "status"}],
                ]
            },
        )

    def _menu_markup(self, chat_id: int) -> dict[str, Any]:
        rows = [
            [
                {"text": "📥 صندوق جديد", "callback_data": "new"},
                {"text": "📨 الرسائل", "callback_data": "messages:0"},
            ],
            [
                {"text": "📋 الحسابات", "callback_data": "accounts"},
                {"text": "🌐 النطاقات", "callback_data": "domains"},
            ],
            [
                {"text": "🌐 الموقع", "callback_data": "site"},
                {"text": "📱 التطبيق", "callback_data": "apk"},
            ],
            [
                {"text": "👤 حسابي", "callback_data": "profile"},
                {"text": "🩺 الحالة", "callback_data": "status"},
            ],
        ]
        return {"inline_keyboard": rows}

    async def _link(self, chat_id: int, label: str, url: Any) -> None:
        value = str(url or "").strip()
        if not value:
            await self.tg.send(chat_id, "⚠️ الرابط غير متاح حاليًا.")
            return
        await self.tg.send(
            chat_id,
            f"{label}\n<code>{esc(value)}</code>",
            reply_markup={"inline_keyboard": [[{"text": "فتح الرابط", "url": value}]]},
        )

    async def _send_or_edit(
        self,
        chat_id: int,
        message_id: int | None,
        text: str,
        reply_markup: dict[str, Any] | None = None,
    ) -> None:
        if message_id:
            try:
                await self.tg.edit(chat_id, message_id, text, reply_markup=reply_markup)
                return
            except RuntimeError as exc:
                if "not modified" in str(exc).lower():
                    return
        await self.tg.send(chat_id, text, reply_markup=reply_markup)

    async def status(self, chat_id: int) -> None:
        await self.tg.typing(chat_id)
        try:
            info = await self.platform.info()
            deployments = await self.platform.deployments()
            domains = await self.platform.domains()
        except PlatformError as exc:
            await self.tg.send(chat_id, f"⚠️ تعذر قراءة الحالة: {esc(exc)}")
            return
        backend = info.get("backend") or {}
        targets = deployments.get("targets") or {}
        lines = [
            "🩺 <b>حالة TempMail Pro</b>",
            f"الموقع: <code>{esc(info.get('site', {}).get('url'))}</code>",
            f"إصدار الموقع: <code>{esc(info.get('site', {}).get('activeVersion') or '—')}</code>",
            f"إصدار Android: <code>{esc(info.get('android', {}).get('activeVersion') or '—')}</code>",
            f"الخلفية: <b>{esc(backend.get('status') or '—')}</b> / {esc(backend.get('health') or '—')}",
            f"نطاق البريد: <code>{esc(', '.join(domains) or '—')}</code>",
        ]
        labels = {"web": "الموقع", "android": "Android", "backend": "الخلفية"}
        for target in ("web", "android", "backend"):
            item = targets.get(target) or {}
            lines.append(
                f"{labels[target]}: {esc(item.get('status') or '—')} "
                f"(#{esc(item.get('id') or '—')})"
            )
        await self.tg.send(chat_id, "\n".join(lines), reply_markup=MAIN_KEYBOARD)

    async def site(self, chat_id: int) -> None:
        try:
            info = await self.platform.info()
            await self._link(chat_id, "🌐 <b>الموقع</b>", info.get("site", {}).get("url") or info.get("publicBaseUrl"))
        except PlatformError as exc:
            await self.tg.send(chat_id, f"⚠️ {esc(exc)}")

    async def apk(self, chat_id: int) -> None:
        try:
            info = await self.platform.info()
            android = info.get("android") or {}
            url = str(android.get("url") or "").strip()
            version = str(android.get("activeVersion") or "—")
        except PlatformError as exc:
            await self.tg.send(chat_id, f"⚠️ {esc(exc)}")
            return
        if not url:
            await self.tg.send(chat_id, "⚠️ رابط التطبيق غير متاح حاليًا.")
            return
        await self.tg.send(
            chat_id,
            f"📱 <b>تطبيق Android</b>\nالإصدار: <code>{esc(version)}</code>\n"
            f"<code>{esc(url)}</code>",
            reply_markup={
                "inline_keyboard": [
                    [{"text": "🌐 فتح الرابط", "url": url}],
                    [{"text": "📥 إرسال ملف APK", "callback_data": "apkfile"}],
                ]
            },
        )

    async def apk_file(self, chat_id: int) -> None:
        if not await self._rate_limited(chat_id, "apkfile", 1, 30):
            return
        try:
            release = await self.platform.release()
        except PlatformError as exc:
            await self.tg.send(chat_id, f"⚠️ تعذر قراءة إصدار التطبيق: {esc(exc)}")
            return
        version = str(release.get("versionName") or "").strip()
        path = local_apk_path(version)
        if path is None:
            await self.tg.send(chat_id, "⚠️ ملف APK لهذا الإصدار غير موجود على خادم البوت.")
            return
        size = path.stat().st_size
        if size > MAX_UPLOAD_BYTES:
            await self.tg.send(chat_id, "⚠️ حجم الملف أكبر من حد تيليجرام؛ استخدم رابط التحميل.")
            return
        await self.tg.typing(chat_id, "upload_document")
        caption = (
            f"📱 <b>TempMail Pro {esc(version)}</b>\n"
            f"الحجم: {size / (1024 * 1024):.1f} MB"
        )
        try:
            await self.tg.send_document(chat_id, path, caption)
        except RuntimeError as exc:
            await self.tg.send(chat_id, f"⚠️ تعذر إرسال الملف: {esc(exc)}")

    async def backend(self, chat_id: int) -> None:
        try:
            backend = await self.platform.backend()
        except PlatformError as exc:
            await self.tg.send(chat_id, f"⚠️ {esc(exc)}")
            return
        await self.tg.send(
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
            await self.tg.send(chat_id, f"⚠️ {esc(exc)}")
            return
        web = info.get("site") or {}
        android = info.get("android") or {}
        await self.tg.send(
            chat_id,
            "📦 <b>الإصدارات</b>\n"
            f"الموقع النشط: <code>{esc(web.get('activeVersion') or '—')}</code>\n"
            f"إصدارات الموقع: <code>{esc(', '.join(web.get('versions') or []) or '—')}</code>\n"
            f"Android النشط: <code>{esc(android.get('activeVersion') or '—')}</code>\n"
            f"إصدارات APK: <code>{esc(', '.join(android.get('versions') or []) or '—')}</code>",
        )

    async def _rate_limited(self, chat_id: int, action: str, limit: int, window: float) -> bool:
        allowed, retry = self.limiter.allow(f"{action}:{chat_id}", limit, window)
        if not allowed:
            await self.tg.send(chat_id, f"⏳ محاولات كثيرة. انتظر {retry} ثانية ثم أعد المحاولة.")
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
            await self.sessions.put(chat_id, session)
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

    async def new_mailbox(
        self,
        chat_id: int,
        rest: str | None,
        domain: str | None = None,
        message_id: int | None = None,
    ) -> None:
        if not await self._rate_limited(chat_id, "new", 5, 600):
            return
        local: str | None = None
        requested_domain: str | None = domain
        if rest:
            try:
                local, requested_domain = split_address(rest)
            except ValueError as exc:
                await self.tg.send(chat_id, f"⚠️ {esc(exc)}")
                return
        accounts = await self.sessions.all(chat_id)
        if len(accounts) >= MAX_ACCOUNTS:
            existing = {item["address"] for item in accounts}
            candidate = f"{local}@{requested_domain}".lower() if local and requested_domain else ""
            if candidate not in existing:
                await self.tg.send(
                    chat_id,
                    f"⚠️ وصلت إلى الحد الأقصى ({MAX_ACCOUNTS}) من الصناديق. احذف صندوقًا من /accounts أولًا.",
                )
                return
        await self.tg.typing(chat_id)
        try:
            mailbox = await self.platform.create_mailbox(local, requested_domain)
        except PlatformError as exc:
            await self.tg.send(chat_id, f"⚠️ تعذر إنشاء الصندوق: {esc(exc)}")
            return
        try:
            await self.sessions.put(chat_id, mailbox)
        except ValueError as exc:
            await self.tg.send(chat_id, f"⚠️ {esc(exc)}")
            return
        self.filters.pop(chat_id, None)
        await self._send_or_edit(
            chat_id,
            message_id,
            "📬 <b>صندوقك الجديد</b>\n\n"
            f"<code>{esc(mailbox['address'])}</code>\n\n"
            "أرسل الرسائل إلى هذا العنوان، ثم اضغط «الرسائل».",
            reply_markup={
                "inline_keyboard": [
                    [{"text": "📨 عرض الرسائل", "callback_data": "messages:0"}],
                    [{"text": "🔔 مراقبة 90 ث", "callback_data": "watch"}],
                    [{"text": "📋 الحسابات", "callback_data": "accounts"}],
                ]
            },
        )

    async def inbox(self, chat_id: int) -> None:
        session = await self.sessions.get(chat_id)
        if not session:
            await self.tg.send(
                chat_id,
                "لا يوجد صندوق محفوظ بعد. أنشئ صندوقًا أولًا.",
                reply_markup={"inline_keyboard": [[{"text": "📥 صندوق جديد", "callback_data": "new"}]]},
            )
            return
        await self.tg.send(
            chat_id,
            "📬 <b>صندوقك الحالي</b>\n"
            f"<code>{esc(session.get('address'))}</code>\n"
            f"الصناديق المحفوظة: <b>{esc(session.get('accountCount') or 1)}</b>",
            reply_markup={
                "inline_keyboard": [
                    [{"text": "📨 الرسائل", "callback_data": "messages:0"}],
                    [{"text": "📋 الحسابات", "callback_data": "accounts"}, {"text": "🔄 صندوق جديد", "callback_data": "new"}],
                ]
            },
        )

    async def accounts(self, chat_id: int, message_id: int | None = None) -> None:
        accounts = await self.sessions.all(chat_id)
        if not accounts:
            await self._send_or_edit(
                chat_id,
                message_id,
                "📋 <b>الحسابات</b>\nلا توجد صناديق محفوظة.",
                reply_markup={"inline_keyboard": [[{"text": "📥 إنشاء صندوق", "callback_data": "new"}]]},
            )
            return
        active = next((item for item in accounts if item.get("active")), None)
        lines = [
            "📋 <b>الحسابات المحفوظة</b>",
            f"النشط: <code>{esc(active.get('address') if active else '—')}</code>",
            "",
        ]
        rows: list[list[dict[str, str]]] = []
        for index, item in enumerate(accounts[:MAX_ACCOUNTS], 1):
            mark = "✅" if item.get("active") else "▫️"
            lines.append(f"{mark} <code>{esc(item['address'])}</code>")
            rows.append(
                [
                    {"text": f"{mark} {item['address'][:38]}", "callback_data": f"acct:{index}"},
                    {"text": "🗑", "callback_data": f"acctdel:{index}"},
                ]
            )
        rows.append(
            [
                {"text": "📥 صندوق جديد", "callback_data": "new"},
                {"text": "📨 الرسائل", "callback_data": "messages:0"},
            ]
        )
        await self._send_or_edit(
            chat_id, message_id, "\n".join(lines), reply_markup={"inline_keyboard": rows}
        )

    async def switch_account(self, chat_id: int, query: str) -> None:
        if not query:
            await self.accounts(chat_id)
            return
        selected = await self.sessions.activate(chat_id, query)
        if selected is None:
            await self.tg.send(
                chat_id,
                "⚠️ لم أجد هذا الصندوق. استخدم رقمه في /accounts أو العنوان الكامل.",
            )
            return
        self.filters.pop(chat_id, None)
        await self.tg.send(
            chat_id,
            "✅ <b>تم تبديل الصندوق النشط</b>\n"
            f"<code>{esc(selected['address'])}</code>",
            reply_markup={"inline_keyboard": [[{"text": "📨 الرسائل", "callback_data": "messages:0"}]]},
        )

    async def confirm_remove_account(self, chat_id: int, query: str) -> None:
        accounts = await self.sessions.all(chat_id)
        if not accounts:
            await self.tg.send(chat_id, "لا توجد صناديق محفوظة.")
            return
        if not query:
            session = await self.sessions.get(chat_id)
            query = str(session.get("address")) if session else ""
        resolved = Sessions.resolve(accounts, query)
        if resolved is None:
            await self.tg.send(chat_id, "⚠️ لم أجد هذا الصندوق. استخدم /accounts.")
            return
        index = accounts.index(resolved) + 1
        await self.tg.send(
            chat_id,
            "⚠️ <b>تأكيد الحذف</b>\n"
            f"سيتم حذف الصندوق <code>{esc(resolved['address'])}</code> من البوت ومن المزود إن أمكن.\n"
            "لا يمكن التراجع.",
            reply_markup={
                "inline_keyboard": [
                    [{"text": "🗑 نعم، احذف", "callback_data": f"acctdelok:{index}"}],
                    [{"text": "↩️ إلغاء", "callback_data": "accounts"}],
                ]
            },
        )

    async def _delete_account(self, chat_id: int, index: str, message_id: int | None = None) -> None:
        accounts = await self.sessions.all(chat_id)
        resolved = Sessions.resolve(accounts, index)
        if resolved is None:
            await self._send_or_edit(chat_id, message_id, "⚠️ الصندوق غير موجود.")
            return
        note = ""
        try:
            await self.platform.delete_mailbox(resolved["token"], resolved["address"])
        except PlatformError as exc:
            note = f"\n⚠️ تعذر حذفه من المزود: {esc(exc)}"
        await self.sessions.remove(chat_id, resolved["address"])
        self.filters.pop(chat_id, None)
        current = await self.sessions.get(chat_id)
        suffix = f"\nالصندوق النشط الآن: <code>{esc(current['address'])}</code>" if current else "\nلا توجد صناديق متبقية."
        await self._send_or_edit(
            chat_id,
            message_id,
            f"🗑 <b>تم حذف الصندوق</b>\n<code>{esc(resolved['address'])}</code>{note}{suffix}",
            reply_markup={"inline_keyboard": [[{"text": "📋 الحسابات", "callback_data": "accounts"}]]},
        )

    @staticmethod
    def _sender(value: Any) -> tuple[str, str]:
        if isinstance(value, dict):
            return str(value.get("address") or ""), str(value.get("name") or "")
        return str(value or ""), ""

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

    async def messages(self, chat_id: int, page: int = 0, message_id: int | None = None) -> None:
        session = await self.sessions.get(chat_id)
        if not session:
            await self._send_or_edit(
                chat_id,
                message_id,
                "لا يوجد صندوق بعد. أنشئ صندوقًا أولًا.",
                reply_markup={"inline_keyboard": [[{"text": "📥 صندوق جديد", "callback_data": "new"}]]},
            )
            return
        await self.tg.typing(chat_id)
        try:
            items = await self._mailbox_call(chat_id, session, self.platform.messages)
        except PlatformError as exc:
            if exc.status == 401:
                await self.sessions.remove(chat_id, session["address"])
                await self._send_or_edit(
                    chat_id,
                    message_id,
                    "انتهت جلسة الصندوق. أنشئ صندوقًا جديدًا أو اختر حسابًا آخر.",
                    reply_markup={
                        "inline_keyboard": [
                            [{"text": "📥 صندوق جديد", "callback_data": "new"}],
                            [{"text": "📋 الحسابات", "callback_data": "accounts"}],
                        ]
                    },
                )
            else:
                await self._send_or_edit(chat_id, message_id, f"⚠️ تعذر جلب الرسائل: {esc(exc)}")
            return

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
        title = "📨 <b>الرسائل</b>"
        if query:
            title = f"🔎 <b>بحث: {esc(query)}</b>"
        elif unread_only:
            title = "🔵 <b>غير المقروء</b>"
        header = [
            title,
            f"<code>{esc(session['address'])}</code>",
            f"الإجمالي: <b>{len(items)}</b> — المعروض: <b>{len(visible)}</b> — غير مقروء: <b>{unread}</b>",
        ]
        if not items:
            await self._send_or_edit(
                chat_id,
                message_id,
                "\n".join(header) + "\n\n📭 لا رسائل بعد.",
                reply_markup={
                    "inline_keyboard": [
                        [{"text": "🔄 تحديث", "callback_data": "messages:0"}],
                        [{"text": "🔔 مراقبة 90 ث", "callback_data": "watch"}],
                        [{"text": "📥 صندوق جديد", "callback_data": "new"}],
                        [{"text": "📋 الحسابات", "callback_data": "accounts"}],
                    ]
                },
            )
            return
        if not visible:
            empty = "🎉 لا رسائل غير مقروءة." if unread_only else "🔎 لا توجد نتائج مطابقة."
            await self._send_or_edit(
                chat_id,
                message_id,
                "\n".join(header) + f"\n\n{empty}",
                reply_markup={
                    "inline_keyboard": [
                        [{"text": "🔄 تحديث", "callback_data": "messages:0"}],
                        [{"text": "📨 كل الرسائل", "callback_data": "messages_all"}],
                        [{"text": "📋 الحسابات", "callback_data": "accounts"}],
                    ]
                },
            )
            return

        lines = header + ["", f"الصفحة <b>{page + 1}/{total_pages}</b>", ""]
        rows: list[list[dict[str, str]]] = []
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
            rows.append(
                [
                    {
                        "text": f"{icon} {subject[:30]}",
                        "callback_data": f"read:{item.get('id')}",
                    }
                ]
            )
        nav = [
            {"text": "⬅️", "callback_data": f"messages:{max(0, page - 1)}"},
            {"text": "🔄", "callback_data": f"messages:{page}"},
            {"text": "➡️", "callback_data": f"messages:{min(total_pages - 1, page + 1)}"},
        ]
        rows.append(nav)
        if unread:
            rows.append([{"text": "✅ تعليم الكل مقروء", "callback_data": "readall"}])
        rows.append(
            [
                {"text": "🔔 مراقبة", "callback_data": "watch"},
                {"text": "📨 كل الرسائل", "callback_data": "messages_all"},
                {"text": "📋 الحسابات", "callback_data": "accounts"},
            ]
        )
        await self._send_or_edit(
            chat_id, message_id, "\n".join(lines), reply_markup={"inline_keyboard": rows}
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
        unread = [item for item in items if not item.get("seen") and item.get("id")]
        if not unread:
            await self._send_or_edit(
                chat_id,
                via_callback,
                "✅ لا توجد رسائل غير مقروءة.",
                reply_markup={"inline_keyboard": [[{"text": "📨 الرسائل", "callback_data": "messages:0"}]]},
            )
            return
        batch = unread[:100]
        updated = 0
        failed = 0
        for item in batch:
            try:
                await self._mailbox_call(
                    chat_id, session, lambda token: self.platform.mark_seen(token, str(item["id"]))
                )
                updated += 1
            except PlatformError:
                failed += 1
        lines = [f"✅ <b>تم تعليم {updated} رسالة كمقروءة</b>"]
        if failed:
            lines.append(f"⚠️ تعذر تحديث {failed} رسالة.")
        if len(unread) > len(batch):
            lines.append(f"بقي {len(unread) - len(batch)} رسالة؛ أعد المحاولة لاحقاً.")
        await self._send_or_edit(
            chat_id,
            via_callback,
            "\n".join(lines),
            reply_markup={
                "inline_keyboard": [
                    [{"text": "📨 الرسائل", "callback_data": "messages:0"}],
                    [{"text": "🔵 غير المقروء", "callback_data": "unread"}],
                ]
            },
        )


    async def read(self, chat_id: int, message_id: str, via_callback: int | None = None) -> None:
        message_id = (message_id or "").strip()
        if not message_id:
            await self.tg.send(chat_id, "أرسل: <code>/read MESSAGE_ID</code>")
            return
        session = await self.sessions.get(chat_id)
        if not session:
            await self.tg.send(chat_id, "لا يوجد صندوق بعد. أرسل /new.")
            return
        await self.tg.typing(chat_id)
        try:
            message = await self._mailbox_call(
                chat_id, session, lambda token: self.platform.message(token, message_id)
            )
        except PlatformError as exc:
            await self.tg.send(chat_id, f"⚠️ تعذر قراءة الرسالة: {esc(exc)}")
            return
        try:
            await self._mailbox_call(
                chat_id, session, lambda token: self.platform.mark_seen(token, message_id)
            )
        except PlatformError:
            pass
        sender_address, sender_name = self._sender(message.get("from"))
        body = strip_html(message.get("text") or message.get("html") or message.get("body"))
        code = detect_code(body, message.get("subject"), message.get("intro"))
        attachments = message.get("attachments") or []
        lines = [
            f"📖 <b>{esc(message.get('subject') or '(بدون موضوع)')}</b>",
            f"من: {esc(sender_name or '')} <code>{esc(sender_address)}</code>",
        ]
        if code:
            lines.append(f"🔑 <b>رمز التحقق:</b> <code>{esc(code)}</code>")
        rows = [
            [{"text": "⬅️ الرسائل", "callback_data": "messages:0"}],
            [{"text": "🔄 تحديث", "callback_data": f"read:{message_id}"}],
        ]
        if isinstance(attachments, list) and attachments:
            lines.append(f"📎 المرفقات: <b>{len(attachments)}</b>")
            rows.append(
                [
                    {
                        "text": f"📎 عرض المرفقات ({len(attachments)})",
                        "callback_data": f"attlist:{message_id}",
                    }
                ]
            )
        rows.append([{"text": "🗑 حذف الرسالة", "callback_data": f"delete:{message_id}"}])
        lines += ["", esc(clip(body or "(لا يوجد نص)", 2600))]
        await self._send_or_edit(
            chat_id,
            via_callback,
            "\n".join(lines),
            reply_markup={"inline_keyboard": rows},
        )

    async def attachments(
        self, chat_id: int, message_id: str, via_callback: int | None = None
    ) -> None:
        message_id = (message_id or "").strip()
        if not message_id:
            await self.tg.send(chat_id, "أرسل: <code>/attachments MESSAGE_ID</code>")
            return
        session = await self.sessions.get(chat_id)
        if not session:
            await self.tg.send(chat_id, "لا يوجد صندوق بعد. أرسل /new.")
            return
        try:
            message = await self._mailbox_call(
                chat_id, session, lambda token: self.platform.message(token, message_id)
            )
        except PlatformError as exc:
            await self._send_or_edit(chat_id, via_callback, f"⚠️ {esc(exc)}")
            return
        items = message.get("attachments")
        items = items if isinstance(items, list) else []
        if not items:
            await self._send_or_edit(
                chat_id,
                via_callback,
                "📎 لا توجد مرفقات في هذه الرسالة.",
                reply_markup={"inline_keyboard": [[{"text": "⬅️ الرسالة", "callback_data": f"read:{message_id}"}]]},
            )
            return
        rows = []
        for index, item in enumerate(items[:10]):
            if not isinstance(item, dict):
                continue
            filename = Path(str(item.get("filename") or "attachment")).name
            if filename in {"", ".", ".."}:
                filename = "attachment"
            size = item.get("size")
            label = f"📎 {filename[:32]}"
            if isinstance(size, int) and size > 0:
                label += f" ({size / 1024:.0f} KB)"
            rows.append(
                [
                    {
                        "text": label,
                        "callback_data": f"att:{message_id}:{index}",
                    }
                ]
            )
        rows.append([{"text": "⬅️ الرسالة", "callback_data": f"read:{message_id}"}])
        await self._send_or_edit(
            chat_id,
            via_callback,
            f"📎 <b>مرفقات الرسالة</b>\nالعدد: <b>{len(items)}</b>",
            reply_markup={"inline_keyboard": rows},
        )

    async def attachment(
        self, chat_id: int, message_id: str, index: str, via_callback: int | None = None
    ) -> None:
        if not await self._rate_limited(chat_id, "attachment", 3, 60):
            return
        try:
            position = int(index)
        except ValueError:
            await self._send_or_edit(chat_id, via_callback, "⚠️ رقم المرفق غير صالح.")
            return
        session = await self.sessions.get(chat_id)
        if not session:
            await self.tg.send(chat_id, "لا يوجد صندوق بعد.")
            return
        try:
            message = await self._mailbox_call(
                chat_id, session, lambda token: self.platform.message(token, message_id)
            )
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
            content, media_type = await self._mailbox_call(
                chat_id, session, lambda token: self.platform.attachment(token, url)
            )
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
                await self.tg.send_document(
                    chat_id,
                    path,
                    f"📎 <b>{esc(filename)}</b>",
                    mime=str(item.get("contentType") or media_type),
                )
            except RuntimeError as exc:
                await self.tg.send(chat_id, f"⚠️ تعذر إرسال المرفق: {esc(exc)}")

    async def delete(self, chat_id: int, message_id: str, via_callback: int | None = None) -> None:
        message_id = (message_id or "").strip()
        if not message_id:
            await self.tg.send(chat_id, "أرسل: <code>/delete MESSAGE_ID</code>")
            return
        session = await self.sessions.get(chat_id)
        if not session:
            await self.tg.send(chat_id, "لا يوجد صندوق بعد.")
            return
        try:
            await self._mailbox_call(
                chat_id, session, lambda token: self.platform.delete_message(token, message_id)
            )
        except PlatformError as exc:
            await self.tg.send(chat_id, f"⚠️ تعذر الحذف: {esc(exc)}")
            return
        await self._send_or_edit(
            chat_id,
            via_callback,
            "🗑 تم حذف الرسالة.",
            reply_markup={"inline_keyboard": [[{"text": "📨 الرسائل", "callback_data": "messages:0"}]]},
        )


    async def clear(
        self,
        chat_id: int,
        rest: str = "",
        via_callback: int | None = None,
    ) -> None:
        if rest.strip().lower() != "confirm":
            await self._send_or_edit(
                chat_id,
                via_callback,
                "🗑 <b>حذف كل رسائل الصندوق</b>\n"
                "لا يمكن التراجع. الصندوق نفسه يبقى محفوظًا.\n\n"
                "أرسل <code>/clear confirm</code> للتأكيد.",
                reply_markup={
                    "inline_keyboard": [
                        [{"text": "🗑 نعم، احذف الكل", "callback_data": "clear:confirm"}],
                        [{"text": "⬅️ إلغاء", "callback_data": "messages:0"}],
                    ]
                },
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
        batch = [item for item in items if item.get("id")][:100]
        deleted = 0
        failed = 0
        for item in batch:
            try:
                await self._mailbox_call(
                    chat_id,
                    session,
                    lambda token: self.platform.delete_message(token, str(item["id"])),
                )
                deleted += 1
            except PlatformError:
                failed += 1
        lines = [f"🗑 <b>تم حذف {deleted} رسالة</b>"]
        if failed:
            lines.append(f"⚠️ تعذر حذف {failed} رسالة.")
        if len(items) > len(batch):
            lines.append(f"بقي {len(items) - len(batch)} رسالة؛ أعد التنفيذ لاحقاً.")
        await self._send_or_edit(
            chat_id,
            via_callback,
            "\n".join(lines),
            reply_markup={
                "inline_keyboard": [
                    [{"text": "📨 الرسائل", "callback_data": "messages:0"}],
                    [{"text": "📋 الحسابات", "callback_data": "accounts"}],
                ]
            },
        )


    async def watch(self, chat_id: int, rest: str = "") -> None:
        session = await self.sessions.get(chat_id)
        if not session:
            await self.tg.send(chat_id, "لا يوجد صندوق للمراقبة. أنشئ صندوقًا أولًا.")
            return
        if not await self._rate_limited(chat_id, "watch", 1, 10):
            return
        try:
            seconds = int(rest) if rest else 90
        except ValueError:
            seconds = 90
        seconds = max(30, min(seconds, 300))
        previous = self.watchers.pop(chat_id, None)
        if previous:
            previous.cancel()
        try:
            items = await self._mailbox_call(chat_id, session, self.platform.messages)
        except PlatformError as exc:
            await self.tg.send(chat_id, f"⚠️ تعذر بدء المراقبة: {esc(exc)}")
            return
        baseline = {str(item.get("id")) for item in items}
        await self.tg.send(
            chat_id,
            f"🔔 <b>أراقب وصول رسالة جديدة</b>\n"
            f"العنوان: <code>{esc(session['address'])}</code>\n"
            f"المدة: {seconds} ثانية.",
            reply_markup={"inline_keyboard": [[{"text": "⏹ إيقاف", "callback_data": "cancel"}]]},
        )
        task = asyncio.create_task(
            self._watch_loop(chat_id, session["address"], baseline, seconds)
        )
        self.tasks.add(task)
        self.watchers[chat_id] = task
        task.add_done_callback(self.tasks.discard)

    async def _watch_loop(
        self,
        chat_id: int,
        address: str,
        baseline: set[str],
        seconds: int,
    ) -> None:
        deadline = time.monotonic() + seconds
        try:
            while time.monotonic() < deadline:
                await asyncio.sleep(min(8, max(1, deadline - time.monotonic())))
                session = await self.sessions.get(chat_id)
                if not session or session.get("address") != address:
                    return
                try:
                    items = await self._mailbox_call(chat_id, session, self.platform.messages)
                except PlatformError as exc:
                    if exc.status == 401:
                        await self.sessions.remove(chat_id, address)
                        await self.tg.send(chat_id, "انتهت جلسة الصندوق أثناء المراقبة.")
                    return
                fresh = [item for item in items if str(item.get("id")) not in baseline]
                if not fresh:
                    continue
                for item in fresh[:3]:
                    message_id = str(item.get("id") or "")
                    detail: dict[str, Any] = {}
                    try:
                        detail = await self._mailbox_call(
                            chat_id, session, lambda token: self.platform.message(token, message_id)
                        )
                    except PlatformError:
                        detail = item
                    subject = str(detail.get("subject") or item.get("subject") or "(بدون موضوع)")
                    sender_address, sender_name = self._sender(detail.get("from") or item.get("from"))
                    body = strip_html(detail.get("text") or detail.get("html") or detail.get("body"))
                    code = detect_code(body, subject, detail.get("intro") or item.get("intro"))
                    lines = [
                        "📬 <b>رسالة جديدة</b>",
                        f"<b>{esc(subject)}</b>",
                        f"من: {esc(sender_name or '')} <code>{esc(sender_address)}</code>",
                    ]
                    if code:
                        lines.append(f"🔑 <b>رمز التحقق:</b> <code>{esc(code)}</code>")
                    await self.tg.send(
                        chat_id,
                        "\n".join(lines),
                        reply_markup={
                            "inline_keyboard": [
                                [{"text": "📖 قراءة", "callback_data": f"read:{message_id}"}],
                                [{"text": "⏹ إيقاف المراقبة", "callback_data": "cancel"}],
                            ]
                        },
                    )
                return
            await self.tg.send(chat_id, "⏹ انتهت مدة المراقبة دون رسائل جديدة.")
        except asyncio.CancelledError:
            raise
        except Exception:
            LOG.exception("watch loop failed chat=%s", chat_id)
            try:
                await self.tg.send(
                    chat_id,
                    "⚠️ توقفت المراقبة بسبب خطأ غير متوقع. يمكنك تشغيلها من جديد.",
                )
            except Exception:
                LOG.exception("could not report watch failure chat=%s", chat_id)
        finally:
            if self.watchers.get(chat_id) is asyncio.current_task():
                self.watchers.pop(chat_id, None)

    async def cancel(self, chat_id: int) -> None:
        self.pending_phone_updates.discard(chat_id)
        task = self.watchers.pop(chat_id, None)
        if task:
            task.cancel()
            await self.tg.send(chat_id, "⏹ تم إيقاف المراقبة.")
        else:
            await self.tg.send(chat_id, "لا توجد مراقبة نشطة.", reply_markup=MAIN_KEYBOARD)

    async def domains(self, chat_id: int, message_id: int | None = None) -> None:
        try:
            domains = await self.platform.domains()
        except PlatformError as exc:
            await self.tg.send(chat_id, f"⚠️ تعذر جلب النطاقات: {esc(exc)}")
            return
        if not domains:
            await self.tg.send(chat_id, "⚠️ لا يوجد نطاق متاح حاليًا.")
            return
        rows = [
            [{"text": domain[:50], "callback_data": f"newdom:{index}"}]
            for index, domain in enumerate(domains[:8], 1)
        ]
        rows.append([{"text": "🎲 عنوان عشوائي", "callback_data": "new"}])
        await self._send_or_edit(
            chat_id,
            message_id,
            "🌐 <b>النطاقات المتاحة</b>\n"
            "اضغط على نطاق لإنشاء عنوان عشوائي عليه، أو استخدم:\n"
            "<code>/new name@domain</code>\n\n"
            + "\n".join(f"• <code>{esc(domain)}</code>" for domain in domains[:20]),
            reply_markup={"inline_keyboard": rows},
        )

    async def on_callback(self, callback: dict[str, Any]) -> None:
        callback_id = callback.get("id")
        data = str(callback.get("data") or "")
        message = callback.get("message") or {}
        chat_id = int((message.get("chat") or {}).get("id") or 0)
        message_id = int(message.get("message_id") or 0)
        user = callback.get("from") or {}
        LOG.info("callback chat=%s user=%s data=%s", chat_id, user.get("id"), data)
        if callback_id:
            await self.tg.answer(callback_id)
        if not chat_id:
            return
        if not await self._rate_limited(chat_id, "callbacks", CALLBACK_LIMIT, 60):
            return
        try:
            if data in {"menu", "start"}:
                await self.start(chat_id)
            elif data == "new":
                await self.new_mailbox(chat_id, None)
            elif data == "accounts":
                await self.accounts(chat_id, message_id)
            elif data == "domains":
                await self.domains(chat_id, message_id)
            elif data == "messages":
                await self.messages(chat_id, 0, message_id)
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
                await self.profile(chat_id, int(user.get("id") or 0))
            elif data == "export":
                await self.export_data(chat_id, int(user.get("id") or 0))
            elif data == "privacy":
                await self.privacy(chat_id, int(user.get("id") or 0))
            elif data == "reg:phone":
                await self.phone(chat_id, int(user.get("id") or 0))
            elif data == "reg:delete":
                await self.delete_account(chat_id, int(user.get("id") or 0), "", message_id)
            elif data == "reg:delete:confirm":
                await self._delete_account_data(chat_id, int(user.get("id") or 0))
            elif data.startswith("messages:"):
                try:
                    page = int(data.split(":", 1)[1])
                except ValueError:
                    page = 0
                await self.messages(chat_id, page, message_id)
            elif data.startswith("read:"):
                await self.read(chat_id, data.split(":", 1)[1], message_id)
            elif data.startswith("attlist:"):
                await self.attachments(chat_id, data.split(":", 1)[1], message_id)
            elif data.startswith("att:"):
                parts = data.split(":", 2)
                if len(parts) == 3:
                    await self.attachment(chat_id, parts[1], parts[2], message_id)
            elif data.startswith("delete:"):
                await self.delete(chat_id, data.split(":", 1)[1], message_id)
            elif data.startswith("acct:"):
                await self.switch_account(chat_id, data.split(":", 1)[1])
            elif data.startswith("acctdel:"):
                await self.confirm_remove_account(chat_id, data.split(":", 1)[1])
            elif data.startswith("acctdelok:"):
                await self._delete_account(chat_id, data.split(":", 1)[1], message_id)
            elif data.startswith("newdom:"):
                index = data.split(":", 1)[1]
                try:
                    domains = await self.platform.domains()
                    domain = domains[int(index) - 1]
                except (PlatformError, ValueError, IndexError):
                    await self._send_or_edit(chat_id, message_id, "⚠️ النطاق غير متاح.")
                else:
                    await self.new_mailbox(chat_id, None, domain=domain, message_id=message_id)
            elif data == "watch":
                await self.watch(chat_id)
            elif data == "cancel":
                await self.cancel(chat_id)
            elif data == "site":
                await self.site(chat_id)
            elif data == "apk":
                await self.apk(chat_id)
            elif data == "apkfile":
                await self.apk_file(chat_id)
            elif data == "status":
                await self.status(chat_id)
            elif data in {"admin", "admin:refresh", "admin:logs"} or data.startswith(("deploy:", "logs:")):
                await self._send_or_edit(
                    chat_id,
                    message_id,
                    "ℹ️ أُزيل قسم الإدارة من البوت. النشر والإدارة من لوحة الويب فقط.",
                )
            elif message_id:
                await self.tg.edit(chat_id, message_id, "تم.")
        except Exception:
            LOG.exception("callback failed: %s", data)
            await self.tg.send(chat_id, "⚠️ حدث خطأ أثناء تنفيذ العملية.")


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
