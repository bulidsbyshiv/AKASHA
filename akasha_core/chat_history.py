"""
AKASHA — Chat History System
Saves every conversation to a JSON file.
Run viewer with: python chat_history.py

Place this file in your akasha/ folder.
"""

import json
import os
from datetime import datetime

try:
    import config as _cfg
    HISTORY_FILE = os.path.join(_cfg.DATA_DIR, "akasha_chats.json")
except ImportError:
    HISTORY_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "akasha_chats.json")


def load_history() -> list:
    if os.path.exists(HISTORY_FILE):
        try:
            with open(HISTORY_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return []
    return []


def save_message(user_id: str, role: str, message: str,
                 emotion: str = "neutral", model: str = "—",
                 source: str = "text", chat_id: str = None):
    """
    Save a single message to history.
    Call this after every user message and every AKASHA response.

    role:   "user" or "akasha"
    source: "text" or "voice"
    """
    history = load_history()

    entry = {
        "id":        len(history) + 1,
        "user_id":   user_id,
        "role":      role,
        "message":   message,
        "emotion":   emotion,
        "model":     model,
        "source":    source,
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "date":      datetime.now().strftime("%Y-%m-%d"),
        "time":      datetime.now().strftime("%H:%M"),
    }
    if chat_id:
        entry["chat_id"] = chat_id      # which conversation (the UI's "previous chats")

    history.append(entry)

    with open(HISTORY_FILE, "w", encoding="utf-8") as f:
        json.dump(history, f, ensure_ascii=False, indent=2)

    return entry


def save_exchange(user_id: str, user_message: str, akasha_response: str,
                  emotion: str = "neutral", model: str = "—", source: str = "text", chat_id: str = None):
    """
    Save a complete exchange (user + akasha) in one call.
    This is the main function to call after every chat turn.
    """
    save_message(user_id, "user",   user_message,    emotion, model, source, chat_id)
    save_message(user_id, "akasha", akasha_response, emotion, model, source, chat_id)


# ── Conversations ("previous chats" in the UI) ──────────────────────────────
LEGACY_GAP_MINUTES = 30     # old messages have no chat_id: a pause this long starts a new conversation


def _conversations(user_id: str) -> dict:
    """chat_id → its messages, oldest first. Messages saved before chat ids existed are grouped by time gaps."""
    chats, legacy_id, last_ts = {}, None, None
    for i, h in enumerate(load_history()):
        if h.get("user_id") != user_id or h.get("source") == "system" or h.get("message") == "[SESSION START]":
            continue
        cid = h.get("chat_id")
        if not cid:
            try:
                ts = datetime.strptime(h.get("timestamp", ""), "%Y-%m-%d %H:%M:%S")
            except ValueError:
                ts = None
            gap = (ts - last_ts).total_seconds() if ts and last_ts else None
            if legacy_id is None or gap is None or gap > LEGACY_GAP_MINUTES * 60:
                legacy_id = "t" + (ts.strftime("%Y%m%d%H%M%S") if ts else str(len(chats)))
            last_ts = ts or last_ts
            cid = legacy_id
        chats.setdefault(cid, []).append(dict(h, _i=i))      # _i: position in the file (ties within a second)
    return chats


def list_chats(user_id: str, limit: int = 40) -> list:
    """Newest first: [{id, title, started, updated, turns}]."""
    out = []
    for cid, msgs in _conversations(user_id).items():
        first_user = next((m["message"] for m in msgs if m["role"] == "user"), "") or "Conversation"
        title = " ".join(first_user.split())
        out.append({"id": cid, "title": title[:60] + ("…" if len(title) > 60 else ""),
                    "started": msgs[0].get("timestamp", ""), "updated": msgs[-1].get("timestamp", ""),
                    "turns": sum(1 for m in msgs if m["role"] == "user"), "_i": msgs[-1]["_i"]})
    out.sort(key=lambda c: (c["updated"], c.pop("_i")), reverse=True)
    return out[:limit]


def get_chat(user_id: str, chat_id: str) -> list:
    """The messages of one conversation: [{role, message, emotion, source, timestamp}]."""
    keep = ("role", "message", "emotion", "source", "timestamp")
    return [{k: m.get(k, "") for k in keep} for m in _conversations(user_id).get(chat_id, [])]


def get_history(user_id: str = None, date: str = None, limit: int = None) -> list:
    """
    Get chat history with optional filters.
    user_id: filter by specific user
    date:    filter by date e.g. "2026-03-22"
    limit:   return last N messages
    """
    history = load_history()

    if user_id:
        history = [h for h in history if h.get("user_id") == user_id]
    if date:
        history = [h for h in history if h.get("date") == date]
    if limit:
        history = history[-limit:]

    return history


def get_stats() -> dict:
    """Returns basic stats about all conversations."""
    history = load_history()
    if not history:
        return {"total_messages": 0}

    users      = set(h["user_id"] for h in history)
    user_msgs  = [h for h in history if h["role"] == "user"]
    akasha_msgs= [h for h in history if h["role"] == "akasha"]
    emotions   = {}
    for h in user_msgs:
        e = h.get("emotion","neutral")
        emotions[e] = emotions.get(e, 0) + 1

    return {
        "total_messages":    len(history),
        "total_users":       len(users),
        "user_messages":     len(user_msgs),
        "akasha_responses":  len(akasha_msgs),
        "emotion_breakdown": emotions,
        "first_chat":        history[0]["timestamp"] if history else "—",
        "last_chat":         history[-1]["timestamp"] if history else "—",
    }


# ── CLI Viewer ──────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import sys

    GREEN  = "\033[92m"
    ORANGE = "\033[38;5;208m"
    BLUE   = "\033[94m"
    GREY   = "\033[90m"
    BOLD   = "\033[1m"
    RESET  = "\033[0m"

    print(f"\n{BOLD}{ORANGE}AKASHA — Chat History Viewer{RESET}")
    print(f"{ORANGE}{'═'*50}{RESET}\n")

    if not os.path.exists(HISTORY_FILE):
        print(f"{GREY}No chat history found yet.{RESET}")
        print(f"{GREY}History will be saved to: {HISTORY_FILE}{RESET}\n")
        sys.exit(0)

    # Stats
    stats = get_stats()
    print(f"  {BOLD}Total messages  :{RESET} {stats['total_messages']}")
    print(f"  {BOLD}Total users     :{RESET} {stats['total_users']}")
    print(f"  {BOLD}First chat      :{RESET} {stats['first_chat']}")
    print(f"  {BOLD}Last chat       :{RESET} {stats['last_chat']}")
    if stats.get("emotion_breakdown"):
        emotions = ", ".join(f"{k}:{v}" for k,v in stats["emotion_breakdown"].items())
        print(f"  {BOLD}Emotions seen   :{RESET} {emotions}")

    print(f"\n{ORANGE}{'─'*50}{RESET}")

    # Show options
    print(f"\n  1. View all conversations")
    print(f"  2. View by user ID")
    print(f"  3. View by date (today)")
    print(f"  4. View last 20 messages")
    print(f"  5. Export to readable text file")
    print(f"  6. Exit\n")

    choice = input("  Choose (1-6): ").strip()

    def print_messages(messages):
        if not messages:
            print(f"\n{GREY}  No messages found.{RESET}\n")
            return
        current_date = None
        for msg in messages:
            date = msg.get("date","")
            if date != current_date:
                current_date = date
                print(f"\n{GREY}  ── {date} ─────────────────────────{RESET}")

            role    = msg["role"]
            time    = msg.get("time","")
            emotion = msg.get("emotion","")
            model   = msg.get("model","")
            text    = msg["message"]
            user_id = msg.get("user_id","")
            source  = msg.get("source","text")
            src_icon= "🎤" if source == "voice" else "💬"

            if role == "user":
                print(f"\n  {GREY}{time}{RESET}  {BOLD}You ({user_id}){RESET} {src_icon}")
                print(f"  {text}")
                print(f"  {GREY}[{emotion}]{RESET}")
            else:
                print(f"\n  {GREY}{time}{RESET}  {ORANGE}{BOLD}AKASHA{RESET} {GREY}({model}){RESET}")
                print(f"  {GREEN}{text}{RESET}")

    if choice == "1":
        print_messages(get_history())

    elif choice == "2":
        uid = input("\n  Enter user ID: ").strip()
        print_messages(get_history(user_id=uid))

    elif choice == "3":
        today = datetime.now().strftime("%Y-%m-%d")
        print(f"\n  Showing today ({today}):\n")
        print_messages(get_history(date=today))

    elif choice == "4":
        print_messages(get_history(limit=20))

    elif choice == "5":
        history = load_history()
        out_file = os.path.join(
            os.path.dirname(HISTORY_FILE),
            f"akasha_chats_export_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
        )
        with open(out_file, "w", encoding="utf-8") as f:
            f.write("AKASHA — Chat History Export\n")
            f.write(f"Exported: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write("="*60 + "\n\n")

            current_date = None
            for msg in history:
                date = msg.get("date","")
                if date != current_date:
                    current_date = date
                    f.write(f"\n── {date} ──────────────────────────────\n")

                role    = msg["role"]
                time    = msg.get("time","")
                emotion = msg.get("emotion","")
                model   = msg.get("model","")
                text    = msg["message"]
                uid     = msg.get("user_id","")

                if role == "user":
                    f.write(f"\n[{time}] User ({uid}): {text}\n")
                    f.write(f"         Emotion: {emotion}\n")
                else:
                    f.write(f"\n[{time}] AKASHA ({model}): {text}\n")

        print(f"\n  {GREEN}Exported to: {out_file}{RESET}\n")

    else:
        print(f"\n  {GREY}Bye.{RESET}\n")

    print()
