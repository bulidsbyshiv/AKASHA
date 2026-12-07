"""
AKASHA — Ollama client (plain REST, so it doesn't break when the `ollama`
pip package changes its object types between versions).
"""

import base64
import os
import sys

import requests

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config


class LLMError(RuntimeError):
    pass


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

    def vision(self, prompt: str, images: list, model: str = None, temperature: float = 0.2,
               options: dict = None) -> str:
        """images: list of file paths or raw bytes."""
        model = model or config.VISION_MODEL
        if not self.has_model(model):
            raise LLMError(f"The vision model '{model}' isn't installed. Run:  ollama pull {model}")
        enc = []
        for img in images:
            data = img if isinstance(img, (bytes, bytearray)) else open(img, "rb").read()
            enc.append(base64.b64encode(data).decode("ascii"))
        msg = {"role": "user", "content": prompt, "images": enc}
        return (self.chat([msg], model=model, temperature=temperature, timeout=180,
                          options=options).get("content") or "").strip()

    def warm_up(self):
        try:
            requests.post(self.url + "/api/generate",
                          json={"model": self.model, "prompt": "", "keep_alive": config.KEEP_ALIVE}, timeout=120)
        except Exception:
            pass
