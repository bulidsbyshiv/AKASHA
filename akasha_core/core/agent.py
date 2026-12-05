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
    (r"\b(open|launch|start|close|quit|kill|app|kholo|khol|band|switch|window|chrome|notepad|spotify|vs ?code)\b",
     ["open_app", "close_app", "focus_app"]),
    (r"\b(file|folder|pdf|ppt|doc|docx|document|resume|notes|read|save|write|find|where|delete|desktop|downloads|"
     r"documents|summar|likho|dhundo|create)\b",
     ["find_file", "open_file", "read_file", "save_file", "list_folder", "create_folder", "delete_file",
      "summarize_file"]),
    (r"\b(photo|image|picture|pic|selfie|jpg|png)\b", ["describe_image", "find_file"]),
    (r"\b(screen|error|bug|this code|dekho|look at)\b", ["describe_screen"]),
    (r"\b(youtube|song|gaana|music|video|play|watch)\b", ["play_youtube", "search_in_browser", "media_control"]),
    (r"\b(search|google|look up|browse|website)\b", ["search_in_browser"]),
    (r"\b(weather|mausam|rain|barish|temperature in)\b", ["get_weather"]),
    (r"\b(cpu|ram|gpu|battery|stats|temp|storage|disk|specs|performance|slow)\b", ["get_system_stats"]),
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
    (r"\b(remind|reminder|yaad|timer|alarm|minutes|baje)\b", ["set_reminder"]),
    (r"\b(clipboard|copied|paste)\b", ["get_clipboard"]),
    (r"\b(recycle)\b", ["empty_recycle_bin"]),
    (r"\b(desktop|minimi[sz]e)\b", ["minimize_all"]),
    (r"\b(remember|yaad rakh|note that|don't forget)\b", ["remember_fact"]),
]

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


@dataclass
class AgentResult:
    text: str
    actions: list = field(default_factory=list)
    pending: object = None
    model: str = ""


def select_tools(message: str) -> list:
    low = message.lower()
    names = list(CORE_TOOLS)
    for rx, group in TOOL_GROUPS:
        if re.search(rx, low):
            for n in group:
                if n not in names:
                    names.append(n)
    return [n for n in names if n in tools.REGISTRY and tools.REGISTRY[n].llm_visible][:14]


def _extract_text_tool_calls(content: str) -> list:
    """Qwen sometimes writes the call as text: <tool_call>{"name":…,"arguments":…}</tool_call>."""
    if not content:
        return []
    calls = []
    blocks = re.findall(r"<tool_call>\s*(\{.*?\})\s*</tool_call>", content, re.DOTALL)
    if not blocks:
        m = re.search(r"^\s*(?:```(?:json)?\s*)?(\{\s*\"name\"\s*:.*\})\s*(?:```)?\s*$", content, re.DOTALL)
        if m:
            blocks = [m.group(1)]
    for b in blocks:
        try:
            obj = json.loads(b)
            if obj.get("name") in tools.REGISTRY:
                calls.append({"function": {"name": obj["name"],
                                           "arguments": obj.get("arguments") or obj.get("parameters") or {}}})
        except Exception:
            continue
    return calls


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
        guard_used = False
        confirm_guard_used = False
        source_guard_used = False

        for step in range(self.MAX_STEPS):
            try:
                reply = llm.chat(messages, tools=schemas or None)
            except LLMError as e:
                return AgentResult(f"⚠️ {e}", actions, model=llm.model)

            calls = reply.get("tool_calls") or _extract_text_tool_calls(reply.get("content", ""))
            content = (reply.get("content") or "").strip()

            if not calls:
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
                if not actions and not guard_used and CLAIM_RE.search(content):
                    guard_used = True
                    print("  [Honesty] Model claimed an action without a tool call — challenging it.")
                    messages.append({"role": "assistant", "content": content})
                    messages.append({"role": "user", "content":
                                     "[SYSTEM CHECK] You claimed to have done something, but you did not call any "
                                     "tool, so nothing actually happened. Either call the correct tool now, or tell "
                                     "the user plainly that you haven't done it. Do not pretend." + SAME_LANG})
                    continue
                content = re.sub(r"<tool_call>.*?</tool_call>", "", content, flags=re.DOTALL).strip()
                if not actions and guard_used and CLAIM_RE.search(content):
                    # Challenged once and it STILL claims an action it never performed: never let
                    # that reach the user unmarked.
                    print("  [Honesty] Model repeated an unbacked claim — adding an honesty note.")
                    content += HONEST_NOTE
                elif not actions and confirm_guard_used and FAKE_CONFIRM_RE.search(content):
                    content = re.sub(r"\s*\(?\s*(?:confirmation:\s*)?(?:yes|y)\s*/\s*(?:no|n)\s*\)?\s*", " ",
                                     content, flags=re.I).strip() + \
                        "\n\n(Nothing has been done yet — if you want it, say exactly what to do.)"
                if not searched and source_guard_used and FAKE_SOURCE_RE.search(content):
                    content = strip_unverified_sources(content) + UNVERIFIED_NOTE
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
                        actions.append({"tool": name, "ok": False, "denied": True})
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
                        actions.append({"tool": name, "ok": res.ok, "ms": int((time.time() - t0) * 1000)})
                        output = ("OK: " if res.ok else "FAILED: ") + res.output
                messages.append({"role": "tool", "content": output[:6000], "tool_name": name})

        # Ran out of steps — ask for a final answer without tools.
        try:
            messages.append({"role": "user", "content": "[SYSTEM] Stop calling tools. Give the user your final answer "
                                                        "now, based only on the tool results above."})
            reply = llm.chat(messages)
            return AgentResult((reply.get("content") or "").strip() or "Done.", actions, model=llm.model)
        except LLMError as e:
            return AgentResult(f"⚠️ {e}", actions, model=llm.model)
