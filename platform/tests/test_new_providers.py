import unittest

from platform.server.multi import adapters, engine


class OneTimeEnvelopeTests(unittest.TestCase):
    def test_decodes_reversed_base64_json(self):
        payload = {"data": "=01W", "type": "object"}
        self.assertEqual([], adapters._reversed_json(payload))

    def test_keeps_plain_payloads_untouched(self):
        payload = {"email": "user@example.com"}
        self.assertIs(payload, adapters._reversed_json(payload))

    def test_rejects_rejected_creation(self):
        with self.assertRaises(adapters.ProviderError):
            adapters._one_time_payload("1timetech", {"success": False, "message": "nope"})


class MessageParsingTests(unittest.TestCase):
    def test_parses_one_time_message_shape(self):
        message = adapters._parse_message(
            {
                "id": "abc",
                "from": {"name": "Sender", "address": "sender@example.com"},
                "to": "user@example.com",
                "subject": "Your code",
                "body": "Code 123456",
                "createdAt": "2026-12-21T10:00:00Z",
                "read": True,
            },
            "1timetech",
        )
        self.assertEqual("abc", message.id)
        self.assertEqual("Sender", message.sender_name)
        self.assertEqual("sender@example.com", message.sender_address)
        self.assertEqual("Code 123456", message.text)
        self.assertTrue(message.seen)

    def test_parses_temp_mail_io_message_shape(self):
        message = adapters._parse_message(
            {
                "id": "msg-1",
                "from": "Shop <shop@example.com>",
                "to": [{"address": "user@example.com"}],
                "subject": "Receipt",
                "body_text": "Thanks",
                "body_html": "<b>Thanks</b>",
                "created_at": "2026-12-21T10:00:00Z",
                "attachments": [{"id": "a1", "name": "receipt.pdf", "size": "12"}],
            },
            "temp-mail.io",
        )
        self.assertEqual("Shop", message.sender_name)
        self.assertEqual("shop@example.com", message.sender_address)
        self.assertEqual("user@example.com", message.recipient)
        self.assertEqual("Thanks", message.text)
        self.assertEqual("<b>Thanks</b>", message.html)
        self.assertEqual("receipt.pdf", message.attachments[0]["name"])
        self.assertEqual(12, message.attachments[0]["size"])

    def test_error_payload_is_not_a_message(self):
        with self.assertRaises(adapters.ProviderError):
            adapters._parse_message({"code": 101, "message": "Email not found"}, "temp-mail.io")


class RegistrationTests(unittest.TestCase):
    def test_new_providers_are_registered(self):
        expected = {
            "1timetech",
            "1timetech2",
            "temp-mail.io",
            "temp-mail.io-official",
            "1timetech-custom",
            "temp-mail.org-mobile",
        }
        self.assertTrue(expected.issubset({adapter.id for adapter in engine.adapters()}))

    def test_official_api_needs_a_key(self):
        adapter = engine.get_adapter("temp-mail.io-official")
        self.assertIsNotNone(adapter)
        self.assertTrue(adapter.requires_key)
        self.assertFalse(adapter.configured(None))

    def test_tokens_round_trip_for_new_providers(self):
        for provider in ("1timetech", "1timetech2", "temp-mail.io", "temp-mail.io-official"):
            token = engine.wrap_token(provider, "mailbox-id")
            self.assertEqual((provider, "mailbox-id"), engine.parse_token(token))
