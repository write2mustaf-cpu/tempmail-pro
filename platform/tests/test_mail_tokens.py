import base64
import pathlib
import tempfile
import unittest

from platform.server import config, db, providers


def wrapped(provider: str, raw: str) -> str:
    encoded = base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")
    return f"mp.{provider}.{encoded}"


class TokenValidationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.old_path = config.DB_PATH
        if db._conn is not None:
            db._conn.close()
        db._conn = None
        config.DB_PATH = pathlib.Path(self.temp.name) / "platform.db"
        db.set_setting("custom_mail_domains", "[]")

    def tearDown(self):
        if db._conn is not None:
            db._conn.close()
        db._conn = None
        config.DB_PATH = self.old_path
        self.temp.cleanup()

    def test_unknown_provider_prefix_is_not_a_session(self):
        self.assertIsNone(providers.token_secret(f"Bearer {wrapped('unknown', 'x')}"))

    def test_a_token_shaped_value_that_was_never_issued_is_not_a_session(self):
        self.assertIsNone(providers.token_secret(f"Bearer {wrapped('guerrilla', 'not-issued')}"))

    def test_an_issued_multi_token_is_a_session(self):
        token = wrapped("guerrilla", "sid-123")
        db.save_mail_session("user@guerrillamailblock.com", "mp:guerrilla", token)
        self.assertEqual(token, providers.token_secret(f"Bearer {token}"))


if __name__ == "__main__":
    unittest.main()
