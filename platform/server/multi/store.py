"""Encrypted storage for provider API keys.

Keys are encrypted with Fernet (AES-128-CBC + HMAC) using a key file that is
created with mode 0600 and never exposed through the API. The public catalog
only returns a masked suffix.
"""
from __future__ import annotations

import os
import pathlib

from cryptography.fernet import Fernet, InvalidToken

from .. import config, db

_KEY_FILE = config.STATE_DIR / "provider-secrets.key"


def _key() -> bytes:
    override = os.environ.get("PROVIDER_SECRET_KEY", "").strip()
    if override:
        return override.encode()
    config.ensure_dirs()
    if _KEY_FILE.exists():
        return _KEY_FILE.read_bytes().strip()
    key = Fernet.generate_key()
    _KEY_FILE.write_bytes(key)
    try:
        _KEY_FILE.chmod(0o600)
    except OSError:
        pass
    return key


def _fernet() -> Fernet:
    return Fernet(_key())


def encrypt(secret: str) -> str:
    return _fernet().encrypt(secret.encode()).decode()


def decrypt(token: str) -> str | None:
    try:
        return _fernet().decrypt(token.encode()).decode()
    except (InvalidToken, ValueError):
        return None


def mask(secret: str | None) -> str | None:
    if not secret:
        return None
    if len(secret) <= 4:
        return "••••"
    return f"••••{secret[-4:]}"


def get_secret(provider: str) -> str | None:
    row = db.get_provider_credential(provider)
    if not row:
        return None
    return decrypt(str(row["secret_enc"]))


def save_secret(provider: str, secret: str, *, enabled: bool = True) -> None:
    db.set_provider_credential(provider, encrypt(secret), enabled=enabled)


def delete_secret(provider: str) -> int:
    return db.delete_provider_credential(provider)


def masked_secret(provider: str) -> str | None:
    return mask(get_secret(provider))


def is_enabled(provider: str) -> bool:
    row = db.get_provider_credential(provider)
    return True if not row else bool(row.get("enabled", 1))


def credential_rows() -> dict[str, dict]:
    result = {}
    for row in db.list_provider_credentials():
        item = dict(row)
        secret = decrypt(str(item.pop("secret_enc", "")))
        item["masked"] = mask(secret)
        item["configured"] = bool(secret)
        result[str(item["provider"])] = item
    return result


def key_path() -> pathlib.Path:
    return _KEY_FILE
