"""
AKASHA — Action safety policy.

Every tool call (from a fast intent OR from the LLM) passes through decide()
before it runs. Four tiers:

  SAFE      → runs immediately           (open app, search, read stats …)
  CONFIRM   → AKASHA asks "yes/no" first  (run a command, send a message, delete …)
              Admin skips the question for commands/scripts, but NOT for
              irreversible or outward actions (delete, shutdown, sending messages).
  ADMIN     → admin only, still confirmed  (wipe memory …)
  BLOCKED   → refused for everyone         (format a drive, delete System32 …)
              Even the creator can't brick the PC by voice by accident.

Why: the LLM can hallucinate or be prompt-injected by a web page/file.
A 7B model must never be able to run 'del /s C:\\' unchecked.
"""

import re
import time
from dataclasses import dataclass, field

SAFE, CONFIRM, ADMIN, BLOCKED = "safe", "confirm", "admin", "blocked"

# Patterns that are refused no matter who asks.
BLOCKED_PATTERNS = [
    r"\bformat(\.com)?\s+[a-z]:", r"\bdiskpart\b", r"\bbcdedit\b", r"\bcipher\s+/w",
    r"\bvssadmin\s+delete", r"\bwbadmin\s+delete", r"\bmkfs\b", r"\bdd\s+if=",
    r"(rd|rmdir)\s+/s\s+/q\s+[a-z]:\\?\s*$", r"(rd|rmdir)\s+/s.*\\windows",
    r"del\s+/[fsq].*[a-z]:\\(\*|windows|system32)", r"remove-item.*[a-z]:\\(windows|\*)",
    r"remove-item\s+-recurse.*[a-z]:\\?\s*(-|$)", r"system32",
    r"reg(\.exe)?\s+delete\s+hk(lm|ey_local_machine)", r"\btakeown\b.*windows",
    r"shutil\.rmtree\(\s*['\"]?[a-z]:\\\\?['\"]?\s*\)", r"rm\s+-rf\s+/",
    r"set-executionpolicy\s+unrestricted", r"invoke-expression.*downloadstring",
    r"iex\s*\(.*net\.webclient", r"\bnet\s+user\s+\S+\s+/add", r"disable-windowsoptionalfeature",
    r"\bschtasks\b.*/create", r"\bsc\s+(delete|config)\b",
]
_BLOCKED_RE = [re.compile(p, re.IGNORECASE) for p in BLOCKED_PATTERNS]

# Read-only commands that are fine to run without asking.
READONLY_COMMANDS = [
    "ipconfig", "systeminfo", "tasklist", "whoami", "hostname", "ver", "ping", "dir",
    "echo", "type", "tree", "date /t", "time /t", "nvidia-smi", "netstat", "getmac",
    "wmic cpu get", "wmic os get", "wmic diskdrive get", "wmic memorychip get",
    "get-process", "get-childitem", "get-date", "get-computerinfo", "get-service",
    "get-netipaddress", "get-volume", "test-connection", "python --version", "pip list",
    "git status", "git log", "node --version", "ollama list",
]
# Characters that chain/redirect commands — a "read-only" command using them needs confirmation.
_CHAIN_RE = re.compile(r"[&|;>`]|\$\(")


def classify_command(cmd: str) -> str:
    c = (cmd or "").strip().lower()
    if not c:
        return BLOCKED
    if any(rx.search(c) for rx in _BLOCKED_RE):
        return BLOCKED
    if not _CHAIN_RE.search(c) and any(c == ro or c.startswith(ro + " ") for ro in READONLY_COMMANDS):
        return SAFE
    return CONFIRM


def classify_python(code: str) -> str:
    c = (code or "").lower()
    if any(rx.search(c) for rx in _BLOCKED_RE):
        return BLOCKED
    return CONFIRM


@dataclass
class Decision:
    action: str            # "allow" | "confirm" | "deny"
    reason: str = ""
    risk: str = ""         # the risk worked out for these arguments (shown in the UI)


def decide(tool, args: dict, is_admin: bool) -> Decision:
    """tool: a tools.base.Tool. Returns what to do with this call."""
    risk = tool.risk
    if tool.name == "run_command":
        risk = classify_command(args.get("command", ""))
    elif tool.name == "execute_python":
        risk = classify_python(args.get("code", ""))
    elif callable(getattr(tool, "risk_fn", None)):
        risk = tool.risk_fn(args) or risk

    if risk == BLOCKED:
        return Decision("deny", "This action is on AKASHA's blocked list (it could damage the system).", risk)
    if risk == ADMIN:
        if not is_admin:
            return Decision("deny", "That needs admin access. Say 'admin login' first.", risk)
        return Decision("confirm", "admin action", risk)
    if risk == CONFIRM:
        if is_admin and not tool.always_confirm:
            return Decision("allow", "admin", risk)
        return Decision("confirm", "needs confirmation", risk)
    return Decision("allow", "", risk)


# ── Gestures (v2.5) ──────────────────────────────────────────────────────────
# 👎 may cancel anything. 👍 may only approve actions that can be undone and stay on this PC: a hand in front of
# the camera by accident must never send a message, shut the PC down or run code. Everything else needs a
# spoken or typed "yes".
GESTURE_APPROVABLE = {"delete_file", "sleep_pc"}       # delete_file only moves to the Recycle Bin
_GESTURE_WHY = {
    "send_whatsapp": "it sends a message to another person",
    "power": "it can't be undone",
    "empty_recycle_bin": "it can't be undone",
    "wipe_memory": "it can't be undone",
    "run_command": "you should read a command before it runs",
    "execute_python": "you should read code before it runs",
    "save_file": "it would overwrite a file",
    "open_file": "it would start a program",
}


def gesture_can_approve(tool, args: dict, is_admin: bool):
    """Can a 👍 gesture approve this pending action? Returns (ok, reason)."""
    if tool is None:
        return False, "I don't know that action any more"
    d = decide(tool, args or {}, is_admin)
    if d.risk in (ADMIN, BLOCKED):
        return False, "admin actions need a typed or spoken yes"
    if tool.name not in GESTURE_APPROVABLE:
        return False, _GESTURE_WHY.get(tool.name, "it isn't on the short list of actions a gesture may approve")
    return True, ""


# ── Pending confirmations ────────────────────────────────────────────────────
YES_WORDS = {"yes", "y", "yeah", "yep", "yup", "haan", "han", "ha", "haa", "haan ji", "ji", "ji haan",
             "ok", "okay", "sure", "confirm", "confirmed", "do it", "go ahead", "proceed", "kar do",
             "karo", "kardo", "theek hai", "thik hai", "chalo", "bilkul", "of course", "yes please",
             "haan kar do", "ha kar do", "send it", "run it", "delete it"}
NO_WORDS = {"no", "n", "nope", "nah", "nahi", "nahin", "na", "cancel", "stop", "don't", "dont",
            "mat karo", "mat kar", "ruk", "ruko", "rehne do", "leave it", "abort", "never mind",
            "nevermind", "no thanks"}


def parse_yes_no(text: str):
    """Returns True / False / None (not a yes/no answer)."""
    t = re.sub(r"[^\w\s']", "", (text or "").lower()).strip()
    t = re.sub(r"^(akasha|aakash|akash)\s+", "", t)
    if t in YES_WORDS:
        return True
    if t in NO_WORDS:
        return False
    first = " ".join(t.split()[:2])
    if first in YES_WORDS or t.split()[:1] and t.split()[0] in {"yes", "haan", "yeah", "ok", "okay"}:
        return True
    if t.split()[:1] and t.split()[0] in {"no", "nahi", "cancel", "nope"}:
        return False
    return None


@dataclass
class PendingAction:
    tool_name: str
    args: dict
    summary: str
    created: float = field(default_factory=time.time)

    def expired(self, timeout: float) -> bool:
        return time.time() - self.created > timeout
