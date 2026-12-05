"""
Set AKASHA's admin password (stored only as a salted PBKDF2 hash in data/admin_auth.json).

    python scripts/set_admin_password.py
"""

import getpass
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "akasha_core"))
from security import auth  # noqa: E402

try:
    sys.stdout.reconfigure(encoding="utf-8")   # the ✅ below must not crash a cp1252 console
except Exception:
    pass

if __name__ == "__main__":
    if auth.is_configured():
        if input("An admin password already exists. Replace it? (y/N): ").strip().lower() != "y":
            sys.exit(0)
    pw = getpass.getpass("New admin password: ")
    if pw != getpass.getpass("Repeat it: "):
        print("Passwords don't match.")
        sys.exit(1)
    try:
        auth.set_password(pw)
    except ValueError as e:
        print(e)
        sys.exit(1)
    print("✅ Admin password saved (hashed). Say 'admin login' or 'I am Shivansh' to AKASHA to use it.")
