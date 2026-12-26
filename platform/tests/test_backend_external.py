import unittest
from unittest.mock import patch

from platform.server import config, deployer


class NetworkAliasTest(unittest.TestCase):
    def test_default_bridge_never_uses_scoped_aliases(self):
        self.assertEqual(
            [],
            deployer._network_scoped_aliases(
                "bridge", ["tempmail-pro-backend"], "tempmail-pro-backend", "backend"
            ),
        )

    def test_user_defined_network_keeps_reachable_aliases(self):
        aliases = deployer._network_scoped_aliases(
            "tempmail-pro_default", ["old"], "tempmail-pro-backend", "backend"
        )
        self.assertEqual(["old", "tempmail-pro-backend", "backend"], aliases)


class ExternalBackendTest(unittest.TestCase):
    def test_status_uses_http_probe_when_compose_owns_backend(self):
        with (
            patch.object(config, "BACKEND_MANAGED_EXTERNALLY", True),
            patch.object(config, "BACKEND_INTERNAL_URL", "http://backend:80"),
            patch.object(deployer, "_http_ok", return_value=True) as probe,
            patch.object(deployer, "DockerAPI") as docker_api,
        ):
            docker_api.return_value.inspect_container.return_value = None
            info = deployer.container_status()
        self.assertTrue(info["running"])
        self.assertEqual(info["health"], "healthy")
        self.assertEqual(info["detail"], "managed through the platform Docker socket")
        probe.assert_called_once_with("http://backend:80/healthz")

    def test_external_backend_delegates_to_docker_api(self):
        expected = {"public_url": "https://backend.test", "checksum": "sha256:test"}
        with (
            patch.object(config, "BACKEND_MANAGED_EXTERNALLY", True),
            patch.object(deployer, "_deploy_backend_external", return_value=expected) as deploy,
        ):
            result = deployer.deploy_backend("1.9.3", lambda _line: None)
        self.assertEqual(result, expected)
        deploy.assert_called_once()
