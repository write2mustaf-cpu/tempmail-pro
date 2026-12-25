import asyncio
import json
import stat
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

import httpx

from platform.bot import main as bot


class TextHelpersTest(unittest.TestCase):
    def test_detects_code_after_english_keyword(self):
        self.assertEqual(bot.detect_code("Your verification code is 481920"), "481920")

    def test_detects_code_after_arabic_keyword(self):
        self.assertEqual(bot.detect_code("رمز التحقق: 123456"), "123456")

    def test_detects_four_digit_pin(self):
        self.assertEqual(bot.detect_code("PIN 9876"), "9876")

    def test_returns_none_without_digits(self):
        self.assertIsNone(bot.detect_code("No code in this message"))

    def test_strips_tags_scripts_and_entities(self):
        value = "Hello <b>world</b> &amp; <script>bad()</script> ok"
        self.assertEqual(bot.strip_html(value), "Hello world & ok")

    def test_strips_html_from_list(self):
        self.assertEqual(bot.strip_html(["<p>one</p>", "two"]), "one two")

    def test_clip_keeps_short_text(self):
        self.assertEqual(bot.clip("short", 10), "short")

    def test_clip_shortens_long_text(self):
        result = bot.clip("x" * 20, 10)
        self.assertEqual(len(result), 10)
        self.assertTrue(result.endswith("…"))


class MembersTest(unittest.TestCase):
    def test_accepts_plain_list_and_filters_non_dicts(self):
        self.assertEqual(bot.members([{"id": 1}, "bad", None]), [{"id": 1}])

    def test_accepts_hydra_member(self):
        self.assertEqual(bot.members({"hydra:member": [{"id": 2}]}), [{"id": 2}])

    def test_accepts_messages_key(self):
        self.assertEqual(bot.members({"messages": [{"id": 3}]}), [{"id": 3}])

    def test_returns_empty_for_unknown_payload(self):
        self.assertEqual(bot.members(None), [])


class OffsetStoreTest(unittest.TestCase):
    def test_round_trip_and_private_permissions(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "offset.json"
            store = bot.OffsetStore(path)
            self.assertEqual(store.get(), 0)
            store.set(4242)
            self.assertEqual(store.get(), 4242)
            self.assertEqual(json.loads(path.read_text()), {"offset": 4242})
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)

    def test_invalid_file_resets_to_zero(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "offset.json"
            path.write_text("not json")
            self.assertEqual(bot.OffsetStore(path).get(), 0)

    def test_negative_offset_is_clamped(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "offset.json"
            path.write_text(json.dumps({"offset": -9}))
            self.assertEqual(bot.OffsetStore(path).get(), 0)


class SessionsTest(unittest.IsolatedAsyncioTestCase):
    async def test_put_get_and_delete_session(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sessions.json"
            sessions = bot.Sessions(path)
            await sessions.put(7, {"address": "a@example.test", "token": "secret"})
            self.assertEqual((await sessions.get(7))["address"], "a@example.test")
            self.assertIn("updatedAt", await sessions.get(7))
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
            await sessions.delete(7)
            self.assertIsNone(await sessions.get(7))




class AddressTest(unittest.TestCase):
    def test_bare_alias(self):
        self.assertEqual(bot.split_address(" User.Test "), ("user.test", None))

    def test_full_address(self):
        self.assertEqual(bot.split_address("Name@Example.COM"), ("name", "example.com"))

    def test_rejects_invalid_addresses(self):
        for value in ("", "a@b@c", "ab", "a@bad_domain", "a@localhost"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                bot.split_address(value)

class InstanceLockTest(unittest.TestCase):
    def test_second_lock_is_rejected(self):
        previous = bot.LOCK_FILE
        try:
            with tempfile.TemporaryDirectory() as tmp:
                bot.LOCK_FILE = Path(tmp) / "bot.lock"
                handle = bot.acquire_instance_lock()
                try:
                    with self.assertRaises(SystemExit):
                        bot.acquire_instance_lock()
                finally:
                    handle.close()
                self.assertEqual(stat.S_IMODE(bot.LOCK_FILE.stat().st_mode), 0o600)
        finally:
            bot.LOCK_FILE = previous


class RateLimiterTest(unittest.TestCase):
    def test_fixed_window_and_retry(self):
        now = [0.0]
        limiter = bot.RateLimiter(lambda: now[0])
        self.assertEqual(limiter.allow("chat", 2, 10), (True, 0))
        self.assertEqual(limiter.allow("chat", 2, 10), (True, 0))
        self.assertEqual(limiter.allow("chat", 2, 10), (False, 10))
        now[0] = 10.0
        self.assertEqual(limiter.allow("chat", 2, 10), (True, 0))

    def test_keys_are_independent(self):
        limiter = bot.RateLimiter(lambda: 0.0)
        self.assertTrue(limiter.allow("a", 1, 10)[0])
        self.assertTrue(limiter.allow("b", 1, 10)[0])

    def test_key_store_is_bounded(self):
        limiter = bot.RateLimiter(lambda: 0.0)
        for index in range(bot.MAX_RATE_KEYS + 20):
            limiter.allow(f"chat-{index}", 1, 10)
        self.assertLessEqual(len(limiter._hits), bot.MAX_RATE_KEYS)


class TelegramRetryTest(unittest.IsolatedAsyncioTestCase):
    class Response:
        def __init__(self, status: int, payload: dict):
            self.status_code = status
            self.payload = payload

        def json(self):
            return self.payload

    class Client:
        def __init__(self, responses=None, error: Exception | None = None):
            self.responses = list(responses or [])
            self.error = error
            self.calls = 0

        async def post(self, url, **kwargs):
            self.calls += 1
            if self.error is not None:
                raise self.error
            return self.responses.pop(0)

        async def aclose(self):
            return None

    async def asyncSetUp(self):
        self.telegram = bot.Telegram("123456:UNIT-SECRET")
        await self.telegram.client.aclose()

    async def test_retries_429_then_succeeds(self):
        self.telegram.client = self.Client(
            [
                self.Response(
                    429,
                    {
                        "ok": False,
                        "error_code": 429,
                        "description": "Too Many Requests",
                        "parameters": {"retry_after": 2},
                    },
                ),
                self.Response(200, {"ok": True, "result": {"id": 1}}),
            ]
        )
        with patch.object(bot.asyncio, "sleep", new=AsyncMock()) as sleep:
            result = await self.telegram.call("getMe")
        self.assertEqual(result, {"id": 1})
        self.assertEqual(self.telegram.client.calls, 2)
        sleep.assert_awaited_once_with(2.0)

    async def test_non_retryable_error_is_not_repeated(self):
        self.telegram.client = self.Client(
            [self.Response(400, {"ok": False, "error_code": 400, "description": "Bad Request"})]
        )
        with self.assertRaises(RuntimeError):
            await self.telegram.call("getMe")
        self.assertEqual(self.telegram.client.calls, 1)

    async def test_transport_error_redacts_token(self):
        token = self.telegram.token
        self.telegram.client = self.Client(
            error=httpx.ConnectError(f"failed https://api.telegram.org/bot{token}/getMe")
        )
        with self.assertRaises(RuntimeError) as raised:
            await self.telegram.call("getMe")
        self.assertNotIn(token, str(raised.exception))


class MultiAccountSessionsTest(unittest.IsolatedAsyncioTestCase):
    async def test_legacy_entry_is_migrated_and_extended(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sessions.json"
            path.write_text(
                json.dumps(
                    {
                        "7": {
                            "address": "first@example.test",
                            "password": "p",
                            "token": "t1",
                            "updatedAt": 100,
                        }
                    }
                )
            )
            sessions = bot.Sessions(path)
            self.assertEqual((await sessions.get(7))["address"], "first@example.test")
            await sessions.put(
                7, {"address": "second@example.test", "password": "p", "token": "t2"}
            )
            stored = json.loads(path.read_text())["7"]
            self.assertEqual(stored["active"], "second@example.test")
            self.assertEqual(set(stored["accounts"]), {"first@example.test", "second@example.test"})
            self.assertEqual(len(await sessions.all(7)), 2)

    async def test_switch_and_remove_active_account(self):
        with tempfile.TemporaryDirectory() as tmp:
            sessions = bot.Sessions(Path(tmp) / "sessions.json")
            await sessions.put(1, {"address": "a@x.test", "password": "p", "token": "ta"})
            await sessions.put(1, {"address": "b@x.test", "password": "p", "token": "tb"})
            self.assertEqual((await sessions.get(1))["address"], "b@x.test")
            selected = await sessions.activate(1, "1")
            self.assertEqual(selected["address"], "a@x.test")
            active = await sessions.remove(1, "a@x.test")
            self.assertEqual(active["address"], "b@x.test")
            self.assertIsNone(await sessions.remove(1, "b@x.test"))
            self.assertIsNone(await sessions.get(1))

    async def test_resolve_rejects_ambiguous_prefix(self):
        with tempfile.TemporaryDirectory() as tmp:
            sessions = bot.Sessions(Path(tmp) / "sessions.json")
            await sessions.put(1, {"address": "same1@x.test", "password": "p", "token": "a"})
            await sessions.put(1, {"address": "same2@x.test", "password": "p", "token": "b"})
            accounts = await sessions.all(1)
            self.assertIsNone(bot.Sessions.resolve(accounts, "same"))

    async def test_account_cap_is_enforced_for_new_addresses(self):
        with tempfile.TemporaryDirectory() as tmp:
            sessions = bot.Sessions(Path(tmp) / "sessions.json")
            for index in range(bot.MAX_ACCOUNTS):
                await sessions.put(
                    1,
                    {
                        "address": f"box{index}@x.test",
                        "password": "p",
                        "token": f"t{index}",
                    },
                )
            with self.assertRaises(ValueError):
                await sessions.put(
                    1, {"address": "overflow@x.test", "password": "p", "token": "to"}
                )


class PlatformRetryTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.platform = bot.Platform("https://platform.test")
        await self.platform.client.aclose()

    async def asyncTearDown(self):
        await self.platform.client.aclose()

    async def test_get_retries_transient_errors_then_succeeds(self):
        calls = []

        def handler(request):
            calls.append(request.url.path)
            if len(calls) < 3:
                return httpx.Response(502, json={"detail": "temporarily down"})
            return httpx.Response(200, json={"ok": True})

        self.platform.client = httpx.AsyncClient(
            base_url="https://platform.test",
            transport=httpx.MockTransport(handler),
        )
        self.assertEqual(await self.platform.request("GET", "/health"), {"ok": True})
        self.assertEqual(len(calls), 3)

    async def test_post_does_not_retry(self):
        calls = []

        def handler(request):
            calls.append(request.url.path)
            return httpx.Response(502, json={"detail": "down"})

        self.platform.client = httpx.AsyncClient(
            base_url="https://platform.test",
            transport=httpx.MockTransport(handler),
        )
        with self.assertRaises(bot.PlatformError):
            await self.platform.request("POST", "/deploy")
        self.assertEqual(len(calls), 1)


class BotHandlersTest(unittest.IsolatedAsyncioTestCase):
    class Telegram:
        def __init__(self):
            self.sent = []
            self.edited = []
            self.documents = []
            self.calls = []

        async def send(self, chat_id, text, *, reply_markup=None):
            self.sent.append((chat_id, text, reply_markup))

        async def edit(self, chat_id, message_id, text, *, reply_markup=None):
            self.edited.append((chat_id, message_id, text, reply_markup))

        async def typing(self, chat_id, action="typing"):
            pass

        async def send_document(self, chat_id, path, caption="", mime=""):
            self.documents.append((chat_id, path, caption, mime))

        async def answer(self, callback_id, text=""):
            pass

        async def call(self, method, **payload):
            self.calls.append((method, payload))
            return True

    class Platform:
        def __init__(self):
            self.seen = []
            self.created = []
            self.deleted = []
            self.deleted_messages = []
            self.logins = []
            self.message_calls = 0
        async def login(self, address, password):
            self.logins.append((address, password))
            return "fresh-token"

        async def messages(self, token):
            return [
                {
                    "id": f"m{index}",
                    "subject": f"Code 12345{index}",
                    "from": {"address": "sender@example.test", "name": "Sender"},
                    "seen": index > 7,
                }
                for index in range(10)
            ]

        async def message(self, token, message_id):
            self.message_calls += 1
            return {
                "id": message_id,
                "subject": "Your verification code",
                "from": {"address": "sender@example.test", "name": "Sender"},
                "text": "Your code is 654321",
                "attachments": [
                    {
                        "filename": "code.txt",
                        "size": 5,
                        "contentType": "text/plain",
                        "downloadUrl": "https://example.test/api/v1/attachment?url=x",
                    }
                ],
            }

        async def mark_seen(self, token, message_id):
            self.seen.append(message_id)

        async def delete_message(self, token, message_id):
            self.deleted_messages.append(message_id)

        async def attachment(self, token, url):
            return b"hello", "text/plain"

        async def create_mailbox(self, alias, domain):
            self.created.append((alias, domain))
            return {
                "address": f"{alias or 'random'}@{domain or 'euploading.com'}",
                "password": "p",
                "token": "t",
            }

        async def delete_mailbox(self, token, address):
            self.deleted.append(address)

        async def domains(self):
            return ["euploading.com", "example.test"]

        async def release(self):
            return {"versionName": "1.10.0"}

        async def info(self):
            return {"site": {"url": "https://work-1-vhmserxphhsemrey.prod-runtime.all-hands.dev/site/"}}

    async def test_accounts_switch_and_inbox_rendering(self):
        with tempfile.TemporaryDirectory() as tmp:
            sessions = bot.Sessions(Path(tmp) / "sessions.json")
            await sessions.put(1, {"address": "a@x.test", "password": "p", "token": "ta"})
            await sessions.put(1, {"address": "b@x.test", "password": "p", "token": "tb"})
            telegram = self.Telegram()
            platform = self.Platform()
            handler = bot.Bot(
                telegram,
                platform,
                sessions,
                bot.OffsetStore(Path(tmp) / "offset.json"),
                bot.RegistrationStore(Path(tmp) / "registrations.db"),
            )
            await handler.accounts(1)
            self.assertIn("a@x.test", telegram.sent[-1][1])
            self.assertIn("acct:1", str(telegram.sent[-1][2]))
            await handler.switch_account(1, "1")
            self.assertEqual((await sessions.get(1))["address"], "a@x.test")
            await handler.messages(1, 0)
            text, markup = telegram.sent[-1][1], telegram.sent[-1][2]
            self.assertIn("123450", text)
            self.assertIn("1/2", text)
            self.assertIn("messages:1", str(markup))
            await handler.read(1, "m0")
            self.assertIn("654321", telegram.sent[-1][1])
            await asyncio.gather(*handler.tasks)
            self.assertEqual(platform.seen, ["m0"])
            await handler.read(1, "m0")
            self.assertEqual(platform.message_calls, 1)

    async def test_attachment_listing_and_delivery(self):
        with tempfile.TemporaryDirectory() as tmp:
            sessions = bot.Sessions(Path(tmp) / "sessions.json")
            await sessions.put(1, {"address": "a@x.test", "password": "p", "token": "ta"})
            telegram = self.Telegram()
            handler = bot.Bot(
                telegram,
                self.Platform(),
                sessions,
                bot.OffsetStore(Path(tmp) / "offset.json"),
                bot.RegistrationStore(Path(tmp) / "registrations.db"),
            )
            await handler.attachments(1, "m0")
            text, markup = telegram.sent[-1][1], telegram.sent[-1][2]
            self.assertIn("code.txt", str(markup))
            self.assertIn("att:m0:0", str(markup))
            await handler.attachment(1, "m0", "0")
            self.assertEqual(telegram.documents[-1][0], 1)
            self.assertEqual(telegram.documents[-1][3], "text/plain")

    async def test_clear_requires_confirmation_and_deletes_all(self):
        with tempfile.TemporaryDirectory() as tmp:
            sessions = bot.Sessions(Path(tmp) / "sessions.json")
            await sessions.put(1, {"address": "a@x.test", "password": "p", "token": "ta"})
            telegram = self.Telegram()
            platform = self.Platform()
            handler = bot.Bot(
                telegram,
                platform,
                sessions,
                bot.OffsetStore(Path(tmp) / "offset.json"),
                bot.RegistrationStore(Path(tmp) / "registrations.db"),
            )
            await handler.clear(1)
            self.assertEqual(platform.deleted_messages, [])
            self.assertIn("/clear confirm", telegram.sent[-1][1])
            await handler.clear(1, "confirm")
            self.assertEqual(len(platform.deleted_messages), 10)
            self.assertIn("10", telegram.sent[-1][1])

    async def test_expired_session_is_renewed_before_showing_inbox(self):
        class ExpiringPlatform(self.Platform):
            async def messages(self, token):
                if token == "old-token":
                    raise bot.PlatformError("expired", 401)
                return await super().messages(token)

        with tempfile.TemporaryDirectory() as tmp:
            sessions = bot.Sessions(Path(tmp) / "sessions.json")
            await sessions.put(1, {"address": "a@x.test", "password": "secret", "token": "old-token"})
            telegram = self.Telegram()
            platform = ExpiringPlatform()
            handler = bot.Bot(
                telegram,
                platform,
                sessions,
                bot.OffsetStore(Path(tmp) / "offset.json"),
                bot.RegistrationStore(Path(tmp) / "registrations.db"),
            )
            await handler.messages(1, 0)
            self.assertEqual(platform.logins, [("a@x.test", "secret")])
            self.assertEqual((await sessions.get(1))["token"], "fresh-token")
            self.assertIn("123450", telegram.sent[-1][1])

    async def test_mark_all_read_and_help(self):
        with tempfile.TemporaryDirectory() as tmp:
            sessions = bot.Sessions(Path(tmp) / "sessions.json")
            await sessions.put(1, {"address": "a@x.test", "password": "p", "token": "ta"})
            telegram = self.Telegram()
            platform = self.Platform()
            handler = bot.Bot(
                telegram,
                platform,
                sessions,
                bot.OffsetStore(Path(tmp) / "offset.json"),
                bot.RegistrationStore(Path(tmp) / "registrations.db"),
            )
            await handler.read_all(1)
            self.assertEqual(len(platform.seen), 8)
            self.assertIn("8", telegram.sent[-1][1])
            await handler.help(1)
            self.assertIn("/readall", telegram.sent[-1][1])

    async def test_message_search_and_unread_filters(self):
        with tempfile.TemporaryDirectory() as tmp:
            sessions = bot.Sessions(Path(tmp) / "sessions.json")
            await sessions.put(1, {"address": "a@x.test", "password": "p", "token": "ta"})
            telegram = self.Telegram()
            handler = bot.Bot(
                telegram,
                self.Platform(),
                sessions,
                bot.OffsetStore(Path(tmp) / "offset.json"),
                bot.RegistrationStore(Path(tmp) / "registrations.db"),
            )
            await handler.show_messages(1, query="123459")
            text, markup = telegram.sent[-1][1], telegram.sent[-1][2]
            self.assertIn("بحث", text)
            self.assertIn("123459", text)
            self.assertIn("read:m9", str(markup))

            await handler.show_messages(1, unread=True, page=1)
            text, markup = telegram.sent[-1][1], telegram.sent[-1][2]
            self.assertIn("غير المقروء", text)
            self.assertIn("read:m7", str(markup))
            self.assertNotIn("read:m8", str(markup))

            await handler.show_messages(1, query="no-such-message")
            text, markup = telegram.sent[-1][1], telegram.sent[-1][2]
            self.assertIn("لا توجد نتائج", text)
            self.assertIn("messages_all", str(markup))

    async def test_apk_file_delivery_uses_local_artifact(self):
        previous = bot.local_apk_path
        try:
            with tempfile.TemporaryDirectory() as tmp:
                apk = Path(tmp) / "TempMailPro-1.10.0.apk"
                apk.write_bytes(b"fake apk")
                bot.local_apk_path = lambda version: apk if version == "1.10.0" else None
                sessions = bot.Sessions(Path(tmp) / "sessions.json")
                telegram = self.Telegram()
                platform = self.Platform()
                handler = bot.Bot(
                    telegram,
                    platform,
                    sessions,
                    bot.OffsetStore(Path(tmp) / "offset.json"),
                    bot.RegistrationStore(Path(tmp) / "registrations.db"),
                )
                await handler.apk_file(1)
                self.assertEqual(telegram.documents[-1][1], apk)
                self.assertIn("1.10.0", telegram.documents[-1][2])
        finally:
            bot.local_apk_path = previous


    def _message(self, user_id, text="", contact=None):
        message = {
            "message_id": 1,
            "from": {"id": user_id},
            "chat": {"id": user_id, "type": "private"},
        }
        if text:
            message["text"] = text
        if contact is not None:
            message["contact"] = contact
        return message



    async def test_configure_installs_official_open_menu_button(self):
        with tempfile.TemporaryDirectory() as tmp:
            telegram = self.Telegram()
            store = bot.RegistrationStore(Path(tmp) / "registrations.db")
            store.register(8980000271, 8980000271, "+201234567890")
            handler = bot.Bot(
                telegram,
                self.Platform(),
                bot.Sessions(Path(tmp) / "sessions.json"),
                bot.OffsetStore(Path(tmp) / "offset.json"),
                store,
            )
            await handler.configure()
            buttons = [
                payload for method, payload in telegram.calls
                if method == "setChatMenuButton" and "chat_id" not in payload
            ]
            self.assertEqual(len(buttons), 1)
            self.assertEqual(buttons[0]["menu_button"]["type"], "web_app")
            self.assertEqual(buttons[0]["menu_button"]["text"], "OPEN")
            self.assertTrue(buttons[0]["menu_button"]["web_app"]["url"].startswith("https://"))
            self.assertTrue(
                any(
                    payload.get("chat_id") == 8980000271
                    and payload.get("menu_button", {}).get("type") == "web_app"
                    for _, payload in telegram.calls
                )
            )

    async def test_profile_and_json_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            telegram = self.Telegram()
            platform = self.Platform()
            sessions = bot.Sessions(Path(tmp) / "sessions.json")
            store = bot.RegistrationStore(Path(tmp) / "registrations.db")
            store.register(7, 7, "+201234567890")
            await sessions.put(7, {"address": "box@example.test", "password": "p", "token": "t"})
            handler = bot.Bot(
                telegram,
                platform,
                sessions,
                bot.OffsetStore(Path(tmp) / "offset.json"),
                store,
            )
            await handler.dispatch({"message": self._message(7, "/profile")})
            self.assertIn("ملف حسابي", telegram.sent[-1][1])
            self.assertIn("box@example.test", telegram.sent[-1][1])
            self.assertNotIn("+201234567890", telegram.sent[-1][1])

            await handler.dispatch({"message": self._message(7, "/export")})
            _, path, caption, mime = telegram.documents[-1]
            self.assertEqual(mime, "application/json")
            self.assertIn("تصدير بيانات", caption)
            self.assertTrue(str(path).endswith(".json"))

    async def test_export_without_mailbox_is_safe(self):
        with tempfile.TemporaryDirectory() as tmp:
            telegram = self.Telegram()
            store = bot.RegistrationStore(Path(tmp) / "registrations.db")
            store.register(7, 7, "+201234567890")
            handler = bot.Bot(
                telegram,
                self.Platform(),
                bot.Sessions(Path(tmp) / "sessions.json"),
                bot.OffsetStore(Path(tmp) / "offset.json"),
                store,
            )
            await handler.dispatch({"message": self._message(7, "/export")})
            self.assertIn("لا يوجد صندوق نشط", telegram.sent[-1][1])
            self.assertEqual(telegram.documents, [])

    async def test_unregistered_users_are_locked_out(self):
        with tempfile.TemporaryDirectory() as tmp:
            telegram = self.Telegram()
            platform = self.Platform()
            handler = bot.Bot(
                telegram,
                platform,
                bot.Sessions(Path(tmp) / "sessions.json"),
                bot.OffsetStore(Path(tmp) / "offset.json"),
                bot.RegistrationStore(Path(tmp) / "registrations.db"),
            )
            await handler.dispatch({"message": self._message(7, "/new")})
            self.assertIn("الوصول مقفل", telegram.sent[-1][1])
            self.assertEqual(platform.created, [])
            await handler.dispatch({"message": self._message(7, "/start")})
            self.assertIn("مرحباً بك", telegram.sent[-1][1])
            self.assertTrue(telegram.sent[-1][2]["keyboard"][0][0]["request_contact"])
            await handler.dispatch({"message": self._message(7, "📨 الرسائل")})
            self.assertIn("الوصول مقفل", telegram.sent[-1][1])
            await handler.dispatch(
                {
                    "callback_query": {
                        "id": "cb-lock",
                        "from": {"id": 7},
                        "message": {"message_id": 2, "chat": {"id": 7}},
                        "data": "messages:0",
                    }
                }
            )
            self.assertIn("الوصول مقفل", telegram.sent[-1][1])
            self.assertEqual(telegram.edited, [])

    async def test_only_own_contact_registers_and_unlocks_bot(self):
        with tempfile.TemporaryDirectory() as tmp:
            telegram = self.Telegram()
            platform = self.Platform()
            store = bot.RegistrationStore(Path(tmp) / "registrations.db")
            handler = bot.Bot(
                telegram,
                platform,
                bot.Sessions(Path(tmp) / "sessions.json"),
                bot.OffsetStore(Path(tmp) / "offset.json"),
                store,
            )
            await handler.dispatch(
                {
                    "message": self._message(
                        7,
                        contact={"user_id": 8, "phone_number": "+201234567890"},
                    )
                }
            )
            self.assertFalse(store.is_registered(7))
            self.assertIn("رقم هاتفك الشخصي", telegram.sent[-1][1])

            await handler.dispatch(
                {
                    "message": self._message(
                        7,
                        contact={"user_id": 7, "phone_number": "+201234567890"},
                    )
                }
            )
            self.assertTrue(store.is_registered(7))
            self.assertTrue(any("تم تسجيل رقم هاتفك بنجاح" in item[1] for item in telegram.sent))
            self.assertIn("اختر من القائمة", telegram.sent[-1][1])

            await handler.dispatch({"message": self._message(7, "/new")})
            self.assertEqual(len(platform.created), 1)

    async def test_removed_phone_ui_duplicate_phone_and_delete_account(self):
        with tempfile.TemporaryDirectory() as tmp:
            telegram = self.Telegram()
            platform = self.Platform()
            sessions = bot.Sessions(Path(tmp) / "sessions.json")
            store = bot.RegistrationStore(Path(tmp) / "registrations.db")
            store.register(7, 7, "+201234567890")
            handler = bot.Bot(
                telegram,
                platform,
                sessions,
                bot.OffsetStore(Path(tmp) / "offset.json"),
                store,
            )
            self.assertFalse(hasattr(bot, "MAIN_KEYBOARD"))
            self.assertFalse(hasattr(bot, "main_keyboard"))
            await handler.dispatch({"message": self._message(7, "/phone")})
            self.assertIn("أمر غير معروف", telegram.sent[-1][1])
            await handler.dispatch(
                {
                    "message": self._message(
                        9,
                        contact={"user_id": 9, "phone_number": "+201234567890"},
                    )
                }
            )
            self.assertFalse(store.is_registered(9))
            self.assertIn("حساب آخر", telegram.sent[-1][1])
            await sessions.put(7, {"address": "a@x.test", "password": "p", "token": "t"})
            await handler.dispatch({"message": self._message(7, "/deleteaccount")})
            self.assertIn("حذف الحساب والبيانات", telegram.sent[-1][1])
            await handler.dispatch(
                {
                    "callback_query": {
                        "id": "cb-1",
                        "from": {"id": 7},
                        "message": {"message_id": 3, "chat": {"id": 7}},
                        "data": "reg:delete:confirm",
                    }
                }
            )
            self.assertFalse(store.is_registered(7))
            self.assertIsNone(await sessions.get(7))
            self.assertIn("تم حذف حسابك", telegram.sent[-1][1])

    async def test_new_mailbox_accepts_selected_domain(self):
        with tempfile.TemporaryDirectory() as tmp:
            sessions = bot.Sessions(Path(tmp) / "sessions.json")
            telegram = self.Telegram()
            platform = self.Platform()
            handler = bot.Bot(
                telegram,
                platform,
                sessions,
                bot.OffsetStore(Path(tmp) / "offset.json"),
                bot.RegistrationStore(Path(tmp) / "registrations.db"),
            )
            await handler.new_mailbox(1, "chosen@example.test")
            self.assertEqual(platform.created[-1], ("chosen", "example.test"))
            self.assertEqual((await sessions.get(1))["address"], "chosen@example.test")


if __name__ == "__main__":
    unittest.main()
