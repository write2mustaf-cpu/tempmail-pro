import unittest

from platform.server.main import deployment_versions


class DeploymentVersionTests(unittest.TestCase):
    def test_each_target_can_use_its_own_version(self):
        versions = deployment_versions(
            {"versions": {"web": "1.9.12", "android": "1.9.11", "backend": "1.9.3"}}
        )
        self.assertEqual(
            {"web": "1.9.12", "android": "1.9.11", "backend": "1.9.3"}, versions
        )

    def test_shared_version_is_the_fallback(self):
        versions = deployment_versions({"version": "1.9.12", "versions": {"android": "1.9.11"}})
        self.assertEqual(
            {"web": "1.9.12", "android": "1.9.11", "backend": "1.9.12"}, versions
        )

    def test_blank_and_unknown_values_fall_back_to_latest(self):
        versions = deployment_versions({"versions": {"web": "", "android": None, "other": "9.9.9"}})
        self.assertEqual({"web": None, "android": None, "backend": None}, versions)

    def test_invalid_payload_is_safe(self):
        self.assertEqual({"web": None, "android": None, "backend": None}, deployment_versions(None))
