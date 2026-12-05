# AKASHA — notes for Claude Code

AKASHA is a Windows voice/text assistant ("like Jarvis") by team Panchtantra AI, built as a final-year college project.
**The showcase is Monday 7 Dec 2026.** Prioritise making the demo commands in `SETUP_AND_DEMO.md` §3 work reliably on this PC over adding features.

## Stack
- Python 3 + FastAPI backend (`akasha_core/api/main.py`, port 8000, localhost only)
- Ollama: chat model `qwen2.5:7b`, vision model `qwen2.5vl:3b` (REST client in `akasha_core/core/llm.py`)
- ChromaDB memory (`core/memory_system.py`, falls back to RAM if chromadb fails)
- Voice: edge-tts (falls back to pyttsx3) + faster-whisper, wake word "Akasha" (`akasha_core/voice/`)
- Electron UI: `akasha_electron/ui/index.html`
- Launcher: `scripts/launch_akasha.bat`

## v2 architecture (rewritten 5 Dec 2026)
Request flow in `akasha_core/main.py` → `AKASHAPipeline.chat(message, source)`:
admin password step → admin login/logout → pending yes/no confirmation → emotion detection + mood update →
special commands → **fast intents** (`core/intents.py`, regex, Hinglish, no LLM) → **LLM agent** (`core/agent.py`, Ollama tool calling).

- **Tools:** `akasha_core/tools/`. Register a tool with the `@tool(...)` decorator in `tools/base.py`. The fast intents and the LLM agent share one registry of 40 tools. `core/agent.py::select_tools` sends the LLM only the 3–14 tools relevant to each message.
- **Security:** `akasha_core/security/`. `policy.decide()` returns allow / confirm / deny (tiers SAFE / CONFIRM / ADMIN / BLOCKED). The admin password is stored as a PBKDF2 hash in `data/admin_auth.json` (set with `scripts/set_admin_password.py`). Every action goes to the audit log at `data/security_audit.log`.
- **Honesty guard:** if the LLM claims it did something without calling a tool, it is challenged (`CLAIM_RE` in `core/agent.py`). Tools must report what really happened, never fake success.
- **Emotion/mood:** `core/emotion_detector.py` (offline rules: negation, intensifiers, sarcasm, Hinglish) and `personality/mood_vector.py` (PAD-model mood vector per user; decays toward a baseline; apologies restore warmth and patience).
- **Screen awareness:** `awareness/screen_watcher.py` shows a "need help with your code?" toast after N minutes in an editor. Clicking "Help me" sends a screenshot to the vision model.
- **Windows helpers:** `tools/winapi.py`, using ctypes `SendInput` (Unicode typing), window focus, toasts (win11toast, with a PowerShell fallback) and MCI audio.

## Conventions
- All settings live in `akasha_core/config.py`. `data/settings.json` overrides them (e.g. `{"WATCHER_CODING_MINUTES": 1}` for the demo). The `AKASHA_DATA_DIR` env var redirects `data/`, which the tests use.
- Modules do `sys.path.insert(0, <akasha_core>)` and then `import config` / `from tools.base import ...`. Keep this pattern.
- Keep the public API: `AKASHAPipeline(user_id, use_real_models)`, `.chat()`, `.get_greeting()`, `.mood`, `.is_admin`.

## Commands (PowerShell, repo root)
```
.venv\Scripts\python scripts\doctor.py --full          # checks deps, Ollama, models, mic, TTS, STT
.venv\Scripts\python scripts\live_test.py              # 22 real-LLM scenarios -> data\live_test_report.txt
.venv\Scripts\python -m unittest tests.test_akasha -v  # 16 offline tests (FakeLLM, no Ollama)
```

## Status / what to do next
- Verified on Linux: 16/16 unit tests, 74/74 on `tests/emotion_testset.json`, API smoke tests, everything compiles.
- **Never tested on real Windows yet:** app open/close, typing, toasts, notification reading (`wpndatabase.db`), WhatsApp, edge-tts, Whisper/mic/wake word, vision model, web search, real Ollama tool-calling.
- Next steps:
  1. `pip install -r requirements.txt`, then `ollama pull` both models.
  2. Run `doctor.py --full` and fix every ❌.
  3. Run `live_test.py`, read `data\live_test_report.txt` and fix the failing scenarios.
  4. Rehearse the 16-step demo in `SETUP_AND_DEMO.md` §3.
- Don't send the admin password to the LLM or write it to logs. Destructive commands stay BLOCKED even for admin.
