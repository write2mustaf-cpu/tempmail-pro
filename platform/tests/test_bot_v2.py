import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from platform.bot import i18n, smart, ui
from platform.bot.main import Bot, OffsetStore, PlatformError, Sessions
from platform.bot.provider import ProviderHub
from platform.bot.registration import RegistrationStore
from platform.bot.store import BotStore


def assert_styled(testcase, markup):
    testcase.assertIsInstance(markup, dict)
    for key in ("inline_keyboard", "keyboard"):
        for row in markup.get(key) or []:
            for button in row:
                testcase.assertIn("style", button, button)
                testcase.assertIn(button["style"], {"primary", "success", "danger"}, button)


class UiAndI18nTest(unittest.TestCase):
    def test_menu_tree_labels_exist_in_both_languages_and_fit_telegram(self):
        from platform.bot import menu

        for lang in ("ar", "en"):
            for node in menu.ALL_NODES.values():
                self.assertIn(node.title, i18n.STRINGS[lang], node.title)
                for row in node.rows:
                    for entry in row:
                        self.assertIn(entry.label, i18n.STRINGS[lang], entry.label)
                        self.assertLessEqual(len(entry.target.encode()), 64, entry.target)
                        self.assertFalse(entry.target.startswith("menu:section:"), entry.target)
        self.assertEqual(menu.invalid_callbacks(), [])

    def test_dynamic_page_back_buttons_use_action_callbacks(self):
        from platform.bot import menu

        for node_id in menu.ALL_NODES:
            callback = menu.callback_for_node(node_id)
            self.assertFalse(callback.startswith("m:page:"), (node_id, callback))
            self.assertIsNotNone(menu.page_for_callback(callback), (node_id, callback))

    def test_normalizer_colors_old_markup(self):
        markup = {
            "inline_keyboard": [
                [{"text": "حذف", "callback_data": "delete:1"}],
                [{"text": "جديد", "callback_data": "new"}],
                [{"text": "━━ قسم ━━", "callback_data": "menu:section:mail", "style": "primary"}],
            ],
            "keyboard": [[{"text": "عادي", "request_contact": True}]],
        }
        result = ui.normalize_markup(markup)
        self.assertEqual(result["inline_keyboard"][0][0]["style"], "danger")
        self.assertEqual(result["inline_keyboard"][1][0]["style"], "success")
        self.assertNotIn("style", result["inline_keyboard"][2][0])
        self.assertIn("style", result["keyboard"][0][0])
        self.assertNotIn("style", ui.btn("عنوان", "menu:section:mail", plain=True))

    def test_english_catalogue_and_translation(self):
        self.assertEqual(i18n.t("en", "menu.new"), "📥 New inbox")
        self.assertIn("Settings", i18n.translate_text("en", "⚙️ الإعدادات"))
        self.assertEqual(i18n.normalize_lang("en-US"), "en")


class SmartMailTest(unittest.TestCase):
    def test_otp_links_and_suspicion(self):
        self.assertEqual(smart.detect_code("Your verification code is 481920"), "481920")
        self.assertEqual(smart.detect_code("رمز التحقق: 123456"), "123456")
        links = smart.extract_links("Go https://example.com/a and http://bit.ly/x")
        self.assertEqual(len(links), 2)
        self.assertTrue(smart.suspicious_url("http://bit.ly/x")[0])
        self.assertFalse(smart.suspicious_url("https://example.com/a")[0])

    def test_pages_keep_long_messages(self):
        pages = smart.split_pages("x" * 6000, limit=1000)
        self.assertGreaterEqual(len(pages), 6)
        self.assertTrue(all(len(page) <= 1000 for page in pages))

    def test_eml_export_has_headers(self):
        value = smart.export_eml(
            {"id": "m1", "subject": "Hello", "from": {"address": "a@b.test", "name": "A"}, "text": "Body"},
            "box@b.test",
        )
        self.assertIn("Subject: Hello", value)
        self.assertIn("To: box@b.test", value)


class StoreTest(unittest.TestCase):
    def test_settings_watch_favorites_and_ban_survive_reopen(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bot.db"
            store = BotStore(path)
            store.set_setting(7, "lang", "en")
            store.set_setting(7, "watch_interval", 30)
            store.watch_set(7, "box@x.test", enabled=True, interval=30, last_ids=["m1"])
            store.favorite_toggle(7, "m1", "box@x.test", "Hello")
            store.ban(99, "spam")
            store.error(7, 7, "test", "boom")
            reopened = BotStore(path)
            self.assertEqual(reopened.settings(7)["lang"], "en")
            self.assertEqual(reopened.settings(7)["watch_interval"], 30)
            self.assertEqual(reopened.watch(7)["last_ids"], ["m1"])
            self.assertTrue(reopened.favorite(7, "m1"))
            self.assertTrue(reopened.is_banned(99))
            self.assertEqual(reopened.error_count(), 1)
            self.assertEqual(reopened.watch_all()[0]["address"], "box@x.test")

    def test_owner_settings_are_typed_clamped_and_reset(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = BotStore(Path(tmp) / "bot.db")
            self.assertEqual(store.global_value("max_accounts"), 10)
            self.assertEqual(store.global_value("maintenance"), 0)
            store.set_global_setting("max_accounts", 999)
            store.set_global_setting("maintenance", "on")
            store.set_global_setting("force_channel", "@example")
            store.set_global_setting("force_channel_url", "https://t.me/example")
            self.assertEqual(store.global_value("max_accounts"), 100)
            self.assertEqual(store.global_value("maintenance"), 1)
            self.assertEqual(store.global_value("force_channel"), "@example")
            self.assertEqual(store.global_value("force_channel_url"), "https://t.me/example")
            store.reset_global_settings()
            self.assertEqual(store.global_value("max_accounts"), 10)
            self.assertEqual(store.global_value("maintenance"), 0)
            self.assertEqual(store.global_value("force_channel"), "")
            self.assertEqual(store.global_value("force_channel_url"), "")

    def test_owner_audit_survives_reopen_and_is_bounded(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bot.db"
            store = BotStore(path)
            store.audit(7, "setting", "max_accounts", "10 -> 20")
            reopened = BotStore(path)
            rows = reopened.audits()
            self.assertEqual(rows[0]["action"], "setting")
            self.assertEqual(rows[0]["target"], "max_accounts")
            self.assertEqual(reopened.audit_count(), 1)


class ProviderHubTest(unittest.IsolatedAsyncioTestCase):
    class Platform:
        def __init__(self):
            self.created = []

        async def provider_catalog(self):
            return {
                "providers": [
                    {"id": "one", "status": "healthy"},
                    {"id": "two", "status": "healthy"},
                    {"id": "three", "status": "unhealthy"},
                ]
            }

        async def domain_records(self):
            return [
                {"domain": "one.test", "isActive": True, "source": "one"},
                {"domain": "two.test", "isActive": True, "source": "two"},
            ]

        async def create_mailbox(self, alias, domain):
            self.created.append(domain)
            if domain == "one.test":
                raise RuntimeError("provider down")
            return {"address": f"{alias or 'user'}@{domain}", "password": "p", "token": "t"}

    async def test_catalog_accepts_dict_shapes(self):
        class DictPlatform:
            async def provider_catalog(self):
                return {
                    "providers": {"one": {"id": "one", "status": "healthy"}},
                    "multiProviders": {"two": {"id": "two", "status": "active"}},
                }

            async def domain_records(self):
                return [{"domain": "one.test", "isActive": True}]

        hub = ProviderHub(DictPlatform())
        await hub.refresh(force=True)
        snapshot = hub.snapshot()
        self.assertEqual(snapshot["total"], 2)
        self.assertEqual(snapshot["healthy"], 2)
        self.assertEqual(hub.domain_names(), ["one.test"])

    async def test_failover_tries_the_next_domain(self):
        platform = self.Platform()
        hub = ProviderHub(platform)
        await hub.refresh(force=True)
        mailbox = await hub.create_mailbox("chosen", None)
        self.assertEqual(platform.created, ["one.test", "two.test"])
        self.assertEqual(mailbox["address"], "chosen@two.test")
        self.assertEqual(hub.snapshot()["healthy"], 2)


class BotV2Test(unittest.IsolatedAsyncioTestCase):
    class Telegram:
        def __init__(self):
            self.sent = []
            self.edited = []
            self.documents = []
            self.calls = []
            self.counter = 0
            self.bot_status = "administrator"
            self.user_status = "member"

        async def send(self, chat_id, text, *, reply_markup=None):
            self.counter += 1
            self.sent.append((chat_id, text, reply_markup))
            return {"message_id": self.counter}

        async def edit(self, chat_id, message_id, text, *, reply_markup=None):
            self.edited.append((chat_id, message_id, text, reply_markup))

        async def typing(self, chat_id, action="typing"):
            pass

        async def send_document(self, chat_id, path, caption="", mime=""):
            self.documents.append((chat_id, path, caption, mime))
            return {"message_id": 99}

        async def answer(self, callback_id, text=""):
            pass

        async def call(self, method, **payload):
            self.calls.append((method, payload))
            if method == "getMe":
                return {"id": 999, "username": "test_bot"}
            if method == "getChat":
                if str(payload.get("chat_id")) == "-1001234567890":
                    return {
                        "id": -1001234567890,
                        "type": "channel",
                        "title": "Private Example",
                        "invite_link": "https://t.me/+private-example",
                    }
                chat_id = str(payload.get("chat_id") or "")
                username = chat_id.lstrip("@") if chat_id.startswith("@") else "example"
                title = (
                    "NOVA FORGE"
                    if "kkekekei" in username
                    else "SOURCEFORGING"
                    if "sourceforging" in username.casefold()
                    else "Example Channel"
                )
                return {
                    "id": -1001234567890,
                    "type": "channel",
                    "title": title,
                    "username": username,
                }
            if method == "getChatMember":
                if payload.get("user_id") == 999:
                    return {"status": self.bot_status}
                return {"status": self.user_status}
            if method == "createChatInviteLink":
                return {"invite_link": "https://t.me/+created-example"}
            return {"message_id": 1}

    class Platform:
        def __init__(self):
            self.created = []
            self.deleted = []
            self.seen = []

        async def info(self):
            return {"site": {"url": "https://example.test/site/"}, "android": {"url": "https://example.test/app.apk", "activeVersion": "1.0"}}

        async def deployments(self):
            return {"targets": {"web": {"status": "success", "id": 1}}}

        async def release(self):
            return {"versionName": "1.0"}

        async def domains(self):
            return ["one.test", "two.test"]

        async def provider_catalog(self):
            return {"providers": [{"id": "one", "status": "healthy"}, {"id": "two", "status": "healthy"}]}

        async def domain_records(self):
            return [{"domain": "one.test", "isActive": True}, {"domain": "two.test", "isActive": True}]

        async def create_mailbox(self, alias, domain):
            self.created.append((alias, domain))
            return {"address": f"{alias or 'user'}@{domain or 'one.test'}", "password": "p", "token": "t"}

        async def messages(self, token):
            return [
                {"id": "m1", "subject": "Your code is 654321", "from": {"address": "a@b.test", "name": "A"}, "seen": False, "intro": "code 654321"},
                {"id": "m2", "subject": "Hello", "from": {"address": "c@d.test"}, "seen": True},
            ]

        async def message(self, token, message_id):
            return {
                "id": message_id,
                "subject": "Your code is 654321",
                "from": {"address": "a@b.test", "name": "A"},
                "text": "Your verification code is 654321. Open https://bit.ly/evil",
                "attachments": [{"filename": "x.txt", "size": 3, "contentType": "text/plain", "downloadUrl": "https://example.test/api/v1/attachment?url=x"}],
            }

        async def mark_seen(self, token, message_id):
            self.seen.append(message_id)

        async def delete_message(self, token, message_id):
            pass

        async def delete_mailbox(self, token, address):
            self.deleted.append(address)

        async def attachment(self, token, url):
            return b"abc", "text/plain"

        async def qr_svg(self, data):
            return b"<svg></svg>"

        async def provider_enable(self, provider_id, enabled):
            return {"provider": provider_id, "enabled": enabled}

        async def login(self, address, password):
            return "t"

    async def _handler(self, tmp, user=7, owner=False):
        telegram = self.Telegram()
        platform = self.Platform()
        sessions = Sessions(Path(tmp) / "sessions.json")
        registration = RegistrationStore(Path(tmp) / "users.db")
        registration.register(user, user, "+201234567890")
        store = BotStore(Path(tmp) / "bot.db")
        if owner:
            with patch.dict(os.environ, {"TELEGRAM_ADMIN_IDS": str(user)}):
                handler = Bot(telegram, platform, sessions, OffsetStore(Path(tmp) / "offset.json"), registration, store)
        else:
            handler = Bot(telegram, platform, sessions, OffsetStore(Path(tmp) / "offset.json"), registration, store)
        await sessions.put(user, {"address": "box@one.test", "password": "p", "token": "t"})
        return handler, telegram, platform, store

    async def test_main_menu_is_compact_and_hierarchical(self):
        with tempfile.TemporaryDirectory() as tmp:
            handler, telegram, _, _ = await self._handler(tmp)
            await handler.start(7)
            rows = telegram.sent[-1][2]["inline_keyboard"]
            self.assertEqual([len(row) for row in rows], [1, 2, 1])
            self.assertEqual(rows[0][0]["callback_data"], "new")
            self.assertEqual(rows[0][0]["style"], "success")
            self.assertEqual([item["callback_data"] for item in rows[1]], ["m:mail", "m:account"])
            self.assertEqual(rows[2][0]["callback_data"], "m:services")
            flattened = json.dumps(rows, ensure_ascii=False)
            self.assertNotIn("menu:section:", flattened)
            self.assertNotIn("الخصوصية", flattened)
            self.assertNotIn("رقمي", flattened)

    async def test_owner_menu_adds_only_the_owner_row(self):
        with tempfile.TemporaryDirectory() as tmp:
            handler, telegram, _, _ = await self._handler(tmp, owner=True)
            await handler.start(7)
            rows = telegram.sent[-1][2]["inline_keyboard"]
            self.assertEqual([len(row) for row in rows], [1, 2, 1, 1])
            self.assertEqual(rows[-1][0]["callback_data"], "m:owner")
            self.assertEqual(rows[-1][0]["style"], "danger")

    async def test_sections_open_and_old_callbacks_return_home(self):
        with tempfile.TemporaryDirectory() as tmp:
            handler, telegram, _, _ = await self._handler(tmp)
            await handler.on_callback(
                {
                    "id": "cb-mail",
                    "from": {"id": 7},
                    "message": {"message_id": 4, "chat": {"id": 7}},
                    "data": "m:mail",
                }
            )
            text, markup = telegram.edited[-1][2], telegram.edited[-1][3]
            self.assertIn("📬", text)
            callbacks = [button["callback_data"] for row in markup["inline_keyboard"] for button in row]
            self.assertIn("messages:0", callbacks)
            self.assertIn("accounts", callbacks)
            self.assertIn("m:home", callbacks)
            before = len(telegram.sent) + len(telegram.edited)
            await handler.on_callback(
                {
                    "id": "cb-old",
                    "from": {"id": 7},
                    "message": {"message_id": 4, "chat": {"id": 7}},
                    "data": "menu:section:mail",
                }
            )
            self.assertEqual(len(telegram.sent) + len(telegram.edited), before + 1)
            self.assertIn("الرئيسية", telegram.edited[-1][2])
            self.assertIn("m:mail", json.dumps(telegram.edited[-1][3], ensure_ascii=False))

    async def test_every_menu_tree_target_is_handled(self):
        from platform.bot import menu

        with tempfile.TemporaryDirectory() as tmp:
            handler, telegram, _, _ = await self._handler(tmp, owner=True)
            expired = []

            async def fake_expired(chat_id, user_id, message_id):
                expired.append((chat_id, user_id, message_id))

            handler._expired = fake_expired
            targets = []
            for node in menu.ALL_NODES.values():
                for row in node.rows:
                    for entry in row:
                        if entry.target not in targets:
                            targets.append(entry.target)
            for data in targets:
                before = len(telegram.sent) + len(telegram.edited) + len(telegram.documents)
                await handler.on_callback(
                    {
                        "id": f"cb-menu-{data}",
                        "from": {"id": 7},
                        "message": {"message_id": 1, "chat": {"id": 7}},
                        "data": data,
                    }
                )
                after = len(telegram.sent) + len(telegram.edited) + len(telegram.documents)
                self.assertGreater(after, before, data)
                texts = [item[1] for item in telegram.sent] + [item[2] for item in telegram.edited]
                for text in texts:
                    self.assertNotIn("حدث خطأ أثناء تنفيذ العملية", text, data)
            self.assertEqual(expired, [])
    async def test_settings_english_and_style(self):
        with tempfile.TemporaryDirectory() as tmp:
            handler, telegram, _, store = await self._handler(tmp)
            store.set_setting(7, "lang", "en")
            await handler.settings(7)
            text, markup = telegram.sent[-1][1], telegram.sent[-1][2]
            self.assertIn("Settings", text)
            assert_styled(self, markup)
            await handler.start(7)
            self.assertTrue(any("New inbox" in json.dumps(item[2], ensure_ascii=False) for item in telegram.sent if item[2]))

    async def test_start_request_deeplink_opens_request_flow(self):
        with tempfile.TemporaryDirectory() as tmp:
            handler, telegram, _, _ = await self._handler(tmp)
            await handler.dispatch(
                {
                    "message": {
                        "message_id": 1,
                        "from": {"id": 7, "first_name": "Tester"},
                        "chat": {"id": 7, "type": "private"},
                        "text": "/start request",
                    }
                }
            )
            self.assertTrue(any("طلب تطبيق" in item[1] for item in telegram.sent))
            markup = telegram.sent[-1][2]
            self.assertIn("appreq:type:mod", json.dumps(markup, ensure_ascii=False))
            await handler.dispatch(
                {
                    "message": {
                        "message_id": 2,
                        "from": {"id": 7, "first_name": "Tester"},
                        "chat": {"id": 7, "type": "private"},
                        "text": "/start request_mod",
                    }
                }
            )
            self.assertEqual(handler.pending[7]["kind"], "mod")
            self.assertIn("اسم التطبيق", telegram.sent[-1][1])

    async def test_app_request_flow_sends_structured_message_to_owner(self):
        with tempfile.TemporaryDirectory() as tmp:
            handler, telegram, _, _ = await self._handler(tmp, user=7, owner=True)
            await handler.start_app_request(7)
            self.assertTrue(any("طلب تطبيق" in item[1] for item in telegram.sent))
            await handler.dispatch(
                {
                    "callback_query": {
                        "id": "cb-request",
                        "data": "appreq:type:mod",
                        "from": {"id": 7, "first_name": "Tester"},
                        "message": {"message_id": 5, "chat": {"id": 7, "type": "private"}},
                    }
                }
            )
            for text in ("تطبيق تجريبي", "https://example.test/app", "إضافة وضع ليلي", "-"):
                await handler.dispatch(
                    {
                        "message": {
                            "message_id": 2,
                            "from": {"id": 7, "first_name": "Tester"},
                            "chat": {"id": 7, "type": "private"},
                            "text": text,
                        }
                    }
                )
            owner_messages = [item[1] for item in telegram.sent if "طلب تطبيق جديد" in item[1]]
            self.assertEqual(len(owner_messages), 1)
            self.assertIn("تعديل تطبيق موجود", owner_messages[0])
            self.assertIn("تطبيق تجريبي", owner_messages[0])
            self.assertIn("إضافة وضع ليلي", owner_messages[0])
            self.assertIn("تم إرسال طلبك إلى المالك", telegram.sent[-1][1])

    async def test_read_has_copy_button_links_and_attachment(self):
        with tempfile.TemporaryDirectory() as tmp:
            handler, telegram, _, _ = await self._handler(tmp)
            await handler.read(7, "m1")
            text, markup = telegram.sent[-1][1], telegram.sent[-1][2]
            self.assertIn("654321", text)
            flattened = json.dumps(markup, ensure_ascii=False)
            self.assertIn("copy_text", flattened)
            self.assertIn("https://bit.ly/evil", flattened)
            self.assertIn(f"attlist:{handler._message_ref(7, 'm1')}", flattened)
            assert_styled(self, markup)
            for row in markup["inline_keyboard"]:
                for button in row:
                    if button.get("copy_text"):
                        self.assertEqual(button["copy_text"]["text"], "654321")
                    if button.get("url"):
                        self.assertEqual(button["style"], "danger")

    async def test_persistent_watch_toggle_and_restart_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            handler, _, _, store = await self._handler(tmp)
            await handler.watch(7, "30")
            self.assertTrue(store.watch(7)["enabled"])
            self.assertEqual(store.watch(7)["interval"], 30)
            self.assertIn(7, handler.watchers)
            await handler.cancel_watch(7)
            self.assertFalse(store.watch(7)["enabled"])
            await handler.resume_watches()
            self.assertNotIn(7, handler.watchers)

    async def test_owner_checks_broadcast_and_ban(self):
        with tempfile.TemporaryDirectory() as tmp:
            handler, telegram, _, store = await self._handler(tmp, owner=True)
            await handler.owner_panel(7, 7)
            self.assertIn("لوحة المالك", telegram.sent[-1][1])
            await handler.owner_panel(8, 8)
            self.assertIn("للمالك فقط", telegram.sent[-1][1])
            await handler._broadcast_worker(7, 1, [7], "hello")
            self.assertTrue(any("hello" in item[1] for item in telegram.sent))
            self.assertTrue(any("اكتملت" in item[2] for item in telegram.edited))
            await handler.ban(7, 7, "8 spam")
            self.assertTrue(store.is_banned(8))
            await handler.unban(7, 7, "8")
            self.assertFalse(store.is_banned(8))
            await handler.ban(7, 7, "7 self")
            self.assertFalse(store.is_banned(7))
            self.assertTrue(any("لا يمكن حظر مالك" in item[1] for item in telegram.sent))
            self.assertGreaterEqual(store.audit_count(), 3)

    async def test_owner_settings_page_and_setting_audit(self):
        with tempfile.TemporaryDirectory() as tmp:
            handler, telegram, _, store = await self._handler(tmp, owner=True)
            await handler.owner_settings(7, 7)
            text, markup = telegram.sent[-1][1], telegram.sent[-1][2]
            self.assertIn("إعدادات المالك", text)
            self.assertIn("owner:set:maintenance:1", json.dumps(markup, ensure_ascii=False))
            await handler.set_owner_setting(7, 7, "max_accounts", "20")
            self.assertEqual(store.global_value("max_accounts"), 20)
            self.assertEqual(store.audits()[0]["action"], "setting")
            await handler.owner_audit(7, 7)
            self.assertIn("سجل الإدارة", telegram.sent[-1][1])
            await handler.owner_reset(7, 7, confirm=True)
            self.assertEqual(store.global_value("max_accounts"), 10)
            self.assertEqual(store.audits()[0]["action"], "reset")

    async def test_maintenance_registration_and_feature_toggles(self):
        with tempfile.TemporaryDirectory() as tmp:
            handler, telegram, platform, store = await self._handler(tmp, user=8)
            handler.owner_ids = {7}
            store.set_global_setting("maintenance", 1)
            await handler.dispatch(
                {
                    "message": {
                        "message_id": 1,
                        "from": {"id": 8},
                        "chat": {"id": 8, "type": "private"},
                        "text": "/start",
                    }
                }
            )
            self.assertIn("تحت الصيانة", telegram.sent[-1][1])
            store.set_global_setting("maintenance", 0)
            handler.registration.delete(8)
            store.set_global_setting("registration_open", 0)
            await handler.dispatch(
                {
                    "message": {
                        "message_id": 2,
                        "from": {"id": 8},
                        "chat": {"id": 8, "type": "private"},
                        "text": "/start",
                    }
                }
            )
            self.assertIn("التسجيل مغلق", telegram.sent[-1][1])
            handler.registration.register(8, 8, "+201234567891")
            store.set_global_setting("registration_open", 1)
            store.set_global_setting("allow_new_mailboxes", 0)
            before = len(platform.created)
            await handler.new_mailbox(8, None)
            self.assertEqual(len(platform.created), before)
            self.assertIn("موقوفة مؤقتًا", telegram.sent[-1][1])
            store.set_global_setting("allow_new_mailboxes", 1)
            store.set_global_setting("max_accounts", 1)
            await handler.new_mailbox(8, None)
            self.assertIn("الحد الأقصى", telegram.sent[-1][1])

    async def test_broadcast_requires_confirmation_and_channel_is_validated(self):
        with tempfile.TemporaryDirectory() as tmp:
            handler, telegram, _, store = await self._handler(tmp, owner=True)
            await handler.broadcast(7, 7, "hello everyone")
            self.assertEqual(handler.pending[7]["action"], "broadcast_confirm")
            self.assertIn("تأكيد الإذاعة", telegram.sent[-1][1])
            self.assertIn("owner:broadcast:send", json.dumps(telegram.sent[-1][2], ensure_ascii=False))
            await handler.set_channel(7, 7, "not a channel")
            self.assertEqual(store.global_value("force_enabled"), 0)
            self.assertIn("معرف قناة صالح", telegram.sent[-1][1])
            await handler.set_channel(7, 7, "https://t.me/example")
            self.assertEqual(store.global_value("force_channel"), "@example")
            self.assertEqual(store.global_value("force_channel_url"), "https://t.me/example")
            self.assertEqual(store.global_value("force_channel_title"), "Example Channel")
            self.assertEqual(store.global_value("force_enabled"), 1)
            self.assertIn("أُضيفت قناة الاشتراك", telegram.sent[-1][1])
            self.assertIn("https://t.me/example", json.dumps(telegram.sent[-1][2], ensure_ascii=False))

    async def test_private_channel_gets_invite_link_and_non_admin_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            handler, telegram, _, store = await self._handler(tmp, owner=True)
            await handler.set_channel(7, 7, "-1001234567890")
            self.assertEqual(store.global_value("force_channel"), "-1001234567890")
            self.assertEqual(store.global_value("force_channel_url"), "https://t.me/+private-example")
            self.assertEqual(store.global_value("force_channel_title"), "Private Example")
            telegram.bot_status = "member"
            await handler.set_channel(7, 7, "@example")
            self.assertIn("ليس مشرفاً", telegram.sent[-1][1])
            self.assertEqual(store.global_value("force_channel"), "-1001234567890")

    async def test_private_invite_link_is_rejected_with_clear_message(self):
        with tempfile.TemporaryDirectory() as tmp:
            handler, telegram, _, store = await self._handler(tmp, owner=True)
            await handler.set_channel(7, 7, "https://t.me/+secret-invite")
            self.assertIn("روابط الدعوة الخاصة", telegram.sent[-1][1])
            self.assertEqual(store.global_value("force_enabled"), 0)
            self.assertEqual(store.global_value("force_channel"), "")

    async def test_forced_subscription_uses_stored_invite_url(self):
        with tempfile.TemporaryDirectory() as tmp:
            handler, telegram, _, store = await self._handler(tmp, owner=True)
            store.set_global_setting("force_enabled", 1)
            store.set_global_setting("force_channel", "-1001234567890")
            store.set_global_setting("force_channel_url", "https://t.me/+private-example")
            telegram.calls.clear()
            allowed = await handler._subscription_ok(8, 8)
            self.assertTrue(allowed)
            self.assertEqual(telegram.sent, [])
            telegram.user_status = "left"
            handler._subscription_cache.clear()
            allowed = await handler._subscription_ok(8, 8)
            self.assertFalse(allowed)
            self.assertIn("اشتراك إجباري", telegram.sent[-1][1])
            self.assertIn(
                "https://t.me/+private-example",
                json.dumps(telegram.sent[-1][2], ensure_ascii=False),
            )

    async def test_two_forced_channels_are_added_and_both_are_required(self):
        with tempfile.TemporaryDirectory() as tmp:
            handler, telegram, _, store = await self._handler(tmp, owner=True)
            await handler.set_channel(7, 7, "https://t.me/SourceForging")
            await handler.set_channel(7, 7, "https://t.me/kkekekei2225")
            channels = handler._forced_channels()
            self.assertEqual([item["id"] for item in channels], ["@SourceForging", "@kkekekei2225"])
            self.assertEqual(json.loads(store.global_value("force_channels")), channels)
            telegram.user_status = "left"
            handler._subscription_cache.clear()
            allowed = await handler._subscription_ok(8, 8)
            self.assertFalse(allowed)
            markup = json.dumps(telegram.sent[-1][2], ensure_ascii=False)
            self.assertIn("https://t.me/SourceForging", markup)
            self.assertIn("https://t.me/kkekekei2225", markup)
            self.assertIn("SOURCEFORGING", telegram.sent[-1][1])
            self.assertIn("NOVA FORGE", telegram.sent[-1][1])
            telegram.user_status = "member"
            handler._subscription_cache.clear()
            self.assertTrue(await handler._subscription_ok(8, 8))

    async def test_remove_one_forced_channel_keeps_the_other(self):
        with tempfile.TemporaryDirectory() as tmp:
            handler, _, _, store = await self._handler(tmp, owner=True)
            await handler.set_channel(7, 7, "@SourceForging")
            await handler.set_channel(7, 7, "@kkekekei2225")
            await handler.remove_channel(7, 7, "@SourceForging")
            self.assertEqual([item["id"] for item in handler._forced_channels()], ["@kkekekei2225"])
            self.assertEqual(store.global_value("force_channel"), "@kkekekei2225")

    async def test_referral_points_are_credited_once_and_self_referral_is_ignored(self):
        with tempfile.TemporaryDirectory() as tmp:
            _, _, _, store = await self._handler(tmp, owner=True)
            self.assertEqual(store.credit_referral(8, 7, 25)["balance"], 25)
            self.assertIsNone(store.credit_referral(8, 7, 25))
            self.assertIsNone(store.credit_referral(9, 9, 25))
            for invited in (9, 10, 11):
                store.credit_referral(invited, 7, 25)
            self.assertEqual(store.points(7)["balance"], 100)
            self.assertEqual(store.referral_count(7), 4)

    async def test_redeemed_referral_slot_raises_mailbox_limit(self):
        with tempfile.TemporaryDirectory() as tmp:
            handler, _, _, store = await self._handler(tmp, owner=True)
            for invited in (8, 9, 10, 11):
                store.credit_referral(invited, 7, 25)
            self.assertEqual(handler._max_accounts(7), handler._base_max_accounts())
            result = store.redeem_slot(7, 100, 20)
            self.assertIsNotNone(result)
            self.assertEqual(result["bonus_slots"], 1)
            self.assertEqual(result["balance"], 0)
            self.assertEqual(handler._max_accounts(7), handler._base_max_accounts() + 1)
            store.set_global_setting("max_accounts", 100)
            self.assertEqual(handler._max_accounts(7), 101)

    async def test_invite_view_has_copy_and_share_links(self):
        with tempfile.TemporaryDirectory() as tmp:
            handler, telegram, _, _ = await self._handler(tmp, owner=True)
            handler.bot_username = "test_bot"
            await handler.invite_view(7, 7)
            text = telegram.sent[-1][1]
            markup = telegram.sent[-1][2]
            self.assertIn("ref_7", text)
            self.assertIn("https://t.me/test_bot?start=ref_7", text)
            self.assertIn("https://t.me/test_bot?start=ref_7", json.dumps(markup, ensure_ascii=False))
            self.assertIn("t.me/share/url", json.dumps(markup, ensure_ascii=False))

    async def test_referral_is_credited_after_verified_registration(self):
        with tempfile.TemporaryDirectory() as tmp:
            handler, telegram, _, store = await self._handler(tmp, owner=True)
            handler.pending_refs[8] = 7
            await handler.register_contact(
                8, 8, {"user_id": 8, "phone_number": "+201234567891"}
            )
            self.assertEqual(store.points(7)["balance"], 25)
            self.assertEqual(store.referral_count(7), 1)
            self.assertTrue(any("انضم صديق جديد" in item[1] for item in telegram.sent))
            handler.pending_refs[8] = 7
            await handler.register_contact(
                8, 8, {"user_id": 8, "phone_number": "+201234567891"}
            )
            self.assertEqual(store.points(7)["balance"], 25)

    async def test_owner_invite_settings_control_points_and_link(self):
        with tempfile.TemporaryDirectory() as tmp:
            handler, telegram, _, store = await self._handler(tmp, owner=True)
            handler.bot_username = "test_bot"
            await handler.owner_settings(7, 7, section="invite")
            self.assertIn("نقاط كل دعوة", telegram.sent[-1][1])
            await handler.set_owner_setting(7, 7, "referral_points", "50")
            await handler.set_owner_setting(7, 7, "slot_cost", "200")
            await handler.set_owner_setting(7, 7, "max_bonus_slots", "5")
            self.assertEqual(store.global_value("referral_points"), 50)
            self.assertEqual(store.global_value("slot_cost"), 200)
            self.assertEqual(store.global_value("max_bonus_slots"), 5)
            self.assertEqual(handler._referral_points(), 50)
            self.assertEqual(handler._slot_cost(), 200)
            self.assertEqual(handler._max_bonus_slots(), 5)
            self.assertEqual(handler._invite_link(7), "https://t.me/test_bot?start=ref_7")
            await handler.set_invite_link(7, 7, "https://t.me/custombot?start=ref_")
            self.assertEqual(
                store.global_value("invite_link_base"), "https://t.me/custombot?start=ref_"
            )
            self.assertEqual(handler._invite_link(7), "https://t.me/custombot?start=ref_7")
            await handler.set_invite_link(7, 7, "not-a-url")
            self.assertIn("رابط غير صالح", telegram.sent[-1][1])
            self.assertEqual(
                store.global_value("invite_link_base"), "https://t.me/custombot?start=ref_"
            )

    async def test_pending_referral_survives_restart_and_is_consumed_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            handler, _, _, store = await self._handler(tmp, owner=True)
            handler._capture_referral({"text": "/start ref_7", "chat": {"id": 9}}, 9)
            self.assertEqual(store.pending_referral(9), 7)
            handler.pending_refs.clear()
            await handler.register_contact(
                9, 9, {"user_id": 9, "phone_number": "+201234567892"}
            )
            self.assertEqual(store.points(7)["balance"], 25)
            self.assertEqual(store.pending_referral(9), 0)
            handler.pending_refs.clear()
            await handler.register_contact(
                9, 9, {"user_id": 9, "phone_number": "+201234567892"}
            )
            self.assertEqual(store.points(7)["balance"], 25)

    async def test_unregistered_user_must_join_before_registration_and_referral_is_kept(self):
        with tempfile.TemporaryDirectory() as tmp:
            handler, telegram, _, store = await self._handler(tmp, owner=True)
            await handler.set_channel(7, 7, "@SourceForging")
            telegram.user_status = "left"
            handler._subscription_cache.clear()
            await handler.dispatch(
                {
                    "message": {
                        "message_id": 1,
                        "from": {"id": 8},
                        "chat": {"id": 8, "type": "private"},
                        "text": "/start ref_7",
                    }
                }
            )
            self.assertFalse(handler.registration.is_registered(8))
            self.assertEqual(handler.pending_refs.get(8), 7)
            self.assertIn("اشتراك إجباري", telegram.sent[-1][1])
            telegram.user_status = "member"
            handler._subscription_cache.clear()
            await handler.dispatch(
                {
                    "message": {
                        "message_id": 2,
                        "from": {"id": 8},
                        "chat": {"id": 8, "type": "private"},
                        "text": "/start ref_7",
                    }
                }
            )
            self.assertIn("تسجيل رقم هاتفك", telegram.sent[-1][1])

    async def test_owner_callback_surface_smoke(self):
        with tempfile.TemporaryDirectory() as tmp:
            handler, telegram, _, store = await self._handler(tmp, owner=True)
            callbacks = [
                "owner:settings",
                "owner:safety",
                "owner:audit",
                "owner:noop",
                "owner:set:max_accounts:20",
                "owner:set:allow_exports:0",
                "owner:reset",
                "owner:reset:confirm",
                "owner:broadcast:send",
                "owner:broadcast:cancel",
            ]
            for data in callbacks:
                before = len(telegram.sent) + len(telegram.edited) + len(telegram.documents)
                await handler.on_callback(
                    {
                        "id": f"cb-{data}",
                        "from": {"id": 7},
                        "message": {"message_id": 1, "chat": {"id": 7}},
                        "data": data,
                    }
                )
                after = len(telegram.sent) + len(telegram.edited) + len(telegram.documents)
                self.assertGreater(after, before, data)
                texts = [item[1] for item in telegram.sent] + [item[2] for item in telegram.edited]
                for text in texts:
                    self.assertNotIn("حدث خطأ أثناء تنفيذ العملية", text, data)
            self.assertEqual(store.global_value("allow_exports"), 1)
            self.assertEqual(store.audit_count() >= 3, True)

    async def test_callback_surface_smoke(self):
        with tempfile.TemporaryDirectory() as tmp:
            handler, telegram, _, _ = await self._handler(tmp)
            callbacks = [
                "menu", "new", "accounts", "domains", "messages", "messages_all", "unread",
                "readall", "profile", "settings", "favs", "qr", "watch", "watchoff", "site",
                "apk", "status", "lang:en", "lang:ar", "notif:1", "notif:0", "interval:30",
                "prefdom:1", "messages:0", "mbox:options", f"read:{handler._message_ref(7, 'm1')}",
                f"attlist:{handler._message_ref(7, 'm1')}", f"att:{handler._message_ref(7, 'm1')}:0",
                f"fav:{handler._message_ref(7, 'm1')}", f"exportmsg:{handler._message_ref(7, 'm1')}",
                "acctlabel:1", "acctpin:1", "acct:1", "acctdel:1",
                "newdom:1", "owner", "owner:providers", "owner:errors", "owner:backup",
                "owner:channel", "owner:broadcast", "owner:ban", "owner:unban",
                "owner:prov:one:0", "clear:confirm", f"delete:{handler._message_ref(7, 'm1')}",
                "acctdelok:1",
                "reg:delete", "reg:delete:confirm",
            ]
            for data in callbacks:
                before = len(telegram.sent) + len(telegram.edited) + len(telegram.documents)
                await handler.on_callback(
                    {
                        "id": f"cb-{data}",
                        "from": {"id": 7},
                        "message": {"message_id": 1, "chat": {"id": 7}},
                        "data": data,
                    }
                )
                after = len(telegram.sent) + len(telegram.edited) + len(telegram.documents)
                self.assertGreater(after, before, data)
                texts = [item[1] for item in telegram.sent] + [item[2] for item in telegram.edited]
                for text in texts:
                    self.assertNotIn("حدث خطأ أثناء تنفيذ العملية", text, data)
            for _, _, markup in telegram.sent:
                if markup:
                    assert_styled(self, markup)

    async def test_removed_commands_and_old_keyboard_upgrade(self):
        with tempfile.TemporaryDirectory() as tmp:
            handler, telegram, _, _ = await self._handler(tmp)
            await handler.configure()
            commands = next(payload["commands"] for method, payload in telegram.calls if method == "setMyCommands")
            names = {item["command"] for item in commands}
            self.assertNotIn("privacy", names)
            self.assertNotIn("phone", names)
            await handler.on_message({"message_id": 1, "from": {"id": 7}, "chat": {"id": 7, "type": "private"}, "text": "📱 رقمي"})
            self.assertTrue(any("تم تحديث القائمة" in item[1] for item in telegram.sent))

    async def test_qr_and_message_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            handler, telegram, _, _ = await self._handler(tmp)
            await handler.qr(7)
            self.assertEqual(telegram.documents[-1][3], "image/svg+xml")
            await handler.export_message(7, "m1")
            self.assertEqual(telegram.documents[-1][3], "message/rfc822")


if __name__ == "__main__":
    unittest.main()
