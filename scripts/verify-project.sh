#!/usr/bin/env bash
# Fails the build when a file needed to rebuild the app from source is missing.
set -uo pipefail

fail=0
required=(
  "settings.gradle"
  "build.gradle"
  "gradle.properties"
  "gradlew"
  "gradlew.bat"
  "gradle/wrapper/gradle-wrapper.jar"
  "gradle/wrapper/gradle-wrapper.properties"
  "app/build.gradle"
  "app/src/main/AndroidManifest.xml"
  "app/src/main/java/com/bhnsoftech/tempmailpro/MainActivity.kt"
  "app/src/main/res/values/styles.xml"
  "app/src/test/java/com/bhnsoftech/tempmailpro/QuickActionsTest.kt"
  "README.md"
  "LICENSE"
)

for path in "${required[@]}"; do
  if [[ -e "$path" ]]; then
    printf '  ok    %s\n' "$path"
  else
    printf '  MISS  %s\n' "$path"
    fail=1
  fi
done

check() {
  local label="$1" pattern="$2" file="$3"
  if grep -qE "$pattern" "$file" 2>/dev/null; then
    printf '  ok    %s\n' "$label"
  else
    printf '  FAIL  %s (%s missing in %s)\n' "$label" "$pattern" "$file"
    fail=1
  fi
}

check "namespace is com.bhnsoftech.tempmailpro" "namespace 'com\\.bhnsoftech\\.tempmailpro'" app/build.gradle
check "launcher activity declared" 'android.intent.category.LAUNCHER' app/src/main/AndroidManifest.xml
check "applicationId unchanged" 'applicationId "com\.bhnsoftech\.tempmailpro"' app/build.gradle
check "minSdk is 26" 'minSdk 26' app/build.gradle
check "wrapper is executable" 'distributionUrl=https' gradle/wrapper/gradle-wrapper.properties

# The release keystore is deliberately not committed; CI builds unsigned without it.
if [[ -f keystore/release.jks ]]; then
  echo "  ok    keystore/release.jks (local signing)"
else
  echo "  note  keystore/release.jks absent — release build will be unsigned"
fi

if [[ ! -x gradlew ]]; then
  printf '  FAIL  gradlew is not executable\n'
  fail=1
fi

if [[ $fail -ne 0 ]]; then
  echo "Project structure check failed."
  exit 1
fi
echo "Project structure check passed."
