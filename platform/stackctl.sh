#!/usr/bin/env bash
# Start the repository's 24/7 Docker Compose stack.
set -euo pipefail
cd "$(dirname "$0")/.."

init_runtime() {
  mkdir -p platform/state
  chmod 700 platform/state
  if [ ! -f platform/state/admin.env ]; then
    python3 - <<'PY'
import pathlib
import secrets

path = pathlib.Path("platform/state/admin.env")
path.write_text(
    "PLATFORM_ADMIN_TOKEN=" + secrets.token_urlsafe(32) + "\n"
    "PLATFORM_SECURITY_HASH_SECRET=" + secrets.token_hex(32) + "\n",
    encoding="utf-8",
)
path.chmod(0o600)
PY
  fi
  if [ ! -f platform/state/telegram.env ]; then
    if [ -z "${TELEGRAM_BOT_TOKEN:-}" ]; then
      echo "TELEGRAM_BOT_TOKEN is required to create platform/state/telegram.env" >&2
      exit 2
    fi
    (
      umask 077
      printf 'TELEGRAM_BOT_TOKEN=%s\n' "$TELEGRAM_BOT_TOKEN" > platform/state/telegram.env
      if [ -n "${TELEGRAM_ADMIN_IDS:-}" ]; then
        printf 'TELEGRAM_ADMIN_IDS=%s\n' "$TELEGRAM_ADMIN_IDS" >> platform/state/telegram.env
      fi
    )
  fi
}

if [ "${1:-start}" = "init" ]; then
  init_runtime
  echo "runtime env files are ready under platform/state"
  exit 0
fi

for file in platform/state/admin.env platform/state/telegram.env; do
  if [ ! -f "$file" ]; then
    init_runtime
    break
  fi
done

DOCKER=(docker)
if ! docker info >/dev/null 2>&1; then
  if ! sudo -n docker info >/dev/null 2>&1; then
    if command -v systemctl >/dev/null 2>&1 && systemctl is-system-running >/dev/null 2>&1; then
      sudo -n systemctl start docker
    else
      sudo -n setsid nohup dockerd > platform/state/docker.log 2>&1 &
      sleep 5
    fi
  fi
  DOCKER=(sudo -n env "USER_UID=$(id -u)" "USER_GID=$(id -g)" docker)
fi

export USER_UID="$(id -u)" USER_GID="$(id -g)"
case "${1:-start}" in
  start)
    "${DOCKER[@]}" compose up -d --build
    "${DOCKER[@]}" compose ps
    ;;
  stop)
    "${DOCKER[@]}" compose down
    ;;
  restart)
    "${DOCKER[@]}" compose up -d --build --force-recreate
    ;;
  status)
    "${DOCKER[@]}" compose ps
    ;;
  logs)
    shift || true
    "${DOCKER[@]}" compose logs -f --tail=100 "$@"
    ;;
  *)
    echo "usage: $0 {start|stop|restart|status|logs [service...]}" >&2
    exit 2
    ;;
esac
