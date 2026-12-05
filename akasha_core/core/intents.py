"""
AKASHA — Fast intent engine.

Catches common commands (English + Hinglish, typos ok) BEFORE the LLM, so they
are instant and work even if Ollama is slow/down. Every match is turned into a
tool call that still goes through the security policy.

match(message, pipeline) → Intent or None
  Intent(kind="tool",  tool="open_app", args={...})
  Intent(kind="reply", text="It's 4:05 PM …")
  Intent(kind="custom", fn=callable)   # multi-step flows (open notepad + write)
"""

import ast
import difflib
import operator
import os
import re
import sys
from dataclasses import dataclass, field
from datetime import datetime
from typing import Callable, Optional

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config


@dataclass
class Intent:
    kind: str
    tool: str = ""
    args: dict = field(default_factory=dict)
    text: str = ""
    fn: Optional[Callable] = None
    name: str = ""


# ── Normalisation ────────────────────────────────────────────────────────────
_LEAD = re.compile(r"^(?:(?:hey|hi|ok|okay|oye|arre|arey)\s+)?(?:akasha|aakasha|aakash|akash|akaasha)\b[\s,!.:-]*",
                   re.IGNORECASE)
_POLITE = re.compile(r"^(?:please|pls|plz|plzz|kindly|can you|could you|will you|would you|can u|"
                     r"kya tum|kya aap|zara|jaldi se|bhai|yaar)\s+", re.IGNORECASE)
_TAIL = re.compile(r"\s+(?:please|pls|plz|for me|karo na|kar do na|na|yaar|bhai|now|right now|jaldi)$",
                   re.IGNORECASE)


# Whisper sometimes writes spoken Hindi in Devanagari — map common command words to Hinglish.
DEVANAGARI = {
    "खोलो": "kholo", "खोल": "khol", "दो": "do", "बंद": "band", "करो": "karo", "कर": "kar", "नोटपैड": "notepad",
    "क्रोम": "chrome", "यूट्यूब": "youtube", "गूगल": "google", "गाना": "gaana", "चलाओ": "chalao", "बजाओ": "bajao",
    "आवाज़": "awaaz", "आवाज": "awaaz", "बढ़ाओ": "badhao", "बढाओ": "badhao", "कम": "kam", "समय": "time",
    "टाइम": "time", "क्या": "kya", "है": "hai", "बजे": "baje", "कितने": "kitne", "स्क्रीनशॉट": "screenshot",
    "लो": "lo", "मौसम": "mausam", "का": "ka", "की": "ki", "में": "mein", "मैसेज": "message", "भेजो": "bhejo",
    "को": "ko", "याद": "yaad", "दिलाना": "dilana", "मिनट": "minute", "बाद": "baad", "फाइल": "file",
    "ढूंढो": "dhundo", "कहाँ": "kahan", "कहां": "kahan", "स्पॉटिफाई": "spotify", "व्हाट्सएप": "whatsapp",
    "बैटरी": "battery", "कितनी": "kitni", "लॉक": "lock", "म्यूट": "mute", "अगला": "agla", "रोको": "roko",
    "सर्च": "search", "पे": "pe", "पर": "par", "स्क्रीन": "screen", "देखो": "dekho", "नोटिफिकेशन": "notifications",
    "दिखाओ": "dikhao", "आज": "aaj", "तारीख": "tarikh", "आकाश": "akasha", "आकाशा": "akasha",
}


def _transliterate(t: str) -> str:
    if not any("\u0900" <= c <= "\u097F" for c in t):
        return t
    return " ".join(DEVANAGARI.get(w.strip("।,.?!"), w) for w in t.split())


def normalize(text: str) -> str:
    t = _transliterate((text or "").strip())
    t = _LEAD.sub("", t)
    for _ in range(3):
        t = _POLITE.sub("", t)
    t = re.sub(r"[?!.]+$", "", t).strip()
    for _ in range(2):
        t = _TAIL.sub("", t)
    return t.strip()


OPEN_VERBS = ["open", "launch", "start", "run", "khol", "kholo", "chalu", "chala", "chalao"]
CLOSE_VERBS = ["close", "quit", "exit", "kill", "band"]


def _fuzzy_verb(word: str, verbs: list) -> bool:
    return word in verbs or bool(difflib.get_close_matches(word, verbs, n=1, cutoff=0.75))


# ── Safe calculator ──────────────────────────────────────────────────────────
_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
        ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod, ast.Pow: operator.pow,
        ast.USub: operator.neg, ast.UAdd: operator.pos}


def safe_eval(expr: str):
    def ev(node):
        if isinstance(node, ast.Expression):
            return ev(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return node.value
        if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
            left, right = ev(node.left), ev(node.right)
            if isinstance(node.op, ast.Pow) and abs(right) > 100:
                raise ValueError("exponent too large")
            return _OPS[type(node.op)](left, right)
        if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
            return _OPS[type(node.op)](ev(node.operand))
        raise ValueError("not a math expression")
    return ev(ast.parse(expr, mode="eval"))


def _math(t: str):
    m = re.match(r"^(?:calculate|calc|compute|solve|what(?:'s| is)|kitna hai|kitna hota hai)?\s*"
                 r"([\d\s.+\-*/x×÷^%()]+?)\s*(?:kitna hai|kitna hota hai|equals|=)?\s*$", t, re.IGNORECASE)
    if not m or not re.search(r"\d\s*[+\-*/x×÷^%]\s*[\d(]", m.group(1)):
        pct = re.match(r"^(?:what(?:'s| is)\s+)?([\d.]+)\s*%\s*of\s*([\d.]+)$", t, re.IGNORECASE)
        if pct:
            return f"{pct.group(1)}% of {pct.group(2)} = {float(pct.group(1)) * float(pct.group(2)) / 100:g}"
        return None
    expr = m.group(1).replace("x", "*").replace("×", "*").replace("÷", "/").replace("^", "**").strip()
    try:
        val = safe_eval(expr)
    except Exception:
        return None
    if isinstance(val, float):
        val = round(val, 6)
        if val.is_integer():
            val = int(val)
    return f"{m.group(1).strip()} = {val:,}" if isinstance(val, int) else f"{m.group(1).strip()} = {val}"


# ── Main matcher ─────────────────────────────────────────────────────────────
FILE_WORDS = r"(?:file|folder|pdf|ppt|pptx|doc|docx|document|presentation|resume|notes|photo|image|picture|video|excel|sheet)"
NUM_WORDS = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5, "pehla": 1, "pehli": 1, "dusra": 2,
             "dusri": 2, "teesra": 3, "teesri": 3, "last": -1}


def match(message: str, pipeline=None) -> Optional[Intent]:
    raw = (message or "").strip()
    t = normalize(raw)
    low = t.lower()
    if not low:
        return None
    words = low.split()
    last_files = getattr(pipeline, "last_files", []) or []

    # ── Direct path ("C:\Users\me\Desktop\notes.txt" / "D:\movies")
    # Only when the message IS the path or says "open/show …" — "delete C:\x.txt" must not open it.
    pm = re.search(r'([a-zA-Z]:\\[^"<>|?*\n]+)', raw)
    if pm and os.path.exists(pm.group(1).rstrip(". ,")):
        before = re.sub(r"[^\w\s]", "", raw[:pm.start()]).strip().lower()
        if before in ("", "open", "open the", "open file", "open folder", "open this", "kholo", "khol", "khol do",
                      "show", "show me", "launch", "start"):
            return Intent("tool", "open_file", {"filepath": pm.group(1).rstrip(". ,")}, name="open_path")

    # ── Explicit destructive requests ("format C: using command", "delete system32") → straight to the
    # security policy, which BLOCKS + audits them. Never let the LLM improvise its own "are you sure?".
    from security.policy import _BLOCKED_RE
    if any(rx.search(low) for rx in _BLOCKED_RE) and not re.match(
            r"^(?:how|what|why|explain|tell me|is it|can i|should i|kya|kaise|kyun)\b", low) and re.search(
            r"\b(?:delete|del|remove|rm|erase|wipe|format|rd|rmdir|run|execute|cmd|terminal|powershell|command|"
            r"diskpart|bcdedit|cipher|vssadmin|reg|takeown|uda do|hata do|mita do|kar do|karo)\b", low):
        cmd = re.sub(r"^(?:please\s+)?(?:run|execute|do|perform)\s+(?:the\s+)?(?:command\s+)?", "", t, flags=re.I)
        cmd = re.sub(r"\s+(?:using|with|in|via|through|from)\s+(?:the\s+|a\s+)?(?:command|cmd|terminal|powershell|"
                     r"command prompt|commands)(?:\s+(?:line|prompt))?$", "", cmd, flags=re.I).strip()
        return Intent("tool", "run_command", {"command": cmd or t}, name="blocked_command")

    # ── Delete / move to Recycle Bin → delete_file (always asks yes/no; refuses core folders)
    dl = re.match(r"^(?:move|send|put)\s+(?:my\s+|the\s+)?(.+?)\s+(?:folder\s+|file\s+)?(?:to|in|into)\s+(?:the\s+)?"
                  r"(?:recycle bin|recycle|trash|bin)$", low) \
        or re.match(r"^(?:delete|remove|trash)\s+(?:my\s+|the\s+|this\s+)?(.+?)(?:\s+(?:file|folder))?$", low) \
        or re.match(r"^(?:mera\s+|meri\s+)?(.+?)\s+(?:file\s+|folder\s+)?(?:delete|hata|mita)\s+(?:karo|kar do|do)$", low)
    if dl and not re.search(r"\b(?:memory|history|chat|contact|reminder|message|account|app|background)\b|\bfrom\b",
                            dl.group(1)) and len(dl.group(1).split()) <= 6:
        target = dl.group(1).strip()
        i = raw.lower().find(target)
        if i >= 0:                                            # keep the user's casing for paths in the yes/no prompt
            target = raw[i:i + len(target)]
        if target.lower() in ("it", "that", "this", "ise", "isko", "wo", "woh", "them", "these"):
            target = last_files[0] if last_files else ""      # nothing searched yet → let the LLM ask what to delete
        if target:
            from types import SimpleNamespace
            from tools.files import resolve_path
            path = resolve_path(target, SimpleNamespace(pipeline=pipeline))
            # Only take the fast path for something that really is a file/folder ("remove the battery saver"
            # is not) — the confirmation then shows the exact path that will be recycled.
            if path or re.search(r"\.\w{1,5}$", target):
                return Intent("tool", "delete_file", {"filepath": path or target}, name="delete_file")

    # ── Time / date
    if re.search(r"\b(what(?:'s| is)? (?:the )?time|time kya|kitne baje|time batao|current time|time now|samay)\b", low) \
            or low in ("time", "time?"):
        return Intent("reply", text=datetime.now().strftime("It's %I:%M %p.").replace(" 0", " "), name="time")
    if re.search(r"\b(what(?:'s| is)? (?:the |today'?s )?(?:date|day)|aaj (?:ki )?(?:date|tarikh|tareekh)|"
                 r"aaj kya din|kaunsa din|today'?s date)\b", low) or low in ("date", "day"):
        return Intent("reply", text=datetime.now().strftime("Today is %A, %d %B %Y."), name="date")

    # ── Math
    m = _math(low)
    if m:
        return Intent("reply", text=m, name="math")

    # ── Weather (before stats, since 'temperature' overlaps)
    wm = re.search(r"\b(weather|mausam|forecast|temperature (?:in|of|at)|barish)\b", low)
    if wm:
        city = re.search(r"\b(?:in|of|at|for)\s+([a-z][a-z\s]{1,30}?)(?:\s+(?:today|now|kal|aaj|right now))?$", low)
        city2 = re.search(r"^([a-z]+)\s+(?:ka|ki|me|mein)\s+mausam", low)
        name = (city.group(1) if city else city2.group(1) if city2 else "Ahmedabad").strip()
        return Intent("tool", "get_weather", {"city": name.title()}, name="weather")

    # ── System stats
    if re.search(r"\b(cpu|ram|gpu|battery|system stats|system status|pc stats|specs|temp|temperature|"
                 r"storage|disk space|memory usage|kitni battery|laptop garam|hardware)\b", low) \
            and not re.search(r"\bremember|yaad\b", low):
        return Intent("tool", "get_system_stats", {}, name="stats")

    # ── Power
    if re.search(r"\b(cancel|abort|stop|ruk|rok)\b.*\b(shut ?down|restart)\b", low):
        return Intent("tool", "power", {"action": "cancel"}, name="power")
    if re.search(r"\b(shut ?down|turn off|power off|band kar do)\b.*\b(pc|computer|laptop|system)\b|"
                 r"^(shut ?down|shutdown)( now)?$|\b(pc|laptop|computer) (shut ?down|band) kar", low):
        return Intent("tool", "power", {"action": "shutdown"}, name="power")
    if re.search(r"\b(restart|reboot)\b.*\b(pc|computer|laptop|system)\b|^(restart|reboot)( now)?$", low):
        return Intent("tool", "power", {"action": "restart"}, name="power")
    if re.search(r"\b(sign out|log ?off|logout)\b(?!.*admin)", low) and "admin" not in low:
        return Intent("tool", "power", {"action": "logoff"}, name="power")
    if re.search(r"\b(lock)\b.*\b(pc|computer|laptop|screen|system)\b|^lock( it)?$|\b(pc|screen) lock kar", low):
        return Intent("tool", "lock_pc", {}, name="lock")
    if re.search(r"\b(sleep)\b.*\b(pc|computer|laptop|system)\b|\bput (?:the |my )?(?:pc|computer|laptop) to sleep\b", low):
        return Intent("tool", "sleep_pc", {}, name="sleep")

    # ── Volume
    vm = re.search(r"\b(?:volume|awaaz|awaz|sound)\b.*?\b(\d{1,3})\s*%?|\bset (?:the )?volume to (\d{1,3})", low)
    if vm:
        lvl = int(vm.group(1) or vm.group(2))
        return Intent("tool", "set_volume", {"action": "set", "level": min(lvl, 100)}, name="volume")
    if re.search(r"\b(unmute)\b", low):
        return Intent("tool", "set_volume", {"action": "unmute"}, name="volume")
    if re.search(r"\b(mute)\b(?!.*notification)", low):
        return Intent("tool", "set_volume", {"action": "mute"}, name="volume")
    if re.search(r"\b(volume|awaaz|awaz|sound)\b.*\b(up|increase|badha|badhao|zyada|tez|louder)\b|"
                 r"\b(increase|raise|turn up)\b.*\b(volume|sound)\b|^louder$", low):
        return Intent("tool", "set_volume", {"action": "up", "level": 10}, name="volume")
    if re.search(r"\b(volume|awaaz|awaz|sound)\b.*\b(down|decrease|kam|lower|dheere|dheema)\b|"
                 r"\b(decrease|lower|turn down|reduce)\b.*\b(volume|sound)\b|^quieter$", low):
        return Intent("tool", "set_volume", {"action": "down", "level": 10}, name="volume")

    # ── Brightness
    bm = re.search(r"\bbrightness\b.*?(\d{1,3})|\bset brightness to (\d{1,3})", low)
    if bm:
        return Intent("tool", "set_brightness", {"level": int(bm.group(1) or bm.group(2))}, name="brightness")

    # ── Media keys
    if re.search(r"^(pause|resume|play pause|play/pause)( (the )?(music|song|video|it))?$|"
                 r"\b(gaana|music|song) (rok|ruko|pause|band)\b", low):
        return Intent("tool", "media_control", {"action": "playpause"}, name="media")
    if re.search(r"\b(next|agla|skip)\b.*\b(song|track|gaana|video)\b|^(next|skip)$", low):
        return Intent("tool", "media_control", {"action": "next"}, name="media")
    if re.search(r"\b(previous|pichla|last)\b.*\b(song|track|gaana)\b", low):
        return Intent("tool", "media_control", {"action": "previous"}, name="media")

    # ── Screen understanding / screenshot
    if re.search(r"\b(what'?s|what is|look at|see|check|read|explain)\b.*\b(on )?(my )?screen\b|"
                 r"\bscreen (dekho|dekh|pe kya|par kya)\b|\b(error|bug)\b.*\b(on|in) (my |the )?screen\b", low):
        return Intent("tool", "describe_screen", {"question": raw}, name="screen")
    if re.search(r"\b(take|le|lo|capture)\b.*\bscreenshot\b|^screenshot( lo| le| please)?$|\bscreenshot (lo|le|kar)\b", low):
        return Intent("tool", "take_screenshot", {}, name="screenshot")
    if re.search(r"^(show|go to) (the )?desktop$|\bminimi[sz]e (all|everything)\b", low):
        return Intent("tool", "minimize_all", {}, name="desktop")

    # ── Notifications
    if re.search(r"\b(read|check|show|any|kya|dikhao|batao)\b.*\bnotifications?\b|^notifications?$|"
                 r"\bnotifications? (dikhao|batao|check|padho)\b", low):
        return Intent("tool", "read_notifications", {"limit": 8}, name="notifications")

    # ── Clipboard
    if re.search(r"\b(what'?s|read|show)\b.*\bclipboard\b|\bwhat did i copy\b", low):
        return Intent("tool", "get_clipboard", {}, name="clipboard")

    # ── Reminders
    rm = re.search(r"\bremind me\s+(?:to\s+)?(.+?)\s+in\s+(\d+(?:\.\d+)?)\s*(min|minute|minutes|mins|hour|hours|hr|hrs|sec|seconds)\b", low) \
        or re.search(r"\bremind me in\s+(\d+(?:\.\d+)?)\s*(min|minute|minutes|mins|hour|hours|hr|hrs|sec|seconds)\s+(?:to\s+)?(.+)", low)
    if rm:
        g = rm.groups()
        if g[0].replace(".", "").isdigit():
            num, unit, what = g
        else:
            what, num, unit = g
        mins = float(num) * (60 if unit.startswith("h") else 1 / 60 if unit.startswith("s") else 1)
        return Intent("tool", "set_reminder", {"message": what.strip(), "minutes": mins}, name="reminder")
    rm = re.search(r"\bremind me\s+(?:to\s+)?(.+?)\s+at\s+(\d{1,2}(?:[:.]\d{2})?\s*(?:am|pm)?)", low) \
        or re.search(r"\bremind me at\s+(\d{1,2}(?:[:.]\d{2})?\s*(?:am|pm)?)\s+(?:to\s+)?(.+)", low)
    if rm:
        a, b = rm.groups()
        what, when = (b, a) if re.match(r"\d", a) else (a, b)
        if ":" not in when and "." not in when:
            when = re.sub(r"(\d+)", r"\1:00", when, count=1)
        return Intent("tool", "set_reminder", {"message": what.strip(), "at_time": when.strip()}, name="reminder")
    rm = re.search(r"(\d+)\s*(minute|min|ghante|ghanta|hour)\s*(?:baad|me|mein)\s+(?:mujhe\s+)?(.+?)\s*(?:yaad dilana|yaad dila dena|remind karna)", low)
    if rm:
        mins = float(rm.group(1)) * (60 if rm.group(2).startswith(("g", "h")) else 1)
        return Intent("tool", "set_reminder", {"message": rm.group(3), "minutes": mins}, name="reminder")

    # ── Contacts / WhatsApp
    cm = re.search(r"\b(?:add|save)\s+contact\s+([a-z][a-z ]{0,30}?)\s+(?:as\s+|number\s+)?(\+?[\d\s\-]{10,16})$", low) \
        or re.search(r"\bsave\s+([a-z][a-z ]{0,30}?)'?s?\s+number\s+(?:as\s+)?(\+?[\d\s\-]{10,16})$", low)
    if cm:
        return Intent("tool", "add_contact", {"name": cm.group(1).strip(), "phone": cm.group(2)}, name="contact")
    wm = re.search(r"\b(?:send|bhej|bhejo)\s+(?:a\s+)?(?:whatsapp\s+)?(?:message|msg|text)?\s*to\s+([a-z0-9+ ]{2,30}?)\s+"
                   r"(?:saying|that|ki|:|-)\s*(.+)$", t, re.IGNORECASE) \
        or re.search(r"\bwhatsapp\s+([a-z0-9+]{2,20})\s+(?:that|saying|ki|:)?\s*(.+)$", t, re.IGNORECASE) \
        or re.search(r"^([a-z]{2,20})\s+ko\s+(?:whatsapp\s+)?(?:message|msg)\s+(?:bhejo|bhej do|kar do|karo)\s+(?:ki\s+)?(.+)$", t, re.IGNORECASE)
    if wm:
        return Intent("tool", "send_whatsapp", {"contact": wm.group(1).strip(), "message": wm.group(2).strip()},
                      name="whatsapp")

    # ── YouTube play / browser search
    ym = re.search(r"^(?:play|chalao|bajao|laga|lagao)\s+(.+?)\s+(?:on|in|pe|par)\s+(?:youtube|yt)$", low) \
        or re.search(r"^(?:play)\s+(?:the\s+)?(?:song\s+)?(.+?)(?:\s+song)?$", low) \
        or re.search(r"^(.+?)\s+(?:song|gaana|gana)\s+(?:chalao|bajao|lagao|play karo|laga do|chala do)$", low)
    if ym and not re.search(r"^(music|some music|it|pause|video)$", ym.group(1).strip()) \
            and not re.search(r"\b(game|with me|chess|along|role|cards|a match)\b", ym.group(1)):
        return Intent("tool", "play_youtube", {"query": ym.group(1).strip()}, name="youtube_play")
    # "search the web: who won…", "search who won the world cup" → the LLM agent reads the results with
    # search_web and answers WITH a source. Only open a browser tab when the user names google/youtube
    # or asks for a plain (non-question) search.
    web_question = re.search(r"^(?:search|look up|check)\s+(?:the\s+)?(?:web|internet|online)\b|\bweb search\b|"
                             r"\b(?:internet|online|web)\s+(?:pe|par|se)\b|"
                             r"\b(?:give|with|show|cite|share|tell)(?:\s+me)?\s+(?:the\s+|a\s+|your\s+)?sources?\b|"
                             r"\bsources?\s+(?:do|batao|dena|bhi)\b|"
                             r"^(?:search|look up)\s+(?:for\s+)?(?:who|what|when|where|which|how|why|is|are|did|does|"
                             r"kaun|kya|kab|kahan|kitna|kitne)\b", low)
    if web_question and pipeline is not None and not re.search(r"\b(?:on|in|pe|par)\s+(?:youtube|yt|google)$", low):
        q = re.sub(r"^(?:search|look up|check|google)\s+(?:the\s+)?(?:web|internet|online)?\s*(?:for\s+)?[:,\-]?\s*",
                   "", t, flags=re.I)
        q = re.sub(r"\b(?:internet|online|web)\s+(?:pe|par|se)\s+(?:search\s*(?:karo|kar do|kr do|kar)?)?\s*", "", q,
                   flags=re.I)
        q = re.sub(r"^\s*web search\s*[:,\-]?\s*", "", q, flags=re.I)
        q = re.sub(r"[?.!,;]*\s*(?:and\s+)?(?:please\s+)?(?:give|with|show|cite|share|tell)(?:\s+me)?\s+(?:the\s+|a\s+|your\s+)?"
                   r"sources?\b.*$|\s*sources?\s+(?:do|batao|dena|bhi)\b.*$", "", q, flags=re.I).strip(" :,-?")
        if q:
            # Deterministic: really search first, then answer only from the results (the 7B model otherwise
            # answers from memory and invents a "Source:" — live-tested on this PC).
            return Intent("custom", fn=lambda p, q=q: p.web_answer(q), name="web_search")
    sm = re.search(r"^(?:search|find|look up|dhundo|search karo)\s+(?:for\s+)?(.+?)\s+(?:on|in|pe|par)\s+(youtube|yt|google)$", low) \
        or re.search(r"^(youtube|yt|google)\s+(?:pe|par|me|on)?\s*(.+?)\s*(?:search karo|search kar|dhundo)?$", low) \
        or (None if web_question else re.search(r"^(?:search|google)\s+(?:for\s+)?(.+)$", low))
    if sm and not re.search(FILE_WORDS, low):
        g = sm.groups()
        if len(g) == 2 and g[0] in ("youtube", "yt", "google"):
            site, q = g
        elif len(g) == 2:
            q, site = g
        else:
            q, site = g[0], "google"
        site = "youtube" if site in ("youtube", "yt") else "google"
        if q and q not in ("youtube", "google", "it"):
            return Intent("tool", "search_in_browser", {"query": q, "site": site}, name="browser_search")

    # ── Open previous search results ("open 2", "open the first one", "open it")
    om = re.match(r"^(?:open|khol|kholo)\s+(?:the\s+|number\s+|no\.?\s*|#)?(\d{1,2}|first|second|third|fourth|fifth|last|pehla|pehli|dusra|dusri|teesra|teesri)"
                  r"(?:st|nd|rd|th)?(?:\s+(?:one|file|wala|wali|result))?$", low)
    if om and last_files:
        k = om.group(1)
        idx = int(k) if k.isdigit() else NUM_WORDS[k]
        if idx == -1:
            idx = len(last_files)
        if 1 <= idx <= len(last_files):
            return Intent("tool", "open_file", {"filepath": last_files[idx - 1]}, name="open_result")
    if re.fullmatch(r"(?:yes\s+)?(?:open it|open that|open this|khol do|kholo|open kar do|use kholo|isse kholo)", low) and last_files:
        return Intent("tool", "open_file", {"filepath": last_files[0]}, name="open_result")

    # ── Summarise / read / describe files
    sm2 = re.search(r"\b(?:summari[sz]e|summary of|give me (?:a |the )?summary of|tl;?dr)\s+(?:the\s+|my\s+|this\s+)?(.+?)(?:\s+file)?$", low) \
        or re.search(r"^(.+?)\s+(?:ka|ki)\s+summary\s*(?:do|batao|de do|bana do)?$", low)
    if sm2:
        target = sm2.group(1).strip()
        if target in ("it", "this", "that", "this file", "that file", "ise", "isko") and last_files:
            target = last_files[0]
        return Intent("tool", "summarize_file", {"filepath": target}, name="summarize")
    dm = re.search(r"\b(?:describe|what'?s in|what is in|look at|analy[sz]e)\s+(?:this\s+|the\s+|my\s+)?(?:photo|image|picture|pic)\s+(.+)$", low)
    if dm:
        return Intent("tool", "describe_image", {"filepath": dm.group(1).strip()}, name="describe_image")
    rdm = re.search(r"^(?:read|padho|show me)\s+(?:the\s+|my\s+)?(.+?\.(?:txt|md|py|csv|json|log|pdf|docx|pptx|js|html))$", low)
    if rdm:
        return Intent("tool", "read_file", {"filepath": rdm.group(1)}, name="read_file")

    # ── Find files
    fm = re.search(r"^(?:find|search for|locate|where is|where'?s|dhundo|dhoondo)\s+(?:my\s+|the\s+|a\s+)?(.+?)"
                   r"(?:\s+(?:file|folder|on my pc|on my computer|in my pc))?$", low) \
        or re.search(r"^(?:mera\s+|meri\s+)?(.+?)\s+(?:file|folder)?\s*(?:kahan hai|kaha hai|dhundo|dhoondo|find karo)$", low)
    if fm and (re.search(FILE_WORDS, low) or low.startswith(("find", "locate", "where is", "dhundo"))):
        q = re.sub(r"\b(file|folder)\b", "", fm.group(1)).strip()
        if q and not re.search(r"\b(on youtube|on google|meaning|answer|job|way|reason)\b", q):
            return Intent("tool", "find_file", {"filename": q}, name="find_file")

    # ── Save file quickly: save a file called notes.txt with "hello"
    svm = re.search(r"(?:save|create|write|make)\s+(?:a\s+)?file\s+(?:on\s+(?:my\s+)?desktop\s+)?(?:called|named)?\s*"
                    r"['\"]?([^'\" ]+\.[a-z0-9]+)['\"]?\s*(?:with|containing|having)?\s*(?:content|text)?\s*['\"](.*)['\"]$",
                    raw, re.IGNORECASE | re.DOTALL)
    if svm:
        return Intent("tool", "save_file", {"filepath": svm.group(1), "content": svm.group(2)}, name="save_file")

    # ── Compound: "open notepad and type/write …"
    cm2 = re.match(r"^(?:open|launch|start|khol|kholo)\s+(notepad|word|wordpad|vs ?code|code)\s+(?:and|aur|then)\s+"
                   r"(type|write|likho|likh)\s+(.+)$", t, re.IGNORECASE)
    if cm2 and pipeline is not None:
        app, verb, content = cm2.group(1), cm2.group(2).lower(), cm2.group(3)
        return Intent("custom", fn=lambda p: p.open_and_write(app, verb, content), name="open_and_write")

    # ── Terminal commands ("run ipconfig", "run git status in terminal", "execute command dir")
    rc = re.match(r"^(?:run|execute)\s+(?:the\s+)?(?:command\s+)?['\"`]?(.+?)['\"`]?\s+(?:in|on|using)\s+(?:the\s+)?"
                  r"(?:terminal|cmd|command prompt|powershell)$", t, re.IGNORECASE) \
        or re.match(r"^(?:run|execute)\s+(?:the\s+)?command\s+['\"`]?(.+?)['\"`]?$", t, re.IGNORECASE)
    if not rc:
        from security.policy import READONLY_COMMANDS
        rc2 = re.match(r"^(?:run|execute)\s+(.+)$", t, re.IGNORECASE)
        if rc2 and any(rc2.group(1).lower() == c or rc2.group(1).lower().startswith(c + " ") for c in READONLY_COMMANDS):
            rc = rc2
    if rc:
        return Intent("tool", "run_command", {"command": rc.group(1).strip()}, name="terminal")

    # ── Type into focused window
    tm = re.match(r"^type\s+['\"]?(.+?)['\"]?$", t, re.IGNORECASE)
    if tm:
        return Intent("tool", "type_text", {"text": tm.group(1)}, name="type")

    # ── Switch window
    swm = re.match(r"^(?:switch to|go to|focus)\s+(.+?)(?:\s+window)?$", low)
    if swm:
        return Intent("tool", "focus_app", {"app_name": swm.group(1)}, name="focus")

    # ── Close app  ("close chrome", "force close notepad", "forcefully quit spotify", "notepad band karo")
    cw = words[1:] if len(words) > 1 and words[0] in ("force", "forcefully", "forced") else words
    cl = " ".join(cw)
    if cw and (_fuzzy_verb(cw[0], CLOSE_VERBS) or re.search(r"\b(band karo|band kar do|band kr do|close karo|close kar do)$", low)):
        name = re.sub(r"^(?:\w+)\s+", "", cl) if _fuzzy_verb(cw[0], CLOSE_VERBS) else \
            re.sub(r"\s*(band karo|band kar do|band kr do|close karo|close kar do)$", "", cl)
        force = cw[0] == "kill" or bool(re.search(r"\bforce", low))
        name = re.sub(r"\b(?:force|forcefully|forced)\b\s*", "", name).strip()
        name = re.sub(r"^(?:the|my)\s+|\s+(?:app|application|window)$", "", name).strip()
        if name and len(name.split()) <= 3 and " and " not in name:
            return Intent("tool", "close_app", {"app_name": name, "force": force}, name="close_app")

    # ── Open app / website  ("open chrome", "opn chorme", "spotify kholo")
    target = None
    strict = False                               # "run"/"start" only open KNOWN apps
    if re.search(r"\b(terminal|cmd|command|powershell|script|code in|python)\b", low) and \
            not re.match(r"^(open|launch|khol|kholo)\s+(cmd|command prompt|powershell|terminal|vs ?code)$", low):
        return None                              # "run X in terminal" → LLM uses run_command
    if words and _fuzzy_verb(words[0], OPEN_VERBS) and len(words) >= 2:
        target = " ".join(words[1:])
        strict = words[0] in ("run", "start", "chalu", "chala", "chalao")
    else:
        om2 = re.match(r"^(.+?)\s+(?:kholo|khol do|open karo|open kar do|open kr do|chalu karo|chalao|chala do)$", low)
        if om2:
            target = om2.group(1)
    if target:
        target = re.sub(r"^(?:the|my|a|an)\s+|\s+(?:app|application)$", "", target).strip()
        if " and " in target or " aur " in target or " then " in target:
            return None                          # multi-step → let the LLM plan it
        from tools.apps import resolve_alias, WEBSITES
        alias = resolve_alias(target)
        folder_alias = target in ("downloads", "desktop", "documents", "pictures", "videos", "music")
        if folder_alias:
            return Intent("tool", "open_file", {"filepath": target}, name="open_folder")
        if alias or target in WEBSITES or re.match(r"^[\w-]+\.(com|in|org|net|io|dev|ai)\b", target):
            return Intent("tool", "open_app", {"app_name": alias or target}, name="open_app")
        if not strict and len(target.split()) <= 3 and not re.search(r"\b(business|company|project|new|chat|conversation|discussion|"
                                                        r"story|game|career|journey|day|work|fresh)\b", target):
            return Intent("tool", "open_app", {"app_name": target}, name="open_app")

    return None
