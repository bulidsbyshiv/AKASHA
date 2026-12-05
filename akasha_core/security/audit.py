"""AKASHA — security audit log (one JSON object per line in data/security_audit.log)."""

import json
import os
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config

_lock = threading.Lock()


def audit(event: str, user: str = "?", detail: str = "", **extra):
    entry = {"time": time.strftime("%Y-%m-%d %H:%M:%S"), "event": event,
             "user": user, "detail": str(detail)[:300]}
    entry.update({k: str(v)[:300] for k, v in extra.items()})
    try:
        with _lock, open(config.AUDIT_LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except Exception:
        pass


def recent(n: int = 20) -> list:
    if not os.path.exists(config.AUDIT_LOG):
        return []
    with open(config.AUDIT_LOG, "r", encoding="utf-8") as f:
        lines = f.readlines()[-n:]
    out = []
    for line in lines:
        try:
            out.append(json.loads(line))
        except Exception:
            pass
    return out
