"""
AKASHA — Image tools.

  • detect_objects — find / count objects in a photo and draw labelled boxes on a copy
                     (vision model qwen2.5vl, which can point at things with bounding boxes)
  • generate_image — make a NEW picture from a description
  • edit_image     — redraw an existing picture in a new style / with a change
                     ("make it look like a watercolour painting", "turn this photo into a cartoon")

What each model can really do (AKASHA must never claim more — see model_facts()):
  qwen2.5:7b     chat model, text only
  qwen2.5vl:3b   vision model: can only LOOK at images (describe, read text, find and count objects)
  sd-turbo       Stable Diffusion Turbo through the `diffusers` package: the only thing here that creates
                 pixels. Offline after a one-time ≈2.6 GB download (scripts/get_image_model.py). It runs on
                 the CPU so it never fights Ollama for the 8 GB of VRAM: ~5-15 s per 512×512 image.
"""

import gc
import importlib.util
import json
import math
import os
import re
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config
from tools.base import tool, ToolResult, friendly_name, short_dir
from tools.files import resolve_path, IMAGE_EXT

GEN_FILES = ("model_index.json", "unet/diffusion_pytorch_model.fp16.safetensors",
             "text_encoder/model.fp16.safetensors", "vae/diffusion_pytorch_model.fp16.safetensors")
INSTALL_HINT = r".venv\Scripts\python scripts\get_image_model.py"

# Prompts the image model must not draw (it has no safety filter of its own).
BLOCKED_PROMPT = re.compile(
    r"\b(nude|nudes|naked|nsfw|porn\w*|sex|sexy|sexual|explicit|topless|erotic\w*|hentai|lingerie|undress\w*|"
    r"gore|gory|behead\w*|dismember\w*|deepfake)\b", re.IGNORECASE)


# ── Where pictures go ────────────────────────────────────────────────────────
def images_dir() -> str:
    d = config.IMAGES_DIR
    if not d:
        if os.environ.get("AKASHA_DATA_DIR"):              # tests: never write into the real Pictures folder
            d = os.path.join(config.DATA_DIR, "images")
        else:
            from tools.files import known_folder
            d = os.path.join(known_folder("pictures"), "AKASHA")
    os.makedirs(d, exist_ok=True)
    return d


def _slug(text: str, n: int = 40) -> str:
    s = re.sub(r"[^a-z0-9]+", "_", (text or "").lower()).strip("_")
    return s[:n].strip("_") or "image"


def _new_path(stem: str) -> str:
    d = images_dir()
    path = os.path.join(d, f"{stem}.png")
    k = 2
    while os.path.exists(path):
        path = os.path.join(d, f"{stem}_{k}.png")
        k += 1
    return path


def image_arg(args: dict, ctx) -> str:
    """The image a tool should work on: the path/name given, else the last image in this chat."""
    raw = (args.get("filepath") or args.get("image") or "").strip()
    pipeline = getattr(ctx, "pipeline", None)
    if not raw or raw.lower() in ("it", "this", "that", "last", "the last one", "this image", "this photo",
                                  "the image", "the photo", "last image"):
        return getattr(pipeline, "last_image", "") or ""
    path = resolve_path(raw, ctx)
    return path if path and os.path.isfile(path) else ""


NO_IMAGE = ("Which picture? Drop or paste an image into the chat (or click 📎), or tell me its path — "
            "e.g. 'make C:\\Users\\me\\Pictures\\dog.jpg look like a cartoon'.")


# ── Honest capability facts (system prompt + "what can the vision model do?") ─
def image_model_ready() -> bool:
    if importlib.util.find_spec("diffusers") is None or importlib.util.find_spec("torch") is None:
        return False
    try:
        from huggingface_hub import try_to_load_from_cache
    except Exception:
        return False
    for f in GEN_FILES:
        p = try_to_load_from_cache(config.IMAGE_GEN_MODEL, f)
        if not isinstance(p, str) or not os.path.exists(p):
            return False
    return True


def model_facts() -> str:
    ready = image_model_ready()
    gen = ("generate_image (new picture from a description) and edit_image (redraw a picture in a new style) "
           "work offline with Stable Diffusion Turbo." if ready else
           "Creating or editing images is NOT installed on this PC (the Stable Diffusion Turbo model is missing) — "
           "if asked, say so and give the install command: " + INSTALL_HINT)
    return ("YOUR MODELS (facts — never claim more):\n"
            f"- Chat: {config.CHAT_MODEL} — text only.\n"
            f"- Vision: {config.VISION_MODEL} — it can only LOOK at images: describe/caption them, read text in "
            "them, answer questions about them, find and count objects (describe_image, detect_objects, "
            "describe_screen). It can NOT create, edit, restyle or transfer the style of images.\n"
            f"- Images: {gen}\n"
            "- Never say you 'tried' or 'had an issue' doing something unless a tool actually ran and failed.")


def capabilities_text(hindi: bool = False) -> str:
    ready = image_model_ready()
    lines = [f"Honest answer: {config.VISION_MODEL} is a vision model — it can only *look* at images, not make them.",
             "",
             "What I can do with pictures:",
             "• Describe or caption a photo, and answer questions about it — 'describe this image'",
             "• Read the text in it (signs, screenshots, notes)",
             "• Find and count objects, with boxes drawn on a copy — 'find the objects in this photo', "
             "'how many people are in this image'",
             "• Look at your screen and explain it or spot an error — 'what's on my screen?'"]
    if ready:
        lines += ["• Create a new picture (offline, Stable Diffusion Turbo, ~10 s) — 'generate an image of a dog "
                  "in a park'",
                  "• Restyle a picture you give me — 'make this photo look like a watercolour painting'",
                  "", "Drop or paste an image into the chat (📎) to use it."]
    else:
        lines += ["", "Creating or editing images needs a separate model that isn't installed yet. Install it once "
                  f"(≈2.6 GB, then fully offline):  {INSTALL_HINT}"]
    if hindi:
        lines[0] = (f"Seedhi baat: {config.VISION_MODEL} ek vision model hai — ye images sirf *dekh* sakta hai, "
                    "bana nahi sakta.")
    return "\n".join(lines)


# ── Object detection (vision-model grounding) ────────────────────────────────
# Ollama rescales every image for qwen2.5vl into a fixed pixel budget (measured on this PC: a 504×504 image
# came back with boxes ×1.78, i.e. it was upscaled to ≈0.8 MP) and the boxes are in THAT image's pixels.
# So we resize the photo ourselves to a size inside the budget — Ollama then leaves it alone, and the boxes
# map back to the original with a plain scale factor.
DETECT_MIN_PIXELS = 28 * 28 * 1040         # ≈ 0.82 MP
DETECT_MAX_PIXELS = 28 * 28 * 1240         # ≈ 0.97 MP


def smart_size(w: int, h: int, factor: int = 28, min_pixels: int = DETECT_MIN_PIXELS,
               max_pixels: int = DETECT_MAX_PIXELS):
    """Qwen2.5-VL's resize rule: both sides multiples of 28, total pixels within limits. An image already at
    this size is passed to the model unchanged, so its box coordinates are in this image's pixels."""
    h_bar = max(factor, round(h / factor) * factor)
    w_bar = max(factor, round(w / factor) * factor)
    if h_bar * w_bar > max_pixels:
        beta = math.sqrt((h * w) / max_pixels)
        h_bar = max(factor, math.floor(h / beta / factor) * factor)
        w_bar = max(factor, math.floor(w / beta / factor) * factor)
    elif h_bar * w_bar < min_pixels:
        beta = math.sqrt(min_pixels / (h * w))
        h_bar = math.ceil(h * beta / factor) * factor
        w_bar = math.ceil(w * beta / factor) * factor
    return w_bar, h_bar


def parse_boxes(text: str) -> list:
    """[{'label': str, 'box': [x1, y1, x2, y2]}] from the model's JSON (fenced, partial or messy)."""
    items = []
    t = text or ""
    s, e = t.find("["), t.rfind("]")
    if s != -1 and e > s:
        try:
            data = json.loads(t[s:e + 1])
            if isinstance(data, dict):
                data = [data]
            for d in data if isinstance(data, list) else []:
                if not isinstance(d, dict):
                    continue
                box = d.get("bbox_2d") or d.get("bbox") or d.get("box")
                if isinstance(box, list) and len(box) == 4 and all(isinstance(v, (int, float)) for v in box):
                    items.append({"label": str(d.get("label") or d.get("name") or "object").strip().lower(),
                                  "box": [float(v) for v in box]})
            if items:
                return items
        except ValueError:
            pass
    for m in re.finditer(r'"bbox_2d"\s*:\s*\[\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)\s*\]'
                         r'(?:[^{}]*?"label"\s*:\s*"([^"]+)")?', t):
        items.append({"label": (m.group(5) or "object").strip().lower(),
                      "box": [float(m.group(i)) for i in range(1, 5)]})
    return items


def _count_summary(items: list) -> str:
    counts = {}
    for it in items:
        counts[it["label"]] = counts.get(it["label"], 0) + 1
    parts = [f"{n}× {lbl}" if n > 1 else f"1 {lbl}" for lbl, n in sorted(counts.items(), key=lambda kv: -kv[1])]
    return ", ".join(parts)


def _draw_boxes(img, items: list):
    from PIL import ImageDraw, ImageFont
    draw = ImageDraw.Draw(img)
    w = max(2, round(max(img.size) / 300))
    try:
        font = ImageFont.truetype("arial.ttf", max(14, round(max(img.size) / 45)))
    except OSError:
        font = ImageFont.load_default()
    colors = ["#FF6B35", "#4CAF80", "#5B9BD5", "#E0C070", "#A898E0", "#E07060", "#7FD1A8"]
    for i, it in enumerate(items):
        c = colors[i % len(colors)]
        x1, y1, x2, y2 = it["box"]
        draw.rectangle([x1, y1, x2, y2], outline=c, width=w)
        label = it["label"]
        tb = draw.textbbox((x1, y1), label, font=font)
        th = tb[3] - tb[1]
        ty = y1 - th - 6 if y1 - th - 6 > 0 else y1 + 2
        draw.rectangle([x1, ty, x1 + (tb[2] - tb[0]) + 8, ty + th + 6], fill=c)
        draw.text((x1 + 4, ty + 2), label, fill="black", font=font)
    return img


_NUM_WORDS = {"zero": 0, "no": 0, "none": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
              "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12}


def _short_label(label: str, what: str = "") -> str:
    """'every distinct object (people, …)' → 'object'. Keeps labels to a short name."""
    lab = re.split(r"[(,;:…]|\.\.\.", (label or "").strip().lower())[0].strip(" .-\"'")
    lab = re.sub(r"^(?:(?:a|an|the|every|each|all|distinct)\s+)+", "", lab)
    if not lab or len(lab.split()) > 3 or len(lab) > 28:
        return re.sub(r"s$", "", what) if what and len(what.split()) <= 3 else "object"
    return lab


def _singular(what: str) -> str:
    """'circles' → 'circle', 'people' → 'person' ("Locate every circles" found fewer boxes than "every circle")."""
    w = (what or "").strip()
    irregular = {"people": "person", "men": "man", "women": "woman", "children": "child", "mice": "mouse",
                 "feet": "foot", "teeth": "tooth", "geese": "goose", "knives": "knife", "leaves": "leaf"}
    words = w.split()
    if not words:
        return w
    last = words[-1]
    if last in irregular:
        last = irregular[last]
    elif re.search(r"[^aeiou]ies$", last):
        last = last[:-3] + "y"
    elif re.search(r"(?:ss|x|ch|sh)es$", last):
        last = last[:-2]
    elif last.endswith("s") and not last.endswith(("ss", "us", "is")):
        last = last[:-1]
    return " ".join(words[:-1] + [last])


def _vision_count(ctx, image_path: str, what: str):
    """A plain 'how many X?' question to the vision model, as a cross-check for the boxes. None if unclear."""
    from core.llm import LLMError
    try:
        ans = ctx.llm.vision(f"How many {what} are in this image? Count carefully. Reply with only the number.",
                             [image_path], temperature=0.0, shrink=False, options={"num_predict": 10})
    except LLMError:
        return None
    m = re.search(r"\d+", ans or "")
    if m:
        return int(m.group())
    w = re.search(r"\b(" + "|".join(_NUM_WORDS) + r")\b", (ans or "").lower())
    return _NUM_WORDS[w.group(1)] if w else None


@tool("detect_objects", "Find and count objects in a photo/image and draw labelled boxes on a copy "
      "(object detection). Leave filepath empty to use the image the user just shared or made.",
      params={"filepath": ("string", "Image path or name; empty = the last image in this chat"),
              "objects": ("string", "Optional: what to look for, e.g. 'people', 'cars', 'dogs'")},
      required=[], summary=lambda a: f"find objects in {a.get('filepath') or 'the image'}")
def detect_objects(args, ctx):
    from PIL import Image
    path = image_arg(args, ctx)
    if not path:
        return ToolResult(False, NO_IMAGE)
    if not ctx.llm or not ctx.llm.has_model(config.VISION_MODEL):
        return ToolResult(False, f"I can't look at images yet — the vision model '{config.VISION_MODEL}' isn't "
                                 f"installed. Run:  ollama pull {config.VISION_MODEL}")
    what = re.sub(r"^(?:all|the|every)\s+", "", (args.get("objects") or "").strip().lower())
    if what in ("objects", "object", "things", "items", "everything"):
        what = ""
    ctx.event("status", f"🔍 Looking for {what or 'objects'} in {os.path.basename(path)}…")
    img = Image.open(path).convert("RGB")
    W, H = img.size
    sw, sh = smart_size(W, H)
    small = img.resize((sw, sh))
    tmp = os.path.join(config.UPLOAD_DIR, "_detect_input.png")
    small.save(tmp)
    # Live 7 Dec (test pack): our own JSON-format prompt + repeat_penalty found 2 of 3 circles and 1 desk object
    # labelled "distinct" — the penalty punishes the repeated boxes/labels a count needs. Qwen2.5-VL's own grounding
    # prompts with no penalty found 3/3 circles, 2/2 squares, 4/4 plants. The penalty is only a retry for loops.
    one = _singular(what)
    base = (f"Locate every {one} in this image and output the bbox coordinates in JSON format." if what else
            "Detect all objects in this image and output their bbox coordinates and labels in JSON format.")
    from core.llm import LLMError

    def locate(prompt):
        raw = ""
        for opts in ({}, {"repeat_penalty": 1.15}, {"repeat_penalty": 1.35}):
            try:
                raw = ctx.llm.vision(prompt, [tmp], temperature=0.0, shrink=False,     # boxes are in tmp's pixels
                                     options={"num_predict": 900, **opts})
                break
            except LLMError as e:     # "token repeat limit": the 3B model looped on one box until Ollama aborted
                if "repeat" not in str(e).lower():
                    raise
        sx, sy = W / sw, H / sh
        found = []
        for it in parse_boxes(raw):
            x1, y1, x2, y2 = it["box"]
            x1, x2 = sorted((max(0.0, min(sw, x1)) * sx, max(0.0, min(sw, x2)) * sx))
            y1, y2 = sorted((max(0.0, min(sh, y1)) * sy, max(0.0, min(sh, y2)) * sy))
            box = [round(x1), round(y1), round(x2), round(y2)]
            if (x2 - x1) >= 4 and (y2 - y1) >= 4 and all(box != f["box"] for f in found):
                found.append({"label": _short_label(it["label"], what), "box": box})
        return found[:40], raw

    try:
        clean, raw = locate(base)
        expected = _vision_count(ctx, tmp, what) if what else None
        # Live 7 Dec: boxes found 2 of the 3 circles while a plain "how many" question said 3. When the two
        # disagree, look again knowing the number; keep whichever answer has a box for each object.
        if expected is not None and expected != len(clean) and 0 < expected <= 40:
            again, raw2 = locate(f"There are {expected} {what} in this image. Locate each {one} and output the bbox "
                                 "coordinates in JSON format.")
            if abs(len(again) - expected) < abs(len(clean) - expected):
                clean, raw = again, raw2
    except LLMError as e:
        return ToolResult(False, f"The vision model failed: {e}", {"path": path})
    if not clean:
        if parse_boxes(raw) or "[]" in (raw or "").replace(" ", "") or expected == 0 \
                or re.search(r"\b(?:there (?:is|are) no|no \w+ (?:is|are) (?:visible|present)|none)\b", (raw or "").lower()):
            return ToolResult(True, f"I looked carefully and didn't find {what or 'any clear objects'} in "
                                    f"{os.path.basename(path)}.", {"path": path, "objects": []})
        return ToolResult(False, "The vision model didn't return any object positions I could use. Try "
                                 "'describe this image' instead, or name the object: 'find the dogs in this photo'.",
                          {"path": path})
    out = _new_path(f"{_slug(os.path.splitext(os.path.basename(path))[0])}_objects")
    _draw_boxes(img.copy(), clean).save(out)
    return ToolResult(True, f"Found {len(clean)}: {_count_summary(clean)}. I drew the boxes on a copy — "
                            f"saved as {os.path.basename(out)} in {short_dir(out)}.",
                      {"image": out, "path": out, "source": path, "objects": clean})


# ── Image generation / editing (Stable Diffusion Turbo, CPU) ─────────────────
_GEN = {"t2i": None, "i2i": None, "last": 0.0, "unloader": False}
_GEN_LOCK = threading.RLock()


def _unloader():
    while True:
        time.sleep(30)
        with _GEN_LOCK:
            if _GEN["t2i"] is not None and time.time() - _GEN["last"] > config.IMAGE_GEN_IDLE_UNLOAD:
                _GEN["t2i"] = _GEN["i2i"] = None
                gc.collect()
                print("[Images] Image model unloaded after being idle (RAM freed).")


def _pipes(ctx=None):
    """Load sd-turbo once (≈20 s) and keep it while it's being used. Caller must hold _GEN_LOCK."""
    if _GEN["t2i"] is None:
        import torch
        from diffusers import AutoPipelineForImage2Image, AutoPipelineForText2Image
        if ctx:
            ctx.event("status", "🎨 Loading the image model (first time takes about 20 seconds)…")
        t0 = time.time()
        t2i = AutoPipelineForText2Image.from_pretrained(config.IMAGE_GEN_MODEL, variant="fp16",
                                                        torch_dtype=torch.float32, use_safetensors=True,
                                                        local_files_only=True)
        t2i.set_progress_bar_config(disable=True)
        i2i = AutoPipelineForImage2Image.from_pipe(t2i)
        i2i.set_progress_bar_config(disable=True)
        _GEN.update(t2i=t2i, i2i=i2i)
        print(f"[Images] sd-turbo loaded in {time.time() - t0:.1f}s")
        if not _GEN["unloader"]:
            _GEN["unloader"] = True
            threading.Thread(target=_unloader, daemon=True, name="akasha-image-unloader").start()
    _GEN["last"] = time.time()
    return _GEN["t2i"], _GEN["i2i"]


def _not_ready() -> ToolResult:
    return ToolResult(False, "I can't create or edit images on this PC yet — the offline image model (Stable "
                             "Diffusion Turbo) isn't installed. The vision model can only look at pictures. "
                             f"Install it once (≈2.6 GB, then fully offline):  {INSTALL_HINT}")


def _english_prompt(text: str, ctx) -> str:
    """sd-turbo only understands English — translate Hindi/Hinglish descriptions first."""
    hindi = bool(re.search(r"[ऀ-ॿ]", text)) or bool(re.search(
        r"\b(ek|ki|ka|ke|wala|wali|banao|bana|aur|mein|par|pe|sundar|kutta|kutte|billi|ladka|ladki|ghar|"
        r"pahad|nadi|suraj|chand|aasman|tasveer)\b", text, re.I))
    if not hindi or not ctx.llm:
        return text
    try:
        out = ctx.llm.complete("Translate this picture description into short, plain English for an image "
                               "generator. Output ONLY the English description.\n\n" + text, temperature=0.1)
        return out.strip().strip('"') or text
    except Exception:
        return text


def _check_prompt(prompt: str):
    if not prompt.strip():
        return "Tell me what to draw — e.g. 'generate an image of a red sports car on a mountain road'."
    if BLOCKED_PROMPT.search(prompt):
        return "I won't make that kind of image. Ask me for something else to draw."
    return None


@tool("generate_image", "Create a NEW picture from a text description (offline Stable Diffusion Turbo). "
      "Use for: generate/create/draw/make an image, picture, portrait, painting, logo, wallpaper of …",
      params={"prompt": ("string", "What to draw, in English, e.g. 'portrait of a golden retriever, studio light'")},
      summary=lambda a: f"draw '{a.get('prompt', '')[:60]}'")
def generate_image(args, ctx):
    if not image_model_ready():
        return _not_ready()
    prompt = _english_prompt((args.get("prompt") or "").strip(), ctx)
    bad = _check_prompt(prompt)
    if bad:
        return ToolResult(False, bad)
    import torch
    with _GEN_LOCK:
        t2i, _ = _pipes(ctx)
        ctx.event("status", f"🎨 Drawing “{prompt[:60]}”… (about 10 seconds)")
        t0 = time.time()
        seed = int(time.time()) % 2 ** 31
        img = t2i(prompt=prompt + ", high quality, detailed", num_inference_steps=config.IMAGE_GEN_STEPS,
                  guidance_scale=0.0, height=config.IMAGE_GEN_SIZE, width=config.IMAGE_GEN_SIZE,
                  generator=torch.Generator().manual_seed(seed)).images[0]
        _GEN["last"] = time.time()
    out = _new_path(time.strftime("akasha_%Y%m%d_%H%M%S_") + _slug(prompt, 30))
    img.save(out)
    return ToolResult(True, f"Here's your picture of “{prompt}” 🎨 (made offline in {time.time() - t0:.0f} s). "
                            f"Saved as {os.path.basename(out)} in {short_dir(out)}.",
                      {"image": out, "path": out, "prompt": prompt, "seed": seed})


def _style_words(instruction: str) -> str:
    s = (instruction or "").strip().rstrip(".!")
    s = re.sub(r"^(?:please\s+)?(?:make|turn|convert|change|transform|restyle|redraw|edit|render)\s+"
               r"(?:it|this|that|the|my)?\s*(?:photo|image|picture|pic|one)?\s*(?:look\s+)?"
               r"(?:like|into|to|in(?:to)?\s+the\s+style\s+of|in(?:to)?|as)?\s*", "", s, flags=re.I)
    s = re.sub(r"^(?:an?|the)\s+", "", s, flags=re.I)
    return s.strip() or instruction.strip()


def _prep_for_style(img, style: str):
    """
    sd-turbo's img2img takes only 2-3 steps, so it mostly copies the input's look: a photo + "pencil sketch" stayed a
    colour photo even at strength 0.85 (tested 7 Dec). Pre-shaping the input toward the style fixes that.
    Returns (image, strength or None, extra prompt words).
    """
    from PIL import Image, ImageEnhance, ImageFilter, ImageOps
    s = style.lower()
    if re.search(r"\b(?:anime|manga|cartoon|comic|pixar|disney|ghibli|cel|pop art|toon\w*)\b", s):
        return (ImageOps.posterize(img.filter(ImageFilter.MedianFilter(7)), 3), 0.75,
                "anime style illustration, cel shading, flat colors, clean outlines")
    if re.search(r"\b(?:black and white|b&w|grayscale|greyscale|monochrome)\b", s) and not re.search(
            r"\b(?:sketch\w*|pencil|charcoal|drawing|ink)\b", s):
        return (ImageOps.grayscale(img).convert("RGB"), 0.4, "black and white photograph, high contrast")
    if re.search(r"\b(?:sketch\w*|pencil|charcoal|graphite|line art|drawing|ink)\b", s):
        g = ImageOps.grayscale(img)
        edges = ImageOps.invert(g.filter(ImageFilter.FIND_EDGES).point(lambda v: min(255, v * 3)))
        base = Image.blend(ImageOps.autocontrast(g).point(lambda v: 150 + v * 105 // 255), edges, 0.6)
        return (base.convert("RGB"), 0.7,
                "pencil sketch, graphite drawing, black and white, hatching, on white paper")
    if re.search(r"\b(?:watercolou?r\w*|pastel|aquarelle)\b", s):
        soft = ImageEnhance.Color(img.filter(ImageFilter.GaussianBlur(2))).enhance(0.9)
        return (Image.blend(soft, Image.new("RGB", soft.size, "white"), 0.25), 0.75,
                "watercolor painting, soft watercolor washes, visible paper texture, loose brush strokes")
    if re.search(r"\b(?:oil|painting|painted|impressionis\w*|van gogh|monet|acrylic|gouache|brush\w*)\b", s):
        return (img.filter(ImageFilter.MedianFilter(9)), 0.75,
                "oil painting, thick impasto brush strokes, canvas texture")
    if re.search(r"\b(?:night|night ?time|dark|moonlight|midnight|raat)\b", s):
        dark = ImageEnhance.Brightness(img).enhance(0.45)
        return (Image.blend(dark, Image.new("RGB", dark.size, (20, 30, 80)), 0.3), 0.65,
                "at night, moonlight, dark blue tones")
    return img, None, ""


def _fit(img, side: int):
    """Longest side = `side`, both sides multiples of 8 (what the diffusion model needs)."""
    w, h = img.size
    scale = side / max(w, h)
    nw, nh = max(64, int(w * scale) // 8 * 8), max(64, int(h * scale) // 8 * 8)
    return img.resize((nw, nh))


@tool("edit_image", "Redraw an existing picture in a new style or with a change (style transfer / text-driven "
      "edit), e.g. 'watercolour painting', 'anime style', 'pencil sketch', 'make it night time'. Saves a new copy; "
      "the original is never changed. Leave filepath empty to use the image the user just shared or made.",
      params={"filepath": ("string", "Image path or name; empty = the last image in this chat"),
              "instruction": ("string", "The style or change, in English, e.g. 'oil painting in Van Gogh style'"),
              "strength": ("number", "Optional 0.3 (stay close to the photo) … 0.8 (redraw almost completely)")},
      required=["instruction"], summary=lambda a: f"restyle {a.get('filepath') or 'the image'} as "
                                                  f"'{a.get('instruction', '')[:50]}'")
def edit_image(args, ctx):
    from PIL import Image
    if not image_model_ready():
        return _not_ready()
    path = image_arg(args, ctx)
    if not path:
        return ToolResult(False, NO_IMAGE)
    style = _english_prompt(_style_words(args.get("instruction") or ""), ctx)
    bad = _check_prompt(style)
    if bad:
        return ToolResult(False, bad)
    style = re.sub(r"colour", "color", style, flags=re.I)        # the text encoder knows US spelling far better
    low = (args.get("instruction") or "").lower()
    init = _fit(Image.open(path).convert("RGB"), config.IMAGE_GEN_SIZE)
    init, style_strength, extra = _prep_for_style(init, style + " " + low)
    try:
        asked = float(args.get("strength") or 0)
    except (TypeError, ValueError):
        asked = 0
    strength = asked or style_strength or config.IMAGE_EDIT_STRENGTH
    if re.search(r"\b(slight|slightly|a bit|a little|subtle|thoda)\b", low):
        strength = 0.4 if not style_strength else 0.6
    elif re.search(r"\b(completely|fully|totally|heavily|strong|strongly|poora)\b", low):
        strength = 0.8
    strength = min(0.85, max(0.25, strength))
    # Describe the photo first, so the redraw keeps what's in it ("a watercolour painting of a dog on grass").
    subject = ""
    if ctx.llm and ctx.llm.has_model(config.VISION_MODEL):
        try:
            ctx.event("status", f"👀 Looking at {os.path.basename(path)}…")
            subject = ctx.llm.vision("Describe the main subject and setting of this image in one short phrase "
                                     "(max 15 words). Output only the phrase.", [path]).strip().strip('."')
        except Exception:
            subject = ""
    prompt = ", ".join(p for p in (style, subject, extra) if p)
    import torch
    steps = max(2, math.ceil(2 / strength))                   # sd-turbo needs steps × strength ≥ 1-2
    with _GEN_LOCK:
        _, i2i = _pipes(ctx)
        ctx.event("status", f"🎨 Redrawing it as “{style[:50]}”… (about 10 seconds)")
        t0 = time.time()
        img = i2i(prompt=prompt, image=init, num_inference_steps=steps, strength=strength, guidance_scale=0.0,
                  generator=torch.Generator().manual_seed(int(time.time()) % 2 ** 31)).images[0]
        _GEN["last"] = time.time()
    stem = _slug(os.path.splitext(os.path.basename(path))[0], 30) + "_" + _slug(style, 25)
    out = _new_path(stem)
    img.save(out)
    return ToolResult(True, f"Done — redrew {friendly_name(path)} as “{style}” in {time.time() - t0:.0f} s. "
                            f"It's a new copy ({os.path.basename(out)} in {short_dir(out)}); your original "
                            f"is unchanged. Note: this redraws the whole picture in that style, it isn't a precise "
                            f"photo edit.", {"image": out, "path": out, "source": path, "prompt": prompt})
