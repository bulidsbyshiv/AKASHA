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
.venv\Scripts\python scripts\voice_test.py             # mic → STT (GPU probe) → wake word → TTS, step by step
.venv\Scripts\python scripts\doctor.py --full          # checks deps, Ollama, models, mic, TTS, STT
.venv\Scripts\python scripts\live_test.py              # 30 real-LLM scenarios -> data\live_test_report.txt
.venv\Scripts\python -m unittest tests.test_akasha -v  # 28 offline tests (FakeLLM, no Ollama)
```

## v2.1 (6 Dec 2026), fixes from the first real-PC run
- Intents: WhatsApp contact parsing; "open X in brave", "open brave and search …" (+ follow-up question);
  "open my games folder" (`find_folders`); alarms/timers with typos; battery-only stats; "save it on desktop"
  (`save_last`, uses Notepad's Save As and verifies the file); "again"; follow-up slots (`pipeline.awaiting`).
- Honesty: `core/agent.py::unbacked_claims` checks each claim against the tools that actually ran
  ("Saved to Desktop" needs `save_file`). Challenged once, then replaced with `HONEST_FALLBACK`. JSON tool calls
  written as text are executed and stripped. `TOOL_RULES` is added to the system prompt.
- Windows: launched apps/folders are brought to the front (`winapi.wait_and_focus`). AKASHA minimises its own
  window during `describe_screen`, which now uses a neutral prompt.
- Voice: `stt._probe_cuda` tests Whisper on the GPU in a subprocess (RTX 50xx/cuDNN crashes), with CPU fallback;
  mic sample-rate fallback; adaptive threshold; what it heard and any errors are shown in the UI; `scripts/voice_test.py`.
- Merged on the PC (6 Dec) with the local Windows fixes that weren't in the patch: the source/confirm honesty
  guards ("(Not verified online …)"), force-close, verified window focus (`focus_window` ignores AKASHA's own
  window), `open_file` refusing to run programs without confirmation, the Devanagari→Roman rewrite and the
  hidden-Ollama launcher.

## Status / what to do next
- Verified on Linux: 28/28 unit tests, 74/74 on `tests/emotion_testset.json`, API smoke tests, everything compiles.
- **Confirmed working on the real PC (6 Dec):** reading notifications, system stats, locking, opening Notepad and typing, the vision model (after `ollama pull`), Ollama chat.
- **After the v2.1 merge (6 Dec, real PC):** 28/28 unit tests; `live_test.py` 25/25 with the 5 Notepad scenarios
  skipped (the user's Notepad has unsaved tabs, so don't let tests drive or close Notepad); `describe_screen` with
  the vision model; every API endpoint the UI uses (`/tools` now lists 42); `launch_akasha.bat` start and clean shutdown.
- **Not yet confirmed on Windows:** the v2.1 fixes, WhatsApp sending, edge-tts, Whisper/mic/wake word (hands-free didn't work; run `voice_test.py`), web search.
- Next steps:
  1. `pip install -r requirements.txt`, then `ollama pull` both models.
  2. Run `doctor.py --full` and fix every ❌.
  3. Run `live_test.py`, read `data\live_test_report.txt` and fix the failing scenarios.
  4. Run `voice_test.py`, then rehearse the 19-step demo in `SETUP_AND_DEMO.md` §3.
- Don't send the admin password to the LLM or write it to logs. Destructive commands stay BLOCKED even for admin.
