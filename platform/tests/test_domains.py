import asyncio
import unittest

from platform.server import domains, providers
from platform.server.multi import adapters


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

    def test_clean_sources_win_health_ties(self):
        domains._HEALTH["clean.example"] = {"status": "healthy", "checkedAt": 1}
        domains._HEALTH["blocked.example"] = {"status": "healthy", "checkedAt": 1}
        ranked = domains.rank(
            ["blocked.example", "clean.example"],
            {"blocked.example": "guerrilla", "clean.example": "linshi"},
            {},
        )
        self.assertEqual(["clean.example", "blocked.example"], ranked)

    def test_quarantined_domains_rank_last(self):
        domains._HEALTH["clean.example"] = {"status": "healthy", "checkedAt": 1}
        domains._HEALTH["broken.example"] = {"status": "healthy", "checkedAt": 1}
        stats = {"broken.example": {"quarantined": True, "consecutive_failures": 3}}
        self.assertEqual(
            ["clean.example", "broken.example"],
            domains.rank(["broken.example", "clean.example"], {}, stats),
        )

    def test_reliability_breaks_ties_inside_a_source(self):
        domains._HEALTH["a.example"] = {"status": "healthy", "checkedAt": 1}
        domains._HEALTH["b.example"] = {"status": "healthy", "checkedAt": 1}
        stats = {
            "a.example": {"successes": 1, "failures": 3, "consecutive_failures": 0},
            "b.example": {"successes": 9, "failures": 1, "consecutive_failures": 0},
        }
        self.assertEqual(
            ["b.example", "a.example"],
            domains.rank(["a.example", "b.example"], {"a.example": "linshi", "b.example": "linshi"}, stats),
        )
        self.assertGreater(domains.score("b.example", "healthy", stats["b.example"]), domains.score("a.example", "healthy", stats["a.example"]))


if __name__ == "__main__":
    unittest.main()


class SharedClientTests(unittest.TestCase):
    def test_provider_http_clients_are_reused(self):
        async def check():
            for module in (domains, providers, adapters):
                self.assertIs(module._client(), module._client())
            await domains.close_shared_client()
            await providers.close_shared_client()
            await adapters.close_shared_client()

        asyncio.run(check())
