import unittest
from email.message import EmailMessage

from platform.server import inbound


def message(
    to: str = "user123@mail.example.com",
    sender: str = "Site <no-reply@example.com>",
    subject: str = "Your verification code 482913",
    body: str = "Your verification code is 482913",
    message_id: str = "<abc@example.com>",
    attachment: bool = False,
) -> bytes:
    mail = EmailMessage()
    mail["From"] = sender
    mail["To"] = to
    mail["Subject"] = subject
    mail["Message-ID"] = message_id
    mail.set_content(body)
    mail.add_alternative(f"<p>{body}</p>", subtype="html")
    if attachment:
        mail.add_attachment(b"hello", maintype="text", subtype="plain", filename="note.txt")
    return mail.as_bytes()


class InboundParserTests(unittest.TestCase):
    def test_parses_a_custom_domain_recipient(self):
        [parsed] = inbound.parse(message(attachment=True), ["mail.example.com"])
        self.assertEqual("user123@mail.example.com", parsed.recipient)
        self.assertEqual("no-reply@example.com", parsed.sender)
        self.assertIn("482913", parsed.subject)
        self.assertIn("482913", parsed.text)
        self.assertIn("<p>", parsed.html)
        self.assertEqual(1, len(parsed.attachments))
        self.assertEqual("note.txt", parsed.attachments[0]["filename"])

    def test_ignores_recipients_on_other_domains(self):
        raw = message(to="user123@other.example, user123@mail.example.com")
        [parsed] = inbound.parse(raw, ["mail.example.com"])
        self.assertEqual("user123@mail.example.com", parsed.recipient)

    def test_deduplicates_recipients(self):
        raw = message(to="user123@mail.example.com, USER123@mail.example.com")
        [parsed] = inbound.parse(raw, ["mail.example.com"])
        self.assertEqual("user123@mail.example.com", parsed.recipient)

    def test_same_message_gets_distinct_uids_per_recipient(self):
        raw = message(to="one@mail.example.com, two@mail.example.com")
        parsed = inbound.parse(raw, ["mail.example.com"])
        self.assertEqual(2, len(parsed))
        self.assertNotEqual(parsed[0].uid, parsed[1].uid)

    def test_no_custom_domain_means_no_message(self):
        self.assertEqual([], inbound.parse(message(), ["other.example"]))

    def test_plain_text_is_derived_from_html_when_needed(self):
        mail = EmailMessage()
        mail["From"] = "Site <no-reply@example.com>"
        mail["To"] = "user123@mail.example.com"
        mail["Subject"] = "Hello"
        mail.set_content("<p>Only HTML 991122</p>", subtype="html")
        [parsed] = inbound.parse(mail.as_bytes(), ["mail.example.com"])
        self.assertIn("991122", parsed.text)


if __name__ == "__main__":
    unittest.main()
