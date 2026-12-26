#!/usr/bin/env bash
# Verify the public website, APK, backend, Compose containers and social assets.
# Usage: platform/verify_stack.sh [--repair]
set -u
cd "$(dirname "$0")/.."

PUBLIC_BASE_URL="${PUBLIC_BASE_URL:-http://127.0.0.1:12000}"
BACKEND_PUBLIC_URL="${BACKEND_PUBLIC_URL:-http://127.0.0.1:12001}"
SITE_URL="${SITE_URL:-$PUBLIC_BASE_URL/}"
APK_URL="${APK_URL:-$PUBLIC_BASE_URL/downloads/android/latest.apk}"
BACKEND_URL="${BACKEND_URL:-$BACKEND_PUBLIC_URL/healthz}"
FAILED=0
TMP="$(mktemp)"
trap 'rm -f "$TMP"' EXIT

pass() { printf 'PASS  %s\n' "$*"; }
fail() { printf 'FAIL  %s\n' "$*"; FAILED=1; }

check_http() {
  local name="$1" url="$2" needle="${3:-}" code
  code="$(curl -L -sS -o "$TMP" -w '%{http_code}' --max-time 25 "$url" 2>/dev/null || true)"
  if [ "$code" != "200" ]; then
    fail "$name returned HTTP ${code:-none} ($url)"
    return
  fi
  if [ -n "$needle" ] && ! grep -q "$needle" "$TMP"; then
    fail "$name is missing expected content ($needle)"
    return
  fi
  pass "$name"
}

check_apk() {
  local headers size
  headers="$(curl -sSIL --max-time 25 "$APK_URL" 2>/dev/null || true)"
  size="$(printf '%s\n' "$headers" | awk 'BEGIN{IGNORECASE=1} /^content-length:/ {gsub("\r",""); print $2}' | tail -1)"
  if ! printf '%s\n' "$headers" | grep -qE 'HTTP/[0-9.]+ 200'; then
    fail "APK is not reachable ($APK_URL)"
    return
  fi
  if [ -z "$size" ] || [ "$size" -lt 1000000 ]; then
    fail "APK is too small or has no content-length (${size:-unknown} bytes)"
    return
  fi
  pass "APK ($size bytes)"
}

check_compose() {
  local docker_cmd=() ps line service state health
  if docker info >/dev/null 2>&1; then
    docker_cmd=(docker)
  elif sudo -n docker info >/dev/null 2>&1; then
    docker_cmd=(sudo -n docker)
  else
    fail "Docker daemon is not reachable"
    return
  fi
  ps="$("${docker_cmd[@]}" compose ps --format '{{.Service}}|{{.State}}|{{.Health}}' 2>/dev/null || true)"
  if printf '%s\n' "$ps" | grep -q '^platform|'; then
    for service in platform backend bot; do
      line="$(printf '%s\n' "$ps" | awk -F'|' -v s="$service" '$1 == s {print; exit}')"
      if [ -z "$line" ]; then
        fail "Compose service $service is missing"
        continue
      fi
      IFS='|' read -r _ state health <<<"$line"
      if [ "$state" != "running" ]; then
        fail "Compose service $service is $state"
      elif [ "$service" != "bot" ] && [ "$health" != "healthy" ]; then
        fail "Compose service $service health is ${health:-unknown}"
      else
        pass "Compose service $service ($state${health:+, $health})"
      fi
    done
    return
  fi

  # The sandbox deployment uses standalone restart-always containers.
  for service in platform backend bot; do
    name="tempmail-pro-$service"
    state="$("${docker_cmd[@]}" inspect "$name" --format '{{.State.Status}}' 2>/dev/null || true)"
    health="$("${docker_cmd[@]}" inspect "$name" --format '{{if .State.Health}}{{.State.Health.Status}}{{end}}' 2>/dev/null || true)"
    if [ -z "$state" ]; then
      fail "Container $name is missing"
    elif [ "$state" != "running" ]; then
      fail "Container $name is $state"
    elif [ "$service" != "bot" ] && [ "$health" != "healthy" ]; then
      fail "Container $name health is ${health:-unknown}"
    else
      pass "Container $name ($state${health:+, $health})"
    fi
  done
}

check_http "website" "$SITE_URL" "TempMail Pro"
check_http "platform health" "$PUBLIC_BASE_URL/api/v1/health"
check_http "mail health" "$PUBLIC_BASE_URL/api/v1/mail/health"
check_http "backend health" "$BACKEND_URL"
check_apk
check_compose

if [ -f platform/state/telegram.env ] && grep -q '^TELEGRAM_BOT_TOKEN=.' platform/state/telegram.env 2>/dev/null; then
  heartbeat="platform/state/telegram-bot.heartbeat"
  if [ -f "$heartbeat" ] && [ $(( $(date +%s) - $(stat -c %Y "$heartbeat") )) -lt 300 ]; then
    pass "bot heartbeat"
  else
    fail "bot heartbeat is stale or missing ($heartbeat)"
  fi
fi

for asset in \
  platform/social/promo-1080.png \
  platform/social/promo-1080.mp4 \
  platform/social/youtube-thumb-1280x720.png; do
  if [ -s "$asset" ]; then
    pass "asset $asset"
  else
    fail "asset $asset is missing or empty"
  fi
done

if [ "$FAILED" -ne 0 ] && [ "${1:-}" = "--repair" ] && [ "${VERIFY_REPAIR_ACTIVE:-0}" != "1" ]; then
  if sudo -n docker inspect tempmail-pro-platform >/dev/null 2>&1; then
    printf '\nAttempting one repair with platform/containerctl.sh start...\n'
    VERIFY_REPAIR_ACTIVE=1 platform/containerctl.sh start || true
    VERIFY_REPAIR_ACTIVE=1 platform/backendctl.sh start || true
    sudo -n docker start tempmail-pro-bot >/dev/null 2>&1 || true
  else
    printf '\nAttempting one repair with platform/stackctl.sh start...\n'
    VERIFY_REPAIR_ACTIVE=1 platform/stackctl.sh start || true
  fi
  sleep 8
  export VERIFY_REPAIR_ACTIVE=1
  exec "$0"
fi

if [ "$FAILED" -ne 0 ]; then
  printf '\nStack verification failed.\n'
  exit 1
fi
printf '\nAll checks passed.\n'
