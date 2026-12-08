"""
AKASHA — Main Pipeline (v2)
The master connector. Every message — typed, spoken, or from the gesture module — flows through here.

  message
    → admin auth / pending yes-no confirmation
    → emotion detection  → mood update (per-user, decaying, forgiving)
    → identity shortcuts
    → fast intents  ─┐   (instant, no LLM)
    → LLM agent  ────┤   (Ollama + only the relevant tools)
                     └→ security policy on every action (allow / confirm / deny)
    → honesty guard → Hinglish polish → memory → chat history → result
"""

import os
import re
import sys
import threading
import time
from collections import deque

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import config
import tools
from tools.base import ToolContext
from core.emotion_detector import EmotionDetector
from core.memory_system import MemorySystem
from core.router import SmartRouter
from core.llm import LLM, LLMError
from core.agent import Agent, select_tools
from core import intents
from personality.honesty_layer import HonestyLayer, get_user_profile, USER_PROFILES
from personality.mood_vector import MoodVector
from security import auth, policy
from security.audit import audit, recent as recent_audit

try:
    from chat_history import save_exchange, get_chat
    HISTORY_ENABLED = True
except ImportError:
    HISTORY_ENABLED = False

def new_chat_id() -> str:
    """A new conversation id, e.g. c20261208193005a1f3 (the UI's "previous chats")."""
    return "c" + time.strftime("%Y%m%d%H%M%S") + os.urandom(2).hex()


# ── AKASHA identity ──────────────────────────────────────────────────────────
AKASHA_NAME    = "AKASHA"
AKASHA_MEANING = "आकाश — the infinite space where consciousness lives"
TEAM_NAMES     = "Panchtantra AI"
TEAM_MEMBERS   = "Shivansh, Vedant, Krisha, Kartik, Yashvardhan, Jash"
VERSION        = "v2.1"

GREETING = ("Hi, I'm AKASHA — आकाश. Built by Panchtantra AI. I'm not here to make you feel good. "
            "I'm here to tell you the truth. What's on your mind?")

TOOL_RULES = """TOOL RULES (strict — breaking these is lying to the user):
- You can only change anything on the PC by calling a tool. If you did not call a tool in THIS turn, nothing
  happened: never say "done", "saved", "opened", "sent", "set" or "is open" unless a tool result says OK.
- Never invent search results, video titles, links, news, prices, file names or numbers. To get them, call a
  tool (search_web, search_in_browser, play_youtube, find_file, get_system_stats). Otherwise say you don't know.
- Questions about what a file says (a total, a date, a name, "which item…", "his CGPA") need the file's text
  from a tool in THIS conversation: call summarize_file with the question as focus (or read_file). Never invent
  file contents or numbers. For CSV numbers, use the EXACT FIGURES lines; never add numbers up yourself.
- If a tool FAILED, say so in one line with the reason it gave. Don't retry the same failing call.
- A short message right after you asked a question (e.g. a search term after "what should I search?") is the
  answer to that question — act on it with the matching tool.
- Never write tool calls as JSON in your reply text; call the tool properly."""

IDENTITY_KEYWORDS = ["who are you", "what are you", "introduce yourself", "your name", "tum kaun ho",
                     "aap kaun ho", "kaun ho tum", "tumhara naam", "apna naam", "what is your name"]
CREATOR_KEYWORDS = ["who made you", "who built you", "who created you", "who is your creator", "kisne banaya",
                    "kisne banai", "who developed you", "your creator", "your developer", "your team",
                    "your founders"]

ADMIN_LOGIN_RE = re.compile(r"^(?:admin login|login as admin|sudo|god mode|i am (?:your )?creator|"
                            r"i'?m (?:your )?creator|i am the creator|i am shivansh|i'?m shivansh|main shivansh hoon)"
                            r"(?:[\s:,-]+(.+))?$", re.IGNORECASE)
# "admin login with password" / "admin login with face" pick the method; they are not the password itself
LOGIN_WITH_PASSWORD_RE = re.compile(r"^(?:with|using|by|via)?\s*(?:the\s+|my\s+)?(?:admin\s+)?password$", re.IGNORECASE)
LOGIN_WITH_FACE_RE = re.compile(r"^(?:with|using|by|via)?\s*(?:the\s+|my\s+)?(?:face(?:\s*(?:id|unlock|lock))?|windows hello|"
                                r"hello|fingerprint|camera|chehra)$", re.IGNORECASE)
# "who am I?" / "can you see me?" — answered from what the webcam really sees (v2.6), never guessed by the model
WHO_AM_I_RE = re.compile(r"^(?:(?:hey|hi|ok|okay|akasha)[\s,]+)*(?:who am i|do you (?:know|recogni[sz]e) me|can you see me|"
                         r"who(?:'s| is) (?:in front of|at|near) (?:you|the camera|the screen|the pc|the laptop)|"
                         r"who do you see|who(?:'s| is) here|mujhe pehchan\w*|kya (?:tum|aap) mujhe (?:dekh|pehchan)\w*"
                         r"(?: (?:sakti|sakte) (?:ho|hain))?|main kaun (?:hoon|hu|hun))\s*[?.!]*$", re.IGNORECASE)
ADMIN_LOGOUT_RE = re.compile(r"^(?:admin logout|logout admin|exit admin|lock admin|exit god mode)$", re.IGNORECASE)
# Live 8 Dec: "i want to change the admin's password" → the LLM said "What should the new one be?", the user typed a
# new password into the chat (so it went to the model and into the chat history) and got "Password changed" — nothing
# had changed. Now AKASHA's own masked flow handles it: current password → new → repeat, never stored or sent anywhere.
PW_CHANGE_RE = re.compile(r"\b(?:change|reset|update|set|replace|badal\w*|badlo)\b[^.?!]{0,25}\b(?:admin(?:'s)?\s+)?"
                          r"(?:password|passcode|pin)\b|\b(?:admin(?:'s)?\s+)?password\b[^.?!]{0,25}"
                          r"\b(?:change|reset|update|badal\w*|badlo)\b|\bnew\s+admin\s+password\b", re.IGNORECASE)
PW_OTHER_RE = re.compile(r"\b(?:wi-?fi|router|gmail|google|e-?mail|mail|instagram|facebook|whatsapp|windows|microsoft|"
                         r"bank|netflix|github|laptop|pc|phone|mobile|account|zip|pdf|excel|word)\b", re.IGNORECASE)
PW_MIN_LEN = 8
# "are you sure the admin is speaking to you?" — answered from the real login state, not by the model (live 8 Dec it
# said "I'm sure, Shivansh. You are the admin" while nobody had logged in).
ADMIN_STATUS_RE = re.compile(r"\b(?:am i (?:the |an |your )?admin|am i logged in|is (?:the )?admin (?:mode )?(?:on|active|"
                             r"logged in|speaking|talking|here)|(?:sure|know|verify|verified) (?:that )?(?:the |it'?s the |"
                             r"i'?m the |i am the )?admin|is admin mode|admin mode (?:on|off|active) hai|kya main admin|"
                             r"admin (?:hai|hoon|hu) kya)\b", re.IGNORECASE)

_DETECTOR = None
_DETECTOR_LOCK = threading.Lock()


def shared_detector() -> EmotionDetector:
    """One emotion detector for all sessions (the old code built one per user)."""
    global _DETECTOR
    with _DETECTOR_LOCK:
        if _DETECTOR is None:
            _DETECTOR = EmotionDetector(use_model=config.EMOTION_USE_MODEL)
        return _DETECTOR


def is_identity_question(text: str) -> bool:
    return len(text) <= 50 and any(kw in text.lower() for kw in IDENTITY_KEYWORDS)


def is_creator_question(text: str) -> bool:
    return len(text) <= 80 and any(kw in text.lower() for kw in CREATOR_KEYWORDS)


HINGLISH_MARKERS = {
    "kya", "hai", "hain", "ho", "hoon", "hu", "kaun", "batao", "bata", "kaisa", "kaise", "kaisi", "yaar", "suno",
    "bhai", "bhidu", "nahi", "nahin", "achha", "accha", "acha", "theek", "thik", "mera", "meri", "mere", "tera",
    "teri", "tere", "apna", "apni", "apne", "apun", "bolo", "chal", "kar", "karo", "karega", "karenge", "karna",
    "hoga", "hogi", "baat", "cheez", "dukh", "khushi", "aaj", "kal", "abhi", "kyun", "kyu", "kuch", "mat", "raha",
    "rahe", "rahi", "thoda", "bahut", "bohot", "mast", "kaam", "naam", "tum", "tumhara", "aap", "aapka", "kahan",
    "idhar", "udhar", "mujhe", "tujhe", "humein", "chahiye", "dekh", "sun", "kholo", "khol", "band", "bhejo",
    "wala", "wali", "matlab", "samajh", "lekin", "aur", "toh", "bhi", "sab", "kitna", "kitni", "kab", "kaha",
    # Live 8 Dec: "tumhe hindi nahi aati" had only one marker ("nahi") in four words, so it was treated as English.
    "tumhe", "tumko", "tujhko", "tumne", "tune", "maine", "mujhko", "humko", "unko", "usko", "isko", "aati", "aata",
    "aate", "jaata", "jaati", "jaate", "karta", "karti", "karte", "sakta", "sakti", "sakte", "chahta", "chahti",
    "lagta", "lagti", "pata", "haan", "nahin", "kyunki", "phir", "fir", "bas", "yahan", "wahan", "kaisa", "kitne",
    "accha", "badhiya", "sahi", "galat", "zyada", "jyada", "kaafi", "bilkul", "sach", "jhooth", "bol", "bolo",
    "batao", "dekho", "suno", "chalo", "hoon", "hun", "gaya", "gayi", "diya", "kiya", "kyon", "abey", "arre",
}


_DEVANAGARI_RE = re.compile(r"[ऀ-ॿ]")


def _has_devanagari(text: str) -> bool:
    return bool(_DEVANAGARI_RE.search(text or ""))


def _devanagari_share(text: str) -> float:
    """Fraction of letters in `text` that are Devanagari (0.0 – 1.0)."""
    letters = [c for c in (text or "") if c.isalpha()]
    if not letters:
        return 0.0
    return sum(1 for c in letters if "ऀ" <= c <= "ॿ") / len(letters)


def is_hinglish_or_hindi(text: str) -> bool:
    if not text:
        return False
    if any("ऀ" <= c <= "ॿ" for c in text):
        return True
    tokens = re.findall(r"\b[a-zA-Z]+\b", text.lower())
    if not tokens:
        return False
    matched = sum(1 for t in tokens if t in HINGLISH_MARKERS)
    return matched >= 2 or (matched >= 1 and len(tokens) <= 3)


_SITES = r"(?:youtube|you tube|google|brave|chrome|edge|firefox|amazon|flipkart|spotify|wikipedia|it|there)"


def clean_slot_answer(message: str, slot: str) -> str:
    """
    The answer to a follow-up question, without the command words around it. Live 7 Dec (voice):
    "What should I search for?" → "In YouTube, search BBS." searched YouTube for that whole sentence.
    """
    t = (message or "").strip().strip('"').strip()
    t = re.sub(r"[.!?।]+$", "", t).strip()
    if slot not in ("query", "prompt", "instruction"):
        return t
    for _ in range(3):
        before = t
        t = re.sub(r"^(?:sorry|no|nahi|arre|ok(?:ay)?|haan|yes|so)\b[\s,]*(?:i\s+(?:said|meant|mean)\b[\s,]*)?", "", t,
                   flags=re.I)
        t = re.sub(r"^(?:i\s+(?:said|meant|mean|want(?:ed)?(?:\s+to)?))\b[\s,]*", "", t, flags=re.I)
        t = re.sub(r"^(?:in|on)\s+" + _SITES + r"\b[\s,:-]*", "", t, flags=re.I)
        t = re.sub(r"^(?:please\s+|just\s+)?(?:search(?:\s+for)?|look\s+up|find|play|type|google|draw|show(?:\s+me)?)"
                   r"\b[\s,:-]*", "", t, flags=re.I)
        t = re.sub(r"[\s,]+(?:in|on)\s+" + _SITES + r"$", "", t, flags=re.I)
        t = re.sub(r"\s+(?:search|dhundo|chalao|lagao|karo)$", "", t, flags=re.I)
        t = t.strip(" ,'\"")
        if t == before:
            break
    return t


class AKASHAPipeline:

    def __init__(self, user_id: str = "guest", use_real_models: bool = False):
        self.user_profile = get_user_profile(user_id)
        self.user_id = self.user_profile.get("id", str(user_id).lower().strip())
        self.use_real = use_real_models

        print(f"\n[AKASHA] Initialising for user: {self.user_profile['name']} ({self.user_profile['tone_badge']})")
        print(f"[AKASHA] Mode: {'real models' if use_real_models else 'stub/demo mode'}")

        self.llm = LLM()
        self.emotion_detector = shared_detector()
        self.memory = MemorySystem(user_id=self.user_id, use_real_db=use_real_models)
        self.router = SmartRouter()
        self.honesty_layer = HonestyLayer()
        self.mood = MoodVector(user_id=self.user_id)
        self.agent = Agent(self)
        self.admin = auth.AdminSession()

        self.conversation_history = []
        self.chat_id = new_chat_id()           # which conversation new messages belong to
        self.events = deque(maxlen=100)        # for the UI (voice turns, reminders, proactive pings)
        self.pending = None                    # PendingAction awaiting yes/no
        self.pw_change = None                  # admin password change in progress: {"step", "new"}
        self.last_files = []                   # results of the last find/list for "open 2"
        self.recent_files = []                 # files AKASHA made/opened, newest first ("open that txt file")
        self.last_image = ""                   # image shared/made last → "make it look like…", "describe this image"
        self.last_image_turn = -99             # len(conversation_history) when last_image was set
        self.last_doc, self.last_doc_turn = "", -99   # the document last summarised/read, for "what is his CGPA?"
        self.last_action = None                # {"tool", "args"} or {"fn"} — for "again"
        self.last_written = ""                 # text AKASHA last typed into an app
        self.last_written_app = ""
        self.last_topic = ""                   # "a poem about rain" → default file name
        self.last_answer = ""                  # last long LLM answer (for "save it" / "write it in notepad")
        self.awaiting = None                   # follow-up slot: {"tool", "args", "slot", "ts"}
        self.browser = ""                      # browser the user asked for last ("brave")
        self.last_lang = "english"
        self.speak = None                      # set by the voice assistant: speak(text)
        self.faces_here = {}                   # webcam (v2.6): person id → {"name", "role", "since"}
        self.face_seen_t = 0.0                 # last word from the camera process (0 = camera off)
        self.face_greeted = {}                 # person id → when AKASHA last said hello
        self.face_scores = {}                  # person id → how closely the camera matched them (SFace cosine)
        self.admin_via = ""                    # "face" / "password": how admin mode was switched on
        self.face_admin_left_t = None          # when the owner left the camera while face-unlocked admin was on
        self._lock = threading.RLock()         # voice + text can arrive at the same time
        self.is_first_message = True

        self.memory.store(f"User Profile: {self.user_profile['name']} ({self.user_profile['role']})", category="profile")

    # ── State helpers ────────────────────────────────────────────────────────
    @property
    def is_admin(self) -> bool:
        if self.admin_via == "face" and self.admin.active:
            self._check_face_admin()
        return self.admin.check()

    @is_admin.setter
    def is_admin(self, value: bool):          # for old test scripts; users can only log in via password
        self.admin.login() if value else self.admin.logout()

    def emit(self, event: dict):
        event = dict(event)
        event.setdefault("ts", time.time())
        self.events.append(event)

    def events_since(self, ts: float) -> list:
        _ = self.is_admin                     # the UI polls every 2 s: face-unlocked admin locks on time
        return [e for e in list(self.events) if e.get("ts", 0) > ts]

    def confirmation_prompt(self, pend) -> str:
        if pend.tool_name in ("run_command", "execute_python"):
            # Live 8 Dec: "I'm about to run: Get-ChildItem -Path 'C:\Windows\…' | Where-Object { … }" was read out loud
            # word by word. The command stays on screen (you must see what will run); "▸" lines are never spoken.
            code = str(pend.args.get("command") or pend.args.get("code") or "").strip()
            shown = "\n".join("▸ " + ln for ln in code.splitlines()[:12]) or "▸ (empty)"
            what = "Python code" if pend.tool_name == "execute_python" else "command"
            if self.last_lang == "hindi":
                return f"⚠️ Screen par dikh raha {what} chalane se pehle tumhara OK chahiye:\n{shown}\nChalaun? (haan / nahi)"
            return f"⚠️ I need your OK to run the {what} shown on screen:\n{shown}\nShould I go ahead? (yes / no)"
        if self.last_lang == "hindi":
            return f"⚠️ Main ye karne wali hoon: {pend.summary}. Karun? (haan / nahi)"
        return f"⚠️ I'm about to {pend.summary}. Should I go ahead? (yes / no)"

    # ── Greeting ─────────────────────────────────────────────────────────────
    def get_greeting(self) -> dict:
        greeting_text = self.user_profile.get("greeting", GREETING)
        self.is_first_message = False
        self.conversation_history.append({"user": "", "akasha": greeting_text})
        self._save("[SESSION START]", greeting_text, "neutral", "akasha-system", "system")
        res = self._result(greeting_text, "neutral", 1.0, "akasha-system", "system")
        res["tone_badge"] = self.user_profile.get("tone_badge", "✦ Radical Honesty")
        res["user_name"] = self.user_profile.get("name", "User")
        res["nickname"] = self.memory.get_nickname()
        return res

    # ── Conversations (the UI's "previous chats") ──────────────────────────
    def _clear_context(self):
        self.conversation_history = []
        self.pending = self.awaiting = None
        self.admin.awaiting_password = False   # a half-finished admin login doesn't follow you
        self.pw_change = None
        self.last_files, self.last_image, self.last_image_turn = [], "", -99
        self.recent_files = []
        self.last_doc, self.last_doc_turn = "", -99
        self.last_action, self.last_answer, self.last_topic = None, "", ""

    def new_chat(self) -> str:
        """Start a fresh conversation (old ones stay in the history)."""
        with self._lock:
            self._clear_context()
            self.chat_id = new_chat_id()
            return self.chat_id

    def resume_chat(self, chat_id: str) -> list:
        """Continue an earlier conversation: its last 30 turns become the context again.
        Returns its messages ([] if there is no such chat)."""
        msgs = get_chat(self.user_id, chat_id) if HISTORY_ENABLED else []
        if not msgs:
            return []
        turns, user = [], None
        for m in msgs:
            if m["role"] == "user":
                user = m["message"]
            elif m["role"] == "akasha" and user is not None:
                turns.append({"user": user, "akasha": m["message"]})
                user = None
        with self._lock:
            self._clear_context()
            self.conversation_history = turns[-30:]
            self.chat_id = chat_id
        return msgs

    # ── Main entry ───────────────────────────────────────────────────────────
    def chat(self, message: str, source: str = "text", model_family: str = None) -> dict:
        with self._lock:
            return self._chat(message.strip(), source)

    def _chat(self, message: str, source: str) -> dict:
        secret = self.admin.awaiting_password or self.pw_change is not None
        print(f"\n{'─' * 55}\n  User ({source}): {message if not secret else '••••••'}\n{'─' * 55}")
        self._turn_memories = []            # memories recalled this turn (shown in the UI's live panel)

        # 1. Password entry — never logged, never sent to the LLM, never stored in memory.
        if self.admin.awaiting_password:
            return self._finish_password(message, source)
        if self.pw_change is not None:
            return self._pw_change_step(message, source)

        # 2. Admin login / logout
        m = ADMIN_LOGIN_RE.match(message.strip())
        if m:
            if self.is_admin:
                return self._reply("Already in admin mode, boss. 😎", message, source, "akasha-admin")
            inline = (m.group(1) or "").strip()
            want_pw = bool(inline and LOGIN_WITH_PASSWORD_RE.match(inline))
            with_face = bool(inline and LOGIN_WITH_FACE_RE.match(inline))
            if inline and not (want_pw or with_face) and \
                    message.lower().startswith(("admin login", "sudo", "login as admin", "god mode")):
                return self._finish_password(inline, source, redact_user=True)
            if not want_pw and config.FACE_UNLOCKS_ADMIN:          # the owner's face in view = admin (v2.6)
                hit = self._owner_in_view(config.FACE_ADMIN_MATCH)
                if hit:
                    return self._reply(self._face_admin_on(*hit, source=source), message, source, "akasha-admin")
            if not auth.is_configured():
                return self._reply("Admin mode isn't set up on this PC yet — no admin password exists. "
                                   "Run:  python scripts/set_admin_password.py  (or answer Y when the launcher asks).",
                                   message, source, "akasha-admin")
            self.admin.awaiting_password = True
            ask = "Prove it. What's the admin password?"
            if not want_pw and (with_face or config.FACE_UNLOCKS_ADMIN):
                if not config.FACE_UNLOCKS_ADMIN:
                    ask = "Face unlock is switched off (FACE_UNLOCKS_ADMIN), so: what's the admin password?"
                elif self.faces_present() is None:
                    ask = ("My camera is off, so I can't check your face. Switch Gestures on and say 'admin login' "
                           "again — or type the admin password.")
                else:
                    ask = ("I can't see the owner's face clearly enough to unlock admin mode. Look at the camera and "
                           "say 'admin login' again — or type the admin password.")
            return self._reply(ask, message, source, "akasha-admin")
        if ADMIN_LOGOUT_RE.match(message.strip()):
            self.admin.logout()
            self.admin_via = ""
            audit("admin_logout", user=self.user_id)
            return self._reply("Admin mode off. Back to normal.", message, source, "akasha-admin")
        if PW_CHANGE_RE.search(message) and len(message) <= 120 and not PW_OTHER_RE.search(message):
            return self._start_pw_change(message, source)
        if ADMIN_STATUS_RE.search(message) and len(message) <= 120:
            if self.is_admin and self.admin_via == "face":
                text = ("Yes — admin mode is ON: I recognised the owner's face on the camera. It locks when the owner "
                        f"is away from the camera for {config.FACE_ADMIN_AWAY_S} s, or after "
                        f"{config.ADMIN_SESSION_MINUTES} minutes without activity.")
            elif self.is_admin:
                text = "Yes — admin mode is ON in this session: the admin password was entered. It locks itself after " \
                       f"{config.ADMIN_SESSION_MINUTES} minutes without activity."
            else:
                text = ("No — admin mode is OFF. Picking a profile doesn't prove who you are. Say 'admin login': if "
                        "the camera sees the owner's face I'll unlock it, otherwise I'll ask for the admin password.")
            return self._reply(text, message, source, "akasha-admin", tier="fast")
        if WHO_AM_I_RE.match(message.strip()):
            return self._reply(self.who_is_here(), message, source, "akasha-camera", tier="fast")

        # 3. Pending yes/no confirmation
        if self.pending:
            if self.pending.expired(config.CONFIRM_TIMEOUT):
                self.pending = None
            else:
                yn = policy.parse_yes_no(message)
                if yn is not None:
                    return self._resolve_pending(yn, message, source)
                self.pending = None            # user moved on → drop the pending action

        # 4. Emotion → mood (every normal message, including commands)
        emo = self.emotion_detector.detect(message)
        emotion, confidence = emo["emotion"], emo["confidence"]
        self.mood.update(emotion, confidence, emo.get("intensity", 0.5))
        self.last_lang = "hindi" if is_hinglish_or_hindi(message) else "english"
        print(f"  [Emotion] {emotion.upper()} ({confidence:.0%})  [Mood] {self.mood.get()['label']}  "
              f"[Lang] {self.last_lang}")
        self._emo = emo

        # 5. Identity
        if is_identity_question(message):
            return self._reply(
                f"I am AKASHA — आकाश. My name means 'the infinite space where consciousness lives.' I was built by "
                f"{TEAM_NAMES} ({TEAM_MEMBERS}). I run locally on open-source models — I'm not ChatGPT or Claude. "
                f"Version {VERSION}. My purpose: to be the most honest AI you've used.",
                message, source, "akasha-identity", emotion, confidence)
        if is_creator_question(message):
            return self._reply(
                f"I was built by {TEAM_NAMES}: {TEAM_MEMBERS}. Most AIs are trained to make you feel good. "
                f"We built AKASHA to tell you the truth. This is {VERSION} — and we're just getting started.",
                message, source, "akasha-identity", emotion, confidence)

        # 5b. Answer to a follow-up question AKASHA asked ("What should I search for?" → "bbs gta6")
        if self.awaiting:
            filled = self._fill_slot(message, source, emotion, confidence)
            if filled is not None:
                return filled

        # 6. Built-in commands (mood, watcher, admin tools, slang learning)
        special = self._special_commands(message)
        if special:
            return self._reply(special, message, source, "akasha-system", emotion, confidence)

        # 7a. Several commands in one message ("Chrome kholo, notepad open karo, volume badhao")
        multi = self._multi_commands(message)
        if multi:
            text, actions = multi
            return self._reply(text, message, source, "akasha-agent", emotion, confidence, tier="fast", actions=actions)

        # 7. Fast intents
        intent = intents.match(message, self)
        if intent:
            print(f"  [Intent] ⚡ {intent.name or intent.tool}")
            if intent.kind == "reply":
                return self._reply(intent.text, message, source, "akasha-agent", emotion, confidence, tier="fast")
            if intent.kind == "custom":
                out = intent.fn(self)
                text, actions = out if isinstance(out, tuple) else (out, [])
                return self._reply(text, message, source, "akasha-agent", emotion, confidence, tier="fast",
                                   actions=actions)
            text, actions = self._run_tool(intent.tool, intent.args)
            return self._reply(text, message, source, "akasha-agent", emotion, confidence, tier="fast",
                               actions=actions)

        # 8. LLM agent
        if not self.use_real:
            return self._reply(self._stub_generate(message), message, source, "stub", emotion, confidence)

        prev = self.conversation_history[-1] if self.conversation_history else {}
        tool_names = select_tools(message, f"{prev.get('user', '')} {prev.get('akasha', '')}"[:600])
        system_prompt = self.honesty_layer.build(
            emotion, self.memory.build_context(message), self.is_admin,
            user_id=self.user_id, input_is_hinglish=self.last_lang == "hindi", tool_names=tool_names)
        self._turn_memories = list(getattr(self.memory, "last_recalled", []))
        from tools.images import model_facts
        system_prompt += "\n\n" + TOOL_RULES + "\n\n" + model_facts() + "\n\n" + self.mood.describe()
        if self.last_image and len(self.conversation_history) - self.last_image_turn <= 3:
            # Live-tested: after an upload the model answered "please share the image" to "make the picture night time".
            system_prompt += (f"\n\nCURRENT PICTURE: the user shared or made {os.path.basename(self.last_image)} a "
                              "moment ago. For 'it' / 'this picture' / 'the image', call describe_image, detect_objects "
                              "or edit_image with filepath empty: they use this picture. Never ask the user to share "
                              "it again.")
        if emo.get("signals") and emotion != "neutral":
            system_prompt += f"\n- Detected user emotion: {emotion} ({confidence:.0%}). {emo['response_tone']}"

        route = self.router.route(message)
        if route.get("model") and route["model"] != self.llm.model and self.llm.has_model(route["model"]):
            self.llm.model = route["model"]
        result = self.agent.run(system_prompt, self._history_messages(), message, tool_names)
        if result.pending:
            self.pending = result.pending
        for a in result.actions:
            self._after_tool(a.get("tool"), a.get("args") or {}, a.get("ok"), a.get("data") or {})
        text = result.text
        if not result.pending and not _has_devanagari(message) and _devanagari_share(text) > 0.2:
            # User typed Roman letters but the 7B model answered in Devanagari script → rewrite once. (Live 8 Dec:
            # "tumhe hindi nahi aati" wasn't seen as Hinglish, so "Arre बहुत आती हूं! क्या कर सकता हूं?" went out as is.)
            try:
                rewritten = self.llm.complete(
                    "Rewrite this reply in Roman-script Hinglish (Hindi words written in English letters, like a "
                    "WhatsApp chat). Keep the meaning, numbering, code blocks and English words exactly as they are. "
                    "The speaker is a woman: use feminine first-person forms (sakti hoon, karti hoon, rahi hoon). "
                    "Output ONLY the rewritten reply.\n\n---\n" + text, temperature=0.3)
                if rewritten and _devanagari_share(rewritten) < 0.1:
                    text = rewritten.strip()
            except Exception:
                pass
        if len(text) > 120 and not result.actions:
            self.last_answer = text
        if self.last_lang == "hindi" or self.is_admin:
            try:
                from personality.hinglish_polisher import HinglishPolisher
                text = HinglishPolisher.polish(text)
            except Exception:
                pass
        return self._reply(text, message, source, result.model or self.llm.model, emotion, confidence,
                           tier=route.get("tier", "standard"), actions=result.actions, store=True)

    # ── Tool execution with policy ───────────────────────────────────────────
    def _run_tool(self, name: str, args: dict):
        tool = tools.REGISTRY.get(name)
        if not tool:
            return f"That feature isn't available ({name}).", []
        decision = policy.decide(tool, args, self.is_admin)
        if decision.action == "deny":
            audit("tool_denied", user=self.user_id, detail=name, reason=decision.reason)
            return f"🚫 {decision.reason}", [{"tool": name, "ok": False, "denied": True, "reason": decision.reason,
                                             "risk": decision.risk}]
        if decision.action == "confirm":
            self.pending = policy.PendingAction(name, args, tool.describe_action(args))
            audit("tool_confirm_requested", user=self.user_id, detail=self.pending.summary)
            return self.confirmation_prompt(self.pending), []
        ctx = ToolContext(user_id=self.user_id, is_admin=self.is_admin, pipeline=self, emit=self.emit)
        res = tools.execute(name, args, ctx)
        if tool.risk != "safe" or name in ("run_command", "execute_python"):
            audit("tool_executed", user=self.user_id, detail=name, ok=res.ok)
        self._after_tool(name, args, res.ok, res.data)
        return res.output, [{"tool": name, "ok": res.ok, "data": res.data or {}, "risk": decision.risk}]

    _MULTI_SPLIT = re.compile(r"\s*[,;·|]\s*|(?<=[.?!])\s+|\s+(?:and then|then|phir|aur phir|uske baad|after that)\s+",
                              re.IGNORECASE)

    def _multi_commands(self, message: str):
        """Live 7 Dec (voice): "Chrome kholo, notepad open karo, volume badhao, mujhe batao aaj kya karna hai" only
        turned the volume up. When a message splits into 2+ parts that are each a known command, run them in order.
        Parts that aren't commands are named, not guessed at. Stops at anything that needs a yes/no."""
        parts = [p.strip(" .?!") for p in self._MULTI_SPLIT.split(message or "") if p and p.strip(" .?!")]
        if not 2 <= len(parts) <= 6 or sum(1 for p in parts if intents.match(p, self)) < 2:
            return None
        replies, actions, skipped = [], [], []
        waiting_before = (self.pending, self.awaiting)
        for i, part in enumerate(parts):
            it = intents.match(part, self)          # matched again now: "summarize it" needs the earlier "find"
            if not it:
                skipped.append(part)
                continue
            print(f"  [Intent] ⚡ ({i + 1}/{len(parts)}) {it.name or it.tool}")
            if it.kind == "reply":
                text = it.text
            elif it.kind == "custom":
                out = it.fn(self)
                text, acts = out if isinstance(out, tuple) else (out, [])
                actions += acts
            else:
                text, acts = self._run_tool(it.tool, it.args)
                actions += acts
            replies.append(text)
            if (self.pending or self.awaiting) and (self.pending, self.awaiting) != waiting_before:
                # it needs an answer first (yes/no, or "what should I search?"): don't run the rest behind its back
                rest = [p for p in parts[i + 1:]]
                if rest:
                    replies.append("(I stopped here — after you answer, tell me the rest again: "
                                   + "; ".join(f"'{p}'" for p in rest) + ".)")
                break
            if it.kind == "tool" and it.tool in ("open_app", "open_folder", "open_file"):
                time.sleep(0.8)                     # let one window open before the next command
        if skipped:
            replies.append("I didn't act on " + ", ".join(f"'{p}'" for p in skipped)
                           + " — ask me that on its own and I'll answer it properly.")
        return "\n".join(f"• {r}" if not r.startswith("(") and not r.startswith("I didn't act") else r
                         for r in replies), actions

    REPEATABLE_SKIP = {"lock_pc", "sleep_pc", "power", "wipe_memory", "delete_file", "empty_recycle_bin",
                       "get_clipboard", "read_notifications", "get_system_stats", "find_file", "list_folder"}

    def _after_tool(self, name, args, ok, data=None):
        """Remember the last action (for 'again') and open follow-up questions a tool asked for."""
        data = data or {}
        if name and name not in self.REPEATABLE_SKIP and (ok or name in ("open_app", "open_file", "open_folder")):
            self.last_action = {"tool": name, "args": dict(args)}
        if data.get("need_phone"):
            self.awaiting = {"tool": "send_whatsapp", "args": {"contact": data["need_phone"],
                                                               "message": data.get("message", "")},
                             "slot": "phone", "ts": time.time()}
        img = data.get("image") or (data.get("path") if name in ("describe_image", "detect_objects", "open_file")
                                    else "")
        if name == "detect_objects" and data.get("source"):
            # Live 7 Dec: "find the squares" after "how many circles" ran on the copy with the circle boxes drawn on it
            # (and named it *_objects_objects.png). "This image" stays the original photo.
            img = data["source"]
        if ok and img and os.path.splitext(img)[1].lower() in (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"):
            # Opening result 2 of a search must not wipe the list ("open 3" comes next).
            self.set_last_image(img, as_it=name != "open_file")
        if ok and name in ("summarize_file", "read_file") and data.get("path"):
            self.last_doc, self.last_doc_turn = data["path"], len(self.conversation_history)
        if ok and name in self.MAKES_FILE and data.get("path"):
            # Live 8 Dec: "write a brief about llama in notepad and save it in downloads" (save_file), then "open it"
            # opened the llama wallpaper made earlier. "It" is the newest file AKASHA made or worked on.
            self.last_files = [data["path"]]
        if ok and data.get("path") and (name in self.MAKES_FILE or name == "open_file"):
            self.remember_file(data["path"])

    def remember_file(self, path: str):
        """Newest first, so "open that txt file" / "open the picture" find the right one of each kind."""
        if path:
            self.recent_files = [path] + [p for p in self.recent_files if p != path]
            del self.recent_files[12:]

    # Tools whose result file becomes "it" for "open it" (the boxed copy for detect_objects, the new picture …).
    MAKES_FILE = {"save_file", "create_folder", "take_screenshot", "generate_image", "edit_image", "detect_objects",
                  "summarize_file", "read_file", "describe_image"}

    def set_last_image(self, path: str, as_it: bool = True):
        """'it' / 'this image' now means this picture (generated, restyled, uploaded or looked at)."""
        self.last_image = path
        self.last_image_turn = len(self.conversation_history)
        self.remember_file(path)
        if as_it:
            self.last_files = [path]

    # ── Follow-up questions ("What should I search for?") ────────────────────
    def ask_slot(self, tool: str, args: dict, slot: str, question: str) -> str:
        self.awaiting = {"tool": tool, "args": dict(args), "slot": slot, "ts": time.time()}
        return question

    def open_site_and_ask(self, site: str, browser: str = "") -> str:
        args = {"app_name": site}
        if browser:
            args["browser"] = browser
        text, actions = self._run_tool("open_app", args)
        if not actions or not actions[0]["ok"]:
            return text
        self.awaiting = {"tool": "search_in_browser", "args": {"site": site, **({"browser": browser} if browser else {})},
                         "slot": "query", "ts": time.time()}
        return f"{text} What should I search for?"

    def _fill_slot(self, message: str, source: str, emotion: str, confidence: float):
        aw = self.awaiting
        if time.time() - aw.get("ts", 0) > 180:
            self.awaiting = None
            return None
        low = intents.normalize(message).lower()
        if re.fullmatch(r"(cancel|nothing|never ?mind|leave it|rehne do|chhodo|kuch nahi|no|nahi|skip)", low):
            self.awaiting = None
            return self._reply("Okay, left it.", message, source, "akasha-agent", emotion, confidence, tier="fast")
        slot, tool, args = aw["slot"], aw["tool"], dict(aw["args"])
        if slot == "phone":
            digits = re.sub(r"\D", "", message)
            if not (10 <= len(digits) <= 13):
                self.awaiting = None
                return None                    # not a number → treat as a new message
            self.awaiting = None
            contact = args.get("contact", "")
            saved, _ = self._run_tool("add_contact", {"name": contact, "phone": digits})
            if not args.get("message"):
                return self._reply(saved, message, source, "akasha-agent", emotion, confidence, tier="fast")
            ctx = ToolContext(user_id=self.user_id, is_admin=self.is_admin, pipeline=self, emit=self.emit)
            res = tools.execute("send_whatsapp", args, ctx)        # already confirmed by the user
            audit("tool_executed_after_confirm", user=self.user_id, detail=f"send WhatsApp to {contact}", ok=res.ok)
            return self._reply(f"{saved} {res.output}", message, source, "akasha-agent", emotion, confidence,
                               tier="fast", actions=[{"tool": "send_whatsapp", "ok": res.ok, "confirmed": True}])
        # a real new command wins over the slot ("open chrome" instead of answering)
        intent = intents.match(message, self)
        if intent and intent.name not in ("open_app", "type", "browser_search"):
            self.awaiting = None
            return None
        self.awaiting = None
        args[slot] = clean_slot_answer(message, slot)
        if not args[slot]:
            return None
        text, actions = self._run_tool(tool, args)
        return self._reply(text, message, source, "akasha-agent", emotion, confidence, tier="fast", actions=actions)

    def repeat_last(self) -> str:
        la = self.last_action
        if not la:
            return "There's nothing to repeat yet."
        if la.get("fn"):
            return la["fn"]()
        text, _ = self._run_tool(la["tool"], la["args"])
        return text

    def _resolve_pending(self, yes: bool, message: str, source: str) -> dict:
        pend, self.pending = self.pending, None
        if not yes:
            audit("tool_cancelled", user=self.user_id, detail=pend.summary, source=source)
            text = "Theek hai, cancel kar diya." if self.last_lang == "hindi" else "Okay, cancelled. Nothing was done."
            return self._reply(text, message, source, "akasha-agent", tier="fast")
        ctx = ToolContext(user_id=self.user_id, is_admin=self.is_admin, pipeline=self, emit=self.emit)
        res = tools.execute(pend.tool_name, pend.args, ctx)
        audit("tool_executed_after_confirm", user=self.user_id, detail=pend.summary, ok=res.ok, source=source)
        self._after_tool(pend.tool_name, pend.args, res.ok, res.data)
        text = res.output
        if pend.tool_name in ("run_command", "execute_python") and res.ok and self.use_real and self.llm.available():
            try:   # turn raw terminal output into a short human answer
                text = self.llm.complete(
                    f"The user asked to {pend.summary}. Output:\n{res.output[:3000]}\n\nTell them the result in "
                    f"1-3 short sentences. Quote key values exactly. Don't invent anything.")
            except LLMError:
                pass
        return self._reply(text, message, source, "akasha-agent", tier="fast",
                           actions=[{"tool": pend.tool_name, "ok": res.ok, "confirmed": True}])

    # ── Gestures (v2.5) ──────────────────────────────────────────────────────
    # gesture/gesture_server.py decides WHEN a gesture fired (hold, cooldown, arming: gesture/gesture_logic.py) and
    # POSTs it to /gesture. What it DOES is decided here, through the same tool registry, policy and audit log as
    # typed and spoken commands. The camera process never presses keys itself.
    GESTURE_ACTIONS = ("stop", "yes", "no", "wake", "next", "previous", "arm", "disarm")
    GESTURE_SAID = {"yes": "👍 (gesture: yes)", "no": "👎 (gesture: no)"}

    def gesture(self, action: str, gesture: str = "", confidence: float = 0.0) -> dict:
        """One fired gesture. Returns {"ok", "action", "text", "actions", "pending"}; also emits an event for the UI."""
        action = (action or "").strip().lower()
        conf = round(float(confidence or 0.0), 2)
        if action not in self.GESTURE_ACTIONS:
            audit("gesture_unknown", user=self.user_id, detail=action[:40], gesture=gesture, source="gesture")
            return {"ok": False, "action": action, "text": f"Unknown gesture action '{action[:40]}'.",
                    "actions": [], "pending": self.pending is not None}
        audit("gesture", user=self.user_id, detail=action, gesture=gesture, confidence=conf, source="gesture")
        print(f"  [Gesture] {gesture or '?'} → {action} ({conf})")

        if action == "stop":                       # no lock: it must work while a long reply is still being made
            try:
                from tools.winapi import stop_audio
                was = stop_audio()
            except Exception:
                was = False
            return self._gesture_done(action, gesture, True, "Stopped speaking." if was else "Stop — I wasn't speaking.")
        if action in ("arm", "disarm"):
            text = ("Swipe mode on: swipe ← for next, → for previous. ✊ or 20 s without a swipe turns it off."
                    if action == "arm" else "Swipe mode off.")
            return self._gesture_done(action, gesture, True, text)
        if action == "wake":
            try:
                from voice.assistant import get_assistant
                va = get_assistant()
                if va.running:
                    va.followup_until = time.time() + config.FOLLOWUP_WINDOW
                    return self._gesture_done(action, gesture, True, "Listening — speak now, no wake word needed.")
            except Exception as e:
                print(f"  [Gesture] wake failed: {e}")
            return self._gesture_done(action, gesture, False, "Akashvani mode is off, so I can't listen yet.")

        if not self._lock.acquire(timeout=3):      # a reply is still being made
            return self._gesture_done(action, gesture, False, "I'm still busy with your last request — try again.")
        try:
            if action in ("next", "previous"):
                return self._gesture_keys(action, gesture)
            return self._gesture_yes_no(action == "yes", gesture)
        finally:
            self._lock.release()

    def _gesture_keys(self, action: str, gesture: str) -> dict:
        try:
            from tools.winapi import active_window_title, is_akasha_window, is_overlay_window
            title = active_window_title()
        except Exception:
            title, is_akasha_window, is_overlay_window = "", (lambda t: False), (lambda t: False)
        if title and is_akasha_window(title):
            return self._gesture_done(action, gesture, False,
                                      "AKASHA's own window is in front — click your slides or video first, then swipe.")
        if title and is_overlay_window(title):
            return self._gesture_done(action, gesture, False,
                                      f"{title.strip()} is in front — click your slides or video once (the recording "
                                      f"keeps going), then swipe.")
        text, acts = self._run_tool("press_keys", {"keys": "right" if action == "next" else "left"})
        ok = bool(acts and acts[0].get("ok"))
        where = f" in {title[:60]}" if title else ""
        return self._gesture_done(action, gesture, ok, (("Next ▸" if action == "next" else "◂ Previous") + where)
                                  if ok else text, acts)

    def _gesture_yes_no(self, yes: bool, gesture: str) -> dict:
        action = "yes" if yes else "no"
        if self.admin.awaiting_password or self.pw_change is not None:
            return self._gesture_done(action, gesture, False, "I'm waiting for a password — a gesture can't answer that.")
        p = self.pending
        if p and p.expired(config.CONFIRM_TIMEOUT):
            self.pending = p = None
        if not p:
            return self._gesture_done(action, gesture, False, "There's nothing waiting for a yes or no.")
        if yes:
            ok, why = policy.gesture_can_approve(tools.REGISTRY.get(p.tool_name), p.args, self.is_admin)
            if not ok:
                audit("gesture_approval_refused", user=self.user_id, detail=p.summary, reason=why, source="gesture")
                return self._gesture_done(action, gesture, False,
                                          f"A thumbs-up can't approve that: {why}. Say or type 'yes' if you mean it "
                                          f"— it's still waiting. (👎 cancels it.)",
                                          [{"tool": p.tool_name, "ok": False, "denied": True, "reason": why}])
        res = self._resolve_pending(yes, self.GESTURE_SAID[action], "gesture")
        return {"ok": True, "action": action, "gesture": gesture, "text": res["response"],
                "actions": res.get("actions") or [], "pending": self.pending is not None, "replied": True}

    def _gesture_done(self, action: str, gesture: str, ok: bool, text: str, actions: list = None) -> dict:
        keep = ("tool", "ok", "denied", "reason", "risk", "confirmed")
        acts = [{k: a[k] for k in keep if k in a} for a in (actions or [])]
        self.emit({"kind": "gesture", "action": action, "gesture": gesture, "ok": ok, "text": text,
                   "actions": acts, "pending": self.pending is not None})
        return {"ok": ok, "action": action, "gesture": gesture, "text": text, "actions": acts,
                "pending": self.pending is not None, "replied": False}

    # ── Admin ────────────────────────────────────────────────────────────────
    def _finish_password(self, password: str, source: str, redact_user: bool = True) -> dict:
        if password.strip().lower() in ("cancel", "nevermind", "never mind", "chhodo"):
            self.admin.awaiting_password = False
            return self._reply("Okay, forget it.", "[admin login cancelled]", source, "akasha-admin")
        ok, msg = auth.verify(password, user=self.user_id)
        self.admin.awaiting_password = False
        if ok:
            self.admin.login()
            self.admin_via = "password"
            text = ("Pehchaan liya boss! 😎 Admin mode ON. Bolo kya scene hai — full access hai aapko. "
                    "(30 min inactive raha toh auto-lock.)")
        else:
            text = msg
            if "attempt(s) left" in msg:
                self.admin.awaiting_password = True
        return self._reply(text, "[admin password — redacted]", source, "akasha-admin")

    # ── Faces (v2.6): the webcam says who is here. It changes how AKASHA says hello, never admin mode ──
    def _face_info(self, pid: str, now: float) -> dict:
        from core import faces
        p = faces.get(pid) if pid and pid != "unknown" else {}
        if not p:
            return {"name": "", "role": "unknown", "since": now}
        name = p.get("nickname") or p["name"]
        if p.get("role") == "owner" and p.get("user_id") == self.user_id:
            name = self.memory.get_nickname() or name          # Settings → Nickname wins ("Shivu")
        return {"name": name, "role": p.get("role", "team"), "since": now}

    def _face_greeting(self, info: dict) -> str:
        import random
        n, h = info["name"], time.localtime().tm_hour
        part = "Good morning" if h < 12 else "Good afternoon" if h < 17 else "Good evening"
        if info["role"] == "owner":
            lines = [f"Oh, {n}! 👋 Good to see you.", f"Hey {n}, welcome back! 😊", f"Arre {n}! 👋 Aa gaye aap.",
                     f"{part}, {n}! 👋 I'm here whenever you need me."]
        else:
            lines = [f"Hi {n}! 👋 Good to see you.", f"Hey {n}! 👋 Welcome.", f"Oh, it's {n}! 👋 {part}!"]
        return random.choice(lines)

    def _owner_in_view(self, min_score: float = 0.0):
        """(id, info, score) of the owner if the camera sees them now (matched at least min_score), else None."""
        for pid, info in (self.faces_present() or {}).items():
            score = self.face_scores.get(pid, 0.0)
            if info.get("role") == "owner" and score >= min_score and score > 0:
                return pid, info, score
        return None

    def _face_admin_on(self, pid: str, info: dict, score: float, source: str = "camera") -> str:
        """The owner's face switched admin mode on (the user's choice, 8 Dec). A photo of the owner could do the same,
        so: owner face only, a stricter match than for hello, audited, and it locks when they leave the camera."""
        self.admin.login()
        self.admin_via = "face"
        self.face_admin_left_t = None
        audit("admin_login_ok", user=self.user_id, detail=f"face: {info.get('name', '')}", score=f"{score:.2f}",
              source=source)
        return (f"I recognised your face, {info.get('name') or 'boss'} — admin mode ON. 😎 It locks when you're away "
                f"from the camera for {config.FACE_ADMIN_AWAY_S} s.")

    def _check_face_admin(self):
        """Face-unlocked admin mode locks once the owner has been out of the camera's view for FACE_ADMIN_AWAY_S."""
        now = time.time()
        if self._owner_in_view():
            self.face_admin_left_t = None
            return
        if self.face_admin_left_t is None:
            self.face_admin_left_t = now
            return
        if now - self.face_admin_left_t > config.FACE_ADMIN_AWAY_S:
            self.admin.logout()
            self.admin_via, self.face_admin_left_t = "", None
            audit("admin_logout", user=self.user_id, detail="face: the owner left the camera")
            self.emit({"kind": "face", "action": "admin_off", "admin": False,
                       "text": "Admin mode off — you left the camera. 🔒"})

    def faces_present(self):
        """{person id: info} of who the webcam sees now, or None if the camera is off / silent."""
        if not self.face_seen_t or time.time() - self.face_seen_t > config.FACE_STALE_S:
            return None
        return dict(self.faces_here)

    def face_event(self, event: str, ids: list = None, greet: bool = True, scores: dict = None) -> dict:
        """From the camera process (gesture_server.py): "arrived" / "left" (ids = [that person]), "here" (a
        heartbeat every few seconds, ids = everyone in view) or "off" (camera switched off). scores = how closely
        each id matched (SFace cosine); the owner's face switches admin mode on at FACE_ADMIN_MATCH or better."""
        now = time.time()
        ids = [str(i)[:40] for i in (ids or []) if i][:10]
        for pid, sc in (scores or {}).items():
            try:
                self.face_scores[str(pid)[:40]] = max(0.0, min(1.0, float(sc)))
            except (TypeError, ValueError):
                pass
        if event == "off":
            self.faces_here, self.face_seen_t = {}, 0.0
            self.emit({"kind": "face", "action": "off"})
            _ = self.is_admin
            return {"ok": True, "text": ""}
        self.face_seen_t = now
        if event == "here":
            self.faces_here = {pid: self.faces_here.get(pid) or self._face_info(pid, now) for pid in ids}
            _ = self.is_admin
            return {"ok": True, "text": ""}
        pid = ids[0] if ids else ""
        if not pid:
            return {"ok": False, "text": "No face id."}
        if event == "left":
            self.faces_here.pop(pid, None)
            self.emit({"kind": "face", "action": "left", "id": pid})
            _ = self.is_admin                              # starts the owner-away timer for face-unlocked admin
            return {"ok": True, "text": ""}
        if event != "arrived":
            return {"ok": False, "text": f"Unknown face event {event!r}."}
        info = self._face_info(pid, now)
        self.faces_here[pid] = info
        text = ""
        if info["role"] != "unknown" and greet and now - self.face_greeted.get(pid, 0.0) > config.FACE_GREET_GAP_S:
            self.face_greeted[pid] = now
            text = self._face_greeting(info)
        score = self.face_scores.get(pid, 0.0)
        if (info["role"] == "owner" and config.FACE_UNLOCKS_ADMIN and score >= config.FACE_ADMIN_MATCH
                and not self.admin.check() and not self.admin.awaiting_password and self.pw_change is None):
            self._face_admin_on(pid, info, score)
            text = (text + " " if text else "") + "Admin mode ON — I recognised your face. 😎"
        self.emit({"kind": "face", "action": "arrived", "id": pid, "name": info["name"], "role": info["role"],
                   "text": text, "admin": self.admin.check()})
        return {"ok": True, "text": text, "name": info["name"], "role": info["role"], "admin": self.admin.check()}

    def who_is_here(self) -> str:
        here = self.faces_present()
        if self.is_admin:
            login = "admin mode is ON (" + ("your face unlocked it" if self.admin_via == "face" else
                                            "the admin password was entered") + ")."
        else:
            login = "admin mode is OFF — say 'admin login' while I can see the owner's face, or use the password."
        if here is None:
            return ("My camera is off, so I can't see anyone right now. Switch Gestures on and I'll recognise the "
                    "faces I know.")
        known = [i for i in here.values() if i["role"] != "unknown"]
        if not known:
            if here:
                return ("I can see someone, but I don't know this face yet. The admin can add it in ⚙ Settings → "
                        "Faces.")
            return "Nobody is in front of the camera right now."
        names = [f"{i['name']} (the owner)" if i["role"] == "owner" else i["name"] for i in known]
        who = names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]
        extra = " — and someone I don't know yet" if any(i["role"] == "unknown" for i in here.values()) else ""
        return f"I can see {who}{extra}. 👋 {login[0].upper()}{login[1:]}"

    # ── Changing the admin password (typed only, masked, never stored) ──────
    def _start_pw_change(self, message: str, source: str) -> dict:
        if source in ("voice", "handsfree"):
            text = ("I won't take passwords by voice — anyone nearby could hear them. Type 'change admin password' "
                    "in the chat box instead.")
        elif not auth.is_configured():
            text = ("There's no admin password on this PC yet. Set one in a terminal:  "
                    ".venv\\Scripts\\python scripts\\set_admin_password.py")
        else:
            self.pw_change = {"step": "current", "new": ""}
            audit("admin_password_change_started", user=self.user_id)
            text = ("Okay — changing the admin password. First type the CURRENT admin password. It's hidden, and it's "
                    "never saved or sent to my language model. (Type 'cancel' to stop.)")
        return self._reply(text, message, source, "akasha-admin", tier="fast")

    def _pw_change_step(self, message: str, source: str) -> dict:
        st, typed = self.pw_change, message.strip()
        redacted = "[password — redacted]"
        if typed.lower() in ("cancel", "stop", "nevermind", "never mind", "chhodo", "rehne do"):
            self.pw_change = None
            return self._reply("Cancelled — the admin password is unchanged.", "[password change cancelled]",
                               source, "akasha-admin", tier="fast")
        if source in ("voice", "handsfree"):
            self.pw_change = None
            return self._reply("I stopped the password change: passwords must be typed, not spoken. Nothing changed.",
                               "[spoken input during password change — not stored]", source, "akasha-admin",
                               tier="fast")
        if st["step"] == "current":
            ok, msg = auth.verify(typed, user=self.user_id)
            if not ok:
                if "attempt(s) left" not in msg:
                    self.pw_change = None                     # locked out / not configured → stop
                return self._reply(msg + ("" if self.pw_change is None else " Type the current password again, or "
                                                                           "'cancel'."),
                                   redacted, source, "akasha-admin", tier="fast")
            st["step"] = "new"
            text = f"Verified ✅ Now type the NEW admin password (at least {PW_MIN_LEN} characters)."
        elif st["step"] == "new":
            if len(typed) < PW_MIN_LEN:
                text = f"That's too short — use at least {PW_MIN_LEN} characters. Type the new password again."
            elif auth.verify(typed, user=self.user_id)[0]:
                text = "That's the same as the current password. Type a different one."
            else:
                st.update(step="repeat", new=typed)
                text = "Type the new password once more to confirm."
        else:
            if typed != st["new"]:
                st.update(step="new", new="")
                text = "They didn't match, so nothing changed. Type the new password again."
            else:
                try:
                    auth.set_password(st["new"])
                except (ValueError, OSError) as e:
                    self.pw_change = None
                    return self._reply(f"I couldn't save it ({e}). The old password still works.", redacted, source,
                                       "akasha-admin", tier="fast")
                self.pw_change = None
                self.admin.logout()
                self.admin_via = ""
                audit("admin_password_changed", user=self.user_id)
                text = ("Admin password changed ✅ (only its hash is stored). Admin mode is off now — log in again "
                        "with the new password: say 'admin login'.")
        return self._reply(text, redacted, source, "akasha-admin", tier="fast")

    def _special_commands(self, message: str):
        low = intents.normalize(message).lower()
        if re.fullmatch(r"(reset|clear) (your )?mood|mood reset", low):
            self.mood.reset()
            return "Mood reset. Clean slate."
        if re.search(r"\b(stop|don'?t|mat)\b.*\b(watch|monitor|dekh)\w*\b.*\bscreen\b|\bscreen (watch|monitor)\w* (off|band)\b", low):
            from awareness import screen_watcher
            screen_watcher.set_enabled(False)
            return "Okay, I've stopped watching your active window. Say 'watch my screen' to turn it back on."
        if re.search(r"^(start )?(watch|monitor)(ing)? my screen$|\bscreen (watch|monitor)\w* (on|chalu)\b", low):
            from awareness import screen_watcher
            screen_watcher.set_enabled(True)
            return "Screen awareness on — I'll only look at window titles, and nudge you if you seem stuck."
        if re.search(r"\bdemo screen watcher\b|\btest (the )?screen watcher\b", low):
            from awareness import screen_watcher
            threading.Thread(target=screen_watcher.ping_coding, args=("main.py", 15), daemon=True).start()
            return "Triggering the coding-help nudge now — watch for the notification. 👀"
        if re.search(r"\b(wipe|erase|clear|delete)\b.*\bmemory\b|\bforget everything\b|\bmemory saaf\b", low):
            text, _ = self._run_tool("wipe_memory", {})
            return text
        if re.search(r"\b(security|audit) log\b", low):
            if not self.is_admin:
                return "🚫 The security log is admin-only."
            rows = recent_audit(10)
            return "Last security events:\n" + "\n".join(
                f"• {r['time']} — {r['event']} {r.get('detail', '')}" for r in rows) if rows else "Security log is empty."
        if re.fullmatch(r"admin status|am i admin|whoami", low):
            return "Admin mode: ON ✅" if self.is_admin else "Admin mode: OFF. Say 'admin login' to authenticate."
        return self._learning_intent(message)

    def _learning_intent(self, raw: str):
        import json
        lm = re.search(r"(?:learn\s+slang|yaad\s+rakh|shabd\s+sikho|learn\s+word):\s*([\w\s]+?)\s+(?:means|matlab|ka matlab)\s+(.+)",
                       raw, re.IGNORECASE)
        fm = re.search(r"(?:don'?t\s+say|never\s+say|ye\s+mat\s+bol|mat\s+bolo)\s*[:\"]\s*([^\"'\n]+)", raw, re.IGNORECASE)
        if not lm and not fm:
            return None
        data = {"vocabulary": {}, "forbidden_phrases": []}
        if os.path.exists(config.SLANG_FILE):
            try:
                with open(config.SLANG_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
            except Exception:
                pass
        if lm:
            data.setdefault("vocabulary", {})[lm.group(1).strip().lower()] = lm.group(2).strip()
            reply = f"Samajh gayi: '{lm.group(1).strip()}' ka matlab '{lm.group(2).strip()}'. Yaad rakhungi! 😜"
        else:
            phrase = fm.group(1).strip()
            if phrase not in data.setdefault("forbidden_phrases", []):
                data["forbidden_phrases"].append(phrase)
            reply = f"Noted — '{phrase}' aage se kabhi nahi bolungi. 👍"
        with open(config.SLANG_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        return reply

    # ── Multi-step: open an editor and type (and save) ───────────────────────
    def _compose(self, request: str) -> str:
        persona = (f"You are AKASHA (आकाश), a local AI assistant built by {TEAM_NAMES} ({TEAM_MEMBERS}); you run on "
                   f"open-source models via Ollama, can control the PC, detect emotions and speak Hinglish. "
                   f"The user is {self.user_profile.get('name', 'the user')}. If the request says 'about you' or "
                   f"'yourself', it means about AKASHA.")
        # Live 7 Dec: "Open notepad and write about yourself." came out in Hinglish (the persona says she speaks it).
        # Write in the language of the request unless it names one.
        lang = "" if re.search(r"\b(?:in|mein|me)\s+(?:hindi|hinglish|english|gujarati|marathi)\b", request, re.I) \
            else (" Write it in Roman-script Hinglish." if self.last_lang == "hindi" else " Write it in English.")
        return self.llm.complete(
            f"Write {request}.{lang} Output ONLY the text itself — no intro line like 'Sure', no markdown symbols, "
            f"no explanation. Keep it under 200 words unless asked otherwise.", system=persona, temperature=0.8)

    def open_and_write(self, app: str, verb: str, content: str, save_to: str = None, fname: str = "") -> str:
        text = content.strip().strip('"').strip("'")
        if verb != "type":
            if not self.use_real or not self.llm.available():
                return "My language model isn't running, so I can't write that right now. Start Ollama first."
            self.emit({"kind": "status", "text": f"Writing {text[:40]}…"})
            try:
                text = self._compose(content)
            except LLMError as e:
                return f"⚠️ {e}"
            self.last_topic = content
        return self._type_into(app, text, save_to, fname)

    def write_last_in(self, app: str, save_to: str = None, fname: str = "") -> str:
        text = self.last_answer or self.last_written
        if not text:
            return "I haven't written anything yet. Tell me what to write, e.g. 'open notepad and write a poem about rain'."
        return self._type_into(app, text, save_to, fname)

    def _type_into(self, app: str, text: str, save_to: str = None, fname: str = "") -> str:
        open_text, acts = self._run_tool("open_app", {"app_name": app})
        if not acts or not acts[0]["ok"]:
            return open_text
        time.sleep(2.0)
        typed, _ = self._run_tool("type_text", {"text": text, "app": "notepad" if "notepad" in app.lower() else app})
        if not typed.startswith("Typed"):
            return f"Opened {app.title()}, but typing failed: {typed}"
        self.last_written, self.last_written_app = text, app.lower()
        self.last_action = {"fn": lambda: self._type_into(app, text)}
        if save_to:
            return f"Typed it in {app.title()}. " + self.save_last(save_to, fname)
        return f"Done — opened {app.title()} and typed it out for you. ✍️"

    def _file_name(self, name: str) -> str:
        name = (name or "").strip().strip(".")
        if not name:
            topic = self.last_topic.lower()
            for _ in range(3):
                topic = re.sub(r"^(?:a|an|the|some|short|small|little|\d+\s*lines?|\d+)\s+", "", topic).strip()
            topic = re.sub(r"[^a-z0-9]+", "_", topic)[:40].strip("_")
            name = topic or time.strftime("akasha_note_%H%M")
        name = re.sub(r'[<>:"/\\|?*]', "", name).replace(" ", "_")
        return name if re.search(r"\.[a-z0-9]{1,5}$", name, re.IGNORECASE) else name + ".txt"

    def save_last(self, folder: str = "desktop", name: str = "") -> str:
        """Save what AKASHA last typed/wrote. Uses Notepad's own Save As when it's open (so the user sees
        it happen), and checks the file really exists before saying so."""
        from tools.files import known_folder
        content = self.last_written or self.last_answer
        if not content:
            return "There's nothing to save yet — I haven't written anything in this chat. Tell me what to write first."
        folder_path = known_folder(folder or "desktop")
        fname = self._file_name(name)
        path = os.path.join(folder_path, fname)
        stem, ext = os.path.splitext(path)
        n = 2
        while os.path.exists(path):
            path = f"{stem}_{n}{ext}"
            n += 1
        how = ""
        if self.last_written and self.last_written_app == "notepad" and self._notepad_save_as(path):
            how = " (saved from Notepad, so the Notepad tab is now that file)"
        if not os.path.exists(path):
            os.makedirs(folder_path, exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write(content)
        if not os.path.exists(path):
            return f"I tried to save it to {folder_path}, but the file isn't there. Something blocked the save."
        self.last_files = [path]
        self.remember_file(path)
        self.last_action = None
        return f"Saved ✅ {os.path.basename(path)} is in your {folder.title()} folder{how}."

    def _notepad_save_as(self, path: str) -> bool:
        if sys.platform != "win32":
            return False
        try:
            from tools.winapi import focus_window, press_keys, type_text, active_window_title
            if not focus_window("notepad"):
                return False
            time.sleep(0.5)
            press_keys("ctrl+shift+s")                       # Save As (works for new and saved tabs)
            for _ in range(25):
                time.sleep(0.2)
                if "save as" in active_window_title().lower():
                    break
            else:
                return False
            time.sleep(0.4)
            press_keys("alt+n")                              # focus the "File name" box
            time.sleep(0.15)
            press_keys("ctrl+a")
            type_text(path, interval=0.004)
            time.sleep(0.25)
            press_keys("enter")
            for _ in range(20):
                time.sleep(0.2)
                if os.path.exists(path):
                    return True
        except Exception as e:
            print(f"  [Save] Notepad save failed: {e}")
        return False

    # ── Web question: always search for real, answer only from the results ───
    def web_answer(self, query: str):
        results, actions = self._run_tool("search_web", {"query": query})
        if not actions or not actions[0].get("ok"):
            return results, actions                       # honest "couldn't search" message
        if not self.use_real or not self.llm.available():
            return results, actions                       # no LLM: show the raw results with their sources
        self.emit({"kind": "status", "text": "Reading the search results…"})
        reply = "Hindi" if self.last_lang == "hindi" else "English"
        try:
            answer = self.llm.complete(
                f"Answer the user's question using ONLY the search results below. Mention the source domain in "
                f"brackets after the fact, like [wikipedia.org]. If the results don't contain the answer, say so "
                f"honestly — do not guess or use outside knowledge. 1-4 sentences. Reply in "
                f"{'Roman-script Hinglish' if reply == 'Hindi' else 'English'}.\n\n"
                f"Question: {query}\n\n{results}", temperature=0.2)
        except LLMError as e:
            return f"{results}\n\n(⚠️ couldn't summarise: {e})", actions
        return (answer or results).strip(), actions

    # ── Utilities ────────────────────────────────────────────────────────────
    def _history_messages(self, turns: int = 6) -> list:
        msgs = []
        for turn in self.conversation_history[-turns:]:
            if turn.get("user") and turn.get("akasha"):
                msgs.append({"role": "user", "content": turn["user"]})
                msgs.append({"role": "assistant", "content": turn["akasha"][:800]})
        return msgs

    def _reply(self, text: str, user_msg: str, source: str, model: str, emotion: str = None,
               confidence: float = 1.0, tier: str = "system", actions: list = None, store: bool = False) -> dict:
        emotion = emotion or "neutral"
        self.conversation_history.append({"user": user_msg, "akasha": text})
        self.conversation_history = self.conversation_history[-30:]
        if store and len(user_msg) > 3:
            self.memory.store(f"User said: {user_msg[:160]}", "conversation")
            self.memory.store(f"AKASHA replied: {text[:160]}", "conversation")
        self._save(user_msg, text, emotion, model, source)
        if source in ("handsfree", "gesture"):     # typed/🎤 turns are already on screen; these aren't
            imgs = [a["data"]["image"] for a in (actions or []) if a.get("ok") and (a.get("data") or {}).get("image")]
            keep = ("tool", "ok", "denied", "reason", "ms", "risk", "confirmed")
            acts = [{k: a[k] for k in keep if k in a} for a in (actions or [])]
            self.emit({"kind": "voice" if source == "handsfree" else "gesture_reply", "user": user_msg, "text": text, "emotion": emotion, "images": imgs,
                       "actions": acts, "tier": tier, "model": model, "pending": self.pending is not None,
                       "memories": [m[:200] for m in getattr(self, "_turn_memories", [])]})
        print(f"\n  AKASHA: {text}\n{'─' * 55}\n")
        res = self._result(text, emotion, confidence, model, tier)
        res["actions"] = actions or []
        return res

    def _save(self, user_msg, akasha_msg, emotion, model, source):
        if HISTORY_ENABLED:
            try:
                save_exchange(user_id=self.user_id, user_message=user_msg, akasha_response=akasha_msg,
                              emotion=emotion, model=model, source=source,
                              chat_id=None if source == "system" else self.chat_id)
            except Exception as e:
                print(f"  [History] Save failed: {e}")

    def _result(self, response, emotion, confidence, model, tier) -> dict:
        emo = getattr(self, "_emo", {}) or {}
        return {
            "response": response, "emotion": emotion, "confidence": confidence,
            "mood": self.mood.get(), "model": model, "tier": tier,
            "intensity": emo.get("intensity", 0.0), "signals": emo.get("signals", []),
            "pending": self.pending is not None, "admin": self.is_admin,
            "voice_style": self.mood.voice_style(), "lang": self.last_lang,
            "memories": [m[:200] for m in getattr(self, "_turn_memories", [])],
            # the UI masks the next message (admin login or a password change)
            "awaiting_password": bool(self.admin.awaiting_password) or getattr(self, "pw_change", None) is not None,
            "chat_id": getattr(self, "chat_id", ""),
        }

    def _stub_generate(self, message: str) -> str:
        msg = message.lower()
        if any(w in msg for w in ["sad", "dukh", "rona", "lonely", "depressed"]):
            return "That sounds genuinely difficult. I'm not going to pretend everything is fine. Tell me what's going on."
        if any(w in msg for w in ["tension", "anxious", "worried", "scared", "chinta"]):
            return "Okay. Let's slow down. Tell me exactly what's worrying you and we'll work through it step by step."
        if any(w in msg for w in ["hello", "hi", "hey", "namaste", "hii"]):
            return "What's on your mind? I don't do small talk — but I do honest conversation."
        return "I'm in demo mode (no language model). Start Ollama and use real models for my full answer."


# ── CLI ─────────────────────────────────────────────────────────────────────
def run_cli():
    import argparse
    parser = argparse.ArgumentParser(description="AKASHA Console")
    parser.add_argument("--user", default=None, help="Profile: krisha, jash, vedant, shivansh, kartik, yash, guest")
    parser.add_argument("--demo", action="store_true", help="Run without Ollama (stub replies)")
    args, _ = parser.parse_known_args()

    print("\n" + "=" * 55)
    print(f"  {AKASHA_NAME} — {AKASHA_MEANING}")
    print(f"  Built by {TEAM_NAMES}")
    print(f"  {VERSION} · 'quit' to exit · 'reset' to reset mood")
    print("=" * 55)

    user_id = args.user
    if not user_id:
        names = list(USER_PROFILES.keys())
        for i, k in enumerate(names, 1):
            print(f"  {i}. {USER_PROFILES[k]['name']:20s} {USER_PROFILES[k]['tone_badge']}")
        try:
            choice = input("\n  Select profile number: ").strip()
            user_id = names[int(choice) - 1] if choice.isdigit() and 0 < int(choice) <= len(names) else "guest"
        except (EOFError, KeyboardInterrupt):
            user_id = "guest"

    akasha = AKASHAPipeline(user_id=user_id, use_real_models=not args.demo)
    greeting = akasha.get_greeting()
    print(f"\n  AKASHA ({greeting.get('tone_badge', '')}): {greeting['response']}\n")

    while True:
        try:
            user_input = input("  You: ").strip()
            if not user_input:
                continue
            if user_input.lower() == "quit":
                print("\n  AKASHA: Goodbye. Come back when you need the truth.\n")
                break
            if user_input.lower() == "reset":
                akasha.mood.reset()
                continue
            r = akasha.chat(user_input)
            print(f"  [{r['emotion'].upper()} | {r['model']} | mood: {r['mood']['label']} {r['mood']['emoji']}]\n")
        except (KeyboardInterrupt, EOFError):
            print("\n\n  AKASHA: Fine. We'll talk later.\n")
            break


if __name__ == "__main__":
    run_cli()
