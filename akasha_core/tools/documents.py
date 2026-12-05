"""
AKASHA — Document & vision tools.
  • summarize_file  — PDF / DOCX / PPTX / TXT / code, any length (map-reduce over chunks)
  • describe_image  — what's in a photo (local vision model via Ollama)
  • describe_screen — screenshot + vision model: "what's on my screen?", "find the error"
"""

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config
from tools.base import tool, ToolResult
from tools.files import resolve_path, extract_text, IMAGE_EXT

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


@tool("summarize_file", "Summarise a document (PDF, Word, PowerPoint, text, code) of any length, "
      "optionally focusing on a question (e.g. 'what are the deadlines?').",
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
    text = extract_text(path)
    if not text.strip():
        return ToolResult(False, f"{os.path.basename(path)} has no readable text.")
    ctx.event("status", f"Reading {os.path.basename(path)} ({len(text):,} characters)…")
    summary = summarize_text(ctx.llm, text, os.path.basename(path), args.get("focus", ""))
    return ToolResult(True, f"Summary of {os.path.basename(path)}:\n{summary}", {"path": path})


@tool("describe_image", "Look at a photo/image file and describe it, or answer a question about it "
      "(read text in it, identify objects, etc.).",
      params={"filepath": ("string", "Image path, name or result number"),
              "question": ("string", "Optional question about the image")},
      required=["filepath"], summary=lambda a: f"look at {a.get('filepath')}")
def describe_image(args, ctx):
    path = resolve_path(args.get("filepath", ""), ctx)
    if not path or not os.path.isfile(path):
        return ToolResult(False, f"Couldn't find the image '{args.get('filepath')}'.")
    if not ctx.llm:
        return ToolResult(False, "The vision model isn't available.")
    if not ctx.llm.has_model(config.VISION_MODEL):
        return ToolResult(False, f"I can't look at images yet — the vision model '{config.VISION_MODEL}' isn't "
                                 f"installed. Run:  ollama pull {config.VISION_MODEL}")
    q = args.get("question") or "Describe this image in detail: people, objects, setting, any text in it."
    ctx.event("status", f"Looking at {os.path.basename(path)}…")
    return ToolResult(True, ctx.llm.vision(q, [path]), {"path": path})


def grab_screen() -> str:
    from PIL import ImageGrab
    img = ImageGrab.grab(all_screens=False)
    img.thumbnail((1600, 1600))
    path = os.path.join(config.SCREENSHOT_DIR, time.strftime("screen_%Y%m%d_%H%M%S.png"))
    img.save(path)
    return path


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
    path = grab_screen()
    q = args.get("question") or "Describe what is on this screen and what the user seems to be doing."
    prompt = (f"{q}\nIf there is code or an error message visible, quote the exact error line and explain "
              f"the likely fix in 2-4 sentences.")
    ctx.event("status", "Looking at your screen…")
    return ToolResult(True, ctx.llm.vision(prompt, [path]), {"path": path})
