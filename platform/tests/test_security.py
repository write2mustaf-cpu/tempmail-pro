import asyncio
import os
import unittest

from starlette.requests import Request

from platform.server import security
from platform.server.main import _admin_allowed


def request(client=("127.0.0.1", 1234), headers=None):
    raw = [(key.lower().encode(), value.encode()) for key, value in (headers or {}).items()]
    return Request(
        {
            "type": "http",
            "method": "POST",
            "path": "/api/v1/deployments",
            "headers": raw,
            "client": client,
            "query_string": b"",
        }
    )


class EventValidationTests(unittest.TestCase):
    def test_accepts_known_event_and_limits_detail(self):
        event = security.validate_event(
            {
                "kind": "hook_framework",
                "severity": "CRITICAL",
                "version": "1.10.0",
                "installId": "abc",
                "detail": {"library": "frida", "bad key!": "x", "long": "z" * 500},
            }
        )
        self.assertEqual("hook_framework", event["kind"])
        self.assertEqual("critical", event["severity"])
        self.assertNotIn("bad key!", event["detail"])
        self.assertEqual(200, len(event["detail"]["long"]))

    def test_rejects_unknown_event(self):
        with self.assertRaises(ValueError):
            security.validate_event({"kind": "made_up"})

    def test_unknown_severity_falls_back_to_low(self):
        event = security.validate_event({"kind": "emulator", "severity": "nuclear"})
        self.assertEqual("low", event["severity"])


class RateLimitTests(unittest.IsolatedAsyncioTestCase):
    async def test_allows_up_to_limit_then_returns_retry(self):
        limiter = security.RateLimiter()
        for _ in range(3):
            self.assertTrue((await limiter.allow("ip", 3, 60))[0])
        allowed, retry = await limiter.allow("ip", 3, 60)
        self.assertFalse(allowed)
        self.assertGreater(retry, 0)

    async def test_buckets_are_independent(self):
        limiter = security.RateLimiter()
        self.assertTrue((await limiter.allow("one", 1, 60))[0])
        self.assertTrue((await limiter.allow("two", 1, 60))[0])


class AdminTests(unittest.TestCase):
    def test_loopback_without_proxy_headers_is_allowed_when_no_token(self):
        old = os.environ.pop("PLATFORM_ADMIN_TOKEN", None)
        try:
            self.assertTrue(_admin_allowed(request()))
        finally:
            if old is not None:
                os.environ["PLATFORM_ADMIN_TOKEN"] = old

    def test_forwarded_request_is_not_loopback(self):
        old = os.environ.pop("PLATFORM_ADMIN_TOKEN", None)
        try:
            self.assertFalse(_admin_allowed(request(headers={"x-forwarded-for": "203.0.113.7"})))
        finally:
            if old is not None:
                os.environ["PLATFORM_ADMIN_TOKEN"] = old

    def test_configured_token_must_match(self):
        old = os.environ.get("PLATFORM_ADMIN_TOKEN")
        os.environ["PLATFORM_ADMIN_TOKEN"] = "s3cret"
        try:
            self.assertTrue(_admin_allowed(request(headers={"x-admin-token": "s3cret"})))
            self.assertFalse(_admin_allowed(request(headers={"x-admin-token": "wrong"})))
            self.assertFalse(_admin_allowed(request()))
        finally:
            if old is None:
                os.environ.pop("PLATFORM_ADMIN_TOKEN", None)
            else:
                os.environ["PLATFORM_ADMIN_TOKEN"] = old


class IpHashTests(unittest.TestCase):
    def test_hash_is_deterministic_and_does_not_contain_the_ip(self):
        first = security.event_ip_hash("203.0.113.9")
        second = security.event_ip_hash("203.0.113.9")
        self.assertEqual(first, second)
        self.assertNotIn("203.0.113.9", first)
        self.assertNotEqual(first, security.event_ip_hash("203.0.113.10"))


class PlayIntegrityVerdictTests(unittest.TestCase):
    def payload(self, nonce="nonce-1", app="PLAY_RECOGNIZED", device=None):
        return {
            "tokenPayloadExternal": {
                "requestDetails": {
                    "requestPackageName": "com.bhnsoftech.tempmailpro",
                    "nonce": nonce,
                    "timestampMillis": "1",
                },
                "appIntegrity": {"appRecognitionVerdict": app},
                "deviceIntegrity": {
                    "deviceRecognitionVerdict": device or ["MEETS_DEVICE_INTEGRITY"]
                },
            }
        }

    def test_recognized_app_on_integral_device_is_trusted(self):
        verdict = security.PlayIntegrity()._verdict(self.payload(), "nonce-1")
        self.assertTrue(verdict["trusted"])
        self.assertEqual("PLAY_RECOGNIZED", verdict["appRecognitionVerdict"])

    def test_replayed_nonce_is_not_trusted(self):
        verdict = security.PlayIntegrity()._verdict(self.payload(nonce="other"), "nonce-1")
        self.assertFalse(verdict["trusted"])

    def test_unknown_app_or_emulator_is_not_trusted(self):
        self.assertFalse(
            security.PlayIntegrity()._verdict(self.payload(app="UNRECOGNIZED_VERSION"), "nonce-1")["trusted"]
        )
        self.assertFalse(
            security.PlayIntegrity()._verdict(self.payload(device=["MEETS_BASIC_INTEGRITY"]), "nonce-1")["trusted"]
        )


class BucketTests(unittest.TestCase):
    def test_sensitive_buckets_are_narrower_than_general_api(self):
        deploy = security.bucket_for("/api/v1/deployments")
        self.assertEqual("deploy", deploy[0])
        self.assertGreaterEqual(deploy[1], 120)
        self.assertEqual("security-events", security.bucket_for("/api/v1/security/events")[0])
        self.assertEqual("mail", security.bucket_for("/api/v1/mail/status")[0])
        self.assertIsNone(security.bucket_for("/site/"))


if __name__ == "__main__":
    unittest.main()
