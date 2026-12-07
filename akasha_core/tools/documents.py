"""
AKASHA — Document & vision tools.
  • summarize_file  — PDF / DOCX / PPTX / TXT / code, any length (map-reduce over chunks)
  • describe_image  — what's in a photo (local vision model via Ollama)
  • describe_screen — screenshot + vision model: "what's on my screen?", "find the error"
"""

import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config
from tools.base import tool, ToolResult
from tools.files import resolve_path, extract_text, table_facts, IMAGE_EXT

CHUNK = 7000
MAX_CHUNKS = 12


def _chunks(text: str) -> list:
    parts, i = [], 0
    while i < len(text):
        j = min(len(text), i + CHUNK)
        if j < len(text):                       # cut at a paragraph/sentence boundary when possible
            k = max(text.rfind("\n\n", i, j), text.rfind(". ", i, j))
            if k > i + CHUNK // 2:
                j = k + 1
        parts.append(text[i:j])
        i = j
    if len(parts) > MAX_CHUNKS:                 # very long doc: sample evenly, keep first & last
        step = len(parts) / MAX_CHUNKS
        parts = [parts[int(n * step)] for n in range(MAX_CHUNKS - 1)] + [parts[-1]]
    return parts


def summarize_text(llm, text: str, title: str, focus: str = "") -> str:
    focus_line = f"Focus especially on: {focus}.\n" if focus else ""
    parts = _chunks(text)
    if len(parts) == 1:
        return llm.complete(
            f"{focus_line}Summarise this document titled '{title}'. Give: a one-line TL;DR, then 4-8 key "
            f"points as bullets, then action items/deadlines if there are any. Only use facts from the text.\n\n"
            f"---\n{parts[0]}", temperature=0.2)
    notes = []
    for n, part in enumerate(parts, 1):
        notes.append(llm.complete(
            f"{focus_line}These are part {n}/{len(parts)} of '{title}'. Write 3-6 bullet notes of the key "
            f"facts. Only use the text.\n\n---\n{part}", temperature=0.2))
    return llm.complete(
        f"{focus_line}Combine these section notes of '{title}' into one summary: a one-line TL;DR, 5-10 key "
        f"points, then action items/deadlines if any. Don't invent anything.\n\n" + "\n\n".join(notes),
        temperature=0.2)


QUESTION_RE = re.compile(r"^\s*(?:what|what's|whats|when|where|who|whom|whose|which|why|how|is|are|was|were|does|do|"
                         r"did|can|list|tell me|give me|name|show me|find|count|calculate|kya|kab|kaun|kitna|kitne|"
                         r"kitni)\b|\?\s*$", re.IGNORECASE)


def answer_from_text(llm, text: str, title: str, question: str, facts: str = "") -> str:
    """A direct question about a document ("when is my MCAD exam?") gets a direct answer from its text, not a summary."""
    parts = _chunks(text)
    if len(parts) > 1:
        notes = []
        for n, part in enumerate(parts, 1):
            got = llm.complete(f"Question: {question}\nCopy, word for word, every sentence of this part ({n}/{len(parts)}) "
                               f"of '{title}' that helps answer the question. If nothing does, reply NONE.\n\n---\n{part}",
                               temperature=0.0).strip()
            if got and not got.upper().startswith("NONE"):
                notes.append(got)
        context = "\n".join(notes) or "(no part of the document mentions this)"
    else:
        context = parts[0]
    facts_block = f"\n\n{facts}" if facts else ""
    return llm.complete(
        "Answer the question using ONLY this document. Name the exact value, date or line you used. If the "
        "document does not contain the answer, say \"The document doesn't say.\" Numbers under EXACT FIGURES are "
        "already computed by a program: use them as they are, never add things up yourself. Answer in 1-3 short "
        f"sentences.\n\nDocument '{title}':\n---\n{context}{facts_block}\n---\n\nQuestion: {question}",
        temperature=0.0).strip()


@tool("summarize_file", "Summarise a document (PDF, Word, PowerPoint, text, code, CSV) of any length, or answer a "
      "question about what it says (put the question in focus, e.g. 'when is the MCAD exam?').",
      params={"filepath": ("string", "Path, file name or result number"),
              "focus": ("string", "Optional question or topic to focus on")},
      required=["filepath"], summary=lambda a: f"summarise {a.get('filepath')}")
def summarize_file(args, ctx):
    path = resolve_path(args.get("filepath", ""), ctx)
    if not path or os.path.isdir(path):
        return ToolResult(False, f"Couldn't find the file '{args.get('filepath')}'.")
    if os.path.splitext(path)[1].lower() in IMAGE_EXT:
        return describe_image({"filepath": path}, ctx)
    if not ctx.llm:
        return ToolResult(False, "The language model isn't available to summarise.")
    try:
        text = extract_text(path)
    except ValueError as e:
        return ToolResult(False, str(e))
    if not text.strip():
        return ToolResult(False, f"{os.path.basename(path)} has no readable text.")
    facts, focus = table_facts(path), (args.get("focus") or "").strip()
    ctx.event("status", f"Reading {os.path.basename(path)} ({len(text):,} characters)…")
    if focus and QUESTION_RE.search(focus):
        answer = answer_from_text(ctx.llm, text, os.path.basename(path), focus, facts)
        return ToolResult(bool(answer), f"From {os.path.basename(path)}: {answer}", {"path": path})
    summary = summarize_text(ctx.llm, text + (f"\n\n{facts}" if facts else ""), os.path.basename(path), focus)
    return ToolResult(True, f"Summary of {os.path.basename(path)}:\n{summary}" + (f"\n\n{facts}" if facts else ""),
                      {"path": path})


@tool("describe_image", "Look at a photo/image file and describe or caption it, or answer a question about it "
      "(read text in it, identify objects, etc.). Leave filepath empty to use the image the user just shared or made.",
      params={"filepath": ("string", "Image path, name or result number; empty = the last image in this chat"),
              "question": ("string", "Optional question about the image")},
      required=[], summary=lambda a: f"look at {a.get('filepath') or 'the image'}")
def describe_image(args, ctx):
    from tools.images import image_arg, NO_IMAGE
    path = image_arg(args, ctx)
    if not path:
        return ToolResult(False, NO_IMAGE if not args.get("filepath") else
                          f"Couldn't find the image '{args.get('filepath')}'.")
    if not ctx.llm:
        return ToolResult(False, "The vision model isn't available.")
    if not ctx.llm.has_model(config.VISION_MODEL):
        return ToolResult(False, f"I can't look at images yet — the vision model '{config.VISION_MODEL}' isn't "
                                 f"installed. Run:  ollama pull {config.VISION_MODEL}")
    q = args.get("question") or "Describe this image in detail: people, objects, setting, any text in it."
    ctx.event("status", f"Looking at {os.path.basename(path)}…")
    from core.llm import LLMError, vision_safe_mode
    if vision_safe_mode():
        ctx.event("status", f"Looking at {os.path.basename(path)}… (safe mode, about 15 seconds)")
    try:
        answer = ctx.llm.vision(q, [path])
    except LLMError as e:
        return ToolResult(False, f"I couldn't read that image: {e}", {"path": path})
    return ToolResult(bool(answer), answer or "I looked, but the vision model gave no answer.", {"path": path})


def grab_screen(hide_self: bool = None) -> str:
    """Screenshot of the main screen. AKASHA's own window is minimised for a moment so the model
    sees what the USER is looking at, not the chat asking the question."""
    from PIL import ImageGrab
    from tools.winapi import hide_own_windows, restore_windows
    hide = config.SCREEN_HIDE_SELF if hide_self is None else hide_self
    hidden = hide_own_windows() if hide else []
    try:
        img = ImageGrab.grab(all_screens=False)
    finally:
        restore_windows(hidden)
    img.thumbnail((1920, 1920))
    path = os.path.join(config.SCREENSHOT_DIR, time.strftime("screen_%Y%m%d_%H%M%S.png"))
    img.save(path)
    return path


ERROR_Q = re.compile(r"\b(error|bug|exception|traceback|wrong|fix|not working|issue|problem|galat|crash)\b", re.I)


def screen_prompt(question: str) -> str:
    q = (question or "").strip()
    base = ("This is a screenshot of the user's Windows PC. Be accurate: describe only what you can actually "
            "see, read visible text exactly, and never guess what isn't visible.\n")
    if ERROR_Q.search(q):
        return (base + f"User's question: \"{q}\"\n"
                "Find the error that is visible on screen. Quote the exact error message (and the file/line if "
                "shown), then explain the most likely cause and fix in 2-4 short sentences. Only treat text as an "
                "error if it is clearly an error message (e.g. 'Error', 'Exception', 'Traceback', 'failed', "
                "a red underline). Log lines like '200 OK' are successes. If there is no error, say so plainly.")
    if q and not re.search(r"\b(what'?s|what is)\b.*\bscreen\b|^screen", q, re.I):
        return base + f"Answer the user's question about the screen in 2-5 sentences: \"{q}\""
    return (base + "In 2-4 sentences: which app/window is in front, what it shows (main content, any title or "
            "headline, key text), and what the user seems to be doing. Mention other visible windows briefly.")


@tool("describe_screen", "Take a screenshot and look at the user's screen to answer a question "
      "(what's on screen, find the error in my code, explain this page, etc.).",
      params={"question": ("string", "What to look for on the screen")},
      required=[], summary=lambda a: "look at your screen")
def describe_screen(args, ctx):
    if not ctx.llm:
        return ToolResult(False, "The vision model isn't available.")
    if not ctx.llm.has_model(config.VISION_MODEL):         # don't capture the screen for nothing
        return ToolResult(False, f"I can't see your screen yet — the vision model '{config.VISION_MODEL}' isn't "
                                 f"installed. Run:  ollama pull {config.VISION_MODEL}")
    from core.llm import LLMError, vision_safe_mode
    ctx.event("status", "Looking at your screen…" + (" (safe mode, about 15 seconds)" if vision_safe_mode() else ""))
    path = grab_screen()
    try:
        answer = ctx.llm.vision(screen_prompt(args.get("question", "")), [path])
    except LLMError as e:
        return ToolResult(False, f"I took a screenshot but couldn't read it: {e}", {"path": path})
    return ToolResult(bool(answer), answer or "I looked, but the vision model gave no answer.", {"path": path})
