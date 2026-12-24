import unittest

from platform.server import providers


RAW = {
    "text": "Your verification code is 5566\n",
    "headers": {
        "from": "Sender <sender@example.com>",
        "to": "user@linshi.xyz",
        "subject": "Verify 5566",
        "date": "Wed, 23 Dec 2026 21:54:30 GMT",
    },
    "subject": "Verify 5566",
    "from": [{"address": "sender@example.com", "name": "Sender"}],
    "to": [{"address": "user@linshi.xyz", "name": ""}],
    "html": "<p>Your verification code is <b>5566</b></p>",
    "attachments": [
        {
            "contentType": "text/plain",
            "fileName": "note.txt",
            "length": 13,
            "content": {"type": "Buffer", "data": list(b"attachment-ok")},
        }
    ],
    "connection": {"id": "conn-123"},
}


class LinshiProviderTest(unittest.TestCase):
    def test_linshi_address_is_lowercased_and_domain_checked(self):
        self.assertEqual("user.test@linshi.xyz", providers._linshi_address(" User.Test@Linshi.XYZ "))
        self.assertIsNone(providers._linshi_address("user@guerrillamail.com"))
        self.assertIsNone(providers._linshi_address("bad address@linshi.xyz"))

    def test_token_round_trips_the_full_address(self):
        token = providers.linshi_token("User@Linshi.XYZ")
        self.assertEqual("linshi:user@linshi.xyz", token)
        self.assertEqual("user@linshi.xyz", providers._linshi_session(token))

    def test_summary_matches_the_mail_tm_shape(self):
        summary = providers._linshi_summary(RAW, "user@linshi.xyz")
        self.assertEqual("conn-123", summary["id"])
        self.assertEqual({"name": "Sender", "address": "sender@example.com"}, summary["from"])
        self.assertEqual([{"address": "user@linshi.xyz"}], summary["to"])
        self.assertEqual("Verify 5566", summary["subject"])
        self.assertTrue(summary["hasAttachments"])
        self.assertEqual("2026-12-23T21:54:30Z", summary["createdAt"])
        self.assertIn("5566", summary["intro"])

    def test_detail_extracts_otp_and_exposes_attachments(self):
        detail = providers._linshi_detail(RAW, "user@linshi.xyz")
        self.assertEqual("5566", detail["otp"])
        self.assertEqual(["<p>Your verification code is <b>5566</b></p>"], detail["html"])
        self.assertEqual("conn-123:0", detail["attachments"][0]["id"])
        self.assertEqual("note.txt", detail["attachments"][0]["filename"])
        self.assertIn("linshi%3Aconn-123%3A0", detail["attachments"][0]["downloadUrl"])
        self.assertEqual(b"attachment-ok", providers._linshi_attachment_bytes(RAW["attachments"][0]))

    def test_message_id_falls_back_to_a_stable_hash(self):
        raw = {key: value for key, value in RAW.items() if key != "connection"}
        first = providers._linshi_message_id(raw)
        second = providers._linshi_message_id(dict(raw))
        self.assertEqual(first, second)
        self.assertEqual(16, len(first))


if __name__ == "__main__":
    unittest.main()
