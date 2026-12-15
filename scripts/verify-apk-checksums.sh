#!/usr/bin/env bash
# Recomputes every published APK digest and compares it with dist/SHA256SUMS.
set -uo pipefail
cd "$(dirname "$0")/.." || exit 1

manifest="dist/SHA256SUMS"
[[ -f "$manifest" ]] || { echo "missing $manifest"; exit 1; }

apks=$(find dist -maxdepth 1 -name '*.apk' | wc -l)
listed=$(grep -c '\.apk$' "$manifest")
echo "APK files: $apks · manifest entries: $listed"
[[ "$apks" -eq "$listed" ]] || { echo "manifest does not cover every APK"; exit 1; }

if (cd dist && sha256sum -c SHA256SUMS --quiet); then
  echo "All published APK checksums match the manifest."
else
  echo "Checksum mismatch — a published APK changed after it was recorded."
  exit 1
fi
