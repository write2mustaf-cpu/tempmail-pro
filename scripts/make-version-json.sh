#!/usr/bin/env bash
# Builds the manifest the app reads from the newest release.
# usage: make-version-json.sh <tag> <apk-path> <repo> <output-path> [notes-file]
set -euo pipefail

TAG="${1:?tag}"
APK="${2:?apk}"
REPO="${3:?owner/repo}"
OUT="${4:?output}"
NOTES="${5:-}"

VERSION_NAME="${TAG#v}"
VERSION_CODE="$(sed -nE 's/.*findProperty\("appVersionCode"\)[^"]*"([0-9]+)".*/\1/p' app/build.gradle | head -1)"
: "${VERSION_CODE:?could not read appVersionCode from app/build.gradle}"
SIZE="$(stat -c%s "$APK")"
DIGEST="$(sha256sum "$APK" | cut -d' ' -f1)"
URL="https://github.com/${REPO}/releases/download/${TAG}/TempMailPro-${VERSION_NAME}.apk"
PUBLISHED="$(date -u +%Y-%m-%dT%H:%M:%SZ)"

python3 - "$VERSION_NAME" "$VERSION_CODE" "$SIZE" "$DIGEST" "$URL" "$PUBLISHED" "$OUT" "${TAG}" "$NOTES" <<'PY'
import json, pathlib, re, sys

version, code, size, digest, url, published, out, tag, notes = sys.argv[1:10]
overrides = {}
override_file = pathlib.Path("updates") / f"{version}.json"
if override_file.exists():
    overrides = json.loads(override_file.read_text())

changelog = overrides.get("changelog")
if not changelog:
    changelog = []
    if notes and pathlib.Path(notes).exists():
        for line in pathlib.Path(notes).read_text().splitlines():
            stripped = line.strip()
            if stripped.startswith(("- ", "* ")):
                changelog.append(re.sub(r"^[-*]\s+", "", stripped))
changelog = [c for c in changelog if c][:12] or ["تحسينات وإصلاحات عامة"]

manifest = {
    "versionCode": int(code),
    "versionName": version,
    "sizeBytes": int(size),
    "sha256": digest,
    "apkUrl": url,
    "mandatory": bool(overrides.get("mandatory", False)),
    "minSupportedVersionCode": int(overrides.get("minSupportedVersionCode", 0)),
    "changelog": changelog,
    "publishedAt": published,
}
pathlib.Path(out).write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
print(json.dumps(manifest, ensure_ascii=False, indent=2))
PY
