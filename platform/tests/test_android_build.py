import json
import subprocess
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


class AndroidSignatureTests(unittest.TestCase):
    output = (
        "Signer #1 certificate DN: CN=TempMail Pro\n"
        "Signer #1 certificate SHA-256 digest: "
        "9e:ef:79:03:82:f9:61:26:fd:a5:7c:45:ea:ee:20:3d:"
        "64:8d:07:4e:9b:86:81:24:b5:c5:92:54:91:97:f9:75\n"
    )

    def test_fingerprint_extraction_ignores_colons(self):
        self.assertEqual(
            "9eef790382f96126fda57c45eaee203d648d074e9b868124b5c592549197f975",
            deployer._signer_fingerprint(self.output),
        )

    def test_matching_signer_is_accepted(self):
        completed = subprocess.CompletedProcess([], 0, self.output, "")
        with (
            patch.object(deployer, "_find_apksigner", return_value="/bin/apksigner"),
            patch.object(deployer.subprocess, "run", return_value=completed),
        ):
            deployer._verify_apk_signature(
                Path("app.apk"),
                "9eef790382f96126fda57c45eaee203d648d074e9b868124b5c592549197f975",
                lambda _: None,
            )

    def test_other_signer_is_rejected(self):
        completed = subprocess.CompletedProcess([], 0, self.output, "")
        with (
            patch.object(deployer, "_find_apksigner", return_value="/bin/apksigner"),
            patch.object(deployer.subprocess, "run", return_value=completed),
        ):
            with self.assertRaises(deployer.DeployError):
                deployer._verify_apk_signature(
                    Path("app.apk"),
                    "96d8eeb46a482f38b423be933c62c24ad09d6b5058fcfbd7a7316522e56544ba",
                    lambda _: None,
                )

    def test_broken_apk_is_rejected(self):
        completed = subprocess.CompletedProcess([], 1, "", "DOES NOT VERIFY")
        with (
            patch.object(deployer, "_find_apksigner", return_value="/bin/apksigner"),
            patch.object(deployer.subprocess, "run", return_value=completed),
        ):
            with self.assertRaises(deployer.DeployError):
                deployer._verify_apk_signature(Path("app.apk"), "9eef", lambda _: None)
