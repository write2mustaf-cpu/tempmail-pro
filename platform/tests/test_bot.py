import json
import os
import stat
import tempfile
import unittest
from pathlib import Path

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


class AdminTest(unittest.TestCase):
    def test_accepts_user_and_chat_ids(self):
        previous = os.environ.get("TELEGRAM_ADMIN_IDS")
        os.environ["TELEGRAM_ADMIN_IDS"] = "111, 222"
        try:
            with tempfile.TemporaryDirectory() as tmp:
                user = bot.Bot(object(), object(), bot.Sessions(Path(tmp) / "s.json"))
                self.assertTrue(user.is_admin(111, 0))
                self.assertTrue(user.is_admin(0, 222))
                self.assertFalse(user.is_admin(333, 444))
        finally:
            if previous is None:
                os.environ.pop("TELEGRAM_ADMIN_IDS", None)
            else:
                os.environ["TELEGRAM_ADMIN_IDS"] = previous


if __name__ == "__main__":
    unittest.main()
