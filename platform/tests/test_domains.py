import unittest

from platform.server import domains


class NormalizeTests(unittest.TestCase):
    def test_accepts_a_clean_domain(self):
        self.assertEqual("guerrillamail.com", domains.normalize(" GuerrillaMail.COM. "))

    def test_rejects_retired_and_invalid_domains(self):
        self.assertIsNone(domains.normalize("mail.tm"))
        self.assertIsNone(domains.normalize("not a domain"))
        self.assertIsNone(domains.normalize("*.example.com"))
        self.assertIsNone(domains.normalize(""))

    def test_deduplicates_while_keeping_order(self):
        self.assertEqual(
            ["grr.la", "spam4.me"],
            domains.normalize_all(["grr.la", "GRR.LA", "", "spam4.me", None]),
        )


class RankingTests(unittest.TestCase):
    def setUp(self):
        domains._HEALTH.clear()

    def tearDown(self):
        domains._HEALTH.clear()

    def test_healthy_domains_come_before_unknown_ones(self):
        domains._HEALTH["slow.example"] = {"status": "unreachable", "checkedAt": 1}
        domains._HEALTH["good.example"] = {"status": "healthy", "checkedAt": 1}
        self.assertEqual(
            ["good.example", "middle.example", "slow.example"],
            domains.rank(["slow.example", "middle.example", "good.example"]),
        )

    def test_records_expose_health_without_hiding_the_domain(self):
        domains._HEALTH["good.example"] = {
            "status": "healthy",
            "mx": ["10 mail.example."],
            "checkedAt": 1,
            "latencyMs": 12,
            "error": None,
        }
        record = domains.records(["good.example"])[0]
        self.assertTrue(record["isActive"])
        self.assertTrue(record["healthy"])
        self.assertEqual("10 mail.example.", record["mx"][0])


if __name__ == "__main__":
    unittest.main()
