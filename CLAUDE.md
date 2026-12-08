# AKASHA — notes for Claude Code

AKASHA is a Windows voice/text assistant ("like Jarvis") by team Panchtantra AI, built as a final-year college project.
**The showcase is Monday 7 Dec 2026.** Prioritise making the demo commands in `SETUP_AND_DEMO.md` §3 work reliably on this PC over adding features.

## Stack
- Python 3 + FastAPI backend (`akasha_core/api/main.py`, port 8000, localhost only)
- Ollama: chat model `qwen2.5:7b`, vision model `qwen2.5vl:3b` (REST client in `akasha_core/core/llm.py`)
- ChromaDB memory (`core/memory_system.py`, falls back to RAM if chromadb fails)
- Voice: edge-tts (falls back to pyttsx3) + faster-whisper, wake word "Akasha" (`akasha_core/voice/`); hands-free = **Akashvani mode**
- Images: Stable Diffusion `stabilityai/sd-turbo` via `diffusers` on the CPU (`tools/images.py`; one-time download `scripts/get_image_model.py`)
- Electron UI: `akasha_electron/ui/index.html`
- Launcher: `scripts/launch_akasha.bat`

## v2 architecture (rewritten 5 Dec 2026)
Request flow in `akasha_core/main.py` → `AKASHAPipeline.chat(message, source)`:
admin password step → admin login/logout → pending yes/no confirmation → emotion detection + mood update →
special commands → **fast intents** (`core/intents.py`, regex, Hinglish, no LLM) → **LLM agent** (`core/agent.py`, Ollama tool calling).

- **Tools:** `akasha_core/tools/`. Register a tool with the `@tool(...)` decorator in `tools/base.py`. The fast intents and the LLM agent share one registry of 47 tools. `core/agent.py::select_tools` sends the LLM only the 3–14 tools relevant to each message.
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
.venv\Scripts\python -m unittest tests.test_akasha -v  # 93 offline tests (FakeLLM, no Ollama)
.venv\Scripts\python scripts\get_image_model.py      # one-time sd-turbo download (~2.6 GB) + readiness check
.venv\Scripts\python scripts\get_face_models.py      # one-time face models (~37 MB) for Settings → Faces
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

## v2.2 (7 Dec 2026): images, Akashvani mode, picture honesty
- `tools/images.py`: `detect_objects` (Qwen2.5-VL grounding → boxes drawn on a copy), `generate_image` and
  `edit_image` (sd-turbo txt2img / img2img, 512 px, 2 steps, Hinglish prompts translated, NSFW prompts blocked,
  never overwrites the original); `describe_image` now defaults to the last image. Pictures go to `Pictures\AKASHA`
  (`IMAGES_DIR`, `data/images` under `AKASHA_DATA_DIR`). `pipeline.last_image` = the last picture made/uploaded.
- Ollama rescales images for Qwen2.5-VL, and the box coordinates are in that space, so `smart_size` pre-resizes
  (multiples of 28, ~0.8–1 MP) and boxes are scaled back. Use `repeat_penalty` ("token repeat limit" errors otherwise).
- sd-turbo img2img (2–3 steps) mostly copies the input's look, so `_prep_for_style` pre-shapes the input per style
  (greyscale+edges for sketch, posterize for anime, blur+paper white for watercolour, median for oil, darken+blue
  for night, greyscale for black and white) with a tuned strength and extra prompt words; "colour" → "color".
- API: `ChatResponse.images`, `GET /image?path=` (serves only image files inside the images/uploads/screenshots
  dirs), `POST /upload/image`. UI: inline pictures, click to zoom, 📎 / drag-drop / paste upload.
- Honesty: `tools.images.model_facts()` goes into the system prompt (the chat model is text-only, the vision model
  only looks). Capability questions are answered by a fast intent. `CLAIMS` in `core/agent.py` also catches
  "generated/drew", "here's your wallpaper", markdown `![…](…)` embeds (always stripped from replies), fake
  "issue generating" attempts and "I'll generate the image now" promises. If the model still insists after the
  challenge and the user asked to make a picture (`WANTS_PICTURE_RE`), `Agent._make_picture` runs `generate_image`
  for real. If other tools did succeed, the fallback reports their real results instead of "I didn't do that".
  An empty LLM reply is retried once.
- Voice: hands-free renamed **Akashvani mode** (आकाशवाणी). A 0.5 s pre-roll so the wake word isn't clipped; the
  "mic is silent" warning only fires after 12 s of near-zero peak (the Realtek mic's noise gate zeroes quiet rooms).
  On this PC Whisper runs on the CPU (the GPU lacks `cublas64_12.dll`). The mic's echo cancellation removes the
  laptop's own speaker output, so test Akashvani with a real voice, not by playing TTS at it.
  edge-tts is capped at `TTS_EDGE_TIMEOUT` (5 s + 1 s/100 chars; one reply took 11.6 s on slow Wi-Fi), then
  the offline SAPI voice (0.2 s) is used for `TTS_EDGE_RETRY_AFTER` (60 s).
- Pins: `huggingface-hub>=1.32,<2.0` (2.x breaks transformers/tokenizers). Downloads on this PC need
  `HF_HUB_DISABLE_XET=1` (set by `get_image_model.py`).

## v2.2.1 (7 Dec 2026, evening): fixes from the real-PC run
- **Vision safe mode** (`core/llm.py`): on the RTX 5050 the vision model, fully on the GPU, sometimes outputs
  only "@@@@" (Ollama: "token repeat limit reached") for every image, while text is fine; unloading doesn't
  help, and it's intermittent. `LLM.vision` detects it, retries with `num_gpu=VISION_SAFE_GPU_LAYERS` (image
  encoder on the CPU, ~15 s; big images shrunk to ~1008 px, except `detect_objects` which passes
  `shrink=False`) and remembers it in `data/vision_gpu_state.json` for `VISION_SAFE_HOURS`. `doctor.py` tests it.
- Typos: letters typed 3+ times collapse ("screeen"), punctuation no longer hides a typo ("scren?").
  `select_tools` uses the same fixes. "which window is open" / "what am I looking at" → `describe_screen`.
- Honesty: template placeholders ("[Title … will be displayed here]") and "I ran/I'll run the script"
  without a tool are claims; code nobody asked for (`WANTS_CODE_RE`) is redirected to a real tool once.
- Voice follow-ups: `main.clean_slot_answer` strips command words ("In YouTube, search BBS." → "BBS");
  `intents.CORRECTION_RE` turns "Sorry, I said search BBS in YouTube" back into the command.

## v2.2.2 (7 Dec 2026, night): fixes from the test pack dry run
- `test_pack/` holds files with known contents (résumé PDF, notes DOCX, slides PPTX, budget CSV, `buggy_code.py`,
  shapes and desk pictures) and `TEST_CHECKLIST.md` (command → expected answer → failure signs).
- Weather: wttr.in sends HTML to browser User-Agents, so it is now asked as `curl`, HTML is never passed on, and
  Open-Meteo is the fallback.
- Files:
  - `files.table_facts` computes exact CSV totals, averages, highest/lowest rows and per-category sums.
    The 7B model had added 8 numbers up to 4,564 instead of 2,784.
  - `documents.answer_from_text` answers a question about a document directly ("The document doesn't say" if absent).
  - Intents: "… according to <file>", "<question> … X.csv", "read X.csv and tell me …",
    "summarize X focusing on/about Y", follow-ups about the last document ("what is his CGPA?",
    `pipeline.last_doc`), "open X.pptx" → `open_file`, "remember that …" → `remember_fact`, and
    "5 minute baad yaad dilana X".
  - A TOOL_RULES line bans invented file contents.
- Honesty: "Remembered…/I'll remember" without `remember_fact` is a claim.
- Pictures:
  - A question about a just-shared picture goes to `describe_image`.
  - `detect_objects` uses Qwen2.5-VL's own grounding prompts ("Locate every circle … output the bbox coordinates
    in JSON format") with **no repeat_penalty**. The penalty suppressed repeated boxes: it found 2 of 3 circles and
    1 desk object labelled "distinct". The penalty is now only a retry for loops.
  - Targeted counts are cross-checked with a plain "how many" question.
  - After detection, "this image" stays the original, not the boxed copy.

## v2.2.3 (7 Dec 2026, night): fixes from the user's real Akashvani session
- Voice:
  - Long replies switched to the male robotic offline voice because one edge-tts call for 450 characters took
    10 s. `tts._edge_parallel` now fetches sentences at the same time (3.4 s; the MP3 parts are joined). The
    offline fallback uses a female voice (`TTS_OFFLINE_VOICES`, Zira on this PC).
  - `split_wake` keeps the command's punctuation, so spoken lists can be split.
  - `SLEEP_WORDS` ignores punctuation.
- Typing: Win11 Notepad's autocorrect garbled key-by-key Hinglish. `winapi.insert_text` puts the text into
  Edit/RichEdit controls with EM_REPLACESEL, a few words at a time (checked: the length must grow, else it falls
  back to keys). `_compose` writes in the language of the request.
- Intents:
  - `_spoken_fixes`: "x underscore y dot pptx" → `x_y.pptx`, "Let the timer" → "set the timer", number words
    before units, "half an hour".
  - A bare "my documents folder" → `open_folder`.
  - Time and date asked together are answered together.
- `AKASHAPipeline._multi_commands`: a message that splits (on `, ; · |`, sentence ends, "then/phir") into 2+ known
  commands runs them in order. Parts that aren't commands are named, not guessed. It stops at a new yes/no or
  follow-up question.

## v2.3 (8 Dec 2026): mission-control UI with the Akashvani orb
- `akasha_electron/ui/index.html` is now three columns. Left: profile, mode switches (Akashvani, speak replies,
  screen watcher) and commands to try. Centre: the chat, with a large orb above it in Akashvani mode (states
  listening / transcribing / thinking / speaking, size follows the mic level; `setOrb`) and a mini orb in the top
  bar. Right ("live panel"): mood bars, session counts, the memories the last reply used, and "What AKASHA did"
  (each tool with its real risk, refusals with the reason, pending yes/no; `logTurn`). Under 1180 px the live
  panel slides in from a top-bar button; under 820 px the left column hides. The splash screen is unchanged.
- All reply text is still set with `textContent`. The chat box masks the admin password (`awaiting_password`)
  and the chat shows it as dots.
- Backend additions for the panel: `policy.Decision.risk` (risk worked out for the arguments, so `run ipconfig`
  shows as safe), actions carry `risk`, `reason` (refusals) and `confirmed` (ran after "yes"); replies carry
  `memories` (`MemorySystem.last_recalled`) and `awaiting_password`; hands-free `voice` events carry the same.
  Tests: `TestLivePanel8Dec`.

## v2.4 (8 Dec 2026): previous chats, settings, greeting, Akashvani follow-up fix
- **Akashvani follow-ups** (`voice/assistant.py`): the "no wake word needed" window is now checked against when
  the user STARTED speaking (`_phrase_start`, queued with the audio), not after Whisper finished. Live 8 Dec a
  5-second follow-up started inside the 10 s window was rejected with "start with Akasha…". `FOLLOWUP_GRACE`
  (0.6 s) forgives a short pause; `status()["awake"]` stays true while you finish a sentence; a sentence cut at
  `MAX_PHRASE` keeps its start. Tests: `TestAkashvaniFollowup8Dec`.
- **Previous chats:** every saved message carries `chat_id` (`pipeline.chat_id`, `new_chat_id()`).
  `chat_history.list_chats` / `get_chat` group them (old messages without an id are split at 30-minute gaps,
  ids like `t20261207201703`). `pipeline.new_chat()` / `resume_chat(id)` reset the context (pending yes/no,
  follow-up slot, half-finished admin login) and resume rebuilds `conversation_history` from the last 30 turns.
  API: `GET /chats/{user}`, `POST /chats/{user}/new`, `POST /chats/{user}/{id}/resume`; replies carry `chat_id`.
- **Nickname:** `MemorySystem.get_nickname` / `set_nickname` (profile JSON, max 30 chars, brackets/quotes/control
  characters stripped); `get_profile_summary` tells the LLM "Likes to be called: …". API `GET/POST /settings/{user}`.
  Tests: `TestChatsAndSettings8Dec`.
- **UI** (`index.html`, splash unchanged): left column = New chat, modes, previous chats (Today / Yesterday / This
  week / Earlier; click to continue), and you (opens Settings). ⚙ Settings: nickname, profile (moved here), text
  size, animations (Full / Calm), live panel (Show / Hide); the last three live in `localStorage` (`akasha_prefs`).
  A Gemini-style greeting ("Good evening, <nickname>" + 4 random suggestion cards) on every open and new chat.
  Animations: starfield + aurora behind the chat, entrance animations, word-by-word replies, a Claude-Code-style
  "✻ Thinking… (3s)" indicator. The Akashvani orb is a canvas liquid blob (`orbFrame`) that follows the mic level,
  turns violet with orbiting sparks while thinking and sends out rings while speaking. All colours are CSS
  variables in the `/* ══ APP (v2.4` block (`--orb-*` for the orb), so a colour scheme is one block to change.
- **Colour scheme "Royal akash"** (chosen by the user 8 Dec): midnight blue `#070B1A`, gold `#D4A23A` / `#F5D27A`,
  sky-blue accent `#8EC5FF` (`--violet`), dark text on gold (`--on-accent`). The shared names (`--orange` …) are
  overridden only inside `#app, .modal`, so the splash keeps its original saffron colours (don't change the splash).

## v2.4.1 (8 Dec 2026, morning): fixes from the user's real session
- **"Open it"** (`main._after_tool`, `MAKES_FILE`): the file a tool made or saved (save_file, generate_image,
  screenshot, …) becomes "it". `pipeline.recent_files` (newest first) answers "open that txt file" / "open the
  picture" (`intents.recent_of_kind`). Opening search result 2 no longer wipes the result list.
  "(hey) in notepad write X and save in downloads (folder)" is a fast `open_and_write`.
- **Hinglish:** AKASHA is female. The prompt says so, and `HinglishPolisher.feminine` turns first-person forms
  ("sakta hoon", "karunga", "सकता हूं") feminine. Until 8 Dec the polisher did the opposite.
  - The few-shots (`hinglish_examples.json`, first 6, shown as style examples only for Hinglish input) no longer
    teach invented PC facts or fake "Done!" claims.
  - More `HINGLISH_MARKERS`: "tumhe hindi nahi aati" was treated as English.
  - A Devanagari reply to Roman input is always rewritten. The agent runs at temperature 0.45 for Hinglish.
  - "mood off" counts as sad.
  - qwen2.5:7b's Hindi is still weak; a stronger Hindi model would be the real fix.
- **Honesty:**
  - Small talk (no tool group matches) with a made-up "I did X": the claim sentences are dropped
    (`drop_claims`), not replaced with `HONEST_FALLBACK`.
  - `AFTER_MODAL` skips ability lists ("reminders set karna").
  - "Password changed" is always a claim.
- **Admin password:**
  - "change (the admin) password" starts AKASHA's own masked flow: current → new (≥ 8 characters) → repeat →
    `auth.set_password`, then logout. The password text is never logged, sent to the LLM or saved
    (`[password — redacted]`). The flow is refused by voice.
  - "are you sure the admin is speaking?" is answered from the real login state.
  - The Shivansh profile text no longer tells the LLM he is a verified admin unless he is (`ADMIN STATUS`).
- **Windows Update + status report** (`tools/status.py`, 47 tools in total):
  - `check_windows_update` uses the Windows Update Agent COM API, read-only. It works from Windows' last scan
    (~5–10 s; `online` asks Microsoft's servers) and the result is cached for 30 min. `action=open` opens Settings.
  - `status_report` ("what's the update on my system", "status report", "system ka haal") gathers battery,
    CPU/RAM/GPU, disk, Windows Update, notifications, reminders and weather in parallel (14 s budget), with a
    "Heads-up" line for problems.
- **Speech** (`tts.clean_for_speech`):
  - Lines starting with `▸` are never spoken. Run-command confirmations show the command on those lines.
  - Paths become friendly file names, long inline commands and hex IDs are skipped, and line breaks become pauses.
- **Replies:** `friendly_name` / `short_dir` in `tools/base.py`: "Opened wallpaper_of_a_llama.png (from Pictures › AKASHA)".
- **Live panel:**
  - Four tiles with tooltips: messages, tools used, asked you, blocked.
  - The top bar's tool progress text is cleared after each reply.
- Tests: `TestRealRunFixes8Dec`, `TestAdminPasswordChange8Dec` (78 in total).

## v2.5 (8 Dec 2026, night): gesture control through the policy
- Sir's requirement for Mon 14 Dec. The old `gesture_server.py` fired after 5 frames (~0.17 s) and called pyautogui
  straight from the camera callback (Ctrl+Tab, scroll, Win+Up/Down): no policy, no audit log, and waving switched tabs.
- `gesture/gesture_logic.py`: a pure state machine (no camera, replay-testable). Hold 0.4–0.6 s, hysteresis
  (start ≥ 0.70, keep ≥ 0.50, 0.15 s flicker allowed), the hand must be still, release before the same gesture fires
  again, 1 s cooldown. Swipes only after ✌ arms them (20 s, ✊ disarms), return stroke ignored for 2 s, a hand
  that vanishes and reappears is a jump, not a swipe (`TRACK_GAP_S`).
  ✋ stop speaking · 👍 yes · 👎 no · 🤟 listen (starts Akashvani) · ✌ swipe mode · ← next / → previous.
- `gesture_server.py` only detects: real monotonic timestamps, preview window off (`--preview`), face overlay only with
  `--face` (display only, never admin), every 3rd frame when no hand for 2 s. A fire is POSTed to `/gesture`; every fire
  goes to `data/gesture_log.csv` (recognition + round-trip ms); `--record FILE` saves every frame for evaluation.
- `AKASHAPipeline.gesture()`: stop → `winapi.stop_audio()` (`play_audio` is now interruptible; no lock, so it works
  mid-reply); next/previous → the `press_keys` tool (never into AKASHA's own window); yes/no → `_resolve_pending`.
  `policy.gesture_can_approve`: 👎 cancels anything, 👍 approves only `GESTURE_APPROVABLE` (delete_file = Recycle Bin,
  sleep_pc). Never commands/code, WhatsApp, power, admin actions, or while a password is awaited. Every gesture is
  audited with `source=gesture`; `_resolve_pending` audits its source too.
- UI: "Gestures" switch (camera off until switched on), red camera dot in the top bar, a live hand view with a hold
  ring above the input (WebSocket ws://localhost:8765), events `gesture` / `gesture_reply` in the chat and the live
  panel; ✋ also stops the window's own read-aloud. `main.js` sends camera events to both windows; the gesture panel
  cards now show the real actions.
- **This PC:** Windows "Let desktop apps access your camera" was OFF (since 5 Oct), so OpenCV couldn't open the ASUS FHD
  webcam; switched on 8 Dec with the user's OK. The server and `doctor.py` now detect and explain it. The gesture process
  writes UTF-8 (cp1252 turned "→" into "→" in the chat) and silences OpenCV's own "[ERROR] obsensor" probe lines.
- **First real-webcam run (8 Dec, 640×480 at ~20 fps, dim room):** ✋ 👍 👎 🤟 ✌ all fired (confidence 0.80–0.94,
  recognition ≤ 16 ms, replaying the recording reproduced every fire), but no swipe was caught: fast hands blurred and
  vanished for seconds, the hand sat near the left edge, and every-3rd-frame idle mode thinned what was left. Tuned from
  the recording: swipe 0.12 in 0.5 s, dropouts up to 0.25 s, swipes that leave the picture at an edge count, every frame
  is analysed in swipe mode, ✋ hold 0.5 s, the same command can't repeat within 4 s, 🤟 starts at 0.65. Replayed, the
  run now gives one fire per static gesture and 4 swipes (2 next, 2 previous).
- **Live in the app after the tuning (8 Dec, 22:58–23:18):** every static gesture fired with the right reply (backend
  1–110 ms); ~20 swipes in the Photos app each moved exactly one picture the right way (the window title before each
  key confirms it). Fixes from that run: a return stroke 1 s after a swipe fired the opposite swipe → ignored for 2 s;
  ✌ while already in swipe mode just extends it quietly; swipes are refused while Snipping Tool's "Recording toolbar"
  (or Game Bar) is in front (`winapi.is_overlay_window`). An open palm held still before a swipe sometimes fires ✋
  (harmless: it only stops speech, shown in the live panel, not the chat). Still to check live: 👍 approving a delete.
  Tests: `TestGestures8Dec` (86 in total).

## v2.6 (8 Dec 2026, night): faces on the webcam, the owner's face unlocks admin
- The webcam recognises people and greets them by nickname. **The owner's face also switches admin mode on**
  (`FACE_UNLOCKS_ADMIN`, the user's choice on 8 Dec after being told a photo of the owner could do it too). Limits:
  only the face added with "This is me" (role owner; team faces only get a hello), a stricter match
  (`FACE_ADMIN_MATCH` 0.55 vs 0.42 for hello, the median of the last checks), it locks when the owner is out of view
  for `FACE_ADMIN_AWAY_S` (60 s; `_check_face_admin`, also run on every `/events` poll), audited as
  `admin_login_ok detail="face: <name>" score=…`, and the password still works ("admin login with password" never
  uses the face). It unlocks when the owner arrives at the camera, or on "admin login" while the owner is in view.
- `/face/event` needs the `X-Akasha-Camera` header = `data/camera.key` (created once by whichever side starts first,
  `core/faces.camera_key`): the API allows any origin, so without it a web page could fake the owner's face.
- **Windows Hello was tried and dropped (8 Dec):** "admin login" through the WinRT `UserConsentVerifier` (PowerShell)
  waited 60 s and timed out in the real app (its window didn't show up in front of AKASHA). The user chose to leave
  it out, so `security/windows_hello.py` was deleted.
- **Webcam faces:** OpenCV YuNet (detect) + SFace (128 numbers per face) from OpenCV's model zoo
  (`scripts/get_face_models.py`, ≈37 MB, git-ignored). `gesture/face_logic.py` is the pure part (cosine match ≥ 0.42
  and 0.06 better than the next person, 3 checks before someone counts as here, `FaceTracker` arrived/left).
  `gesture/face_id.py` wraps OpenCV and reads `data/faces/faces.json`. The camera process runs ~3 face checks a
  second in its own thread (≈10 ms each) and POSTs `/face/event` (arrived / left / here heartbeat / off).
  `pipeline.face_event` greets known people by nickname (the owner's Settings nickname wins), at most every
  `FACE_GREET_GAP_S`; "who am I?" / "can you see me?" (`WHO_AM_I_RE`) is answered from what the camera sees.
  Replaces `face_auth.py` (Haar + LBPH, admin-only, never enrolled; deleted).
- **Adding faces (admin only):** ⚙ Settings → Faces → name, optional nickname, "This is me" → the UI gets a one-time
  token from `/faces/enroll/start` (403 unless admin), sends it to the camera process over the WebSocket, which takes
  8 good pictures (one face, close enough, not identical) and POSTs only their numbers to `/faces/enroll`.
  `core/faces.py` stores them (never a photo), refuses a face that already belongs to someone else, same name = retake.
  `DELETE /faces/{id}` (admin). All changes audited (`face_added`, `face_removed`, …).
- UI: face boxes with names in the hand view, a 👤 chip in the top bar, greetings in the chat (spoken by Akashvani or
  with "speak replies"), "Recognise faces" On/Off (WebSocket `face_id`). `doctor.py` checks both face models.
- **Checked on this PC (8 Dec):** live webcam: the user's face in 18/18
  frames, 10 ms per check, same-person similarity 0.79–0.89 vs 0.03 random. YuNet scored the face only 0.87–0.88 in
  the dim room, so the add-a-face limits are 0.80 / 11 % width. Sandbox end-to-end (temp data dir, port 8077):
  403 before admin → login → 8 pictures in ~2 s → recognised at 0.96 → "Good evening, Test Person! 👋" → "who am I?".
  Second run with face unlock: "admin logout" → "admin login" → admin ON from the face (0.98), no password; a faked
  `/face/event` without the camera key → 403.
  **Not yet tried in the real app:** adding the real team's faces in ⚙ Settings → Faces.
  Tests: `TestFaces8Dec` (92 in total).
- 9 Dec: after the 2nd wrong admin password (and while locked) the reply points to `scripts/set_admin_password.py`
  (`auth.FORGOT_HINT`; the user had forgotten the password and was stuck). 93 tests.
- 9 Dec: the gesture view shows the real camera picture (it only drew the skeleton and face boxes before). The camera
  process sends a 320 px mirrored JPEG ~10 times a second as a binary WebSocket message, only to a client that sent
  `video {value: true}` (Settings → Faces → "Camera picture" Show / Hide, `prefs.campic`); a frame is skipped while
  the last one is still being sent or drawn. **The WebSocket now refuses web pages** (`_check_origin`,
  `ALLOWED_ORIGINS` = no Origin or `file://`; not "null", which any site's sandboxed iframe can send): before this,
  any web page could open ws://localhost:8765 and read hand points and face names. Checked: Electron's file:// pages
  send `Origin: file://`; https / http://localhost / null origins get 403; 10.2 pictures/s at 5.5 KB on this webcam.

## Status / what to do next
- Verified on Linux: 28/28 unit tests, 74/74 on `tests/emotion_testset.json`, API smoke tests, everything compiles.
- **Confirmed working on the real PC (6 Dec):** reading notifications, system stats, locking, opening Notepad and typing, the vision model (after `ollama pull`), Ollama chat.
- **After the v2.1 merge (6 Dec, real PC):** 28/28 unit tests; `live_test.py` 25/25 with the 5 Notepad scenarios
  skipped (the user's Notepad has unsaved tabs, so don't let tests drive or close Notepad); `describe_screen` with
  the vision model; every API endpoint the UI uses (`/tools` now lists 42); `launch_akasha.bat` start and clean shutdown.
- **v2.2 on the real PC (7 Dec):** 36/36 unit tests; real-model API check of every image feature (generate, restyle,
  detect, upload, describe, count, `/image` path security, honest capability answers, LLM-path picture requests);
  Akashvani STT → wake word → reply → follow-up → "stop listening" with synthetic speech.
- **Not yet confirmed on Windows:** Akashvani with a real person speaking into the mic, WhatsApp sending, web search.
- Next steps:
  1. `pip install -r requirements.txt`, then `ollama pull` both models.
  2. Run `doctor.py --full` and fix every ❌.
  3. Run `live_test.py`, read `data\live_test_report.txt` and fix the failing scenarios.
  4. Run `voice_test.py` (speak yourself), then rehearse the 23-step demo in `SETUP_AND_DEMO.md` §3.
- Don't send the admin password to the LLM or write it to logs. Destructive commands stay BLOCKED even for admin.
