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
                 source: str = "text"):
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

    history.append(entry)

    with open(HISTORY_FILE, "w", encoding="utf-8") as f:
        json.dump(history, f, ensure_ascii=False, indent=2)

    return entry


def save_exchange(user_id: str, user_message: str, akasha_response: str,
                  emotion: str = "neutral", model: str = "—", source: str = "text"):
    """
    Save a complete exchange (user + akasha) in one call.
    This is the main function to call after every chat turn.
    """
    save_message(user_id, "user",   user_message,    emotion, model, source)
    save_message(user_id, "akasha", akasha_response, emotion, model, source)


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
