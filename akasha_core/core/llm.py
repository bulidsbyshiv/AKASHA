"""
AKASHA — Ollama client (plain REST, so it doesn't break when the `ollama`
pip package changes its object types between versions).
"""

import base64
import io
import json
import os
import re
import sys
import time

import requests

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config


class LLMError(RuntimeError):
    pass


# ── Vision "safe mode" (see VISION_SAFE_GPU_LAYERS in config.py) ─────────────────
def _vision_state_path() -> str:
    return os.path.join(config.DATA_DIR, "vision_gpu_state.json")


def vision_safe_mode() -> bool:
    """True when the vision model must run partly on the CPU (it gave garbage fully on the GPU recently)."""
    if getattr(config, "VISION_NUM_GPU", None) is not None:
        return True
    try:
        with open(_vision_state_path(), encoding="utf-8") as f:
            since = float(json.load(f).get("broken_at", 0))
    except (OSError, ValueError, TypeError):
        return False
    return time.time() - since < float(getattr(config, "VISION_SAFE_HOURS", 12)) * 3600


def set_vision_safe_mode(on: bool, reason: str = ""):
    try:
        if on:
            with open(_vision_state_path(), "w", encoding="utf-8") as f:
                json.dump({"broken_at": time.time(), "reason": reason[:200]}, f)
        elif os.path.exists(_vision_state_path()):
            os.remove(_vision_state_path())
    except OSError:
        pass


def looks_garbled(text: str) -> bool:
    """'@@@@@@@@…' or one character repeated — what the broken GPU path returns."""
    t = (text or "").strip()
    return bool(re.fullmatch(r"(.)\1{11,}", t)) or "@@@@@@@@" in t


def _shrink_image(img, max_w: int = 1008):
    """Big screenshots/photos → ≤ ~0.65 MP (multiples of 28). In safe mode the image encoder runs on the CPU, and
    a 1920×1200 screenshot takes ~45 s there vs ~15 s at 1008 px — with the same answer quality (tested 7 Dec)."""
    from PIL import Image
    data = img if isinstance(img, (bytes, bytearray)) else open(img, "rb").read()
    try:
        im = Image.open(io.BytesIO(data)).convert("RGB")
    except Exception:
        return data
    w, h = im.size
    if w * h <= 700_000:
        return data
    scale = min(max_w / w, (700_000 / (w * h)) ** 0.5)
    nw, nh = max(28, round(w * scale / 28) * 28), max(28, round(h * scale / 28) * 28)
    buf = io.BytesIO()
    im.resize((nw, nh), Image.LANCZOS).save(buf, "PNG")
    return buf.getvalue()


class LLM:
    def __init__(self, url: str = None, model: str = None):
        self.url = (url or config.OLLAMA_URL).rstrip("/")
        self.model = model or config.CHAT_MODEL
        self._models_cache = None

    # ── Health ───────────────────────────────────────────────────────────────
    def available(self) -> bool:
        try:
            return requests.get(self.url + "/api/version", timeout=2).status_code == 200
        except Exception:
            return False

    def models(self, refresh: bool = False) -> list:
        if self._models_cache is None or refresh:
            try:
                r = requests.get(self.url + "/api/tags", timeout=4)
                self._models_cache = [m["name"] for m in r.json().get("models", [])]
            except Exception:
                self._models_cache = []
        return self._models_cache

    def has_model(self, name: str) -> bool:
        names = self.models()
        return name in names or f"{name}:latest" in names or any(n.split(":")[0] == name for n in names)

    # ── Chat ─────────────────────────────────────────────────────────────────
    def chat(self, messages: list, tools: list = None, model: str = None, temperature: float = 0.6,
             num_ctx: int = None, timeout: int = None, options: dict = None) -> dict:
        """Returns the assistant message dict: {"role", "content", "tool_calls"?}."""
        body = {
            "model": model or self.model,
            "messages": messages,
            "stream": False,
            "keep_alive": config.KEEP_ALIVE,
            "options": {"temperature": temperature, "num_ctx": num_ctx or config.NUM_CTX, **(options or {})},
        }
        if tools:
            body["tools"] = tools
        try:
            r = requests.post(self.url + "/api/chat", json=body, timeout=timeout or config.LLM_TIMEOUT)
        except requests.ConnectionError:
            raise LLMError("Ollama isn't running. Start it with:  ollama serve")
        except requests.Timeout:
            raise LLMError("The model took too long to answer.")
        if r.status_code == 404:
            raise LLMError(f"Model '{body['model']}' isn't installed. Run:  ollama pull {body['model']}")
        if r.status_code != 200:
            raise LLMError(f"Ollama error {r.status_code}: {r.text[:200]}")
        return r.json().get("message", {"role": "assistant", "content": ""})

    def complete(self, prompt: str, system: str = None, model: str = None, temperature: float = 0.4,
                 num_ctx: int = None) -> str:
        msgs = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]
        return (self.chat(msgs, model=model, temperature=temperature, num_ctx=num_ctx).get("content") or "").strip()

    def _vision_call(self, prompt, images, model, temperature, options) -> str:
        enc = []
        for img in images:
            data = img if isinstance(img, (bytes, bytearray)) else open(img, "rb").read()
            enc.append(base64.b64encode(data).decode("ascii"))
        msg = {"role": "user", "content": prompt, "images": enc}
        return (self.chat([msg], model=model, temperature=temperature, timeout=240,
                          options=options).get("content") or "").strip()

    def vision(self, prompt: str, images: list, model: str = None, temperature: float = 0.2,
               options: dict = None, shrink: bool = True) -> str:
        """
        images: list of file paths or raw bytes. shrink=False keeps the exact pixels (detect_objects needs that,
        because its box coordinates are in the sent image's pixel space).
        """
        model = model or config.VISION_MODEL
        if not self.has_model(model):
            raise LLMError(f"The vision model '{model}' isn't installed. Run:  ollama pull {model}")
        if not vision_safe_mode():
            try:
                out = self._vision_call(prompt, images, model, temperature, options)
                if not looks_garbled(out):
                    return out
                reason = "garbled output: " + out[:40]
            except LLMError as e:
                if "repeat" not in str(e).lower():
                    raise
                reason = str(e)
            print(f"[LLM] The vision model gave garbage fully on the GPU ({reason[:80]}) — switching to safe mode "
                  f"({config.VISION_SAFE_GPU_LAYERS} GPU layers, image encoder on the CPU).")
            set_vision_safe_mode(True, reason)
        layers = getattr(config, "VISION_NUM_GPU", None)
        opts = {**(options or {}), "num_gpu": layers if layers is not None else config.VISION_SAFE_GPU_LAYERS}
        imgs = [_shrink_image(i) for i in images] if shrink else images
        try:
            out = self._vision_call(prompt, imgs, model, temperature, opts)
        except LLMError as e:
            if "repeat" in str(e).lower():
                raise LLMError("The vision model got stuck repeating itself on this picture. Try again, or ask a "
                               "more specific question.")
            raise
        if looks_garbled(out):
            raise LLMError("The vision model returned garbage. Restarting the PC usually fixes the GPU; until then "
                           "try again in a moment.")
        return out

    def warm_up(self):
        try:
            requests.post(self.url + "/api/generate",
                          json={"model": self.model, "prompt": "", "keep_alive": config.KEEP_ALIVE}, timeout=120)
        except Exception:
            pass
