import unittest
from unittest.mock import patch

from platform.server import config, deployer


class ExternalBackendTest(unittest.TestCase):
    def test_status_uses_http_probe_when_compose_owns_backend(self):
        with (
            patch.object(config, "BACKEND_MANAGED_EXTERNALLY", True),
            patch.object(config, "BACKEND_INTERNAL_URL", "http://backend:80"),
            patch.object(deployer, "_http_ok", return_value=True) as probe,
        ):
            info = deployer.container_status()
        self.assertTrue(info["running"])
        self.assertEqual(info["health"], "healthy")
        self.assertEqual(info["detail"], "managed by Docker Compose")
        probe.assert_called_once_with("http://backend:80/healthz")

    def test_external_backend_refuses_duplicate_container(self):
        with (
            patch.object(config, "BACKEND_MANAGED_EXTERNALLY", True),
            self.assertRaises(deployer.DeployError),
        ):
            deployer.deploy_backend("1.9.3", lambda _line: None)
