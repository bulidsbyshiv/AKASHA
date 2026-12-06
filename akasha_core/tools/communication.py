"""
AKASHA — Communication & assistant tools:
  • send_notification / read_notifications (reads the real Windows notification centre)
  • send_whatsapp (WhatsApp Desktop, falls back to WhatsApp Web) + contacts
  • send_email (opens your mail app with the draft)
  • set_reminder (toast + voice when it fires)
  • remember_fact / wipe_memory
"""

import difflib
import json
import os
import re
import shutil
import sqlite3
import sys
import tempfile
import threading
import time
import urllib.parse
import webbrowser
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config
from tools.base import tool, ToolResult, SAFE, CONFIRM, ADMIN
from tools.winapi import IS_WINDOWS, toast, focus_window, press_keys


# ── Notifications ────────────────────────────────────────────────────────────
@tool("send_notification", "Show a native Windows desktop notification.",
      params={"title": ("string", "Title"), "message": ("string", "Body text")},
      required=["message"], summary=lambda a: f"notify: {a.get('message')}")
def send_notification(args, ctx):
    toast(args.get("title") or "AKASHA", args.get("message", ""))
    return ToolResult(True, "Notification sent.")


def _pretty_app(primary_id: str) -> str:
    pid = primary_id or "?"
    if "!" in pid:
        pid = pid.split("!")[0]
    pid = pid.split("_")[0]
    pid = pid.split("\\")[-1].replace(".exe", "")
    parts = [p for p in pid.split(".") if p.lower() not in ("microsoft", "windows", "com", "app")]
    name = parts[-1] if parts else pid
    known = {"msedge": "Edge", "chrome": "Chrome", "whatsappdesktop": "WhatsApp", "5319275a": "WhatsApp",
             "teams": "Teams", "mstsc": "Remote Desktop", "outlook": "Outlook", "skypeapp": "Skype",
             "telegramdesktop": "Telegram", "discord": "Discord", "securityhealthui": "Windows Security",
             "nvapp": "NVIDIA", "securitycenter": "Windows Security", "screensketch": "Snipping Tool"}
    return known.get(name.lower(), name)


def read_windows_notifications(limit: int = 10, since_minutes: int = 24 * 60) -> list:
    """Reads %LOCALAPPDATA%\\Microsoft\\Windows\\Notifications\\wpndatabase.db (copy, read-only)."""
    src = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "Windows", "Notifications", "wpndatabase.db")
    if not os.path.exists(src):
        raise FileNotFoundError("Windows notification database not found.")
    tmpdir = tempfile.mkdtemp(prefix="akasha_wpn_")
    dst = os.path.join(tmpdir, "wpn.db")
    for suffix in ("", "-wal", "-shm"):
        if os.path.exists(src + suffix):
            shutil.copy2(src + suffix, dst + suffix)
    out = []
    try:
        con = sqlite3.connect(dst)
        rows = con.execute(
            "SELECT n.Payload, n.ArrivalTime, h.PrimaryId FROM Notification n "
            "JOIN NotificationHandler h ON n.HandlerId = h.RecordId "
            "WHERE n.Type = 'toast' ORDER BY n.ArrivalTime DESC LIMIT ?", (limit * 3,)).fetchall()
        con.close()
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)
    cutoff = datetime.now() - timedelta(minutes=since_minutes)
    for payload, arrival, primary in rows:
        try:
            xml = payload.decode("utf-8", "ignore") if isinstance(payload, (bytes, bytearray)) else str(payload)
            texts = [re.sub(r"<[^>]+>", "", t).strip() for t in re.findall(r"<text[^>]*>(.*?)</text>", xml, re.S)]
            texts = [t for t in texts if t]
            when = datetime.fromtimestamp(int(arrival) / 10_000_000 - 11644473600) if arrival else None
            if when and when < cutoff:
                continue
            if texts:
                out.append({"app": _pretty_app(primary), "title": texts[0],
                            "body": " — ".join(texts[1:])[:200], "time": when})
        except Exception:
            continue
        if len(out) >= limit:
            break
    return out


@tool("read_notifications", "Read the user's recent Windows notifications (WhatsApp, email, Teams, etc.).",
      params={"limit": ("integer", "How many (default 8)")}, required=[],
      summary=lambda a: "read your notifications")
def read_notifications(args, ctx):
    if not IS_WINDOWS:
        return ToolResult(False, "Reading notifications only works on Windows.")
    items = read_windows_notifications(int(args.get("limit") or 8))
    if not items:
        return ToolResult(True, "No notifications in the last 24 hours.")
    lines = [f"{len(items)} recent notification(s):"]
    for n in items:
        t = n["time"].strftime("%I:%M %p") if n["time"] else ""
        lines.append(f"• [{n['app']}] {t} — {n['title']}" + (f": {n['body']}" if n["body"] else ""))
    return ToolResult(True, "\n".join(lines))


# ── Contacts & WhatsApp ──────────────────────────────────────────────────────
def load_contacts() -> dict:
    if os.path.exists(config.CONTACTS_FILE):
        try:
            with open(config.CONTACTS_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {}


def _normalize_phone(p: str) -> str:
    digits = re.sub(r"\D", "", p or "")
    if len(digits) == 10:
        digits = "91" + digits            # default to India
    return digits


def lookup_contact(name: str):
    """Returns (display_name, phone) or (None, None). 'vedant' finds 'vedant purohit' if it's the only Vedant."""
    raw = (name or "").strip()
    if re.fullmatch(r"[+\d\s\-]{10,16}", raw):
        return raw, _normalize_phone(raw)
    contacts = load_contacts()
    key = re.sub(r"^(?:my|to)\s+", "", raw.lower()).strip()
    if key in contacts:
        return key, _normalize_phone(contacts[key])
    words = key.split()
    partial = [c for c in contacts if words and (all(w in c.split() for w in words) or
                                                  all(w in key.split() for w in c.split()))]
    if len(partial) == 1:
        return partial[0], _normalize_phone(contacts[partial[0]])
    m = difflib.get_close_matches(key, contacts.keys(), n=1, cutoff=0.75)
    if m:
        return m[0], _normalize_phone(contacts[m[0]])
    return None, None


@tool("add_contact", "Save a contact's phone number so AKASHA can message them later.",
      params={"name": ("string", "Contact name, e.g. 'mom'"), "phone": ("string", "Phone number")},
      summary=lambda a: f"save contact {a.get('name')}")
def add_contact(args, ctx):
    name = (args.get("name") or "").lower().strip()
    phone = _normalize_phone(args.get("phone", ""))
    if not name or len(phone) < 11:
        return ToolResult(False, "I need a name and a valid phone number.")
    contacts = load_contacts()
    contacts[name] = "+" + phone
    with open(config.CONTACTS_FILE, "w", encoding="utf-8") as f:
        json.dump(contacts, f, indent=2, ensure_ascii=False)
    return ToolResult(True, f"Saved {name.title()} (+{phone}).")


@tool("send_whatsapp", "Send a WhatsApp message to a saved contact or phone number. ALWAYS confirms first.",
      params={"contact": ("string", "Contact name or phone number"), "message": ("string", "Message text")},
      risk=CONFIRM, always_confirm=True,
      summary=lambda a: f"send WhatsApp to {a.get('contact')}: \"{a.get('message')}\"")
def send_whatsapp(args, ctx):
    who = (args.get("contact") or "").strip()
    name, phone = lookup_contact(who)
    if not phone:
        return ToolResult(False, f"I don't have {who.title()}'s number saved yet, so I haven't sent anything. "
                                 f"Tell me the number (e.g. 98xxxxxxxx) and I'll save it and send the message.",
                          {"need_phone": who, "message": args.get("message", "")})
    text = urllib.parse.quote(args.get("message", ""))
    used_desktop = False
    if IS_WINDOWS:
        from tools.apps import scheme_registered
        if scheme_registered("whatsapp:"):
            try:
                os.startfile(f"whatsapp://send?phone={phone}&text={text}")
                used_desktop = True
            except OSError:
                pass
    if not used_desktop:
        webbrowser.open(f"https://web.whatsapp.com/send?phone={phone}&text={text}")
    time.sleep(6 if used_desktop else 18)
    where = "WhatsApp" if used_desktop else "WhatsApp Web"
    focused = ""
    if IS_WINDOWS:
        for _ in range(3):
            focused = focus_window("WhatsApp", ["whatsapp.exe", "whatsapp.root.exe"])
            if focused:
                break
            time.sleep(2)
    if not focused:
        # Never press Enter blind — it would land in whatever app happens to be in front.
        return ToolResult(False, f"I opened the chat with {name.title()} in {where} with your message typed in, "
                                 f"but couldn't bring the window to the front to press send. Press Enter there.")
    time.sleep(0.6)
    press_keys("enter")
    return ToolResult(True, f"Opened the chat with {name.title()} in {where} and pressed send. "
                            f"Glance at it to be sure it went through.")


@tool("send_email", "Draft an email in the user's mail app (the user presses Send).",
      params={"to": ("string", "Email address"), "subject": ("string", "Subject"), "body": ("string", "Body")},
      required=["to"], summary=lambda a: f"draft an email to {a.get('to')}")
def send_email(args, ctx):
    q = urllib.parse.urlencode({"subject": args.get("subject", ""), "body": args.get("body", "")},
                               quote_via=urllib.parse.quote)
    webbrowser.open(f"mailto:{args.get('to', '')}?{q}")
    return ToolResult(True, f"Opened a draft to {args.get('to')} in your mail app — review and hit Send.")


# ── Reminders ────────────────────────────────────────────────────────────────
_reminders = []


def _alarm_sound(times: int = 3):
    try:
        import winsound
        wav = os.path.join(os.environ.get("WINDIR", r"C:\\Windows"), "Media", "Alarm01.wav")
        for _ in range(times):
            if os.path.exists(wav):
                winsound.PlaySound(wav, winsound.SND_FILENAME)
            else:
                winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)
                time.sleep(1)
    except Exception:
        pass


def _fire(message: str, ctx, kind: str = "reminder"):
    icon = {"alarm": "⏰ Alarm", "timer": "⏲️ Timer"}.get(kind, "⏰ Reminder")
    try:
        toast(f"{icon} — AKASHA", message)
    except Exception:
        pass
    if kind in ("alarm", "timer") and IS_WINDOWS:
        threading.Thread(target=_alarm_sound, daemon=True).start()
    ctx.event("reminder", f"{icon}: {message}")
    speak = getattr(ctx.pipeline, "speak", None)
    if callable(speak):
        try:
            speak(f"{icon.split()[-1]}: {message}")
        except Exception:
            pass


def parse_clock(text: str, now: datetime = None):
    """'9:57pm', '9.57 p.m.', '21:30', '7' → next datetime. Without am/pm, picks whichever comes first."""
    now = now or datetime.now()
    t = str(text).lower().replace(".", ":").replace(" ", "")
    t = t.replace("a:m:", "am").replace("p:m:", "pm").replace("a:m", "am").replace("p:m", "pm")
    m = re.match(r"(\d{1,2})(?::(\d{2}))?(am|pm)?", t)
    if not m:
        return None
    h, mi, ampm = int(m.group(1)), int(m.group(2) or 0), m.group(3)
    if h > 23 or mi > 59:
        return None
    if ampm:
        h = h % 12 + (12 if ampm == "pm" else 0)
        cands = [h]
    elif h <= 12:
        cands = [h % 12, h % 12 + 12]           # 9:57 → 09:57 or 21:57, whichever is next
    else:
        cands = [h]
    best = None
    for hh in cands:
        when = now.replace(hour=hh, minute=mi, second=0, microsecond=0)
        if when <= now:
            when += timedelta(days=1)
        if best is None or when < best:
            best = when
    return best


@tool("set_reminder", "Set a reminder, alarm or timer. Give EITHER minutes from now OR a clock time like '21:57' / '9:57 pm'.",
      params={"message": ("string", "What to remind about (or 'Alarm')"),
              "minutes": ("number", "Minutes from now"),
              "at_time": ("string", "Clock time, e.g. '21:57' or '9:57 pm'"),
              "kind": ("string", "reminder, alarm or timer", ["reminder", "alarm", "timer"])},
      required=["message"], summary=lambda a: f"{a.get('kind') or 'remind'}: {a.get('message')}")
def set_reminder(args, ctx):
    msg = (args.get("message") or "Reminder").strip()
    kind = (args.get("kind") or "reminder").lower()
    now = datetime.now()
    when = None
    if args.get("minutes") not in (None, ""):
        try:
            when = now + timedelta(minutes=float(args["minutes"]))
        except (TypeError, ValueError):
            when = None
    elif args.get("at_time"):
        when = parse_clock(args["at_time"], now)
    if not when:
        return ToolResult(False, "When should I set it? (e.g. 'in 10 minutes' or 'at 9:57 pm')")
    t = threading.Timer((when - now).total_seconds(), _fire, args=(msg, ctx, kind))
    t.daemon = True
    t.start()
    _reminders.append({"message": msg, "when": when, "timer": t, "kind": kind})
    day = "" if when.date() == now.date() else " tomorrow"
    clock = when.strftime("%I:%M %p").lstrip("0")
    if kind == "alarm":
        text = f"Alarm set for {clock}{day} ⏰ — I'll ring, show a notification and say it out loud."
    elif kind == "timer":
        mins = round((when - now).total_seconds() / 60, 1)
        text = f"Timer started: {mins:g} minute(s), ends at {clock}."
    else:
        text = f"Okay — I'll remind you to {msg} at {clock}{day}."
    text += " (Keep AKASHA running — reminders live in memory.)"
    return ToolResult(True, text)


@tool("list_reminders", "List the reminders/alarms that are still pending.", params={}, required=[],
      summary=lambda a: "list reminders")
def list_reminders(args, ctx):
    now = datetime.now()
    live = [r for r in _reminders if r["when"] > now and r["timer"].is_alive()]
    if not live:
        return ToolResult(True, "No pending reminders or alarms.")
    return ToolResult(True, "Pending:\n" + "\n".join(
        f"• {r['when'].strftime('%I:%M %p').lstrip('0')} — {r.get('kind', 'reminder')}: {r['message']}" for r in live))


# ── Memory ───────────────────────────────────────────────────────────────────
@tool("remember_fact", "Save a fact, preference or rule about the user to long-term memory.",
      params={"fact": ("string", "The fact, e.g. 'Prefers dark mode', 'Exam on 12 Dec'")},
      summary=lambda a: f"remember: {a.get('fact')}")
def remember_fact(args, ctx):
    fact = (args.get("fact") or "").strip()
    if not fact or not ctx.memory:
        return ToolResult(False, "Nothing to remember.")
    ctx.memory.remember_user_fact(fact)
    return ToolResult(True, f"Got it, I'll remember: {fact}")


@tool("wipe_memory", "ADMIN ONLY: erase AKASHA's long-term memory about the current user.", params={},
      risk=ADMIN, always_confirm=True, summary=lambda a: "ERASE all long-term memory for this user",
      llm_visible=False)
def wipe_memory(args, ctx):
    if not ctx.memory:
        return ToolResult(False, "Memory system not available.")
    n = ctx.memory.wipe()
    return ToolResult(True, f"Memory wiped ({n} entries removed). Fresh start.")
