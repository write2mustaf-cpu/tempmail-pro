import socket
import threading
import unittest
from unittest import mock

from platform.server import config, domains, outbound


class SMTPSink:
    """A tiny real SMTP server that keeps the messages it receives."""

    def __init__(self):
        self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.socket.bind(("127.0.0.1", 0))
        self.socket.listen(1)
        self.port = self.socket.getsockname()[1]
        self.messages: list[bytes] = []
        self.recipients: list[str] = []
        self.thread = threading.Thread(target=self._serve, daemon=True)
        self.thread.start()

    def _serve(self):
        try:
            conn, _ = self.socket.accept()
        except OSError:
            return
        with conn:
            conn.sendall(b"220 test ESMTP\r\n")
            reader = conn.makefile("rb")
            data_mode = False
            buffer = bytearray()
            while True:
                line = reader.readline()
                if not line:
                    break
                if data_mode:
                    if line in (b".\r\n", b".\n"):
                        self.messages.append(bytes(buffer))
                        buffer.clear()
                        data_mode = False
                        conn.sendall(b"250 OK\r\n")
                    else:
                        buffer.extend(line[1:] if line.startswith(b"..") else line)
                    continue
                raw_command = line.strip()
                command = raw_command.upper()
                if command.startswith((b"EHLO", b"HELO")):
                    conn.sendall(b"250-test\r\n250 SIZE 10485760\r\n")
                elif command.startswith(b"RCPT TO:"):
                    self.recipients.append(raw_command.decode("ascii", "replace"))
                    conn.sendall(b"250 OK\r\n")
                elif command == b"DATA":
                    conn.sendall(b"354 End data with <CR><LF>.<CR><LF>\r\n")
                    data_mode = True
                elif command == b"QUIT":
                    conn.sendall(b"221 Bye\r\n")
                    break
                else:
                    conn.sendall(b"250 OK\r\n")

    def close(self):
        self.socket.close()
        self.thread.join(timeout=2)


class OutboundTests(unittest.TestCase):
    def setUp(self):
        self.domain_patch = mock.patch.object(config, "custom_mail_domains", return_value=["example.test"])
        self.domain_patch.start()

    def tearDown(self):
        self.domain_patch.stop()

    def test_recipient_list_accepts_names_and_deduplicates(self):
        self.assertEqual(
            ["a@example.net", "b@example.net"],
            outbound.parse_recipients("A <a@example.net>, b@example.net, a@example.net"),
        )

    def test_invalid_recipient_is_rejected(self):
        with self.assertRaises(outbound.OutboundError):
            outbound.parse_recipients("not-an-address")

    def test_sender_must_belong_to_a_configured_custom_domain(self):
        with self.assertRaises(outbound.OutboundError) as ctx:
            outbound.validate({"to": "a@example.net", "subject": "x", "text": "y"}, "me@other.test")
        self.assertEqual(403, ctx.exception.status)

    def test_html_without_text_gets_a_plain_text_alternative(self):
        values = outbound.validate(
            {"to": "a@example.net", "subject": "Hi", "html": "<p>Hello <b>there</b></p>"},
            "me@example.test",
        )
        self.assertIn("Hello there", values["text"])

    def test_message_headers_cannot_be_injected(self):
        with self.assertRaises(outbound.OutboundError):
            outbound.validate(
                {"to": "a@example.net", "subject": "Hi\r\nBcc: victim@example.net", "text": "body"},
                "me@example.test",
            )

    def test_size_limit_is_enforced(self):
        with self.assertRaises(outbound.OutboundError) as ctx:
            outbound.validate(
                {"to": "a@example.net", "subject": "x", "text": "x" * (config.MAIL_SEND_MAX_BYTES + 1)},
                "me@example.test",
            )
        self.assertEqual(413, ctx.exception.status)

    def test_real_smtp_delivery_against_a_local_sink(self):
        sink = SMTPSink()
        try:
            values = outbound.validate(
                {"to": "receiver@example.net", "subject": "Hello", "text": "plain body", "html": "<p>html body</p>"},
                "me@example.test",
            )
            message = outbound.build_message("me@example.test", values)
            code = outbound.send_sync(
                message,
                {
                    "host": "127.0.0.1",
                    "port": sink.port,
                    "security": "none",
                    "username": "",
                    "password": "",
                    "timeout": 5,
                },
            )
            self.assertEqual(250, code)
            self.assertTrue(any("receiver@example.net" in item for item in sink.recipients))
            self.assertEqual(1, len(sink.messages))
            raw = sink.messages[0]
            self.assertIn(b"Subject: Hello", raw)
            self.assertIn(b"plain body", raw)
            self.assertIn(b"html body", raw)
        finally:
            sink.close()


class DomainReadinessTests(unittest.TestCase):
    def setUp(self):
        domains._HEALTH.clear()

    def tearDown(self):
        domains._HEALTH.clear()

    def test_health_records_expose_receive_and_send_readiness(self):
        domains._HEALTH["mail.example.test"] = {
            "status": "healthy",
            "mx": ["10 mx.example.test."],
            "spf": "v=spf1 include:_spf.example.test ~all",
            "dmarc": "v=DMARC1; p=quarantine",
            "checkedAt": 1,
            "latencyMs": 12,
            "error": None,
        }
        record = domains.records(["mail.example.test"])[0]
        self.assertTrue(record["receiveReady"])
        self.assertTrue(record["sendReady"])
        self.assertEqual("v=spf1 include:_spf.example.test ~all", record["spf"])

    def test_txt_parser_finds_spf_and_dmarc(self):
        payload = {
            "Answer": [
                {"type": 16, "data": '"v=spf1 -all"'},
                {"type": 16, "data": '"google-site-verification=abc"'},
            ]
        }
        self.assertEqual("v=spf1 -all", domains._spf(domains._txt_values(payload)))
        dmarc_payload = {"Answer": [{"type": 16, "data": '"v=DMARC1; p=none"'}]}
        self.assertEqual("v=DMARC1; p=none", domains._dmarc(domains._txt_values(dmarc_payload)))
