"""
AKASHA tools package. Importing it registers every tool in tools.base.REGISTRY.
A module that fails to import (missing optional dependency) is skipped, not fatal.
"""

import importlib

LOAD_ERRORS = {}

for _mod in ("apps", "web", "files", "documents", "images", "system", "communication", "status"):
    try:
        importlib.import_module(f"tools.{_mod}")
    except Exception as e:                       # pragma: no cover
        LOAD_ERRORS[_mod] = f"{e.__class__.__name__}: {e}"
        print(f"[Tools] Skipped tools.{_mod}: {e}")

from tools.base import REGISTRY, ToolResult, ToolContext, execute, schemas, get  # noqa: E402,F401
