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
_HEY = re.compile(r"^(?:hey|hey there|oye|oi)[\s,!.]+(?=\S+\s+\S+)", re.IGNORECASE)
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


# Frequent typos / speech-to-text spellings → the word the patterns expect.
TYPOS = {"alarem": "alarm", "alaram": "alarm", "alrm": "alarm", "allarm": "alarm", "alram": "alarm",
         "whatsap": "whatsapp", "watsapp": "whatsapp", "whatsaap": "whatsapp", "watsap": "whatsapp",
         "whatapp": "whatsapp", "wattsapp": "whatsapp", "youtub": "youtube", "utube": "youtube",
         "notpad": "notepad", "notepade": "notepad", "crome": "chrome", "chorme": "chrome", "brve": "brave",
         "remaind": "remind", "remid": "remind", "fodler": "folder", "foldr": "folder", "desktp": "desktop",
         "dekstop": "desktop", "screan": "screen", "scren": "screen", "notifiction": "notification",
         "notifcations": "notifications", "msg": "message", "massage": "message", "mesage": "message",
         "messege": "message", "batery": "battery", "battry": "battery", "volum": "volume", "opn": "open",
         "oepn": "open", "plz": "please", "sreen": "screen", "scrren": "screen", "scrreen": "screen",
         "screem": "screen", "scree": "screen", "srceen": "screen", "screenn": "screen"}


def _fix_typos(t: str) -> str:
    # "screeen", "openn", "notepaddd" → collapse a letter typed 3+ times to 2 first (live 7 Dec: "what's on my
    # screeen" missed the screen command and the LLM wrote Python code instead).
    t = re.sub(r"([a-vx-zA-VX-Z])\1{2,}", r"\1\1", t)            # not "w", so "www.google.com" stays

    def fix(w):
        m = re.match(r"^(\W*)(.*?)([^\w']*)$", w)                   # keep "scren?" → "screen?"
        return m.group(1) + TYPOS.get(m.group(2).lower(), m.group(2)) + m.group(3) if m else w
    return " ".join(fix(w) for w in t.split(" "))


CORRECTION_RE = re.compile(r"^(?:(?:sorry|no|nahi|arre|oops|wait)\b[\s,.!-]*)?i\s+(?:said|meant|mean)\b[\s,:-]*",
                           re.IGNORECASE)


_NUMS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
         "eleven": 11, "twelve": 12, "fifteen": 15, "twenty": 20, "twenty five": 25, "thirty": 30, "forty": 40,
         "forty five": 45, "fifty": 50, "sixty": 60, "ek": 1, "do": 2, "teen": 3, "char": 4, "chaar": 4, "paanch": 5,
         "panch": 5, "das": 10, "pandrah": 15, "bees": 20, "tees": 30}
_UNIT = r"(seconds?|secs?|minutes?|mins?|hours?|hrs?|ghante|ghanta|minat)"


def _spoken_fixes(t: str) -> str:
    """What Whisper writes for things people say (live 7 Dec, Akashvani mode):
    'akasha underscore test underscore slides dot pptx' → 'akasha_test_slides.pptx',
    'Let the timer for one minute' (Set → Let) → 'set the timer for 1 minute', 'half an hour' → '30 minutes'."""
    t = re.sub(r"\s+underscore\s+", "_", t, flags=re.IGNORECASE)
    t = re.sub(r"(\w)\s+(?:dot|point)\s+(pdf|docx?|pptx?|xlsx?|csv|txt|py|png|jpe?g|mp3|mp4|md|json|html)\b", r"\1.\2", t,
               flags=re.IGNORECASE)
    t = re.sub(r"^(?:let|said|sit|sat|set up)\s+(?=(?:a|the|an)\s+(?:timer|alarm|reminder)\b)", "set ", t, flags=re.IGNORECASE)
    t = re.sub(r"\bhalf an? hour\b", "30 minutes", t, flags=re.IGNORECASE)
    t = re.sub(r"\b(?:an|a)\s+(hour|minute)\b", r"1 \1", t, flags=re.IGNORECASE)
    t = re.sub(r"\b(" + "|".join(sorted(_NUMS, key=len, reverse=True)) + r")\s+" + _UNIT + r"\b",
               lambda m: f"{_NUMS[m.group(1).lower()]} {m.group(2)}", t, flags=re.IGNORECASE)
    return t


def normalize(text: str) -> str:
    t = _spoken_fixes(_fix_typos(_transliterate((text or "").strip())))
    # Live 7 Dec (voice): "Sorry, I said search BBS in YouTube." went to the LLM and failed. A correction is just
    # the command again. (Only "sorry, I said/meant …" — a bare "sorry, I was rude" is an apology, kept as is.)
    t = CORRECTION_RE.sub("", t)
    t = _LEAD.sub("", t)
    t = _HEY.sub("", t)                                   # "hey in notepad write …" (live 8 Dec)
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


# ── WhatsApp parsing ─────────────────────────────────────────────────────────
_NO_MSG = {"", "a", "a message", "message", "msg", "a msg", "text", "a text", "whatsapp", "a whatsapp",
           "whatsapp message", "a whatsapp message", "something"}


def _clean_contact(c: str) -> str:
    c = re.sub(r"^(?:to|my|ko)\s+", "", c.strip(), flags=re.IGNORECASE)
    c = re.sub(r"\s+(?:on|via|in|pe|par)\s+whatsapp$", "", c, flags=re.IGNORECASE)
    return c.strip(" .,:;-")


def _clean_msg(m: str) -> str:
    m = m.strip().strip('"').strip("'").strip()
    m = re.sub(r"^(?:a|an)\s+", "", m, flags=re.IGNORECASE)
    m = re.sub(r"\s+(?:message|msg|text)$", "", m, flags=re.IGNORECASE)
    return "" if m.lower() in _NO_MSG else m


def _whatsapp(t: str):
    """Returns (contact, message) — message may be '' (then AKASHA asks for it) — or None."""
    s = t.strip()
    if not re.search(r"\b(whatsapp|message|msg|text|bhejo|bhej)\b", s, re.IGNORECASE):
        return None
    pats = [
        # send a hi message on whatsapp to vedant purohit
        (r"^(?:send|bhejo|bhej)\s+(.+?)\s+(?:on|via|through|in|using)\s+whatsapp\s+to\s+(.+)$", "mc"),
        # send hi to vedant on whatsapp  /  send a message to vedant on whatsapp saying hi
        (r"^(?:send|bhejo)\s+(?:a\s+)?(?:whatsapp\s+)?(?:message|msg|text)\s+to\s+(.+?)\s+(?:on\s+whatsapp\s+)?"
         r"(?:saying|that says|that|ki|:|-)\s*(.+)$", "cm"),
        (r"^(?:send|bhejo)\s+(.+?)\s+to\s+(.+?)\s+(?:on|via|in|pe|par)\s+whatsapp$", "mc"),
        # whatsapp vedant: hi / message vedant saying hi
        (r"^(?:whatsapp|message|msg|text)\s+(?!to\b)(.+?)(?:\s+on\s+whatsapp)?(?:\s+(?:saying|that says|that)|\s*[:\-])\s*(.+)$", "cm"),
        # vedant ko whatsapp pe hi bhejo / vedant ko message bhejo ki hi
        (r"^(.+?)\s+ko\s+(?:whatsapp\s+(?:pe|par)\s+)?(?:message|msg)\s+(?:bhejo|bhej do|kar do|karo)\s+(?:ki\s+)?(.+)$", "cm"),
        (r"^(.+?)\s+ko\s+(?:whatsapp\s+(?:pe|par)\s+)?(.+?)\s+(?:bhejo|bhej do|send karo|send kar do|likh ke bhejo)$", "cm"),
        # no message yet: send a whatsapp (message) to vedant
        (r"^(?:send\s+)?(?:a\s+)?(?:whatsapp|message|msg|text)(?:\s+message)?\s+to\s+(.+?)(?:\s+(?:on|via)\s+whatsapp)?()$", "cm"),
        (r"^(?:send\s+)?(?:a\s+)?(?:message|msg|text)\s+(?:on|via)\s+whatsapp\s+to\s+(.+?)()$", "cm"),
    ]
    for rx, order in pats:
        m = re.match(rx, s, re.IGNORECASE)
        if not m:
            continue
        a, b = m.group(1), m.group(2)
        contact, msg = (b, a) if order == "mc" else (a, b)
        contact, msg = _clean_contact(contact), _clean_msg(msg)
        if not contact or len(contact) > 40 or contact.lower() in ("whatsapp", "him", "her", "them"):
            continue
        return contact, msg
    return None


# ── Images ───────────────────────────────────────────────────────────────────
IMG_NOUN = (r"(?:image|images|picture|pictures|pic|pics|photo|photos|photograph|drawing|painting|portrait|sketch|"
            r"wallpaper|logo|illustration|artwork|art|poster|cartoon|avatar|tasveer)")
_NOUN_KEEP = {"drawing", "painting", "portrait", "sketch", "wallpaper", "logo", "illustration", "artwork", "poster",
              "cartoon", "avatar", "photo", "photograph"}
_IMG_PATH = re.compile(r'([a-zA-Z]:\\[^"<>|?*\n]+?\.(?:png|jpe?g|webp|bmp|gif))', re.IGNORECASE)
_THIS_IMG = r"(?:this|the|my|that|last|above|same)\s+(?:photo|image|picture|pic|one)"


def _recent_image(pipeline) -> bool:
    """An image was shared/made in the last couple of turns, so 'it' / 'this' means that image."""
    if not getattr(pipeline, "last_image", ""):
        return False
    turn = getattr(pipeline, "last_image_turn", -99)
    return len(getattr(pipeline, "conversation_history", []) or []) - turn <= 2


def _image_intent(raw: str, low: str, pipeline) -> Optional[Intent]:
    path_m = _IMG_PATH.search(raw)
    path = path_m.group(1) if path_m and os.path.exists(path_m.group(1)) else ""
    low_np = low if not path_m else low.replace(path_m.group(1).lower(), " the image ").strip()

    # Honest capability questions ("what else can qwen2.5vl do", "can you generate images?") — checked on the raw
    # text, because normalize() strips the leading "can you".
    rl = raw.lower()
    if (re.search(r"\b(?:vision model|qwen\s*2?\.?5?\s*-?\s*vl\w*|qwen\S*vl\S*|image model)\b", rl)
            and re.search(r"\b(?:do|can|capabilit\w*|features?|functions?|abilit\w*|use|support)\b", rl)) \
            or re.search(r"\b(?:can|could|do) (?:you|u|akasha)\s+(?:also\s+|even\s+)?(?:generate|create|make|draw|paint|"
                         r"edit|restyle)\s+(?:an?\s+|any\s+)?" + IMG_NOUN + r"(?:\s+(?:too|also|as well|now|"
                         r"for me|offline|locally))?\s*[?.!]*$", rl) \
            or re.search(r"\bwhat (?:else )?can you do with (?:images?|photos?|pictures?)\b", rl):
        return Intent("custom", fn=_capabilities, name="image_capabilities")

    # Bare requests: "image generation", "generate an image", "style transfer", "object detection"
    if re.fullmatch(r"(?:ai\s+)?(?:image generation|generate (?:an? )?(?:image|picture)|create (?:an? )?(?:image|picture)|"
                    r"make (?:an? )?(?:image|picture)|draw something|text to image|image banao|photo banao|"
                    r"(?:ek\s+)?(?:image|photo|tasveer) bana(?:o| do))", low):
        return Intent("custom", fn=lambda p: _ask_or_explain(p, "generate_image", {}, "prompt",
                      "What should I draw? Describe it — e.g. 'a portrait of a dog in watercolour' or 'a futuristic "
                      "city at night'."), name="generate_ask")
    if re.fullmatch(r"(?:image\s+)?(?:style transfer|restyle|image editing|edit (?:the |this |my )?(?:image|photo))", low):
        if not getattr(pipeline, "last_image", ""):
            return Intent("reply", text="Which picture? Drop or paste an image into the chat (📎) — then tell me the "
                                        "style, e.g. 'make it look like a pencil sketch'.", name="edit_ask")
        return Intent("custom", fn=lambda p: _ask_or_explain(p, "edit_image", {"filepath": p.last_image},
                      "instruction", "Which style? e.g. 'watercolour painting', 'anime style', 'pencil sketch', "
                      "'oil painting like Van Gogh'."), name="edit_ask")
    if re.fullmatch(r"(?:object detection|detect objects|find objects|count objects)", low):
        return Intent("tool", "detect_objects", {"filepath": path}, name="detect_objects")

    # Restyle / edit an image (checked BEFORE generate, so "make it look like a painting" isn't a new picture):
    # "make it look like a watercolour painting", "turn this photo into a cartoon", "convert the image to anime
    # style", "make it a pencil sketch", "apply van gogh style to this photo"
    names_image = bool(path) or re.search(r"\b(?:photo|image|picture|pic)\b", low_np)
    if names_image or _recent_image(pipeline):
        em = re.match(r"^(?:make|turn|convert|change|transform|restyle|redraw|edit|render)\s+(?:it|this|that|the|my|last)?\s*"
                      r"(?:photo|image|picture|pic|one)?\s*(?:look\s+)?(?:like|into|to|in(?:to)?\s+the\s+style\s+of|"
                      r"in(?:to)?|as)\s+(.+)$", low_np) \
            or re.match(r"^(?:make|turn)\s+(?:it|this|that)\s*(?:photo|image|picture|pic)?\s+(?:an?\s+)(.+)$", low_np) \
            or re.match(r"^(?:make|turn)\s+(?:it|this|that|the|my)\s*(?:photo|image|picture|pic)?\s+((?:look\s+)?"
                        r"(?:more\s+)?(?:night(?:\s*time)?|dark(?:er)?|black and white|vintage|retro|sunset|winter[a-z]*|"
                        r"snowy|rainy|autumn[a-z]*|spooky|futuristic|cyberpunk|colou?rful)\b.*)$", low_np)
        am = re.match(r"^apply\s+(?:a\s+|an\s+|the\s+)?(.+?)\s+(style|filter|effect|look)\s+(?:to|on)\s+"
                      r"(?:it|this|that|the|my)\s*(?:photo|image|picture|pic)?$", low_np)
        instruction = em.group(1).strip() if em else (f"{am.group(1)} {am.group(2)}" if am else "")
        if instruction and not re.search(r"\b(?:pdf|word|docx|text|file|folder|shorter|longer|formal|professional)\b",
                                         instruction):
            return Intent("tool", "edit_image", {"filepath": path, "instruction": instruction}, name="edit_image")

    # Generate: "generate an image of a dog", "create a portrait of a dog", "draw a cat", "make a dog picture",
    # "ek kutte ki photo banao". Never for "make it/this/that …" (that's about something that already exists).
    not_pron = r"(?!(?:it|this|that|them|these|those)\b)"
    gm = re.match(r"^(?:generate|create|make|draw|paint|design|render|produce|sketch|bana(?:o)?)\s+(?:me\s+|us\s+)?"
                  r"(?:a\s+|an\s+|one\s+|some\s+|ek\s+)?(?:new\s+|cool\s+|nice\s+|beautiful\s+)?(?:ai\s+)?(" + IMG_NOUN +
                  r")\s+(?:of|showing|with|about|for|depicting|that shows|where)\s+(.+)$", low)
    if gm:
        noun, subject = gm.group(1), gm.group(2).strip()
        noun = noun.rstrip("s") if noun.endswith("s") and noun[:-1] in _NOUN_KEEP else noun
        prompt = f"{noun} of {subject}" if noun in _NOUN_KEEP else subject
        return Intent("tool", "generate_image", {"prompt": prompt}, name="generate_image")
    gm = re.match(r"^(?:generate|create|make|draw|paint|design)\s+(?:me\s+)?" + not_pron + r"(?:a\s+|an\s+|ek\s+)?(.+?)\s+("
                  + IMG_NOUN + r")$", low)
    if gm and not re.search(r"\b(?:folder|file|copy|backup|list|note|presentation|document|my|your|profile)\b",
                            gm.group(1)):
        noun = gm.group(2)
        prompt = f"{gm.group(1)} {noun}" if noun in _NOUN_KEEP else gm.group(1)
        return Intent("tool", "generate_image", {"prompt": prompt}, name="generate_image")
    gm = re.match(r"^(?:draw|paint|sketch)\s+(?:me\s+|us\s+)?" + not_pron + r"(?:a\s+|an\s+|the\s+|some\s+)?(.{3,})$", low)
    if gm and not re.search(r"\b(?:on|in)\s+(?:my\s+|the\s+)?(?:screen|notepad|paint|excel|word|whiteboard)\b|"
                            r"\b(?:curtains?|conclusions?|attention|money|water|line\s+under)\b", low):
        return Intent("tool", "generate_image", {"prompt": gm.group(1).strip()}, name="generate_image")
    gm = re.match(r"^(?:ek\s+)?(.+?)\s+(?:ki|ka|ke|wali|wala)\s+(?:image|photo|picture|tasveer|drawing|painting|pic)\s+"
                  r"(?:banao|bana do|banado|bana ke do|generate karo|generate kar do|draw karo|bana dena)$", low)
    if gm:
        return Intent("tool", "generate_image", {"prompt": gm.group(1).strip()}, name="generate_image")
    # Mid-sentence asks (live-tested — the LLM faked these): "I need a nice wallpaper idea, can you actually make
    # me one with a lighthouse at night?" and "hey could you please make me a poster for our tech fest".
    if not re.search(_THIS_IMG, low):
        verb = r"\b(?:generate|create|make|draw|paint|design)\s+(?:me\s+|us\s+)?"
        tail = r"\s+(?:of|showing|with|about|for|depicting|where)\s+(.{3,}?)[\s?.!]*$"
        om = re.search(verb + r"one" + tail, low)
        nm = re.search(r"\b(" + IMG_NOUN + r")\b", low[:om.start()]) if om else None
        bm = re.search(r"\b(?:can|could|would|will|please|pls|plz)\b.{0,30}?" + verb +
                       r"(?:a\s+|an\s+)(?:new\s+|cool\s+|nice\s+|beautiful\s+|little\s+)?(?:ai\s+)?(" + IMG_NOUN + r")"
                       + tail, low)
        noun, subject = (nm.group(1), om.group(1)) if (om and nm) else ((bm.group(1), bm.group(2)) if bm else ("", ""))
        if noun and subject:
            noun = noun.rstrip("s") if noun.endswith("s") and noun[:-1] in _NOUN_KEEP else noun
            subject = subject.strip()
            return Intent("tool", "generate_image",
                          {"prompt": f"{noun} of {subject}" if noun in _NOUN_KEEP else subject}, name="generate_image")

    # Find / count objects: "find the objects in this photo", "detect cars in the image", "how many people are
    # in this picture", "count the dogs in C:\…\x.jpg"
    if names_image or _recent_image(pipeline):
        dm = re.search(r"\b(?:detect|find|count|locate|spot|mark|highlight|identify|box)\s+(?:all\s+)?(?:the\s+)?"
                       r"(?:objects?|things|items|(.+?))\s+(?:in|on|inside)\s+(?:it|" + _THIS_IMG + r")\b", low_np) \
            or re.search(r"\bhow many\s+(.+?)\s+(?:are\s+)?(?:there\s+)?(?:in|on)\s+(?:it|" + _THIS_IMG + r")\b", low_np) \
            or re.search(r"\bwhat (?:objects|things|items) are (?:there )?(?:in|on) (?:it|" + _THIS_IMG + r")\b()", low_np)
        if dm:
            what = (dm.group(1) or "").strip()
            return Intent("tool", "detect_objects", {"filepath": path, "objects": what}, name="detect_objects")

        # Describe / caption: "describe this image", "what's in this photo", "caption it"
        if re.fullmatch(r"(?:describe|explain|analy[sz]e|look at)\s+(?:it|" + _THIS_IMG + r")|what'?s in (?:it|" + _THIS_IMG +
                        r")|what is in (?:it|" + _THIS_IMG + r")|what do you see(?: in (?:it|" + _THIS_IMG + r"))?", low_np):
            return Intent("tool", "describe_image", {"filepath": path}, name="describe_image")
        if re.fullmatch(r"(?:write |give me |make )?(?:a |an )?caption(?: (?:for|to))?(?: it| " + _THIS_IMG + r")?|"
                        r"caption (?:it|" + _THIS_IMG + r")", low_np):
            return Intent("tool", "describe_image", {"filepath": path, "question":
                          "Write one catchy, accurate caption for this image (max 20 words). Output only the caption."},
                          name="caption_image")
        # Any other question about the picture: "is there a coffee mug in this photo?", "what colour is the car in
        # it?", "do you see a dog in the picture". Live 7 Dec: this went to the text-only chat model, which answered
        # "There is no coffee mug" without looking (right by luck, from the earlier description).
        if re.match(QUESTION_START, low_np) and re.search(r"\b(?:in|on|of|from)\s+(?:it|" + _THIS_IMG + r")\b"
                                                          r"|\b" + _THIS_IMG + r"\b", low_np) \
                and not re.search(r"\b(?:make|turn|convert|change|edit|draw|generate|create|save|delete|open|send)\b", low_np):
            return Intent("tool", "describe_image", {"filepath": path, "question": raw.strip()}, name="ask_image")
    return None


def _capabilities(p) -> str:
    from tools.images import capabilities_text
    return capabilities_text(getattr(p, "last_lang", "") == "hindi")


def _ask_or_explain(p, tool_name: str, args: dict, slot: str, question: str) -> str:
    from tools.images import image_model_ready, capabilities_text
    if not image_model_ready():
        return capabilities_text(getattr(p, "last_lang", "") == "hindi")
    return p.ask_slot(tool_name, args, slot, question)


# ── Main matcher ─────────────────────────────────────────────────────────────
FILE_WORDS =r"(?:file|folder|pdf|ppt|pptx|doc|docx|document|presentation|resume|notes|photo|image|picture|video|excel|sheet)"
NUM_WORDS = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5, "pehla": 1, "pehli": 1, "dusra": 2,
             "dusri": 2, "teesra": 3, "teesri": 3, "last": -1}


DOC_EXT = r"txt|md|csv|tsv|json|log|pdf|docx|pptx|py"
# "… according to akasha test notes", "… in my resume", "… from AKASHA_Test_Budget.csv"
FILE_REF = (r"(?P<f>[\w\-. ]+?\.(?:" + DOC_EXT + r")|(?:[\w\-']+\s+){0,4}?(?:notes|resume|résumé|cv|pdf|document|doc|"
            r"slides|ppt|presentation|sheet|spreadsheet|csv|report|budget|syllabus|assignment)(?:\s+file)?)")
QUESTION_START = (r"(?:what|what's|whats|when|where|who|whom|whose|which|why|how|is|are|was|were|does|do|did|can|"
                  r"list|tell me|give me|name|kya|kab|kaun|kitna|kitne|kitni)\b")


RECENT_KIND = (r"(txt|text|notepad|note|notes|word|docx?|pdf|csv|excel|sheet|ppt|pptx|slides|presentation|code|"
               r"python|script|image|picture|photo|pic|wallpaper|screenshot|drawing|file|document)")
_IMG_EXT = (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif")
_KIND_EXT = {"txt": (".txt",), "notepad": (".txt",), "text": (".txt", ".md", ".log"), "note": (".txt", ".md"),
             "notes": (".txt", ".md", ".docx"), "word": (".docx", ".doc"), "doc": (".docx", ".doc"),
             "docx": (".docx",), "pdf": (".pdf",), "csv": (".csv",), "excel": (".xlsx", ".xls", ".csv"),
             "sheet": (".xlsx", ".xls", ".csv"), "ppt": (".pptx", ".ppt"), "pptx": (".pptx",),
             "slides": (".pptx", ".ppt"), "presentation": (".pptx", ".ppt"),
             "code": (".py", ".js", ".html", ".css", ".java", ".c", ".cpp", ".ts"), "python": (".py",),
             "script": (".py", ".js", ".ps1", ".bat"), "document": (".txt", ".md", ".pdf", ".docx", ".doc", ".pptx",
                                                                    ".csv", ".xlsx")}
for _k in ("image", "picture", "photo", "pic", "wallpaper", "screenshot", "drawing"):
    _KIND_EXT[_k] = _IMG_EXT


def recent_of_kind(pipeline, kind: str) -> str:
    """The newest existing file of this kind that AKASHA made, saved or opened in this chat ('' if none)."""
    exts = _KIND_EXT.get((kind or "").lower())             # None → any file ("open the file")
    for p in getattr(pipeline, "recent_files", []) or []:
        if not p or not os.path.exists(p) or os.path.isdir(p):
            continue
        if exts is None or os.path.splitext(p)[1].lower() in exts:
            return p
    return ""


def match(message: str, pipeline=None) -> Optional[Intent]:
    raw = (message or "").strip()
    t = normalize(raw)
    low = t.lower()
    if not low:
        return None
    last_files = getattr(pipeline, "last_files", []) or []

    # ── "… in brave" / "… on chrome" → remember the browser, match the rest
    from tools.apps import BROWSER_RX, WEBSITES
    browser = ""
    bsfx = re.search(r"\s+(?:in|on|using|with|via)\s+" + BROWSER_RX + r"(?:\s+browser)?$", low)
    if bsfx and len(low[:bsfx.start()].split()) >= 1:
        browser = bsfx.group(1).replace("google ", "").replace("microsoft ", "")
        low = low[:bsfx.start()].strip()
        t = t[:bsfx.start()].strip()
    bpre = re.match(BROWSER_RX + r"\s+(?:me|mein|pe|par)\s+(.+?)\s+(?:kholo|khol do|open karo|chalao|search karo)$", low)
    if bpre:
        browser = bpre.group(1).replace("google ", "").replace("microsoft ", "")
        low = "open " + bpre.group(2)
        t = low
    words = low.split()

    def _b(args: dict) -> dict:
        if browser:
            args["browser"] = browser
        return args

    # ── "again" / "phir se" → repeat the last action
    if re.fullmatch(r"(?:do it |try |do that |once )?again|one more time|phir se|fir se|dobara|"
                    r"(?:please )?repeat(?: that| it)?|once more|ek baar aur", low):
        return Intent("custom", fn=lambda p: p.repeat_last(), name="repeat")

    # ── Direct path ("C:\Users\me\Desktop\notes.txt" / "D:\movies")
    # Only when the message IS the path or says "open/show …" — "delete C:\x.txt" must not open it.
    pm = re.search(r'([a-zA-Z]:\\[^"<>|?*\n]+)', raw)
    if pm and os.path.exists(pm.group(1).rstrip(". ,")):
        before = re.sub(r"[^\w\s]", "", raw[:pm.start()]).strip().lower()
        if before in ("", "open", "open the", "open file", "open folder", "open this", "kholo", "khol", "khol do",
                      "show", "show me", "launch", "start"):
            return Intent("tool", "open_file", {"filepath": pm.group(1).rstrip(". ,")}, name="open_path")
    # "open AKASHA_Test_Slides.pptx" — a file name, not an app (it failed with "couldn't find an app or folder").
    # open_file finds it by name and still asks before running a program or script.
    ofm = re.match(r"^(?:open|khol|kholo|launch|show me|show)\s+(?:the\s+|my\s+|this\s+)?([\w\-. ]{1,80}?\.(?:pdf|docx?|"
                   r"pptx?|xlsx?|csv|txt|md|py|json|log|html|png|jpe?g|gif|bmp|webp|mp3|wav|mp4|mkv|zip))"
                   r"(?:\s+file)?(?:\s+(?:kholo|khol do))?$", low)
    if ofm:
        return Intent("tool", "open_file", {"filepath": ofm.group(1).strip()}, name="open_file")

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
        elif re.fullmatch(r"(?:image|photo|picture|pic|file|folder)s?", target.lower()):
            # "delete this image" = the picture just shared/made, never a search for anything named "image"
            img = getattr(pipeline, "last_image", "") if re.match(r"(?:image|photo|picture|pic)", target.lower()) else ""
            target = img or (last_files[0] if last_files else "")
        if target:
            from types import SimpleNamespace
            from tools.files import resolve_path
            path = resolve_path(target, SimpleNamespace(pipeline=pipeline))
            # Only take the fast path for something that really is a file/folder ("remove the battery saver"
            # is not) — the confirmation then shows the exact path that will be recycled.
            if path or re.search(r"\.\w{1,5}$", target):
                return Intent("tool", "delete_file", {"filepath": path or target}, name="delete_file")

    # ── Images: honest capabilities, generate, restyle, find objects, describe
    img = _image_intent(raw, low, pipeline)
    if img:
        return img

    # ── Time / date (live 7 Dec: "what time is it · aaj ki date kya hai" got only the time — both are answered now)
    asks_time = re.search(r"\b(what(?:'s| is)? (?:the )?time|time kya|kitne baje|time batao|current time|time now|samay|"
                          r"time and (?:the )?date)\b", low) or low in ("time", "time?")
    asks_date = re.search(r"\b(what(?:'s| is)? (?:the |today'?s )?(?:date|day)|aaj (?:ki )?(?:date|tarikh|tareekh)|"
                          r"aaj kya din|kaunsa din|today'?s date|(?:time|and) (?:the )?date)\b", low) or low in ("date", "day")
    if asks_time and asks_date:
        now = datetime.now()
        return Intent("reply", text=now.strftime("It's %I:%M %p, ").replace(" 0", " ") + now.strftime("%A, %d %B %Y."),
                      name="time_date")
    if asks_time:
        return Intent("reply", text=datetime.now().strftime("It's %I:%M %p.").replace(" 0", " "), name="time")
    if asks_date:
        return Intent("reply", text=datetime.now().strftime("Today is %A, %d %B %Y."), name="date")

    # ── Math
    m = _math(low)
    if m:
        return Intent("reply", text=m, name="math")

    # ── "remember that my favourite subject is IoT" (live 7 Dec: the LLM replied "Remembered: …" without calling
    # remember_fact, so nothing reached long-term memory). "remember to …" is a task, left to the reminder intents.
    rmf = re.match(r"^(?:please\s+)?(?:remember|note down|make a note|don'?t forget|do not forget|yaad rakh(?:na|o|iyo)?)"
                   r"(?:\s+(?:that|this|ki))?[\s:,]+(.{4,})$", t, re.IGNORECASE)
    if rmf and not re.match(r"(?:to|me|it|this|that|what|when|where|who|how|my name\??)\b", rmf.group(1).lower()) \
            and not re.search(r"\b(?:remind|alarm|timer|in \d+ (?:min|minute|hour)s?|at \d{1,2}(?::\d\d)?\s*(?:am|pm)?)\b",
                              rmf.group(1).lower()):
        fact = re.sub(r"\s+(?:yaad rakhna|yaad rakho)$", "", rmf.group(1).strip(), flags=re.I)
        return Intent("tool", "remember_fact", {"fact": fact[0].upper() + fact[1:]}, name="remember")

    # ── Windows Update (live 8 Dec: "check whether my windows update are ready to install or not" made the LLM run
    # Get-ChildItem on SoftwareDistribution and read out a folder hash). Read-only check; "install" opens Settings.
    if re.search(r"\bwindows\s*updates?\b|\b(?:check|scan|look)\s+(?:for\s+)?(?:new\s+|any\s+|pending\s+|the\s+|my\s+)?"
                 r"updates?\b|\bupdates?\s+(?:ready|pending|available|aaye?|aaya|hai kya)\b|\bupdate\s+(?:check|status)\b|"
                 r"\b(?:any|pending|new)\s+updates?\s+(?:for|on)\s+(?:my\s+|the\s+)?(?:pc|laptop|computer|windows)\b", low) \
            and not re.search(r"\b(?:youtube|news|whatsapp|instagram|app store|play store|cricket|match)\b", low):
        if re.match(r"^(?:open|go to|show|launch)\s+(?:the\s+|my\s+)?windows\s*update", low) \
                or re.match(r"^(?:install|download|apply|run|start)\s+(?:the\s+|my\s+|all\s+|pending\s+|new\s+)*"
                            r"(?:windows\s+)?updates?\b", low) \
                or re.search(r"windows\s*update\s+(?:kholo|khol do|open karo|open kar do)$", low):
            return Intent("tool", "check_windows_update", {"action": "open"}, name="windows_update")
        online = bool(re.search(r"\b(?:online|now|scan|fresh|abhi)\b", raw.lower()))
        return Intent("tool", "check_windows_update", {"action": "check", "online": online}, name="windows_update")

    # ── Jarvis-style status report ("what's the update on my system?", "status report", "system ka haal batao")
    SYS = r"(?:system|pc|laptop|computer|machine|device|setup)"
    if re.match(r"^(?:so\s+|ok(?:ay)?\s+|and\s+)?(?:what'?s|what is|whats|any)\s+(?:the\s+)?(?:latest\s+|new\s+)?updates?"
                r"(?:\s+(?:about|on|for|with|of)\s+(?:my\s+|the\s+|our\s+)?" + SYS + r")?$", low) \
            or re.search(r"\b(?:status|sitrep)\s+(?:update|report|check)\b|^(?:give me\s+|show me\s+)?(?:a\s+|the\s+|my\s+)?"
                         r"(?:quick\s+|daily\s+|morning\s+)?(?:briefing|status report|status update|sitrep)$", low) \
            or re.search(r"\b" + SYS + r"\s+(?:update|report|briefing|health check|ka update|ki report)\b", low) \
            or re.search(r"\bhow(?:'s| is)\s+(?:my\s+|the\s+)?" + SYS + r"\s+(?:doing|holding up|running)(?:\s+today)?$",
                         low) \
            or re.search(r"\b(?:kya|koi)\s+(?:naya\s+)?update\s+(?:hai|h)\b|\b" + SYS + r"\s+(?:ka|ki)\s+(?:haal|status|update|"
                         r"report|halat)\b", low):
        return Intent("tool", "status_report", {}, name="status_report")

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
        focus = ""
        if not re.search(r"\b(system stats|system status|pc stats|specs|hardware|sab kuch|everything|all)\b", low):
            for key, rx in (("battery", r"battery|charge|charging"), ("gpu", r"\bgpu|graphics|vram"),
                            ("ram", r"\bram\b|memory"), ("disk", r"storage|disk|space"),
                            ("temp", r"temp|temperature|garam|hot"), ("cpu", r"\bcpu|processor")):
                if re.search(rx, low):
                    focus = key
                    break
        return Intent("tool", "get_system_stats", {"focus": focus}, name="stats")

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
                 r"\bscreen (dekho|dekh|pe kya|par kya)\b|\b(error|bug)\b.*\b(on|in) (my |the )?screen\b|"
                 r"\b(which|what)\s+(window|app|application|program|tab)s?\s+((do i have|have i got|is|are)\b.*"
                 r"\b(open|active|in front|on (my |the )?screen)\b|am i (using|on|in)\b)|"
                 r"\bwhat am i (looking at|seeing|doing)( right now| now)?$|"
                 r"\btitle of (the |my )?(active|current|open) window\b", low):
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

    # ── Alarms / timers ("set alarm of 9:57pm today", "wake me up at 7", "alarm 9 baje", "5 minute ka timer")
    TIME_RX = r"(\d{1,2}(?:[:.]\d{2})?\s*(?:am|pm|a\.m\.?|p\.m\.?)?)"
    DUR_RX = r"(\d+(?:\.\d+)?)\s*(sec|secs|second|seconds|min|mins|minute|minutes|hour|hours|hr|hrs|ghante|ghanta)\b"
    if re.search(r"\b(alarm|timer|wake me)\b", low) and not re.search(r"\b(cancel|delete|remove|stop|band)\b", low):
        dur = re.search(r"(?:\b(?:in|after|for|of)\s+)?" + DUR_RX, low)
        if dur and (re.search(r"\btimer\b", low) or re.search(r"\b(in|after|baad)\b", low)):
            num, unit = float(dur.group(1)), dur.group(2)
            mins = num * (60 if unit.startswith(("h", "g")) else 1 / 60 if unit.startswith("s") else 1)
            kind = "timer" if "timer" in low else "alarm"
            return Intent("tool", "set_reminder", {"message": "Timer done" if kind == "timer" else "Alarm",
                                                   "minutes": mins, "kind": kind}, name=kind)
        clock = re.search(r"(\d{1,2}[:.]\d{2}\s*(?:am|pm|a\.m\.?|p\.m\.?)?|\d{1,2}\s*(?:am|pm|a\.m\.?|p\.m\.?)|"
                          r"\d{1,2}(?=\s*(?:baje|o'?clock))|(?<=at )\d{1,2}\b|(?<=for )\d{1,2}\b|(?<=of )\d{1,2}\b)", low)
        if clock and not re.search(r"\btimer\b", low):
            return Intent("tool", "set_reminder", {"message": "Alarm", "at_time": clock.group(1).strip(), "kind": "alarm"},
                          name="alarm")
    if re.search(r"\b(my|pending|all|list|show)\b.*\b(reminders|alarms)\b|^(reminders|alarms)$", low):
        return Intent("tool", "list_reminders", {}, name="reminders")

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
    rm = re.fullmatch(r"remind me (?:at|by)\s+" + TIME_RX + r"(?:\s+today)?", low)
    if rm:
        return Intent("tool", "set_reminder", {"message": "Reminder", "at_time": rm.group(1)}, name="reminder")
    rm = re.search(r"(\d+)\s*(minute|min|ghante|ghanta|hour)s?\s*(?:baad|me|mein)\s+(?:mujhe\s+)?(.+?)\s*(?:yaad dilana|yaad dila dena|remind karna)", low) \
        or re.search(r"(\d+)\s*(minute|min|ghante|ghanta|hour)s?\s*(?:baad|me|mein)\s+(?:mujhe\s+)?(?:yaad dilana|yaad dila dena|"
                     r"remind karna)\s+(?:ki\s+)?(.+)$", low)       # "5 minute baad yaad dilana paani peena"
    if rm:
        mins = float(rm.group(1)) * (60 if rm.group(2).startswith(("g", "h")) else 1)
        what = re.sub(r"\s+(?:hai|he)$", "", rm.group(3).strip())
        return Intent("tool", "set_reminder", {"message": what, "minutes": mins}, name="reminder")

    # ── Contacts / WhatsApp
    cm = re.search(r"\b(?:add|save)\s+contact\s+([a-z][a-z ]{0,30}?)\s+(?:as\s+|number\s+)?(\+?[\d\s\-]{10,16})$", low) \
        or re.search(r"\bsave\s+([a-z][a-z ]{0,30}?)'?s?\s+number\s+(?:as\s+)?(\+?[\d\s\-]{10,16})$", low)
    if cm:
        return Intent("tool", "add_contact", {"name": cm.group(1).strip(), "phone": cm.group(2)}, name="contact")
    wa = _whatsapp(t)
    if wa:
        contact, msg = wa
        if not msg:
            return Intent("custom", fn=lambda p: p.ask_slot(
                "send_whatsapp", {"contact": contact}, "message",
                f"What should I say to {contact.title()} on WhatsApp?"), name="whatsapp_ask")
        return Intent("tool", "send_whatsapp", {"contact": contact, "message": msg}, name="whatsapp")

    # ── Browser compounds: "open brave and search youtube", "open chrome and play kesariya"
    bc = re.match(r"^(?:open|launch|start|khol|kholo)\s+" + BROWSER_RX + r"(?:\s+browser)?\s+(?:and|aur|then|&)\s+(.+)$", low)
    if bc:
        browser = bc.group(1).replace("google ", "").replace("microsoft ", "")
        low = bc.group(2).strip()
        low = re.sub(r"^(?:go to|open|visit)\s+", "open ", low)
        t = low
        words = low.split()
        if re.fullmatch(r"(?:open\s+)?([\w.-]+)", low) and (re.sub(r"^open\s+", "", low) in WEBSITES):
            site = re.sub(r"^open\s+", "", low)
            return Intent("tool", "open_app", _b({"app_name": site}), name="open_site")
    bo = re.match(r"^(?:open|go to)\s+(youtube|google)\s+(?:and|then|aur)\s+(search|play|find|look up|watch)\s+(?:for\s+)?(.+)$", low)
    if bo:
        site, verb, q = bo.groups()
        if verb in ("play", "watch") and site == "youtube":
            return Intent("tool", "play_youtube", _b({"query": q}), name="youtube_play")
        return Intent("tool", "search_in_browser", _b({"query": q, "site": site}), name="browser_search")
    if re.fullmatch(r"(?:search|search on|open and search|search karo)\s+(youtube|google)|(youtube|google)\s+(?:pe\s+)?search(?: karo)?", low):
        site = re.search(r"youtube|google", low).group(0)
        args = _b({"site": site})
        return Intent("custom", fn=lambda p: p.open_site_and_ask(site, args.get("browser", "")), name="open_site_ask")

    # ── YouTube play / browser search
    ym = re.search(r"^(?:play|chalao|bajao|laga|lagao)\s+(.+?)\s+(?:on|in|pe|par)\s+(?:youtube|yt)$", low) \
        or re.search(r"^(?:play)\s+(?:the\s+)?(?:song\s+)?(.+?)(?:\s+song)?$", low) \
        or re.search(r"^(.+?)\s+(?:song|gaana|gana)\s+(?:chalao|bajao|lagao|play karo|laga do|chala do)$", low)
    if ym and not re.search(r"^(music|some music|it|pause|video)$", ym.group(1).strip()) \
            and not re.search(r"\b(game|with me|chess|along|role|cards|a match)\b", ym.group(1)):
        return Intent("tool", "play_youtube", _b({"query": ym.group(1).strip()}), name="youtube_play")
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
        or re.search(r"^(?:search|google|find|look up)\s+(?:for\s+)?(.+?)\s+(?:on|in)\s+(youtube|yt|google)$", low) \
        or (None if web_question else re.search(r"^(?:search|google)\s+(?:for\s+)?(.+)$", low))
    if sm and not re.search(FILE_WORDS, low) and not re.search(r"\b(web|internet|online)\b", low):
        g = sm.groups()
        if len(g) == 2 and g[0] in ("youtube", "yt", "google"):
            site, q = g
        elif len(g) == 2:
            q, site = g
        else:
            q, site = g[0], "google"
        site = "youtube" if site in ("youtube", "yt") else "google"
        if q and q not in ("youtube", "google", "it"):
            return Intent("tool", "search_in_browser", _b({"query": q, "site": site}), name="browser_search")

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
    # Live 8 Dec: "open that txt file" after a picture was made — the newest file of THAT kind, not just the newest.
    okm = re.fullmatch(r"(?:open|show|show me|khol|kholo)\s+(?:the\s+|that\s+|this\s+|my\s+)?(?:last\s+|new\s+|latest\s+|same\s+)?"
                       + RECENT_KIND + r"(?:\s+file)?(?:\s+(?:again|now|you (?:just )?(?:saved|made|created|wrote)))?", low)         or re.fullmatch(r"(?:wo|woh|vo|voh|us|that|the)?\s*" + RECENT_KIND + r"(?:\s+file)?\s+"
                        r"(?:kholo|khol do|khol|open karo|open kar do|dikhao)", low)
    if okm and pipeline is not None:
        path = recent_of_kind(pipeline, okm.group(1))
        if path:
            return Intent("tool", "open_file", {"filepath": path}, name="open_recent")

    # ── Questions about a document (live 7 Dec: "when is my MCAD exam according to akasha test notes?" went to the
    # LLM, which answered without opening the file). The file is read and the question answered from its text.
    ask = re.match(r"^(?P<q>.+?)[\s,]+(?:according to|as per|based on|from|in)\s+(?:the\s+|my\s+|this\s+)?" + FILE_REF + r"$", low)
    if ask and re.match(QUESTION_START, ask.group("q")):
        return Intent("tool", "summarize_file", {"filepath": ask.group("f").strip(), "focus": t},
                      name="ask_file")
    fx = re.search(r"(?<![\w\-.])([\w\-]+\.(?:" + DOC_EXT + r"))\b", low)
    rd_and = re.match(r"^(?:read|open|check|look at|go through|padho)\s+(?:the\s+|my\s+)?[\w\-]+\.\w+\s+and\s+"
                      r"((?:tell|find|give|list|show|say|count|calculate|what|which|who|when|how)\b.*)$", t, re.I)
    if fx and not re.match(r"^(?:where|wheres|find|locate|show me|open)\b", low) \
            and (re.match(QUESTION_START, low) or rd_and):
        return Intent("tool", "summarize_file", {"filepath": fx.group(1), "focus": rd_and.group(1) if rd_and else t},
                      name="ask_file")
    # Follow-up about the document just read: "what is his CGPA and where did he do his internship?" (live 7 Dec:
    # the chat model answered from its own truncated summary and gave the internship year as 2023 instead of 2026).
    last_doc = getattr(pipeline, "last_doc", "") or ""
    if last_doc and os.path.splitext(last_doc)[1].lower() not in (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif") \
            and len(getattr(pipeline, "conversation_history", []) or []) - getattr(pipeline, "last_doc_turn", -99) <= 3 \
            and re.match(QUESTION_START, low) \
            and re.search(r"\b(?:he|his|him|she|her|they|their|it|its|this|that|the (?:document|doc|file|pdf|"
                          r"resume|résumé|cv|notes|slides|presentation|csv|sheet|budget|report|candidate|author))\b", low) \
            and not re.search(r"\b(?:screen|photo|image|picture|weather|mausam|time|date|battery|you|your)\b", low):
        return Intent("tool", "summarize_file", {"filepath": last_doc, "focus": t}, name="ask_file")

    # ── Summarise / read / describe files
    sm2 = re.search(r"\b(?:summari[sz]e|summary of|give me (?:a |the )?summary of|tl;?dr)\s+(?:the\s+|my\s+|this\s+)?(.+?)(?:\s+file)?$", low) \
        or re.search(r"^(.+?)\s+(?:ka|ki)\s+summary\s*(?:do|batao|de do|bana do)?$", low)
    if sm2:
        target, focus = sm2.group(1).strip(), ""
        # "summarize akasha test notes focusing on IoT" took the whole phrase as the file name (live 7 Dec).
        fm2 = re.search(r"\s+(?:focusing on|focussing on|focus(?:ed)? on|with (?:a )?focus on|with emphasis on|"
                        r"especially on|about|regarding)\s+(?:the\s+)?(.+)$", target)
        if fm2 and not re.search(r"\.\w{2,4}$", fm2.group(1)):
            target, focus = target[:fm2.start()].strip(), fm2.group(1).strip()
            keep = re.search(re.escape(focus), t, re.IGNORECASE)          # keep the user's capitals ("IoT")
            focus = keep.group(0) if keep else focus
        target = re.sub(r"\s+file$", "", target)
        if target in ("it", "this", "that", "this file", "that file", "ise", "isko") and last_files:
            target = last_files[0]
        args = {"filepath": target, "focus": focus} if focus else {"filepath": target}
        return Intent("tool", "summarize_file", args, name="summarize")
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

    # ── "save it on desktop (as about_me.txt)" → saves what AKASHA last wrote/typed
    FOLDER_RX = r"(desktop|documents|downloads|pictures)"
    svi = re.match(r"^(?:now\s+|ab\s+|also\s+|and\s+)?(?:save|store)\s+(?:it|this|that|the (?:note|notes|text|poem|story|essay|file|code))"
                   r"(?:\s+(?:on|to|in|at|into)\s+(?:the\s+|my\s+)?" + FOLDER_RX + r")?(?:\s+(?:as|named|called)\s+['\"]?([\w\- .]+?)['\"]?)?$", low) \
        or re.match(r"^(?:isko|ise|ye|yeh|isse)\s+" + FOLDER_RX + r"\s+(?:pe|par|mein|me)\s+save\s+(?:karo|kar do|kr do)()$", low)
    if svi:
        folder, name = svi.group(1) or "desktop", (svi.group(2) or "").strip()
        return Intent("custom", fn=lambda p: p.save_last(folder, name), name="save_last")
    wit = re.match(r"^(?:now\s+)?(?:write|type|put|likho)\s+(it|this|that|the notes?|the poem|the story|the essay|the code)\s+(?:in|on|into)\s+(notepad|word|wordpad)"
                   r"(?:\s+(?:and|then|aur)\s+save\s+(?:it|this)?\s*(?:(?:on|to|in)\s+(?:the\s+|my\s+)?" + FOLDER_RX + r")?"
                   r"(?:\s+(?:as|named)\s+['\"]?([\w\- .]+?)['\"]?)?)?$", low)
    if wit:
        app, folder, name = wit.group(2), wit.group(3), (wit.group(4) or "").strip()
        saving = bool(re.search(r"\bsave\b", low))
        return Intent("custom", fn=lambda p: p.write_last_in(app, (folder or "desktop") if saving else None, name),
                      name="write_last")

    # ── Save file quickly: save a file called notes.txt with "hello"
    svm = re.search(r"(?:save|create|write|make)\s+(?:a\s+)?file\s+(?:on\s+(?:my\s+)?desktop\s+)?(?:called|named)?\s*"
                    r"['\"]?([^'\" ]+\.[a-z0-9]+)['\"]?\s*(?:with|containing|having)?\s*(?:content|text)?\s*['\"](.*)['\"]$",
                    raw, re.IGNORECASE | re.DOTALL)
    if svm:
        return Intent("tool", "save_file", {"filepath": svm.group(1), "content": svm.group(2)}, name="save_file")

    # ── Compound: "open notepad and type/write …"
    cm2 = re.match(r"^(?:open|launch|start|khol|kholo)\s+(notepad|word|wordpad|vs ?code|code)\s+(?:and|aur|then)\s+"
                   r"(type|write|likho|likh)\s+(.+?)"
                   r"(?:\s+(?:and|then|aur)\s+save\s+(?:it|this)?\s*(?:(?:on|to|in|into)\s+(?:the\s+|my\s+)?(desktop|documents|downloads|pictures)(?:\s+folder)?)?"
                   r"(?:\s+(?:as|named)\s+['\"]?([\w\- .]+?)['\"]?)?)?$", t, re.IGNORECASE) \
        or re.match(r"^(?:write|type|likho)\s+(?!it\b|this\b|that\b)(.+?)\s+(?:in|on|into)\s+(notepad|word|wordpad)"
                    r"(?:\s+(?:and|then|aur)\s+save\s+(?:it|this)?\s*(?:(?:on|to|in|into)\s+(?:the\s+|my\s+)?(desktop|documents|downloads|pictures)(?:\s+folder)?)?"
                    r"(?:\s+(?:as|named)\s+['\"]?([\w\- .]+?)['\"]?)?)?$", t, re.IGNORECASE)
    # Live 8 Dec: "hey in notepad write brife about llama and save in downloads folder" went to the LLM, which
    # saved a file without typing anything into Notepad.
    cm3 = None if cm2 else re.match(
        r"^(?:in|on|into|inside)\s+(?:the\s+)?(notepad|word|wordpad)\s+(?:write|type|likho|likh)\s+(.+?)"
        r"(?:\s+(?:and|then|aur)\s+save\s+(?:it|this)?\s*(?:(?:on|to|in|into|at)\s+(?:the\s+|my\s+)?"
        r"(desktop|documents|downloads|pictures)(?:\s+folder)?)?"
        r"(?:\s+(?:as|named)\s+['\"]?([\w\- .]+?)['\"]?)?)?$", t, re.IGNORECASE)
    if (cm2 or cm3) and pipeline is not None:
        g = (cm2 or cm3).groups()
        if cm3:
            app, content, folder, fname = g
            verb = "write"
        elif len(g) == 5:
            app, verb, content, folder, fname = g
        else:
            content, app, folder, fname = g
            verb = "write"
        verb = verb.lower()
        saving = bool(re.search(r"\bsave\b", t[len(content):] if content in t else t, re.IGNORECASE))
        save_to = (folder or "desktop").lower() if saving else None
        return Intent("custom", fn=lambda p: p.open_and_write(app, verb, content, save_to, (fname or "").strip()),
                      name="open_and_write")
    # Hinglish (live 7 Dec: "Notepad kya andar tumhare baare mein likho." ended in "I didn't actually do that"):
    # "notepad kholo aur apne baare mein likho", "notepad mein ek poem likho", "notepad ke andar … likho"
    hm = re.match(r"^(notepad|word|wordpad)\s+(?:kholo|khol|khol do|open karo|open kar do)\s+(?:aur|and|then|phir)\s+(.+?)\s+"
                  r"(?:likho|likh do|likhna|likh|type karo|write karo)$", t, re.IGNORECASE) \
        or re.match(r"^(notepad|word|wordpad)\s+(?:mein|me|main|ke andar|kya andar|ke under|par|pe)\s+(.+?)\s+"
                    r"(?:likho|likh do|likhna|likh|type karo|write karo)$", t, re.IGNORECASE)
    if hm and pipeline is not None:
        app, content = hm.group(1), hm.group(2).strip()
        content = re.sub(r"^(?:apne|tumhare|aapke|tere|tera|khud ke)\s+(?:baare|bare)\s+(?:mein|me|main)$", "about yourself",
                         content, flags=re.IGNORECASE)
        content = re.sub(r"^(?:mere|hamare)\s+(?:baare|bare)\s+(?:mein|me|main)$", "about me", content, flags=re.IGNORECASE)
        return Intent("custom", fn=lambda p: p.open_and_write(app, "write", content, None, ""), name="open_and_write")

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

    # ── Folders: "open my games folder", "screenshots folder kholo"
    fo = re.match(r"^(?:open|khol|kholo|show|show me|go to)\s+(?:the\s+)?(.+?)\s+(?:folder|directory|dir)$", low) \
        or re.match(r"^(?:mera\s+|meri\s+)?(.+?)\s+folder\s+(?:kholo|khol do|open karo|open kar do|dikhao)$", low) \
        or re.match(r"^((?:my|mera|meri)\s+[\w .'-]{2,40}?)\s+folder$", low) \
        or re.match(r"^((?:my\s+)?(?:documents|downloads|pictures|screenshots))$|"
                    r"^((?:the\s+)?(?:documents|downloads|desktop|pictures|photos|music|videos|screenshots))\s+folder$",
                    low)    # live 7 Dec (voice): a bare "My documents folder." went to the LLM, which never opened it
    if fo and fo.lastindex and fo.lastindex > 1 and fo.group(1) is None:
        return Intent("tool", "open_folder", {"folder": fo.group(fo.lastindex).strip()}, name="open_folder")
    if fo:
        return Intent("tool", "open_folder", {"folder": fo.group(1).strip()}, name="open_folder")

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
        has_my = bool(re.match(r"^my\s+", target))
        target = re.sub(r"^(?:the|my|a|an)\s+|\s+(?:app|application)$", "", target).strip()
        if " and " in target or " aur " in target or " then " in target:
            return None                          # multi-step → let the LLM plan it
        from tools.apps import resolve_alias
        alias = resolve_alias(target)
        folder_alias = target in ("downloads", "desktop", "documents", "pictures", "videos", "music")
        if folder_alias:
            return Intent("tool", "open_file", {"filepath": target}, name="open_folder")
        if alias or target in WEBSITES or re.match(r"^[\w-]+\.(com|in|org|net|io|dev|ai)\b", target):
            return Intent("tool", "open_app", _b({"app_name": alias or target}), name="open_app")
        if browser:
            return Intent("tool", "open_app", _b({"app_name": target}), name="open_in_browser")
        if has_my and len(target.split()) <= 3:       # "open my games" → the folder/file, not some game app
            return Intent("tool", "open_app", {"app_name": "my " + target}, name="open_mine")
        if not strict and len(target.split()) <= 3 and not re.search(r"\b(business|company|project|new|chat|conversation|discussion|"
                                                        r"story|game|career|journey|day|work|fresh)\b", target):
            return Intent("tool", "open_app", {"app_name": target}, name="open_app")

    return None
