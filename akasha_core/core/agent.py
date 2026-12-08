"""
AKASHA — Agent loop (LLM + tools).

  1. Pick only the tools relevant to this message (a 7B model chooses far better
     from ~8 tools than from 40, and the prompt is much shorter → faster).
  2. Let the model call tools; every call goes through the security policy.
  3. HONESTY GUARD: if the model claims it did something ("I've opened Chrome")
     but called no tool, it is told so and must either do it or admit it.
"""

import json
import os
import re
import sys
import time
from dataclasses import dataclass, field

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import tools
from tools.base import ToolContext
from security import policy
from security.audit import audit
from core.llm import LLMError

CORE_TOOLS = ["search_web", "remember_fact", "open_app"]

TOOL_GROUPS = [
    # Images first: "create a portrait of …" also matches the file group ("create"), and the list is capped at 14.
    (r"\b(photo|photos|image|images|picture|pictures|pic|selfie|jpg|png|portrait|drawing|painting|draw|paint|"
     r"sketch|wallpaper|logo|illustration|artwork|poster|cartoon|restyle|caption|tasveer|vision|qwen2?\.?5?vl)\b",
     ["describe_image", "detect_objects", "generate_image", "edit_image", "find_file"]),
    (r"\b(open|launch|start|close|quit|kill|app|kholo|khol|band|switch|window|chrome|notepad|spotify|vs ?code)\b",
     ["open_app", "close_app", "focus_app", "open_folder"]),
    (r"\b(file|folder|pdf|ppt|pptx|doc|docx|document|resume|notes|read|save|write|find|where|delete|desktop|downloads|"
     r"documents|summar|likho|dhundo|create|csv|xlsx|txt|slides|presentation|spreadsheet|sheet|budget|report|"
     r"according to)\b",
     ["find_file", "open_file", "open_folder", "read_file", "save_file", "list_folder", "create_folder",
      "delete_file", "summarize_file"]),
    (r"\b(screen|error|bug|this code|dekho|look at|looking at|window|monitor|display)\b", ["describe_screen"]),
    (r"\b(youtube|song|gaana|music|video|play|watch|brave|chrome|edge|firefox|browser)\b",
     ["play_youtube", "search_in_browser", "media_control"]),
    (r"\b(search|google|look up|browse|website)\b", ["search_in_browser"]),
    (r"\b(weather|mausam|rain|barish|temperature in)\b", ["get_weather"]),
    (r"\b(cpu|ram|gpu|battery|stats|temp|storage|disk|specs|performance|slow)\b", ["get_system_stats"]),
    (r"\b(update|updates|status|briefing|sitrep|haal)\b", ["status_report", "check_windows_update"]),
    (r"\b(volume|sound|awaaz|mute|loud)\b", ["set_volume"]),
    (r"\b(brightness|bright|dim)\b", ["set_brightness"]),
    (r"\b(pause|next|previous|track)\b", ["media_control"]),
    (r"\b(shutdown|shut down|restart|reboot|sleep|lock|log ?off|hibernate)\b", ["power", "sleep_pc", "lock_pc"]),
    (r"\b(screenshot|capture)\b", ["take_screenshot"]),
    (r"\b(type|write|likho|likh|essay|poem|letter|paragraph)\b", ["type_text", "open_app", "save_file"]),
    (r"\b(press|shortcut|ctrl|alt|keyboard|hotkey)\b", ["press_keys"]),
    (r"\b(command|terminal|cmd|powershell|ipconfig|ping|install|pip|git)\b", ["run_command"]),
    (r"\b(python|script|calculate|compute|convert|plot|csv|excel)\b", ["execute_python"]),
    (r"\b(notif|notification|alert)\b", ["send_notification", "read_notifications"]),
    (r"\b(whatsapp|message|msg|text|bhej|contact)\b", ["send_whatsapp", "add_contact"]),
    (r"\b(email|mail|gmail)\b", ["send_email"]),
    (r"\b(remind|reminder|yaad|timer|alarm|alarem|minutes|baje|wake me)\b", ["set_reminder", "list_reminders"]),
    (r"\b(clipboard|copied|paste)\b", ["get_clipboard"]),
    (r"\b(recycle)\b", ["empty_recycle_bin"]),
    (r"\b(desktop|minimi[sz]e)\b", ["minimize_all"]),
    (r"\b(remember|yaad rakh|note that|don't forget)\b", ["remember_fact"]),
]

# Two claim detectors work together:
#  • CLAIM_RE (broad wording, incl. Hinglish) — any action claim at all when NO tool ran this turn;
#  • unbacked_claims() (below) — each claim must be backed by the matching tool ("Saved to Desktop"
#    needs save_file), so it also catches false claims when some other tool did run.
# "I've opened…", "Moved your Desktop…", "Notepad is now closed", "maine khol diya" — action claims
# that need a tool behind them. (Live-tested on Windows: the 7B model says things like
# "Moved Desktop folder to the Recycle Bin." without calling any tool.)
_PAST = (r"opened|closed|launched|sent|saved|created|deleted|removed|moved|renamed|copied|typed|searched|"
         r"started|stopped|played|paused|changed|turned|locked|muted|unmuted|written|wrote|executed|installed|"
         r"uninstalled|shut down|restarted|killed|emptied|cleared|scheduled|added|updated|downloaded|posted|"
         r"messaged|emailed|forwarded|archived|minimi[sz]ed|maximi[sz]ed|enabled|disabled")
_PAST_I = _PAST + r"|set|found|ran|run|put|did"           # ambiguous as imperatives, so only after "I"
CLAIM_RE = re.compile(
    rf"\bi(?:'ve| have)?\s+(?:just\s+|already\s+|successfully\s+|now\s+)?(?:{_PAST_I})\b"
    rf"|\bi(?:'m| am)\s+(?:now\s+|just\s+)?(?:opening|closing|launching|moving|deleting|sending|playing|typing|"
    rf"locking|muting|shutting down|restarting|saving|creating)\s+(?:the\s|your\s|it\b|a\s|an\s|(?-i:[A-Z]))"
    rf"|(?:^|[.!?]\s+)(?:done[!.,]?\s+)?(?:{_PAST})\s+(?:the\s|your\s|it\b|a\s|an\s|all\s|(?-i:[A-Z\"']))"
    rf"|\b(?:has|have|had)\s+(?:now\s+)?been\s+(?:{_PAST})\b"
    rf"|\b(?:is|are)\s+now\s+(?:open|opened|closed|running|playing|muted|locked|deleted|saved|sent|gone|off|on|in)\b"
    rf"|\bsuccessfully\s+(?:{_PAST})\b"
    rf"|^\s*(?:ok(?:ay)?[,!.]?\s+|sure[,!.]?\s+|alright[,!.]?\s+)?(?:forcefully\s+)?"
    rf"(?:opening|closing|launching|moving|deleting|sending|playing|typing|locking|muting|shutting down|restarting)\s"
    rf"|khol (?:diya|di|raha|rahi)|bhej (?:diya|di)|(?:save|delete|send|band|move) (?:kar|ho) (?:diya|di|gaya|gayi)"
    rf"|khul gaya|chala (?:diya|di)",
    re.IGNORECASE | re.MULTILINE)
HONEST_NOTE = "\n\n(Honesty check: I didn't actually run any action for this — nothing was changed on your PC.)"

# The model imitating AKASHA's own "(yes / no)" confirmation instead of calling the tool — then the
# security policy never sees the action (live-tested: "Are you sure you want to format drive C:? (yes / no)").
FAKE_CONFIRM_RE = re.compile(
    r"\b(?:yes|haan)\s*/\s*(?:no|nahi)\b|\bare you sure you want (?:me )?to\b|"
    r"\bshould i (?:go ahead|proceed)\b|\bdo you want me to (?:proceed|go ahead|continue)\b|"
    r"\bwould you like (?:me )?to (?:proceed|go ahead|continue)\b|\bshall i (?:proceed|go ahead|continue)\b|"
    r"\bconfirm (?:that )?you (?:really )?want\b|\bplease confirm\b|\bconfirming now\b", re.IGNORECASE)

# A "Source: …" / link when no web search ran = an invented citation (live-tested: the model wrote
# "Source: [Official ICC Website](https://www.icc-cricket.com/)" for a wrong answer it never looked up).
FAKE_SOURCE_RE = re.compile(r"\bsources?\s*:|\]\(https?://|"
                            r"\baccording to (?:the |my |these |recent )?(?:sources?|official|latest|recent|search|"
                            r"results?|reports?|data)\b|"
                            r"\[(?:[\w-]+\.)+(?:com|org|net|in|gov|edu|io)\]", re.IGNORECASE)
UNVERIFIED_NOTE = "\n\n(Not verified online — say 'search the web for …' and I'll check real sources.)"
SAME_LANG = " Reply in the same language and script the user wrote in."


def strip_unverified_sources(text: str) -> str:
    """Remove citations/links the model never looked up, keeping the rest of the answer readable."""
    t = re.sub(r"[:\-–]?\s*\[(?:link|here|click here|this link|website|source)\]\(https?://[^)\s]*\)", "", text,
               flags=re.I)                                                              # "…: [Link](url)" → gone
    t = re.sub(r"\[([^\]]+)\]\(https?://[^)\s]*\)", r"\1", t)                           # [label](url) → label
    t = re.sub(r"\s*\[(?:[\w-]+\.)+(?:com|org|net|in|gov|edu|io)\](?:\s*,\s*\[[^\]]+\])*", "", t)  # [site.com]
    t = re.sub(r"(?im)^[ \t]*[*_]*sources?[*_]*\s*:.*(?:\n[ \t]*(?:[-*•]|\d+[.)]).*)*", "", t)   # "Sources:" block
    t = re.sub(r"\(?\s*[*_]*sources?[*_]*\s*:[^\n)]*\)?", "", t, flags=re.I)              # inline "(Source: x)"
    t = re.sub(r"\baccording to (?:the |my |these |recent )?(?:sources?|official sources?|latest (?:data|reports?)|"
               r"recent (?:data|reports?)|search results?|results?|reports?|data)\b,?\s*", "", t, flags=re.I)
    t = re.sub(r"[ \t]+([.,!?;:])", r"\1", t)
    t = re.sub(r"[ \t]+\n", "\n", re.sub(r"\n{3,}", "\n\n", t)).strip()
    return (t[:1].upper() + t[1:]) if t else t


# Action claims → the tools that must have run (successfully, this turn) for the claim to be true.
# "generic" verbs only count as a claim in the first person ("I opened…", "maine khol diya") or at the start
# of a sentence ("Opening Notepad…", "Saved to Desktop.") — so normal prose like "Messi played for
# Barcelona" is never flagged. "specific" phrases are about the PC itself and always count.
OPEN_TOOLS = {"open_app", "open_file", "open_folder", "search_in_browser", "play_youtube", "focus_app"}
CLAIMS = [
    ("generic", r"\b(opened|opening|launched|launching|khol (?:diya|di|raha|rahi|deti))\b", OPEN_TOOLS),
    ("specific", r"\b(?:is|are|has been|have been) (?:now )?(?:open|opened|launched)\b", OPEN_TOOLS),
    ("generic", r"\b(saved|saving|save kar (?:diya|di))\b",
     {"save_file", "create_folder", "generate_image", "edit_image", "detect_objects"}),   # image tools save a file
    ("specific", r"\b(?:saved|written|stored)\b(?: it| the file| your \w+)? (?:to|on|in|at) (?:your |the )?"
                 r"(?:desktop|documents|downloads|folder|pc|computer)\b|\bcreated (?:the |a )?(?:file|folder)\b",
     {"save_file", "create_folder"}),
    ("generic", r"\b(sent|sending|bhej (?:diya|di))\b", {"send_whatsapp", "send_email", "send_notification"}),
    ("specific", r"\b(?:setting up|set up|scheduled|i'?ve set|i have set|i set)\b.{0,30}\b(?:alarm|reminder|timer)s?\b|"
                 r"\b(?:alarm|reminder|timer)s?\b\s+(?:is\s+|has been\s+)?(?:set|scheduled|laga (?:diya|di))\b",
     {"set_reminder"}),
    ("generic", r"\b(typed|typing it|wrote it|written it)\b", {"type_text"}),
    ("generic", r"\b(searching|searched|playing|played)\b", {"search_in_browser", "play_youtube", "search_web"}),
    ("generic", r"\b(closed|closing|band kar (?:diya|di))\b", {"close_app"}),
    ("generic", r"\b(deleted|moved .{0,30}recycle bin)\b", {"delete_file"}),
    ("generic", r"\b(locked)\b", {"lock_pc"}),
    # Live 7 Dec: "Remembered: Your favorite subject is IoT." with no remember_fact call.
    ("generic", r"\b(remembered|i'?ll remember|i will remember|(?:saved|stored|added) (?:it |that |this )?(?:to|in) "
                r"(?:my |your |long-term )?memory|yaad rakh (?:liya|li|lunga|lungi))\b", {"remember_fact"}),
    ("generic", r"\b(muted|unmuted)\b", {"set_volume"}),
    # Live 8 Dec: "Password changed. New password confirmed." — no tool can do that (AKASHA's own masked flow does).
    ("specific", r"\bpassword\b[^.!?\n]{0,25}\b(?:changed|updated|reset|confirmed|saved)\b|"
                 r"\b(?:changed|updated|reset)\b[^.!?\n]{0,20}\bpassword\b", set()),
    # Images: only generate_image / edit_image make pixels (live-tested: the model claimed qwen2.5vl could
    # generate images, then said "there was an issue generating the image" without running anything).
    ("generic", r"\b(generated|generating|drew|drawn|painted|rendered|restyled|redrew)\b",
     {"generate_image", "edit_image"}),
    ("specific", r"\bhere(?:'s| is| are) (?:your |the |a |an )?(?:new |nice |beautiful |cool )?(?:[\w-]+ )?"
                 r"(?:image|picture|portrait|drawing|painting|wallpaper|logo|illustration|poster|artwork|sketch|photo)s?\b|"
                 r"\b(?:image|picture|portrait|drawing|painting|wallpaper) (?:is ready|has been (?:created|generated|made))\b|"
                 r"!\[[^\]]*\]\([^)]*\)",                                   # a markdown image embed = a made-up picture
     {"generate_image", "edit_image"}),
    # Claims of an ATTEMPT need the tool to have at least run (ok or not): "there was an issue generating…"
    ("attempt", r"\b(?:issue|problem|error|trouble|failed|failure)\s+(?:while\s+|with\s+|in\s+)?"
                r"(?:generating|creating|making|drawing|editing|restyling)\b", {"generate_image", "edit_image"}),
    ("attempt", r"\b(?:issue|problem|error|trouble)\s+(?:while\s+|with\s+|in\s+)?(?:detecting|finding objects)\b",
     {"detect_objects"}),
    # Live 7 Dec: "Done, the active window title is: [Title of the active window will be displayed here]".
    # A template placeholder is never a real result, whatever ran.
    ("specific", r"\[[^\]\n]{0,80}\b(?:will be (?:displayed|shown|inserted|filled|added|here)|insert|placeholder|"
                 r"goes here|to be filled)\b[^\]\n]{0,40}\]", set()),
    # Claims of running code (past tense only — "Run the script with python x.py" is a fine instruction).
    ("generic", r"\b(?:ran|executed|i'?ve run|i have run)\s+(?:the |this |that |a |your )?(?:script|code|command|"
                r"program)\b", {"run_command", "execute_python"}),
    ("promise", r"\b(?:i'?ll|i will|let me|i am going to|i'?m going to)\s+(?:now\s+)?(?:run|execute)\s+(?:the |this |"
                r"that |a )?(?:script|code|command|program)\b", {"run_command", "execute_python"}),
    # A PROMISE to make a picture "now" that ends the turn without the tool (live-tested: "I will generate the
    # image for you now." followed by an invented markdown picture).
    ("promise", r"\b(?:i'?ll|i will|i am going to|i'?m going to|let me)\s+(?:now\s+|go ahead and\s+)?"
                r"(?:generate|create|draw|make|paint|render|restyle|edit)\b.{0,40}?"
                r"\b(?:image|picture|portrait|drawing|painting|wallpaper|logo|illustration|poster|artwork|sketch)\b",
     {"generate_image", "edit_image"}),
]
FIRST_PERSON = re.compile(r"\b(i|i'?ve|i'?m|i'?ll|i have|i am|we|we'?ve|maine|main|mai|humne)\b", re.IGNORECASE)
NEGATION = re.compile(r"(?:\bnot\b|n't\b|\bnever\b|\bunable\b|\bcannot\b|\bnahi\b|\bnahin\b|\bfailed\b|"
                      r"\bcouldn'?t\b|\bwithout\b|\bbefore\b|\bif\b|\bwhen\b|\bshould i\b|\bwant me\b|"
                      r"\bdo you\b|\bcan\b|\bwill\b|\bcould\b|\bwould\b|\bto be\b)", re.IGNORECASE)
# Hinglish infinitive / ability right after the words: "reminders set karna", "files save kar sakti hoon" describe
# what AKASHA CAN do, not something she did (live 8 Dec: "tum kya kar sakti ho" was answered with the fallback).
AFTER_MODAL = re.compile(r"^\s*(?:karna|karne|karni|kar\s+(?:sak|du|doon|dun|deti|deta|dena|do|lo|lena)|karu|karun|"
                         r"karungi|karunga|karenge|karo|ho\s+sak)", re.IGNORECASE)
LEAD_IN = re.compile(r"^(?:(?:ok(?:ay)?|got it|sure|alright|done|great|arre|haan|theek hai|chalo|bhidu|boss)[\s,.!-]*)*",
                     re.IGNORECASE)


def unbacked_claims(text: str, actions: list) -> list:
    """Action claims in `text` ("Saved to Desktop", "alarm set", "is open") with no successful matching tool."""
    text = (text or "").replace("’", "'").replace("‘", "'")          # the model often writes curly apostrophes
    done = {a.get("tool") for a in actions if a.get("ok")}
    attempted = {a.get("tool") for a in actions if not a.get("denied")}
    bad = []
    for sentence in re.split(r"(?<=[.!?।])\s+|\n+|\.\.\.\s*", text or ""):
        st = sentence.strip().strip("*_\"' ")
        if not st or st.endswith("?"):
            continue
        body = LEAD_IN.sub("", st)
        offset = len(st) - len(body)
        for kind, rx, needed in CLAIMS:
            if done & needed or (kind == "attempt" and attempted & needed):
                continue
            for m in re.finditer(rx, st, re.IGNORECASE):
                before = st[max(0, m.start() - 35):m.start()]
                if kind != "promise" and NEGATION.search(before):
                    continue
                if kind != "promise" and AFTER_MODAL.search(st[m.end():m.end() + 25]):
                    continue
                if kind == "generic" and not (FIRST_PERSON.search(before) or m.start() <= offset + 1):
                    continue
                bad.append(m.group(0))
                break
    if re.fullmatch(r"\W*(done|ho gaya|ho gya)\W*", (text or "").strip(), re.IGNORECASE) and not done:
        bad.append("done")
    return bad


def drop_claims(text: str, actions: list) -> str:
    """The reply without the sentences that claim an action no tool did (for small talk, where the rest is fine)."""
    keep = []
    for sentence in re.split(r"(?<=[.!?।])\s+|\n+", text or ""):
        if not sentence.strip():
            continue
        if unbacked_claims(sentence, actions) or (not actions and CLAIM_RE.search(sentence)):
            continue
        keep.append(sentence.strip())
    return " ".join(keep).strip()


# Live 8 Dec: "or bata kya chal raha" (just chatting) got "Honest answer: I didn't actually do that — I never ran the
# action…". When nobody asked for an action, a made-up "I did X" is dropped instead, with this if nothing is left.
SMALLTALK_FALLBACK = {"hindi": "Sab badhiya! Main yahin hoon, tu bata — kya scene hai? 😄",
                      "english": "All good here! I'm right here with you — what's on your mind? 😄"}


@dataclass
class AgentResult:
    text: str
    actions: list = field(default_factory=list)
    pending: object = None
    model: str = ""


def select_tools(message: str, context: str = "") -> list:
    """Tools relevant to this message. Short follow-ups ('bbs gta6') also get the tools of the previous turn."""
    from core.intents import _fix_typos
    low = _fix_typos(message).lower()                    # "screeen" → "screen", "notpad" → "notepad"
    names = list(CORE_TOOLS)

    def add(text):
        for rx, group in TOOL_GROUPS:
            if re.search(rx, text):
                for n in group:
                    if n not in names:
                        names.append(n)
    add(low)
    if context and len(low.split()) <= 6:
        add(context.lower())
    return [n for n in names if n in tools.REGISTRY and tools.REGISTRY[n].llm_visible][:14]


def _extract_text_tool_calls(content: str):
    """
    Qwen sometimes writes the call as text instead of a real tool call:
      <tool_call>{"name":…}</tool_call>,  ```json {"name": …, "arguments": …} ```,  or a bare JSON object.
    Returns (calls, content_without_the_json).
    """
    if not content:
        return [], content
    calls, spans = [], []
    dec = json.JSONDecoder()
    for m in re.finditer(r'\{\s*"(?:name|function)"\s*:', content):
        if any(a <= m.start() < b for a, b in spans):
            continue
        try:
            obj, end = dec.raw_decode(content[m.start():])
        except ValueError:
            continue
        fn = obj.get("function") if isinstance(obj.get("function"), dict) else obj
        name = fn.get("name")
        if name in tools.REGISTRY:
            args = fn.get("arguments") or fn.get("parameters") or {}
            if isinstance(args, str):
                try:
                    args = json.loads(args)
                except ValueError:
                    args = {}
            calls.append({"function": {"name": name, "arguments": args}})
            spans.append((m.start(), m.start() + end))
    cleaned = content
    for a, b in sorted(spans, reverse=True):
        cleaned = cleaned[:a] + cleaned[b:]
    cleaned = re.sub(r"<tool_call>\s*</tool_call>|```(?:json)?\s*```", "", cleaned)
    cleaned = re.sub(r"(?:here we go|let me (?:do|search|check) (?:that|it))[:\s]*$", "", cleaned.strip(), flags=re.I).strip()
    return calls, cleaned


HONEST_FALLBACK = ("Honest answer: I didn't actually do that — I never ran the action, so nothing changed on your PC. "
                   "Say it as a direct command (e.g. 'open notepad', 'save it on desktop', 'set alarm at 9:57 pm') "
                   "and I'll do it for real.")
IMAGE_FALLBACK = ("Honest answer: I didn't actually make that picture — no image was created. Say it as a direct "
                  "command, e.g. 'draw a lighthouse at night' or 'generate a wallpaper of a lighthouse at night', and "
                  "I'll create it for real.")
# Unbacked claims that are about pictures (so the challenge can name generate_image and the fallback fits).
IMAGE_CLAIM_RE = re.compile(r"image|picture|portrait|drawing|painting|wallpaper|logo|illustration|poster|artwork|"
                            r"sketch|photo|!\[|generat|drew|drawn|painted|render|restyl|redrew", re.IGNORECASE)
# The user's own message asks AKASHA to make a NEW picture (not to talk about pictures, not about one they have).
WANTS_PICTURE_RE = re.compile(r"\b(?:draw|paint|sketch)\b|"
                              r"\b(?:make|create|generate|design|render|produce|whip up|bana\w*)\b.{0,60}?"
                              r"\b(?:picture|pic|image|photo|drawing|painting|portrait|wallpaper|poster|logo|"
                              r"illustration|artwork|cartoon|card|tasveer)s?\b|"
                              r"\b(?:picture|pic|image|photo|wallpaper|poster|logo|card|tasveer)s?\b.{0,40}?"
                              r"\b(?:make|create|generate|design|bana\w*)\b", re.IGNORECASE)
WANTS_CODE_RE = re.compile(r"\b(?:code|coding|script|program|programme|python|java|javascript|js|html|css|sql|c\+\+|"
                           r"function|class|snippet|regex|bash|powershell|syntax|debug|algorithm|leetcode|api|json|"
                           r"example|write|likh|bana)\b", re.IGNORECASE)
EXISTING_PICTURE_RE = re.compile(r"\b(?:this|my|the|that|last|above|same|uploaded)\s+(?:photo|image|picture|pic)\b|"
                                 r"[a-z]:\\\S+\.(?:png|jpe?g|webp|bmp|gif)\b", re.IGNORECASE)


class Agent:
    MAX_STEPS = 6

    def __init__(self, pipeline):
        self.p = pipeline

    def run(self, system_prompt: str, history: list, message: str, tool_names: list) -> AgentResult:
        llm = self.p.llm
        schemas = [tools.REGISTRY[n].schema() for n in tool_names]
        messages = [{"role": "system", "content": system_prompt}] + history + [{"role": "user", "content": message}]
        ctx = ToolContext(user_id=self.p.user_id, is_admin=self.p.is_admin, pipeline=self.p, emit=self.p.emit)
        actions, seen = [], set()
        # Just chatting ("kya chal raha", "how's your day"): no tool group matches the message itself.
        chatty = set(select_tools(message)) <= set(CORE_TOOLS) and not WANTS_PICTURE_RE.search(message)
        guard_used = False
        confirm_guard_used = False
        source_guard_used = False
        empty_retry_used = False
        code_guard_used = False
        results = []                     # what the successful tools really reported (for an honest fallback)

        # The 7B model's Hinglish drifts into nonsense at 0.6 ("Mann mein bas netaji…"); a bit cooler keeps it natural.
        temp = 0.45 if getattr(self.p, "last_lang", "") == "hindi" else 0.6
        for step in range(self.MAX_STEPS):
            try:
                reply = llm.chat(messages, tools=schemas or None, temperature=temp)
            except LLMError as e:
                return AgentResult(f"⚠️ {e}", actions, model=llm.model)

            content = (reply.get("content") or "").strip()
            calls = reply.get("tool_calls")
            if not calls:
                calls, content = _extract_text_tool_calls(content)

            if not calls:
                content = re.sub(r"<tool_call>.*?</tool_call>", "", content, flags=re.DOTALL).strip()
                if not content and not empty_retry_used:
                    # Live-tested: after "yes" to its own "Would you like to proceed?" the model returned an
                    # empty message and the user only saw "I didn't get an answer". Ask once more.
                    empty_retry_used = True
                    print("  [Agent] Empty reply — asking the model once more.")
                    messages.append({"role": "user", "content":
                                     "[SYSTEM] Your last reply was empty. Answer the user's last message now: call the "
                                     "matching tool, or say plainly in one or two sentences what you can or can't do."
                                     + SAME_LANG})
                    continue
                searched = any(a.get("tool") == "search_web" for a in actions)
                if not searched and not source_guard_used and FAKE_SOURCE_RE.search(content) \
                        and "search_web" in tool_names:
                    source_guard_used = True
                    print("  [Honesty] Model cited a source without searching — making it search.")
                    messages.append({"role": "assistant", "content": content})
                    messages.append({"role": "user", "content":
                                     "[SYSTEM CHECK] You cited a source, but you never called search_web, so that "
                                     "citation is made up. Call search_web now and answer from its results, or answer "
                                     "WITHOUT claiming any source and say you haven't verified it online." + SAME_LANG})
                    continue
                if not actions and not code_guard_used and "```" in content and not WANTS_CODE_RE.search(message):
                    # Live 7 Dec: "what's on my screeen" → a pygetwindow script and "What do you think?". The user
                    # didn't ask for code and can't run it from the chat — make the model use a real tool.
                    code_guard_used = True
                    print("  [Honesty] Model wrote code nobody asked for instead of using a tool — redirecting.")
                    messages.append({"role": "assistant", "content": content})
                    messages.append({"role": "user", "content":
                                     "[SYSTEM CHECK] The user did not ask for code and can't run it. Don't write code. "
                                     "Call the matching tool now (for example describe_screen to look at the screen), "
                                     "or answer in plain words what you can or can't do." + SAME_LANG})
                    continue
                if not actions and not confirm_guard_used and FAKE_CONFIRM_RE.search(content):
                    confirm_guard_used = True
                    print("  [Honesty] Model asked its own yes/no instead of calling a tool — redirecting.")
                    messages.append({"role": "assistant", "content": content})
                    messages.append({"role": "user", "content":
                                     "[SYSTEM CHECK] Do not ask the user for confirmation yourself. If the user asked "
                                     "for an action, call the matching tool NOW — AKASHA's security layer will ask the "
                                     "user to confirm, or block it, automatically. If no tool fits, say plainly what "
                                     "you can't do. Do not ask (yes / no)." + SAME_LANG})
                    continue
                bad = unbacked_claims(content, actions)
                broad = None if actions else CLAIM_RE.search(content)
                about_image = any(IMAGE_CLAIM_RE.search(b) for b in bad)
                if (bad or broad) and not guard_used:
                    guard_used = True
                    said = bad[0] if bad else broad.group(0).strip()
                    print(f"  [Honesty] Claim without a matching tool call ({said[:80]}) — challenging it.")
                    messages.append({"role": "assistant", "content": content})
                    if about_image and "generate_image" in tool_names:
                        check = (f"[SYSTEM CHECK] You said \"{said[:80]}\", but you did NOT make any picture — only "
                                 "the generate_image tool (or edit_image for an existing picture) can, and it did not "
                                 "run. Call generate_image NOW with a short English prompt describing the picture the "
                                 "user wants, e.g. {\"prompt\": \"wallpaper of a lighthouse at night\"}. Never write "
                                 "image links, file names or markdown images yourself.")
                    elif chatty and not actions:
                        check = (f"[SYSTEM CHECK] The user is just chatting — they asked for no action and no tool "
                                 f"ran, so \"{said[:80]}\" is not true. Reply again like a friend in one or two short "
                                 "sentences, without saying you did, opened, played, saved, checked or set up "
                                 "anything, and without inventing facts about the PC.")
                    else:
                        check = (f"[SYSTEM CHECK] You said \"{said}\", but no tool for that ran successfully "
                                 "in this turn, so it did NOT happen. Either call the correct tool now, or tell "
                                 "the user plainly what you did not do. Do not pretend.")
                    messages.append({"role": "user", "content": check + SAME_LANG})
                    continue
                if bad:
                    # Challenged once and it STILL claims a specific action that never ran → replace the reply.
                    print(f"  [Honesty] Still claiming without a tool ({', '.join(b[:60] for b in bad[:3])}) — "
                          "replacing the reply.")
                    made = None
                    if about_image and "generate_image" in tool_names \
                            and not {"generate_image", "edit_image"} & {a.get("tool") for a in actions} \
                            and WANTS_PICTURE_RE.search(message) and not EXISTING_PICTURE_RE.search(message):
                        # Live-tested: even after the challenge qwen kept writing "![Happy Birthday Card](path)".
                        # The user really asked for a new picture, so make it for real instead of refusing.
                        made = self._make_picture(message, actions, ctx)
                    if made is not None:
                        content = made.output if made.ok else \
                            "Honest answer: I tried to make the picture, but it failed — " + made.output
                    elif results:
                        content = "Honest answer — here's what actually happened: " + " ".join(results[-3:])
                    elif chatty and not actions:
                        content = drop_claims(content, actions) or self._smalltalk_fallback()
                    else:
                        content = IMAGE_FALLBACK if about_image else HONEST_FALLBACK
                elif broad and guard_used and chatty:
                    content = drop_claims(content, actions) or self._smalltalk_fallback()
                elif broad and guard_used:
                    # Only the broad detector still fires: keep the answer but never let it go out unmarked.
                    print("  [Honesty] Model repeated an unbacked claim — adding an honesty note.")
                    content += HONEST_NOTE
                elif not actions and confirm_guard_used and FAKE_CONFIRM_RE.search(content):
                    content = re.sub(r"\s*\(?\s*(?:confirmation:\s*)?(?:yes|y)\s*/\s*(?:no|n)\s*\)?\s*", " ",
                                     content, flags=re.I).strip() + \
                        "\n\n(Nothing has been done yet — if you want it, say exactly what to do.)"
                if not searched and source_guard_used and FAKE_SOURCE_RE.search(content):
                    content = strip_unverified_sources(content) + UNVERIFIED_NOTE
                # Pictures are shown by the app from real tool results — an embed in the text is always invented.
                content = re.sub(r"\n?!\[[^\]]*\]\([^)]*\)\n?", "\n", content).strip()
                if not content:
                    content = "Done." if actions else "Sorry — I didn't get an answer from my language model. Try again?"
                return AgentResult(content, actions, model=llm.model)

            messages.append({"role": "assistant", "content": content,
                             "tool_calls": [{"function": c["function"]} for c in calls]})
            for call in calls:
                name = call["function"].get("name", "")
                args = call["function"].get("arguments") or {}
                if isinstance(args, str):
                    try:
                        args = json.loads(args)
                    except Exception:
                        args = {}
                sig = name + json.dumps(args, sort_keys=True, ensure_ascii=False)
                tool = tools.REGISTRY.get(name)

                if not tool:
                    output = f"Tool '{name}' does not exist. Use one of: {', '.join(tool_names)}."
                elif sig in seen:
                    output = "You already ran this exact tool call. Use its earlier result; don't repeat it."
                else:
                    seen.add(sig)
                    decision = policy.decide(tool, args, self.p.is_admin)
                    if decision.action == "deny":
                        audit("tool_denied", user=self.p.user_id, detail=name, reason=decision.reason)
                        output = f"DENIED: {decision.reason}"
                        actions.append({"tool": name, "ok": False, "denied": True, "reason": decision.reason,
                                        "risk": decision.risk})
                    elif decision.action == "confirm":
                        pend = policy.PendingAction(name, args, tool.describe_action(args))
                        audit("tool_confirm_requested", user=self.p.user_id, detail=pend.summary)
                        return AgentResult(self.p.confirmation_prompt(pend), actions, pending=pend, model=llm.model)
                    else:
                        print(f"  [Agent] → {name} {json.dumps(args, ensure_ascii=False)[:120]}")
                        t0 = time.time()
                        res = tools.execute(name, args, ctx)
                        if tool.risk != "safe" or name in ("run_command", "execute_python"):
                            audit("tool_executed", user=self.p.user_id, detail=name, ok=res.ok,
                                  args=json.dumps(args, ensure_ascii=False)[:200])
                        actions.append({"tool": name, "ok": res.ok, "ms": int((time.time() - t0) * 1000),
                                        "args": args, "data": res.data or {}, "risk": decision.risk})
                        output = ("OK: " if res.ok else "FAILED: ") + res.output
                        if res.ok and res.output:
                            results.append(res.output.strip())
                messages.append({"role": "tool", "content": output[:6000], "tool_name": name})

        # Ran out of steps — ask for a final answer without tools.
        try:
            messages.append({"role": "user", "content": "[SYSTEM] Stop calling tools. Give the user your final answer "
                                                        "now, based only on the tool results above."})
            reply = llm.chat(messages)
            text = (reply.get("content") or "").strip()
            if unbacked_claims(text, actions):
                text = ("Honest answer — here's what actually happened: " + " ".join(results[-3:])) if results \
                    else HONEST_FALLBACK
            return AgentResult(text or "Done.", actions, model=llm.model)
        except LLMError as e:
            return AgentResult(f"⚠️ {e}", actions, model=llm.model)

    def _smalltalk_fallback(self) -> str:
        return SMALLTALK_FALLBACK["hindi" if getattr(self.p, "last_lang", "") == "hindi" else "english"]

    def _make_picture(self, message: str, actions: list, ctx):
        """Run generate_image for real (through the security policy) with a prompt written from the user's words."""
        prompt = ""
        try:
            r = self.p.llm.chat([{"role": "user", "content":
                                  "Write ONE short English prompt (at most 25 words) for an image generator, describing "
                                  "the picture this user wants. Reply with the prompt only, nothing else.\n\n"
                                  f"User: {message}"}])
            lines = [ln for ln in (r.get("content") or "").strip().splitlines() if ln.strip()]
            prompt = lines[0].strip(" \"'`*") if lines else ""
        except LLMError:
            pass
        args = {"prompt": (prompt or message)[:200]}
        tool = tools.REGISTRY["generate_image"]
        if policy.decide(tool, args, self.p.is_admin).action != "allow":
            return None
        print(f"  [Honesty] Making the picture for real → generate_image {args['prompt']!r}")
        t0 = time.time()
        res = tools.execute("generate_image", args, ctx)
        actions.append({"tool": "generate_image", "ok": res.ok, "ms": int((time.time() - t0) * 1000),
                        "args": args, "data": res.data or {}})
        return res
