#!/usr/bin/env bash
# Verify the Android artefacts the security model depends on:
#   * the APK signature fingerprint matches the pinned developer certificate
#   * a modified APK fails APK Signature Scheme verification
#   * a re-signed clone has a different certificate and would be blocked at runtime
#   * no obvious private key / API-key material is embedded in the APK
# Usage: scripts/security-self-test.sh path/to/app.apk [expected-sha256]
set -euo pipefail
APK="${1:?usage: $0 app.apk [expected-sha256]}"
EXPECTED="${2:-}"
SDK="${ANDROID_HOME:-/opt/android-sdk}"
APKSIGNER="${APKSIGNER:-$(find "$SDK/build-tools" -type f -name apksigner 2>/dev/null | sort -V | tail -1)}"
ZIPALIGN="${ZIPALIGN:-$(find "$SDK/build-tools" -type f -name zipalign 2>/dev/null | sort -V | tail -1)}"
[ -n "$APKSIGNER" ] && [ -x "$APKSIGNER" ] || { echo "apksigner not found" >&2; exit 2; }
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

fingerprint() {
  "$APKSIGNER" verify --print-certs "$1" 2>/dev/null | sed -n 's/^Signer #1 certificate SHA-256 digest: //p' | head -1
}

TEST_SIGNER=0
if ! "$APKSIGNER" verify "$APK" >/dev/null 2>&1; then
  echo "[info] APK is unsigned; signing a local test copy (not a release artefact)"
  TEST_SIGNER=1
  keytool -genkeypair -keystore "$TMP/test.jks" -storepass testpass -keypass testpass \
    -alias test -keyalg RSA -keysize 2048 -validity 365 \
    -dname "CN=TempMail Pro Test, O=BHN Softech, C=SA" >/dev/null 2>&1
  "$ZIPALIGN" -p -f 4 "$APK" "$TMP/aligned.apk"
  "$APKSIGNER" sign --ks "$TMP/test.jks" --ks-pass pass:testpass --key-pass pass:testpass \
    --out "$TMP/signed.apk" "$TMP/aligned.apk" >/dev/null
  APK="$TMP/signed.apk"
  EXPECTED="${EXPECTED:-$(fingerprint "$APK")}"
fi

ACTUAL="$(fingerprint "$APK")"
echo "[ok] signer SHA-256: $ACTUAL"
[ -n "$ACTUAL" ] || { echo "[fail] APK has no signer certificate" >&2; exit 1; }
if [ -n "$EXPECTED" ]; then
  NORMALIZED_EXPECTED="$(echo "$EXPECTED" | tr -d ':' | tr 'A-F' 'a-f')"
  NORMALIZED_ACTUAL="$(echo "$ACTUAL" | tr -d ':' | tr 'A-F' 'a-f')"
  [ "$NORMALIZED_EXPECTED" = "$NORMALIZED_ACTUAL" ] || {
    echo "[fail] signer does not match pinned certificate" >&2
    exit 1
  }
  if [ "$TEST_SIGNER" = "1" ]; then
    echo "[ok] test signer matches its own fingerprint (production pin is checked on a signed release)"
  else
    echo "[ok] signer matches the pinned developer certificate"
  fi
else
  echo "[warn] no expected fingerprint supplied; pin comparison skipped"
fi

# Add one entry after signing. Any byte change invalidates the v2/v3 signature.
python3 - "$APK" "$TMP/tampered.apk" <<'PY'
import sys, zipfile
source, target = sys.argv[1], sys.argv[2]
with zipfile.ZipFile(source) as src, zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as dst:
    for info in src.infolist():
        dst.writestr(info, src.read(info.filename))
    dst.writestr("assets/tamper.txt", b"security self-test")
PY
if "$APKSIGNER" verify "$TMP/tampered.apk" >/dev/null 2>&1; then
  echo "[fail] a modified APK still verifies" >&2
  exit 1
fi
echo "[ok] modified APK fails signature verification (tamper protection)"

# A clone re-signed with another key must not match the pinned certificate.
keytool -genkeypair -keystore "$TMP/clone.jks" -storepass clonepass -keypass clonepass \
  -alias clone -keyalg RSA -keysize 2048 -validity 365 \
  -dname "CN=Clone, O=Unknown, C=XX" >/dev/null 2>&1
"$ZIPALIGN" -p -f 4 "$APK" "$TMP/clone-aligned.apk"
"$APKSIGNER" sign --ks "$TMP/clone.jks" --ks-pass pass:clonepass --key-pass pass:clonepass \
  --out "$TMP/clone.apk" "$TMP/clone-aligned.apk" >/dev/null
CLONE="$(fingerprint "$TMP/clone.apk")"
[ "$CLONE" != "$ACTUAL" ] || { echo "[fail] clone has the same signer" >&2; exit 1; }
echo "[ok] re-signed clone has a different signer and would be blocked"

if grep -aE 'BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY|AIza[0-9A-Za-z_-]{35}|xox[baprs]-[0-9A-Za-z-]+' "$APK" >/dev/null; then
  echo "[fail] APK contains a private key or API token" >&2
  exit 1
fi
echo "[ok] no private key or API token pattern found in the APK"

"$APKSIGNER" verify --verbose "$APK" | grep -E 'Verified using v[23] scheme|Number of signers' || true
echo "[done] security self-test passed"
