import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from platform.server import config, deployer


class AndroidBuildTests(unittest.TestCase):
    def test_version_code_comes_from_update_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "1.2.3.json").write_text(
                json.dumps({"versionCode": 42}), encoding="utf-8"
            )
            with patch.object(config, "UPDATES_DIR", Path(tmp)):
                self.assertEqual(deployer._android_version_code("1.2.3", lambda _: None), 42)

    def test_missing_manifest_falls_back_to_gradle(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / "app").mkdir()
            (repo / "app" / "build.gradle").write_text(
                "defaultConfig {\n    versionCode 73\n}\n", encoding="utf-8"
            )
            with (
                patch.object(config, "UPDATES_DIR", repo / "updates"),
                patch.object(config, "BUILD_REPO_DIR", repo),
            ):
                self.assertEqual(deployer._android_version_code("9.9.9", lambda _: None), 73)

    def test_build_requires_source_and_keystore(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / "app").mkdir()
            (repo / "app" / "build.gradle").write_text("", encoding="utf-8")
            with (
                patch.object(config, "BUILD_REPO_DIR", repo),
                patch.object(config, "ANDROID_KEYSTORE", "keystore/release.jks"),
                patch.object(config, "HOST_ANDROID_SDK", "/opt/android-sdk"),
                patch.object(config, "ANDROID_BUILD_ENABLED", True),
            ):
                self.assertFalse(deployer._android_build_available(lambda _: None))
                (repo / "keystore").mkdir()
                (repo / "keystore" / "release.jks").write_bytes(b"test")
                self.assertTrue(deployer._android_build_available(lambda _: None))
