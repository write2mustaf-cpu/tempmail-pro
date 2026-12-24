import pathlib
import tempfile
import unittest

from platform.server import config, db


class DomainStatsTests(unittest.TestCase):
    def setUp(self):
        self._old_db = config.DB_PATH
        self._tmp = tempfile.TemporaryDirectory()
        config.DB_PATH = pathlib.Path(self._tmp.name) / "stats.db"
        db._conn = None

    def tearDown(self):
        if db._conn is not None:
            db._conn.close()
        db._conn = None
        config.DB_PATH = self._old_db
        self._tmp.cleanup()

    def test_quarantine_starts_on_the_third_consecutive_failure(self):
        for _ in range(2):
            db.record_domain_failure("clean.example", "timeout")
        stats = db.domain_stats(["clean.example"])["clean.example"]
        self.assertEqual(2, stats["consecutive_failures"])
        self.assertFalse(stats["quarantined"])

        db.record_domain_failure("clean.example", "timeout")
        stats = db.domain_stats(["clean.example"])["clean.example"]
        self.assertEqual(3, stats["consecutive_failures"])
        self.assertTrue(stats["quarantined"])
        self.assertIsNotNone(stats["quarantine_until"])

    def test_success_clears_a_quarantine(self):
        for _ in range(3):
            db.record_domain_failure("clean.example", "timeout")
        db.record_domain_success("clean.example")
        stats = db.domain_stats(["clean.example"])["clean.example"]
        self.assertEqual(1, stats["successes"])
        self.assertEqual(0, stats["consecutive_failures"])
        self.assertFalse(stats["quarantined"])
        self.assertIsNone(stats["quarantine_until"])
        self.assertIsNone(stats["last_error"])


if __name__ == "__main__":
    unittest.main()
