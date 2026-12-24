import hashlib
import hmac
import json
import os
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from urllib.parse import urlencode

from fastapi import HTTPException

from platform.server import main, telegram_auth


def make_init_data(token: str, user: dict, auth_date: int | None = None, extra: dict | None = None) -> str:
    fields = {
        "auth_date": str(auth_date if auth_date is not None else int(time.time())),
        "query_id": "AAH-test-query",
        "user": json.dumps(user, ensure_ascii=False, separators=(",", ":")),
    }
    if extra:
        fields.update({key: str(value) for key, value in extra.items()})
    check = "\n".join(f"{key}={value}" for key, value in sorted(fields.items()))
    secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    fields["hash"] = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    return urlencode(fields)


class InitDataTest(unittest.TestCase):
    token = "123456:UNIT-TEST-TOKEN"
    user = {
        "id": 8980000271,
        "first_name": "Test",
        "last_name": "User",
        "username": "test_user",
        "language_code": "ar",
        "is_premium": True,
    }

    def test_valid_signature_returns_safe_profile(self):
        result = telegram_auth.validate_init_data(make_init_data(self.token, self.user), token=self.token)
        self.assertEqual(result["user"]["id"], 8980000271)
        self.assertEqual(result["user"]["firstName"], "Test")
        self.assertTrue(result["user"]["isPremium"])
        self.assertEqual(result["queryId"], "AAH-test-query")

    def test_tampering_and_expiry_are_rejected(self):
        valid = make_init_data(self.token, self.user)
        tampered = valid.replace("Test", "Attacker")
        with self.assertRaises(telegram_auth.TelegramAuthError):
            telegram_auth.validate_init_data(tampered, token=self.token)
        expired = make_init_data(self.token, self.user, auth_date=int(time.time()) - 1000)
        with self.assertRaises(telegram_auth.TelegramAuthError):
            telegram_auth.validate_init_data(expired, token=self.token, max_age=60)

    def test_duplicate_fields_are_rejected(self):
        valid = make_init_data(self.token, self.user)
        duplicated = valid + "&" + valid.split("&", 1)[0]
        with self.assertRaises(telegram_auth.TelegramAuthError):
            telegram_auth.validate_init_data(duplicated, token=self.token)

    def test_missing_or_wrong_token_is_rejected(self):
        valid = make_init_data(self.token, self.user)
        with self.assertRaises(telegram_auth.TelegramAuthError):
            telegram_auth.validate_init_data(valid, token="wrong-token")
        with self.assertRaises(telegram_auth.TelegramAuthError):
            telegram_auth.validate_init_data(valid, token="")


class SessionTest(unittest.TestCase):
    token = "123456:UNIT-TEST-TOKEN"
    user = {"id": 42, "firstName": "A", "lastName": "B", "username": "ab", "languageCode": "ar", "isPremium": False, "photoUrl": ""}

    def setUp(self):
        self.env = patch.dict(os.environ, {"TELEGRAM_SESSION_SECRET": "unit-test-session-secret"}, clear=False)
        self.env.start()

    def tearDown(self):
        self.env.stop()

    def test_session_round_trip_and_expiry(self):
        now = int(time.time())
        issued = telegram_auth.issue_session(self.user, ttl=3600, now=now)
        verified = telegram_auth.verify_session(issued["token"], now=now + 10)
        self.assertEqual(verified["user"]["id"], 42)
        with self.assertRaises(telegram_auth.TelegramAuthError):
            telegram_auth.verify_session(issued["token"], now=now + 4000)
        with self.assertRaises(telegram_auth.TelegramAuthError):
            telegram_auth.verify_session(issued["token"] + "x", now=now)

    def test_registration_lookup_is_read_only_and_masks_phone(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bot_users.db"
            conn = sqlite3.connect(path)
            conn.execute(
                "CREATE TABLE bot_users (telegram_user_id INTEGER PRIMARY KEY, phone TEXT, "
                "registered_at TEXT, verified INTEGER, status TEXT)"
            )
            conn.execute(
                "INSERT INTO bot_users VALUES (?, ?, ?, 1, 'active')",
                (42, "+201234567890", "2026-01-01T00:00:00Z"),
            )
            conn.commit()
            conn.close()
            with patch.object(telegram_auth.config, "STATE_DIR", Path(tmp)):
                result = telegram_auth.registration_for(42)
            self.assertTrue(result["registered"])
            self.assertEqual(result["phoneMasked"], "+20********90")
            self.assertNotIn("+201234567890", json.dumps(result))


class EndpointTest(unittest.IsolatedAsyncioTestCase):
    token = "123456:UNIT-TEST-TOKEN"
    user = {"id": 77, "first_name": "Endpoint", "username": "endpoint"}

    async def test_auth_and_me_endpoint(self):
        init_data = make_init_data(self.token, self.user)
        request = SimpleNamespace(json=AsyncMock(return_value={"initData": init_data}))
        with patch.dict(os.environ, {"TELEGRAM_BOT_TOKEN": self.token, "TELEGRAM_SESSION_SECRET": "endpoint-secret"}, clear=False), patch.object(
            telegram_auth, "registration_for", return_value={"registered": False}
        ):
            result = await main.telegram_webapp_auth(request)
            self.assertTrue(result["ok"])
            self.assertEqual(result["user"]["id"], 77)
            token = result["session"]["token"]
            me = main.telegram_webapp_me(
                SimpleNamespace(headers={"authorization": f"Bearer {token}"})
            )
            self.assertEqual(me["user"]["id"], 77)

    async def test_invalid_init_data_returns_401(self):
        request = SimpleNamespace(json=AsyncMock(return_value={"initData": "not-valid"}))
        with patch.dict(os.environ, {"TELEGRAM_BOT_TOKEN": self.token}, clear=False):
            with self.assertRaises(HTTPException) as raised:
                await main.telegram_webapp_auth(request)
            self.assertEqual(raised.exception.status_code, 401)


if __name__ == "__main__":
    unittest.main()
