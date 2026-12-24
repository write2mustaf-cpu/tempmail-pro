"""Telegram bot wired to the existing TempMail Pro platform services.

It uses the same public API as the website and Android client:
mailboxes come from /api/v1/mail, deployments from /api/v1/deployments,
and status/link data from /api/v1/platform.
"""
from __future__ import annotations

import asyncio
import html
import json
import logging
import os
import re
import secrets
import time
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parents[2]
STATE_DIR = ROOT / "platform" / "state"
ENV_FILE = STATE_DIR / "telegram.env"
SESSIONS_FILE = STATE_DIR / "telegram_sessions.json"
OFFSET_FILE = STATE_DIR / "telegram_offset.json"

LOG = logging.getLogger("tempmailpro.bot")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)

CODE_RE = re.compile(
    r"(?i)(?:code|otp|pin|verification|verify|passcode|رمز|كود|التحقق|تحقق)[^0-9]{0,24}(\d{4,8})"
    r"|\b(\d{6})\b"
)
ALIAS_RE = re.compile(r"^[a-zA-Z0-9._-]{3,24}$")
PREFERRED_DOMAINS = ("euploading.com", "punkproof.com", "deltajohnsons.com", "mail.tm")

MAIN_KEYBOARD = {
    "keyboard": [
        [{"text": "📥 صندوق جديد"}, {"text": "📨 الرسائل"}],
        [{"text": "🌐 الموقع"}, {"text": "📱 التطبيق"}, {"text": "🩺 الحالة"}],
    ],
    "resize_keyboard": True,
    "is_persistent": True,
}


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


def detect_code(*values: Any) -> str | None:
    text = " ".join(strip_html(value) for value in values if value)
    match = CODE_RE.search(text)
    if not match:
        return None
    return match.group(1) or match.group(2)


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
            headers={"Accept": "application/json", "User-Agent": "TempMailPro-Telegram/1.0"},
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
        try:
            response = await self.client.request(method, path, headers=headers, **kwargs)
        except httpx.HTTPError as exc:
            raise PlatformError(f"تعذر الوصول إلى المنصة: {exc}", 0) from exc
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

    async def deploy(self, target: str) -> dict[str, Any]:
        if target == "all":
            return await self.request("POST", "/api/v1/deployments", json={})
        return await self.request("POST", f"/api/v1/deployments/{target}", json={})

    async def deployment(self, deployment_id: int) -> dict[str, Any]:
        return await self.request("GET", f"/api/v1/deployments/{deployment_id}")

    async def deployment_logs(self, deployment_id: int) -> str:
        return str(await self.request("GET", f"/api/v1/deployments/{deployment_id}/logs"))

    async def domains(self) -> list[str]:
        payload = await self.request("GET", "/api/v1/mail/domains?page=1")
        return [
            str(item.get("domain") if isinstance(item, dict) else item)
            for item in members(payload)
            if (item.get("domain") if isinstance(item, dict) else item)
        ]

    async def create_mailbox(self, alias: str | None) -> dict[str, str]:
        domains = await self.domains()
        if not domains:
            raise PlatformError("لا يوجد نطاق بريد متاح حاليًا", 502)
        local = alias or random_local()
        if not ALIAS_RE.fullmatch(local):
            raise PlatformError("الاسم يجب أن يكون 3-24 حرفًا/رقمًا أو . _ -", 422)
        domain = next((item for item in PREFERRED_DOMAINS if item in domains), secrets.choice(domains))
        address = f"{local}@{domain}".lower()
        password = secrets.token_urlsafe(24)
        created = await self.request(
            "POST",
            "/api/v1/mail/accounts",
            json={"address": address, "password": password},
        )
        address = str(created.get("address") or address)
        session = await self.request(
            "POST",
            "/api/v1/mail/token",
            json={"address": address, "password": password},
        )
        token = str(session.get("token") or "")
        if not token:
            raise PlatformError("تعذر إنشاء جلسة للصندوق", 502)
        return {"address": address, "password": password, "token": token}

    async def messages(self, token: str) -> list[dict[str, Any]]:
        return members(await self.request("GET", "/api/v1/mail/messages", token=token))

    async def message(self, token: str, message_id: str) -> dict[str, Any]:
        return await self.request("GET", f"/api/v1/mail/messages/{message_id}", token=token)

    async def delete_message(self, token: str, message_id: str) -> None:
        await self.request("DELETE", f"/api/v1/mail/messages/{message_id}", token=token)

    async def delete_mailbox(self, token: str, address: str) -> None:
        await self.request("DELETE", f"/api/v1/mail/accounts/{address}", token=token)


class Sessions:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.lock = asyncio.Lock()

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
            return self._read().get(str(chat_id))

    async def put(self, chat_id: int, value: dict[str, Any]) -> None:
        async with self.lock:
            data = self._read()
            data[str(chat_id)] = {**value, "updatedAt": int(time.time())}
            self._write(data)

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
        self.client = httpx.AsyncClient(timeout=httpx.Timeout(70.0, connect=10.0))

    async def close(self) -> None:
        await self.client.aclose()

    async def call(self, method: str, **payload: Any) -> Any:
        payload = {key: value for key, value in payload.items() if value is not None}
        response = await self.client.post(
            f"https://api.telegram.org/bot{self.token}/{method}",
            json=payload,
        )
        try:
            data = response.json()
        except ValueError as exc:
            raise RuntimeError(f"Telegram returned HTTP {response.status_code}") from exc
        if not data.get("ok"):
            raise RuntimeError(str(data.get("description") or "Telegram API error"))
        return data.get("result")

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

    async def typing(self, chat_id: int) -> None:
        try:
            await self.call("sendChatAction", chat_id=chat_id, action="typing")
        except RuntimeError:
            pass


class Bot:
    def __init__(
        self,
        telegram: Telegram,
        platform: Platform,
        sessions: Sessions,
        offset_store: OffsetStore | None = None,
    ) -> None:
        self.tg = telegram
        self.platform = platform
        self.sessions = sessions
        self.offset_store = offset_store or OffsetStore()
        self.admins = {
            value
            for value in re.split(r"[\s,]+", os.environ.get("TELEGRAM_ADMIN_IDS", ""))
            if value.strip()
        }
        self.tasks: set[asyncio.Task[Any]] = set()

    def is_admin(self, user_id: Any, chat_id: Any) -> bool:
        return str(user_id) in self.admins or str(chat_id) in self.admins

    async def run(self) -> None:
        me = await self.tg.call("getMe")
        LOG.info("Telegram bot @%s connected", me.get("username"))
        await self.configure()
        offset = self.offset_store.get()
        while True:
            try:
                updates = await self.tg.call(
                    "getUpdates",
                    offset=offset,
                    timeout=30,
                    allowed_updates=["message", "callback_query"],
                )
                for update in updates or []:
                    offset = max(offset, int(update.get("update_id", 0)) + 1)
                    try:
                        await self.dispatch(update)
                    except Exception:
                        LOG.exception("failed to handle update %s", update.get("update_id"))
                    try:
                        self.offset_store.set(offset)
                    except OSError as exc:
                        LOG.warning("could not persist update offset: %s", exc)
            except Exception as exc:
                LOG.warning("polling failed: %s", exc)
                await asyncio.sleep(4)

    async def configure(self) -> None:
        commands = [
            {"command": "start", "description": "بدء البوت"},
            {"command": "new", "description": "إنشاء صندوق بريد جديد"},
            {"command": "messages", "description": "عرض الرسائل"},
            {"command": "status", "description": "حالة الخدمات"},
            {"command": "site", "description": "رابط الموقع"},
            {"command": "apk", "description": "رابط تطبيق Android"},
            {"command": "deploy", "description": "نشر خدمة (للمشرف)"},
            {"command": "help", "description": "المساعدة"},
        ]
        try:
            await self.tg.call("setMyCommands", commands=commands)
        except RuntimeError as exc:
            LOG.warning("setMyCommands failed: %s", exc)

    async def dispatch(self, update: dict[str, Any]) -> None:
        if "message" in update:
            await self.on_message(update["message"])
        elif "callback_query" in update:
            await self.on_callback(update["callback_query"])

    async def on_message(self, message: dict[str, Any]) -> None:
        text = (message.get("text") or "").strip()
        chat_id = int(message["chat"]["id"])
        user = message.get("from") or {}
        if not text:
            return

        if text.startswith("/"):
            command, _, rest = text.partition(" ")
            LOG.info("message chat=%s user=%s command=%s", chat_id, user.get("id"), command)
            command = command.split("@", 1)[0].lstrip("/").lower()
            rest = rest.strip()
            await self.command(chat_id, user, command, rest)
            return

        labels = {
            "📥 صندوق جديد": "new",
            "📨 الرسائل": "messages",
            "🌐 الموقع": "site",
            "📱 التطبيق": "apk",
            "🩺 الحالة": "status",
            "🔄 تحديث": "messages",
        }
        command = labels.get(text)
        if command:
            await self.command(chat_id, user, command, "")
            return
        await self.tg.send(chat_id, "استخدم الأزرار أو أرسل /help.", reply_markup=MAIN_KEYBOARD)

    async def command(self, chat_id: int, user: dict[str, Any], command: str, rest: str) -> None:
        if command in {"start", "help"}:
            await self.start(chat_id)
        elif command == "id":
            await self.tg.send(
                chat_id,
                "🆔 <b>بياناتك</b>\n"
                f"Chat ID: <code>{chat_id}</code>\n"
                f"User ID: <code>{user.get('id')}</code>\n"
                f"Username: @{esc(user.get('username') or '—')}\n\n"
                "لتفعيل أوامر النشر أضف الـUser ID إلى <code>TELEGRAM_ADMIN_IDS</code>.",
            )
        elif command == "status":
            await self.status(chat_id)
        elif command == "site":
            await self.site(chat_id)
        elif command == "apk":
            await self.apk(chat_id)
        elif command == "backend":
            await self.backend(chat_id)
        elif command in {"new", "mail"}:
            await self.new_mailbox(chat_id, rest or None)
        elif command == "inbox":
            await self.inbox(chat_id)
        elif command == "messages":
            await self.messages(chat_id)
        elif command == "read":
            await self.read(chat_id, rest)
        elif command == "delete":
            await self.delete(chat_id, rest)
        elif command == "deploy":
            await self.deploy(chat_id, user, rest)
        elif command == "logs":
            await self.logs(chat_id, user, rest)
        else:
            await self.tg.send(chat_id, "أمر غير معروف. أرسل /help.", reply_markup=MAIN_KEYBOARD)

    async def start(self, chat_id: int) -> None:
        await self.tg.send(
            chat_id,
            "👋 <b>TempMail Pro</b>\n"
            "بوت الصندوق المؤقت، مرتبط بنفس خدمات الموقع والتطبيق.\n\n"
            "• <b>صندوق جديد</b> — عنوان بريد مؤقت.\n"
            "• <b>الرسائل</b> — عرض الوارد ورمز التحقق.\n"
            "• <b>الموقع / التطبيق</b> — روابط الوصول المباشرة.\n"
            "• <b>الحالة</b> — صحة المنصة والخدمة الخلفية.\n\n"
            "استخدم الأزرار أدناه.",
            reply_markup=MAIN_KEYBOARD,
        )

    async def _link(self, chat_id: int, label: str, url: str) -> None:
        await self.tg.send(chat_id, f"{label}\n<code>{esc(url)}</code>")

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
            await self._link(chat_id, "📱 <b>تطبيق Android</b>", info.get("android", {}).get("url"))
        except PlatformError as exc:
            await self.tg.send(chat_id, f"⚠️ {esc(exc)}")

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

    async def new_mailbox(self, chat_id: int, alias: str | None) -> None:
        await self.tg.typing(chat_id)
        try:
            mailbox = await self.platform.create_mailbox(alias)
        except PlatformError as exc:
            await self.tg.send(chat_id, f"⚠️ تعذر إنشاء الصندوق: {esc(exc)}")
            return
        await self.sessions.put(chat_id, mailbox)
        await self.tg.send(
            chat_id,
            "📬 <b>صندوقك الجديد</b>\n\n"
            f"<code>{esc(mailbox['address'])}</code>\n\n"
            "أرسل الرسائل إلى هذا العنوان، ثم اضغط «الرسائل».",
            reply_markup={
                "inline_keyboard": [
                    [{"text": "📨 عرض الرسائل", "callback_data": "messages"}],
                    [{"text": "🔄 صندوق جديد", "callback_data": "new"}],
                ]
            },
        )

    async def inbox(self, chat_id: int) -> None:
        session = await self.sessions.get(chat_id)
        if not session:
            await self.new_mailbox(chat_id, None)
            return
        await self.tg.send(
            chat_id,
            "📬 <b>صندوقك الحالي</b>\n"
            f"<code>{esc(session.get('address'))}</code>",
            reply_markup={
                "inline_keyboard": [
                    [{"text": "📨 الرسائل", "callback_data": "messages"}],
                    [{"text": "🔄 صندوق جديد", "callback_data": "new"}],
                ]
            },
        )

    async def messages(self, chat_id: int) -> None:
        session = await self.sessions.get(chat_id)
        if not session:
            await self.tg.send(chat_id, "لا يوجد صندوق بعد. أنشئ صندوقًا أولًا.", reply_markup=MAIN_KEYBOARD)
            return
        await self.tg.typing(chat_id)
        try:
            items = await self.platform.messages(session["token"])
        except PlatformError as exc:
            if exc.status == 401:
                await self.sessions.delete(chat_id)
                await self.tg.send(chat_id, "انتهت جلسة الصندوق. أنشئ صندوقًا جديدًا.", reply_markup=MAIN_KEYBOARD)
            else:
                await self.tg.send(chat_id, f"⚠️ تعذر جلب الرسائل: {esc(exc)}")
            return
        if not items:
            await self.tg.send(
                chat_id,
                "📭 <b>لا رسائل بعد</b>\n"
                f"العنوان: <code>{esc(session['address'])}</code>",
                reply_markup={"inline_keyboard": [[{"text": "🔄 تحديث", "callback_data": "messages"}]]},
            )
            return
        await self.sessions.put(chat_id, session)
        lines = ["📨 <b>الرسائل</b>", f"<code>{esc(session['address'])}</code>", ""]
        rows: list[list[dict[str, str]]] = []
        for item in items[:12]:
            subject = str(item.get("subject") or "(بدون موضوع)")
            sender = (item.get("from") or {}).get("address") or ""
            lines.append(f"• <b>{esc(subject)}</b>\n  {esc(sender)}")
            rows.append([{"text": f"📖 {subject[:32]}", "callback_data": f"read:{item.get('id')}"}])
        rows.append([{"text": "🔄 تحديث", "callback_data": "messages"}])
        await self.tg.send(chat_id, "\n".join(lines), reply_markup={"inline_keyboard": rows})

    async def read(self, chat_id: int, message_id: str) -> None:
        message_id = message_id.strip()
        if not message_id:
            await self.tg.send(chat_id, "أرسل: <code>/read MESSAGE_ID</code>")
            return
        session = await self.sessions.get(chat_id)
        if not session:
            await self.tg.send(chat_id, "لا يوجد صندوق بعد. أرسل /new.")
            return
        await self.tg.typing(chat_id)
        try:
            message = await self.platform.message(session["token"], message_id)
        except PlatformError as exc:
            await self.tg.send(chat_id, f"⚠️ تعذر قراءة الرسالة: {esc(exc)}")
            return
        sender = message.get("from") or {}
        body = strip_html(message.get("text") or message.get("html") or message.get("body"))
        code = detect_code(body, message.get("subject"), message.get("intro"))
        lines = [
            f"📖 <b>{esc(message.get('subject') or '(بدون موضوع)')}</b>",
            f"من: {esc(sender.get('name') or '')} <code>{esc(sender.get('address') or '')}</code>",
        ]
        if code:
            lines.append(f"🔑 رمز التحقق: <code>{esc(code)}</code>")
        lines += ["", esc(clip(body, 2600))]
        await self.tg.send(
            chat_id,
            "\n".join(lines),
            reply_markup={
                "inline_keyboard": [
                    [{"text": "🔄 تحديث", "callback_data": f"read:{message_id}"}],
                    [{"text": "🗑 حذف الرسالة", "callback_data": f"delete:{message_id}"}],
                ]
            },
        )

    async def delete(self, chat_id: int, message_id: str) -> None:
        message_id = message_id.strip()
        if not message_id:
            await self.tg.send(chat_id, "أرسل: <code>/delete MESSAGE_ID</code>")
            return
        session = await self.sessions.get(chat_id)
        if not session:
            await self.tg.send(chat_id, "لا يوجد صندوق بعد.")
            return
        try:
            await self.platform.delete_message(session["token"], message_id)
        except PlatformError as exc:
            await self.tg.send(chat_id, f"⚠️ تعذر الحذف: {esc(exc)}")
            return
        await self.tg.send(chat_id, "🗑 تم حذف الرسالة.", reply_markup={"inline_keyboard": [[{"text": "📨 الرسائل", "callback_data": "messages"}]]})

    async def deploy(self, chat_id: int, user: dict[str, Any], rest: str) -> None:
        if not self.is_admin(user.get("id"), chat_id):
            await self.tg.send(
                chat_id,
                "🔒 أوامر النشر للمشرف فقط.\n"
                f"User ID الخاص بك: <code>{esc(user.get('id'))}</code>\n"
                "أضفه إلى <code>TELEGRAM_ADMIN_IDS</code> ثم أعد تشغيل البوت.",
            )
            return
        target = (rest or "all").strip().lower()
        if target not in {"web", "android", "backend", "all"}:
            await self.tg.send(chat_id, "الهدف يجب أن يكون: web أو android أو backend أو all.")
            return
        await self.tg.typing(chat_id)
        try:
            result = await self.platform.deploy(target)
        except PlatformError as exc:
            await self.tg.send(chat_id, f"⚠️ تعذر بدء النشر: {esc(exc)}")
            return
        deployments = result.get("deployments") if isinstance(result, dict) else None
        records = deployments or [result.get("deployment", result)]
        lines = ["🚀 <b>بدأ النشر</b>"]
        for record in records:
            if not isinstance(record, dict):
                continue
            lines.append(f"#{esc(record.get('id'))} — {esc(record.get('target'))} ({esc(record.get('status'))})")
            task = asyncio.create_task(self.watch_deployment(chat_id, int(record["id"])))
            self.tasks.add(task)
            task.add_done_callback(self.tasks.discard)
        await self.tg.send(chat_id, "\n".join(lines))

    async def watch_deployment(self, chat_id: int, deployment_id: int) -> None:
        for _ in range(180):
            await asyncio.sleep(4)
            try:
                record = await self.platform.deployment(deployment_id)
            except PlatformError:
                continue
            status = str(record.get("status") or "")
            if status in {"success", "failed", "cancelled"}:
                emoji = "✅" if status == "success" else "❌"
                lines = [
                    f"{emoji} <b>انتهى النشر #{deployment_id}</b>",
                    f"الهدف: {esc(record.get('target'))}",
                    f"الحالة: <b>{esc(status)}</b>",
                    f"المرحلة: {esc(record.get('stage'))}",
                ]
                if record.get("public_url"):
                    lines.append(f"الرابط: <code>{esc(record.get('public_url'))}</code>")
                if record.get("detail"):
                    lines.append(esc(clip(str(record["detail"]), 500)))
                await self.tg.send(chat_id, "\n".join(lines))
                return

    async def logs(self, chat_id: int, user: dict[str, Any], rest: str) -> None:
        if not self.is_admin(user.get("id"), chat_id):
            await self.tg.send(chat_id, "🔒 سجلات النشر للمشرف فقط.")
            return
        try:
            deployment_id = int(rest.strip())
        except ValueError:
            await self.tg.send(chat_id, "أرسل: <code>/logs DEPLOYMENT_ID</code>")
            return
        try:
            content = await self.platform.deployment_logs(deployment_id)
        except PlatformError as exc:
            await self.tg.send(chat_id, f"⚠️ {esc(exc)}")
            return
        await self.tg.send(chat_id, f"📜 <b>سجل #{deployment_id}</b>\n<pre>{esc(clip(content, 3500))}</pre>")

    async def on_callback(self, callback: dict[str, Any]) -> None:
        callback_id = callback.get("id")
        data = str(callback.get("data") or "")
        message = callback.get("message") or {}
        chat_id = int((message.get("chat") or {}).get("id") or 0)
        message_id = int(message.get("message_id") or 0)
        user = callback.get("from") or {}
        LOG.info("callback chat=%s user=%s data=%s", chat_id, user.get("id"), data)
        await self.tg.answer(callback_id)
        if not chat_id:
            return
        try:
            if data == "new":
                await self.new_mailbox(chat_id, None)
            elif data == "messages":
                await self.messages(chat_id)
            elif data.startswith("read:"):
                await self.read(chat_id, data.split(":", 1)[1])
            elif data.startswith("delete:"):
                await self.delete(chat_id, data.split(":", 1)[1])
            elif data.startswith("deploy:"):
                await self.deploy(chat_id, user, data.split(":", 1)[1])
            elif data == "site":
                await self.site(chat_id)
            elif data == "apk":
                await self.apk(chat_id)
            elif data == "status":
                await self.status(chat_id)
            elif message_id:
                await self.tg.edit(chat_id, message_id, "تم.")
        except Exception:
            LOG.exception("callback failed: %s", data)
            await self.tg.send(chat_id, "⚠️ حدث خطأ أثناء تنفيذ العملية.")


async def main() -> None:
    load_env()
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        raise SystemExit("TELEGRAM_BOT_TOKEN is required")
    platform_url = os.environ.get("PLATFORM_INTERNAL_URL", "http://127.0.0.1:12000").strip()
    sessions = Sessions(SESSIONS_FILE)
    telegram = Telegram(token)
    platform = Platform(platform_url)
    bot = Bot(telegram, platform, sessions, OffsetStore())
    try:
        await bot.run()
    finally:
        await telegram.close()
        await platform.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
