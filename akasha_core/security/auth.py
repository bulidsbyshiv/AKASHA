"""
AKASHA — Admin authentication.

  • The admin password is never stored in code or in git. Only a salted
    PBKDF2-SHA256 hash lives in data/admin_auth.json.
      Set it once with:   python scripts/set_admin_password.py
  • Exact match only (constant-time compare). Saying a word that merely
    *contains* the password does nothing.
  • 3 wrong attempts → 5 minute lockout. Every attempt is written to the audit log.
  • Admin mode expires after 30 minutes of inactivity.
"""

import hashlib
import hmac
import json
import os
import secrets
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config
from security.audit import audit

ITERATIONS = 200_000

_lock = threading.Lock()
_failed = {"count": 0, "locked_until": 0.0}     # process-wide: switching users won't reset it
# Shown once the password has failed twice: physical access to the PC is the owner's way back in.
FORGOT_HINT = (" Forgot it? Reset it on this PC in a terminal:  "
               ".venv\\Scripts\\python scripts\\set_admin_password.py")


def _hash(password: str, salt: bytes, iterations: int = ITERATIONS) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations).hex()


def set_password(password: str):
    if len(password) < 4:
        raise ValueError("Password must be at least 4 characters.")
    salt = secrets.token_bytes(16)
    data = {"salt": salt.hex(), "hash": _hash(password, salt), "iterations": ITERATIONS,
            "created": time.strftime("%Y-%m-%d %H:%M:%S")}
    with open(config.ADMIN_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    audit("admin_password_set", user="setup")


def is_configured() -> bool:
    return os.path.exists(config.ADMIN_FILE)


def verify(password: str, user: str = "?") -> tuple:
    """Returns (ok: bool, message: str)."""
    with _lock:
        now = time.time()
        if now < _failed["locked_until"]:
            wait = int(_failed["locked_until"] - now)
            audit("admin_login_blocked", user=user, detail=f"locked {wait}s")
            return False, (f"Too many wrong attempts. Admin login is locked for {wait // 60}m {wait % 60}s."
                           + FORGOT_HINT)
        if not is_configured():
            return False, ("No admin password is set yet. Run:  python scripts/set_admin_password.py")
        try:
            with open(config.ADMIN_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            ok = hmac.compare_digest(
                _hash(password.strip(), bytes.fromhex(data["salt"]), data.get("iterations", ITERATIONS)),
                data["hash"])
        except Exception as e:
            return False, f"Admin auth file is unreadable ({e})."

        if ok:
            _failed["count"] = 0
            audit("admin_login_ok", user=user)
            return True, "ok"

        _failed["count"] += 1
        left = config.ADMIN_MAX_ATTEMPTS - _failed["count"]
        audit("admin_login_failed", user=user, detail=f"attempt {_failed['count']}")
        if left <= 0:
            _failed["count"] = 0
            _failed["locked_until"] = now + config.ADMIN_LOCKOUT_MINUTES * 60
            return False, (f"Wrong password. Admin login locked for {config.ADMIN_LOCKOUT_MINUTES} minutes."
                           + FORGOT_HINT)
        return False, f"Wrong password. {left} attempt(s) left." + (FORGOT_HINT if left == 1 else "")


class AdminSession:
    """Per-conversation admin state with inactivity timeout."""

    def __init__(self):
        self.active = False
        self.last_activity = 0.0
        self.awaiting_password = False

    def login(self):
        self.active = True
        self.awaiting_password = False
        self.last_activity = time.time()

    def logout(self):
        self.active = False
        self.awaiting_password = False

    def check(self) -> bool:
        """True if admin is active; auto-expires after inactivity."""
        if self.active and time.time() - self.last_activity > config.ADMIN_SESSION_MINUTES * 60:
            self.active = False
            audit("admin_session_expired")
        if self.active:
            self.last_activity = time.time()
        return self.active
