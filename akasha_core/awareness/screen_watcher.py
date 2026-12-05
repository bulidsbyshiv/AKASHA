"""
AKASHA — Screen awareness (proactive assistant).

Privacy-first: by default only the ACTIVE WINDOW TITLE is read (no screenshots).
A screenshot is taken only when the user clicks "Help me" or asks.

Triggers:
  • Coding continuously for N minutes   → "Stuck on main.py? Want me to look?"  [Help me] [Not now]
      Help me → screenshot → vision model finds the error → answer as a notification + in the app
  • Coding/gaming late at night (1–5 AM) → honest health nudge
  • Gaming for 90+ minutes               → playful nudge

For the live demo: set "WATCHER_CODING_MINUTES": 1 in data/settings.json,
or say "demo screen watcher" to trigger the coding prompt immediately.
"""

import os
import re
import sys
import threading
import time
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config
from tools.winapi import IS_WINDOWS, active_window_title, toast

CATEGORIES = [
    ("coding", re.compile(r"visual studio code|- vs code|pycharm|intellij|cursor|sublime text|notepad\+\+|"
                          r"android studio|jupyter|visual studio|webstorm|vim|neovim|\.py\b|\.js\b|\.java\b|\.cpp\b",
                          re.I)),
    ("gaming", re.compile(r"valorant|minecraft|gta|counter-strike|cs2|fortnite|pubg|bgmi|apex legends|"
                          r"league of legends|roblox|steam", re.I)),
    ("writing", re.compile(r"microsoft word|- word$|powerpoint|google docs|google slides|overleaf", re.I)),
    ("video", re.compile(r"youtube|netflix|prime video|hotstar|jiocinema", re.I)),
]

_state = {
    "enabled": config.WATCHER_ENABLED,
    "thread": None,
    "category": None,
    "since": 0.0,
    "last_seen": 0.0,
    "last_ping": 0.0,
    "cooldown": config.WATCHER_COOLDOWN,
    "title": "",
}
_provider = lambda: None      # returns the active AKASHAPipeline (set by the API)


def set_pipeline_provider(fn):
    global _provider
    _provider = fn


def set_enabled(on: bool):
    _state["enabled"] = bool(on)
    if on:
        start()


def status() -> dict:
    return {"enabled": _state["enabled"], "category": _state["category"],
            "minutes": round((time.time() - _state["since"]) / 60, 1) if _state["category"] else 0,
            "window": _state["title"]}


def classify(title: str):
    for name, rx in CATEGORIES:
        if rx.search(title or ""):
            return name
    return None


def _file_from_title(title: str) -> str:
    m = re.search(r"([\w\-. ]+\.(?:py|js|ts|java|cpp|c|html|css|tsx|jsx|go|rs|kt|ipynb))", title)
    return m.group(1).strip() if m else ""


def _emit(text: str, kind: str = "proactive"):
    p = _provider()
    if p is not None:
        p.emit({"kind": kind, "text": text})
        if callable(getattr(p, "speak", None)) and kind == "proactive_answer":
            try:
                p.speak(text[:300])
            except Exception:
                pass


def _help_with_screen():
    p = _provider()
    if p is None:
        return
    from tools.base import ToolContext
    import tools
    _emit("🔍 Looking at your screen…", "status")
    res = tools.execute("describe_screen", {
        "question": "The user is coding and might be stuck. Look at the code editor / terminal. Is there an error, "
                    "warning or bug visible? Quote it and give the fix in 2-4 short sentences. If nothing is wrong, "
                    "say what they're working on in one line."},
        ToolContext(user_id=p.user_id, is_admin=False, pipeline=p, emit=p.emit))
    answer = res.output if res.ok else f"I couldn't analyse the screen: {res.output}"
    try:
        toast("AKASHA 🔍", answer[:240])
    except Exception:
        pass
    _emit(answer, "proactive_answer")


def ping_coding(file_hint: str = "", minutes: int = None):
    minutes = minutes or config.WATCHER_CODING_MINUTES
    where = f" on {file_hint}" if file_hint else ""
    msg = f"You've been coding{where} for {minutes} min straight. Stuck on something? I can look at your screen."
    _state["last_ping"] = time.time()
    _emit(f"💡 {msg}")

    def on_button(label):
        if label.lower().startswith("help"):
            threading.Thread(target=_help_with_screen, daemon=True).start()
        else:
            _state["cooldown"] = config.WATCHER_COOLDOWN * 2

    if IS_WINDOWS:
        toast("AKASHA 💡", msg, buttons=["Help me", "Not now"], on_button=on_button)


def _tick():
    title = active_window_title()
    now = time.time()
    _state["title"] = title
    cat = classify(title)
    if cat != _state["category"]:
        if cat is None and now - _state["last_seen"] < 120:
            return                           # short alt-tab (e.g. to a browser) doesn't reset the timer
        _state["category"], _state["since"] = cat, now
    if cat:
        _state["last_seen"] = now
    if not cat or now - _state["last_ping"] < _state["cooldown"]:
        return
    minutes = (now - _state["since"]) / 60
    hour = datetime.now().hour
    if cat in ("coding", "gaming") and 1 <= hour < 5 and minutes > 5:
        _state["last_ping"] = now
        msg = ("It's past 1 AM and you're still at it. Honest opinion: your code after 2 AM is usually the code you "
               "delete tomorrow. Save, commit, sleep. 🌙")
        toast("AKASHA 🌙", msg)
        _emit(msg)
    elif cat == "coding" and minutes >= config.WATCHER_CODING_MINUTES:
        ping_coding(_file_from_title(title), int(minutes))
    elif cat == "gaming" and minutes >= 90:
        _state["last_ping"] = now
        msg = "90 minutes of gaming. Not judging… okay, slightly judging. Water break? 💧"
        toast("AKASHA 🎮", msg)
        _emit(msg)


def _loop():
    while True:
        time.sleep(config.WATCHER_INTERVAL)
        if not _state["enabled"]:
            continue
        try:
            _tick()
        except Exception as e:
            print(f"[Watcher] {e}")


def start():
    if not IS_WINDOWS:
        return
    if _state["thread"] is None or not _state["thread"].is_alive():
        _state["thread"] = threading.Thread(target=_loop, daemon=True, name="akasha-screen-watcher")
        _state["thread"].start()
        print("[Watcher] Screen awareness running (window titles only).")
