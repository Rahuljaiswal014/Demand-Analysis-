"""Viewer gate (the Streamlit app's APP_PASSWORD gate, carried over). With APP_PASSWORD set, every /api request except health,
status and the sign-in itself needs a session cookie, which the sign-in page gets by giving the password once per browser
session. Without APP_PASSWORD (as on this computer) the app opens straight away.

The cookie holds an expiry time signed with HMAC-SHA256 (no user data). Its key is SESSION_SECRET when set (sessions then
survive a restart), otherwise a random key made at start-up. Repeated wrong passwords from one address are slowed down."""
from __future__ import annotations

import base64
import hmac
import secrets
import threading
import time
from hashlib import sha256

from demand import config as cfg

COOKIE = "hm_session"
SESSION_SECONDS = 7 * 24 * 3600
OPEN_PATHS = {"/api/health", "/api/status", "/api/auth/status", "/api/auth/login", "/api/auth/logout"}
MAX_FAILURES, WINDOW = 8, 15 * 60                 # wrong passwords per address per window before a pause

_KEY = (cfg.setting("SESSION_SECRET") or secrets.token_hex(32)).encode()
_failures: dict[str, list[float]] = {}
_lock = threading.Lock()


def password() -> str:
    return cfg.setting("APP_PASSWORD")


def required() -> bool:
    return bool(password())


def _sign(payload: bytes) -> str:
    return base64.urlsafe_b64encode(hmac.new(_KEY, payload, sha256).digest()).decode().rstrip("=")


def make_token() -> str:
    exp = str(int(time.time()) + SESSION_SECONDS).encode()
    return base64.urlsafe_b64encode(exp).decode().rstrip("=") + "." + _sign(exp)


def valid(token: str | None) -> bool:
    if not token or "." not in token:
        return False
    head, sig = token.split(".", 1)
    try:
        exp = base64.urlsafe_b64decode(head + "=" * (-len(head) % 4))
        return hmac.compare_digest(sig, _sign(exp)) and int(exp) > time.time()
    except (ValueError, TypeError):
        return False


MAX_FAILURES_ALL = 60                              # wrong passwords from all addresses together per window


def blocked(address: str) -> bool:
    """Too many wrong passwords lately, from this address or from everyone together (addresses can be varied)."""
    now = time.time()
    with _lock:
        for k in list(_failures):
            _failures[k] = [t for t in _failures[k] if now - t < WINDOW]
            if not _failures[k]:
                del _failures[k]
        total = sum(len(v) for v in _failures.values())
        return len(_failures.get(address, [])) >= MAX_FAILURES or total >= MAX_FAILURES_ALL


def check_password(given: str, address: str) -> bool:
    ok = hmac.compare_digest(given.encode(), password().encode())
    if not ok:
        with _lock:
            _failures.setdefault(address, []).append(time.time())
    return ok


def allowed(path: str, token: str | None) -> bool:
    """Whether a request may go through the gate."""
    return not required() or not path.startswith("/api/") or path in OPEN_PATHS or valid(token)

