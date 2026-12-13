"""Secret handling for OneMap credentials.

Priority order for the API token:
    1. ONEMAP_TOKEN environment variable
    2. macOS Keychain item (service "onemap-meetup", account "token")
    3. ~/.onemap_meetup/token  (mode 600)

If only an email/password pair is available, the client exchanges it for a
token at /api/auth/post/getToken. The password is only ever read from the
environment or the Keychain, never from a plain file.
"""

from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
from pathlib import Path

KEYCHAIN_SERVICE = "onemap-meetup"
CONFIG_DIR = Path.home() / ".onemap_meetup"
TOKEN_FILE = CONFIG_DIR / "token"
CACHE_FILE = CONFIG_DIR / "cache.json"

IS_MAC = sys.platform == "darwin"


def _keychain_get(account: str) -> str | None:
    if not IS_MAC:
        return None
    result = subprocess.run(
        ["security", "find-generic-password", "-s", KEYCHAIN_SERVICE, "-a", account, "-w"],
        capture_output=True, text=True,
    )
    if result.returncode != 0:
        return None
    return result.stdout.strip() or None


def _keychain_set(account: str, value: str) -> bool:
    """Store a value without exposing it in argv (password is fed on stdin)."""
    if not IS_MAC:
        return False
    result = subprocess.run(
        ["security", "add-generic-password", "-U", "-a", account, "-s", KEYCHAIN_SERVICE, "-w"],
        input=f"{value}\n{value}\n", text=True, capture_output=True,
    )
    return result.returncode == 0


def _keychain_delete(account: str) -> None:
    if not IS_MAC:
        return
    subprocess.run(
        ["security", "delete-generic-password", "-s", KEYCHAIN_SERVICE, "-a", account],
        capture_output=True,
    )


def _read_token_file() -> str | None:
    try:
        if not TOKEN_FILE.is_file():
            return None
        mode = stat.S_IMODE(TOKEN_FILE.stat().st_mode)
        if mode & 0o077:
            TOKEN_FILE.chmod(0o600)
        return TOKEN_FILE.read_text(encoding="utf-8").strip() or None
    except OSError:
        return None


def looks_like_token(token: str) -> bool:
    """OneMap tokens are long JWTs (three dot-separated parts)."""
    token = token.strip()
    return token.count(".") == 2 and len(token) >= 200


# macOS `security` silently truncates generic-password data to 128 bytes, and
# OneMap tokens are ~570+ characters, so long tokens live in a private file.
KEYCHAIN_MAX_BYTES = 128


def load_token() -> str | None:
    env = os.environ.get("ONEMAP_TOKEN", "").strip()
    if env:
        return env
    for candidate in (_read_token_file(), _keychain_get("token")):
        if candidate and looks_like_token(candidate):
            return candidate
    return None


def _write_token_file(token: str) -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    TOKEN_FILE.write_text(token + "\n", encoding="utf-8")
    TOKEN_FILE.chmod(0o600)


def save_token(token: str, remember: bool = True) -> None:
    token = token.strip()
    if not token:
        return
    if remember and len(token.encode("utf-8")) <= KEYCHAIN_MAX_BYTES:
        if _keychain_set("token", token):
            return
    elif _keychain_get("token") is not None:
        # Remove a truncated leftover so it cannot shadow the real token.
        _keychain_delete("token")
    _write_token_file(token)


def clear_token() -> None:
    _keychain_delete("token")
    try:
        TOKEN_FILE.unlink()
    except OSError:
        pass


def load_credentials() -> tuple[str | None, str | None]:
    email = os.environ.get("ONEMAP_EMAIL", "").strip() or _keychain_get("email")
    password = os.environ.get("ONEMAP_PASSWORD", "").strip() or _keychain_get("password")
    return email, password


def save_credentials(email: str, password: str) -> bool:
    """Persist email/password in the Keychain so tokens can refresh themselves."""
    if not IS_MAC:
        return False
    return _keychain_set("email", email) and _keychain_set("password", password)


def clear_credentials() -> None:
    _keychain_delete("email")
    _keychain_delete("password")


def load_cache() -> dict:
    try:
        return json.loads(CACHE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_cache(cache: dict) -> None:
    try:
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        CACHE_FILE.write_text(json.dumps(cache), encoding="utf-8")
        CACHE_FILE.chmod(0o600)
    except OSError:
        pass
