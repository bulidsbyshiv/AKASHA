"""
AKASHA — Tool registry.

One registry feeds BOTH paths:
  • fast intents (regex shortcuts, no LLM, instant)
  • the LLM agent (Ollama tool-calling)
so an action behaves identically whichever way it was triggered, and every
call passes through the same security policy.

Define a tool:

    @tool("open_app", "Open an application or website.",
          params={"app_name": ("string", "App name or URL")})
    def open_app(args, ctx):
        ...
        return ToolResult(True, "Chrome is open.")      # or just return a string
"""

import json
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

SAFE, CONFIRM, ADMIN, BLOCKED = "safe", "confirm", "admin", "blocked"


@dataclass
class ToolResult:
    ok: bool
    output: str
    data: dict = field(default_factory=dict)


@dataclass
class ToolContext:
    user_id: str = "guest"
    is_admin: bool = False
    pipeline: Any = None                       # AKASHAPipeline (for memory, llm, events)
    emit: Optional[Callable[[dict], None]] = None

    def event(self, kind: str, text: str, **extra):
        if self.emit:
            try:
                self.emit({"kind": kind, "text": text, **extra})
            except Exception:
                pass

    @property
    def llm(self):
        return getattr(self.pipeline, "llm", None)

    @property
    def memory(self):
        return getattr(self.pipeline, "memory", None)


@dataclass
class Tool:
    name: str
    description: str
    params: dict
    required: list
    handler: Callable
    risk: str = SAFE
    always_confirm: bool = False               # confirm even for admin (irreversible / outward)
    summary: Optional[Callable[[dict], str]] = None
    risk_fn: Optional[Callable[[dict], str]] = None
    llm_visible: bool = True                   # hide some tools from the LLM (intent-only)

    def schema(self) -> dict:
        props = {}
        for pname, spec in self.params.items():
            ptype, pdesc = spec[0], spec[1]
            p = {"type": ptype, "description": pdesc}
            if len(spec) > 2 and spec[2]:
                p["enum"] = list(spec[2])
            props[pname] = p
        return {"type": "function", "function": {
            "name": self.name, "description": self.description,
            "parameters": {"type": "object", "properties": props, "required": self.required}}}

    def describe_action(self, args: dict) -> str:
        if self.summary:
            try:
                return self.summary(args)
            except Exception:
                pass
        return f"{self.name} {json.dumps(args, ensure_ascii=False)[:150]}"


REGISTRY: dict = {}


def tool(name: str, description: str, params: dict = None, required: list = None,
         risk: str = SAFE, always_confirm: bool = False, summary=None, risk_fn=None,
         llm_visible: bool = True):
    params = params or {}

    def deco(fn):
        REGISTRY[name] = Tool(name=name, description=description, params=params,
                              required=list(params.keys()) if required is None else required,
                              handler=fn, risk=risk, always_confirm=always_confirm,
                              summary=summary, risk_fn=risk_fn, llm_visible=llm_visible)
        return fn
    return deco


def get(name: str) -> Optional[Tool]:
    return REGISTRY.get(name)


def schemas() -> list:
    return [t.schema() for t in REGISTRY.values() if t.llm_visible]


def execute(name: str, args: dict, ctx: ToolContext) -> ToolResult:
    """Run a tool WITHOUT the security check (the pipeline checks first)."""
    t = REGISTRY.get(name)
    if not t:
        return ToolResult(False, f"Unknown tool '{name}'.")
    if not isinstance(args, dict):
        try:
            args = json.loads(args) if args else {}
        except Exception:
            args = {}
    try:
        res = t.handler(args, ctx)
    except Exception as e:
        cls = e.__class__.__name__
        if cls == "NotWindowsError":
            return ToolResult(False, str(e))
        return ToolResult(False, f"{name} failed: {e}")
    if isinstance(res, ToolResult):
        return res
    return ToolResult(True, str(res))
