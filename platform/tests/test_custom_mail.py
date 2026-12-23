import json
import pathlib
import tempfile
import unittest
import urllib.parse
from email.message import EmailMessage

from platform.server import config, db, inbound, providers


class CustomMailboxTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.old_path = config.DB_PATH
        if db._conn is not None:
            db._conn.close()
        db._conn = None
        config.DB_PATH = pathlib.Path(self.temp.name) / "platform.db"
        db.set_setting("custom_mail_domains", json.dumps(["mail.example.com"]))
        db.set_setting("inbound_secret", "test-secret-at-least-16-chars")

    def tearDown(self):
        if db._conn is not None:
            db._conn.close()
        db._conn = None
        config.DB_PATH = self.old_path
        self.temp.cleanup()

    def _message(self, recipient="user123@mail.example.com"):
        mail = EmailMessage()
        mail["From"] = "Site <no-reply@example.com>"
        mail["To"] = recipient
        mail["Subject"] = "Your code 482913"
        mail["Message-ID"] = "<one@example.com>"
        mail.set_content("Your verification code is 482913")
        mail.add_attachment(b"hello", maintype="text", subtype="plain", filename="note.txt")
        return mail.as_bytes()

    def test_custom_account_and_token_use_the_custom_prefix(self):
        created = self._run(providers.create_account("user123@mail.example.com", "unused"))
        self.assertEqual("custom", created["provider"])
        token = self._run(providers.issue_token("user123@mail.example.com", "unused"))["token"]
        self.assertTrue(token.startswith(providers.CUSTOM_PREFIX))

    def test_inbound_message_is_listed_and_opened(self):
        [message] = inbound.parse(self._message(), ["mail.example.com"])
        self.assertTrue(db.save_custom_message(message.as_record()))
        self.assertFalse(db.save_custom_message(message.as_record()))

        token = self._run(providers.issue_token("user123@mail.example.com", "unused"))["token"]
        messages = self._run(providers.list_messages(token))
        self.assertEqual(1, len(messages))
        self.assertEqual("Your code 482913", messages[0]["subject"])
        self.assertTrue(messages[0]["hasAttachments"])

        detail = self._run(providers.message_detail(token, messages[0]["id"]))
        self.assertIn("482913", detail["text"])
        self.assertIn("482913", detail["otp"] or "")
        self.assertEqual(1, len(detail["attachments"]))
        self.assertIn("custom:", urllib.parse.unquote(detail["attachments"][0]["downloadUrl"]))

        content, media_type = providers.custom_attachment(token, f"{messages[0]['id']}:0")
        self.assertEqual(b"hello", content)
        self.assertEqual("text/plain", media_type)

        row = db.get_custom_message("user123@mail.example.com", int(messages[0]["id"]))
        self.assertEqual(1, row["seen"])

    def test_delete_and_forget_remove_custom_data(self):
        [message] = inbound.parse(self._message(), ["mail.example.com"])
        db.save_custom_message(message.as_record())
        token = self._run(providers.issue_token("user123@mail.example.com", "unused"))["token"]
        [summary] = self._run(providers.list_messages(token))
        self._run(providers.delete_message(token, summary["id"]))
        self.assertEqual([], self._run(providers.list_messages(token)))

        db.save_custom_message(message.as_record())
        self._run(providers.forget(token))
        self.assertEqual([], db.list_custom_messages("user123@mail.example.com"))
        self.assertIsNone(db.find_mail_session_by_secret(token))

    @staticmethod
    def _run(coroutine):
        import asyncio

        return asyncio.run(coroutine)


if __name__ == "__main__":
    unittest.main()
