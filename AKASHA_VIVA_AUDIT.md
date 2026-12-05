# AKASHA: CEO-Style Technical Audit and Viva Guide

**Audit date:** 25 November 2026  
**Scope:** Current workspace contents, including the uncommitted working-tree version. No source files were changed for this audit.

## 1. Executive assessment

AKASHA is a substantial local-AI learning prototype with a real Python chat pipeline, a FastAPI backend, an Electron desktop shell, a separate Streamlit interface, a gesture/camera experiment, a small PWA, and two website/portal prototypes. It combines useful building blocks: Ollama for local text generation, ChromaDB for persistent vector memory, Whisper for speech recognition, MediaPipe/OpenCV for local gesture and face experiments, and SQLite for the portal prototypes.

**CEO verdict:** good demonstration of integration and product ambition; not ready to be represented as a secure, fully offline, zero-hallucination, autonomous AI product. The assistant's unrestricted shell and Python execution, missing authorization boundaries, fixed demo secrets, personal-data handling, and inaccurate marketing claims are release blockers. It is fairest to describe the repository as an educational/prototype system with several partially connected demos.

The repository's own software tells a more modest story than some manuals and website copy. The main chat model is local when Ollama is available, but voice output uses Google's gTTS service, web search uses DuckDuckGo, fonts load from Google, the launcher can download model files, and the PWA lets a user point chat traffic at a remote URL. The installed gesture code recognizes hand gestures and a face locally; it does not implement the advertised screen-understanding vision assistant. Face recognition changes a displayed status; it does not authorize the core API or OS tools.

## 2. Review boundary and repository state

I mapped the AKASHA application/configuration/docs to 75 authored text files (about 23,111 lines, including markup and styling), inspected the working implementation and its entry points, and classified the local data, manuals, diagrams, images, archives, and generated database artifacts. The workspace also contains about 57,651 files in `.venv` and 7,361 files across three `node_modules` trees. Those are third-party runtime packages, so they are treated by dependency manifest and role rather than attributed to AKASHA or reproduced line by line. Binary models, images, PDFs, office documents, SQLite databases, and the zip bundle are likewise classified by purpose; a binary has no useful source-code line-by-line explanation.

The Git working tree already had edits to `akasha_core/api/main.py`, `akasha_core/core/memory_system.py`, `akasha_core/core/router.py`, `akasha_core/main.py`, `akasha_electron/ui/index.html`, and two launcher scripts, plus untracked docs and website prototypes. I audited those current contents and left them untouched. I did not run tests or launch the system: some included scripts call real OS/model actions, and tests were not requested.

## 3. How the system is intended to work

### Main chat path

1. `scripts/launch_akasha.bat` locates Python, checks/pulls the Ollama model, sets `AKASHA_ADMIN_SECRET`, starts Uvicorn on `127.0.0.1:8000`, then launches the Electron app. The backend is started by the batch launcher, not by Electron itself.
2. Electron's `ui/index.html` sends chat requests to FastAPI. The separate legacy Streamlit UI in `ui/app.py` creates the same Python pipeline directly. The PWA also calls the API, but its API address is user-configurable.
3. `akasha_core/api/main.py` validates basic request fields, gets or creates an in-memory pipeline session keyed by a caller-provided `user_id`, and exposes chat, mood, sessions, profile, greeting, and voice routes.
4. `AKASHAPipeline` in `akasha_core/main.py` loads a persona/profile, mood state, emotion detector, memory, and chat history. It first handles some identity, admin, and regex intent shortcuts. Otherwise it asks `SmartRouter` for a tier/model, builds a system prompt with the honesty/personality layer and recalled memory, and sends the conversation to Ollama.
5. Ollama may return a tool call. The Python dispatcher can open/close apps, type, search files/web, save files, send notifications, run shell commands, or execute Python. It then returns tool output to the model for a final response.
6. The assistant response is post-processed by the Hinglish polisher where applicable, updates mood, and is written to chat history and memory. Chroma stores text snippets for recall; JSON files store chat/profile/mood data.

### The surrounding projects

- **Electron:** desktop window, tray, external-link handling, and a child process for the gesture server. It assumes a separately running backend.
- **Gesture module:** MediaPipe hand recognition and OpenCV camera processing, with a localhost WebSocket to the gesture panel. Some UI gestures do not map to an OS action, and the face badge is not an authentication check.
- **Streamlit:** a second chat UI that runs the Python pipeline in-process; it is not just a static mockup.
- **PWA:** browser chat and voice input over the API. It is not a complete offline package, and the service worker's API bypass only checks for `localhost:8000`.
- **Website prototypes 1 and 2:** separate Express/SQLite sites with account, admin, contact, and download-tracking flows. They do not connect the public site's simulated terminal to the Python assistant.

## 4. Technologies: what they do and why they were selected

| Technology | Role in this repository | Viva explanation / limitation |
|---|---|---|
| Python | Main pipeline, tool dispatcher, API, memory, voice, and camera code | Fast to integrate AI libraries and desktop automation. Python code running in a subprocess is still unrestricted code execution unless sandboxed. |
| FastAPI + Uvicorn | HTTP API for chat, profiles, mood, sessions, and audio | Provides request models and a simple local API. The routes do not authenticate users or enforce data ownership. |
| Ollama + Qwen2.5 7B | Local text inference | Keeps ordinary text generation on the machine after model installation. Local inference does not itself prevent hallucination or tool misuse. |
| ChromaDB | Persistent vector collection for memory retrieval | Allows semantically similar text to be recalled. It is not a secure vault and the default embedding model may need a first-run download. |
| JSON files | Chat history, user profile and mood persistence | Easy for a prototype to inspect and implement. These files are plaintext, rewritten wholesale, and not protected from concurrent-write loss. |
| Transformers / Whisper | Optional sentiment model and audio transcription | Reuses pretrained models. First use may download model weights; transcription is not the same as voice identity verification. |
| gTTS | Voice response generation in API | Convenient text-to-speech; sends the response text to an external Google service, so this path is not offline/private by default. |
| Streamlit | Legacy/demo Python chat UI | Quick way to build a Python interface. This UI interpolates chat text into unsafe HTML. |
| Electron | Desktop window and tray | Reuses HTML/JS for a Windows desktop app. Electron security is weakened by `webSecurity: false`; the packaged file list does not bundle the Python backend or models. |
| MediaPipe + OpenCV | Hand landmarks/gesture recognition and face detection/recognition experiment | Provides local camera processing. Face recognition is not liveness detection and is not connected to API authorization. `opencv-python` may not include the `cv2.face` module required by LBPH. |
| PyAutoGUI / subprocess | Desktop actions and shell/Python tools | Makes the assistant feel agentic. These capabilities require strict policy, user confirmation, allowlists, and isolation before any real deployment. |
| Express + SQLite + bcrypt + JWT | Website prototype accounts and admin portal | Demonstrates conventional portal components. Fixed demo admin credentials and a hard-coded JWT fallback make the prototypes unsafe if exposed. |
| HTML/CSS/JS service worker | PWA and website interfaces | Builds the browser UX. The website's terminal and GPU telemetry are prerecorded/scripted content, not live measurements from AKASHA. |

## 5. Critical audit findings

### P0/P1: tools can act as the logged-in OS user without approval

The model tool dispatcher executes commands with `shell=True` and can run generated Python code in a child process. It also types into applications, closes processes, and writes to requested paths. These tools are not gated on `self.is_admin`, face recognition, or a user confirmation step. A language model is probabilistic and its prompt is not a security boundary. An incorrect or manipulated tool call can therefore delete, overwrite, expose, or execute user data. See `akasha_core/main.py` around the tool loop and operations (roughly lines 1090–1375).

The regex shortcut path also uses `eval` for arithmetic. Although it filters characters, unrestricted exponent sizes can consume excessive resources. `find_file` inserts the requested name into a shell command; `close_app` interpolates a process name into a shell command. These should use structured subprocess arguments and strict validation.

### P0/P1: “admin” is a profile choice/chat string, not an authenticated role

`self.is_admin` is set when `user_id == "shivansh"` (`akasha_core/main.py:163`). The API accepts `user_id` from the request, so a caller can select that ID. The chat flow also promotes a session if the configured secret (or the literal `orion`) appears in a message (`main.py:272–296`). `scripts/launch_akasha.bat` sets that secret to the fixed value `orion` (`launch_akasha.bat:47`). There is no login/session token or server-side authorization layer connecting the UI's selected profile to a verified person. Even a correctly checked admin persona would not fix the fact that the OS tools lack an authorization gate.

### P1: local chat/audio is not consistently local

The API's TTS calls gTTS (`akasha_core/api/main.py:117–126`), which sends text to Google. The agent has an internet DuckDuckGo search tool (`main.py` tool dispatcher), the launcher downloads Qwen if absent, and both UIs load Google Fonts. The PWA accepts a custom API URL and explicitly mentions ngrok. A defensible claim is “text inference can run locally after setup”; “100% offline” is false for the whole product.

### P1: chat and profile information is stored in readable local files

`akasha_core/chat_history.py` serializes messages to JSON. The assistant saves every user/assistant exchange, including admin/login phrases. Profile and mood state are also JSON; Chroma stores memory text on disk. There is no encryption, retention policy, per-user OS file permission policy, or locking. Some conversation exports are already present in `extras/`. Treat the current machine's AKASHA data as sensitive and do not present it as safely isolated between users.

### P1: API is unauthenticated and trusts the caller's profile ID

`/chat`, `/voice/chat`, mood, session reset, session listing, and profile routes have no authentication/ownership checks. The caller chooses `user_id`, and `/sessions` exposes active IDs. The new rate limit only covers `/chat`; it is process-local, fixed-window, and not applied to voice. This is acceptable only under a narrow trusted-local-user assumption; it is not suitable if the API is exposed to a LAN, tunnel, or untrusted browser. CORS does not authenticate a caller.

### P1: website prototypes expose secrets and misleading demo outputs

Both Express prototypes have fixed demo credentials and a hard-coded fallback JWT secret. The server prints the default admin login, enables wildcard CORS, disables Helmet CSP, and calls `listen` without a host restriction. The `admin` UI is therefore only a local demo. The download route records an event and the front end generates a text manifest; it does not deliver the advertised installer or model weights. Seeded download/contact rows are demo data, so counters and inbox examples are not production analytics or real leads.

The public terminal simulator uses predetermined scenarios and text, while the GPU calculator uses hard-coded profiles. Prototype 2 even prints a prewritten “verified” air-gap result. These screens must be labeled as a simulation or replaced by real measurements before a public demo.

### P1: privacy and output safety issues in the UIs

The Streamlit UI uses `unsafe_allow_html=True` with raw user and assistant text inside HTML. That can turn chat content into markup/script in the UI. In Electron, `webSecurity: false` disables important origin protections, and any URL passed through the exposed `open-external` handler is not restricted to safe schemes. The gesture panel opens a microphone stream for its meter but does not retain/stop all tracks when the meter closes; review its lifecycle before shipping.

### P2: “smart router”, emotion, memory, and biometric claims exceed implementation

- The router labels lite/standard/pro tiers, but all three map to `qwen2.5:7b`; the returned token limits are not passed into generation. `model_family` is effectively unused.
- The rule-based emotion detector relies on word matches. In model mode, the classifier's positive/negative/neutral outputs cannot represent the advertised nuanced states. Mood values are hand-authored response style controls, not measured human emotion.
- The honesty layer is a prompt/persona. It does not verify claims, retrieve citations, or stop hallucinations. “Zero hallucination” is not a capability supported by a prompt.
- Chroma is real persistence, but saved conversation snippets are not the same as reliable long-term factual memory. Memory deletion can fall back to deleting a whole collection; chat-history reset does not erase the separate JSON chat log.
- Face enrollment trains an LBPH recognizer and displays a badge, but has no liveness protection and never gates admin/API/tool access.
- Gesture names and advertised actions do not always match the Python behavior; for example, some open-palm/fist panel actions have no corresponding OS action, and “two finger scroll” is a fixed scroll-down action.

### P2: setup and packaging are not reproducible yet

`requirements.txt` is unpinned and omits modules used by some voice paths (`sounddevice`, `soundfile`, `pyttsx3`); LBPH may require `opencv-contrib-python`. Electron's configured icon files were not present in the tree inventory, and its package file list excludes the Python service, Python dependencies, and model weights. The launcher installs packages/downloads a model at runtime and can kill whichever process owns port 8000. Avoid running it on a machine where another service on that port must be preserved.

The PWA manifest refers to icon files that are absent. Its service worker only bypasses requests containing `localhost:8000`, so a `127.0.0.1` or tunnel API request can be treated as a cacheable page request. It does not make the assistant work offline.

### P2: documentation and tests are not reliable evidence of the current build

The current `akasha_security_audit.md` and `.html` say the fixed secret was removed and describe a token-bucket limiter, while the launcher still sets `orion`, the core still contains the literal, and the actual limiter is fixed-window. Several manuals describe image/PDF understanding, secure biometric commands, and other features not implemented in the current routes. `CODE_EXPLANATION.md` and `VIVA_GUIDE.md` describe a Java password generator, which is not in this repository. The legacy Python test imports stale module paths; some other test scripts expect tools that do not exist or would invoke live/destructive actions. No tests were run during this audit.

## 6. File-by-file map: what is here and why

### Root files and product documentation

- `README.md` — project pitch, architecture overview, setup, and commands. Useful as an orientation, but its full-offline, full-OS-access, and zero-hallucination claims need revision against the implementation.
- `CHANGELOG.md` — feature history; treat entries as project notes rather than proof every feature works now.
- `requirements.txt` — Python dependencies. Unpinned and incomplete for optional voice/face paths.
- `akasha_security_audit.md` and `akasha_security_audit.html` — duplicate audit writeups; stale and not safe to use as a current security sign-off.
- `AKASHA_Feature_Catalog.html`, `AKASHA_Manual (2).html`, and `akasha_manual.html` — polished feature/manual pages. They include planned or overstated functionality; cross-check every claim with running routes/code.
- `CODE_EXPLANATION.md`, `VIVA_GUIDE.md`, `PASSWORD_GENERATOR_VIVA_AND_PROJECT_GUIDE.html` — guides for a Java password-generator project. No Java implementation is present here, so they are unrelated to an AKASHA viva.
- `proto1.txt`, `proto-2.txt` — website prototype briefs/requirements. Useful design intent; not implementation evidence.
- `comprehensive_test.py`, `test_agent.py` — model/agent exploratory scripts, not safe regression tests to run blindly because they may prompt real agent tools.

### `akasha_core/`: assistant backend and modules

- `__init__.py`, `api/__init__.py`, `core/__init__.py`, `personality/__init__.py`, `voice/__init__.py`, `gesture/__init__.py` — package markers/module notes, not separate services.
- `main.py` — core orchestration and CLI: profile/session initialization, intent shortcuts, prompts, Ollama calls, tool schema/dispatch, memory writes, and OS integration. This is the most safety-sensitive file.
- `api/main.py` — FastAPI application, request/response models, CORS/security headers, process-local session map, rate limiting, chat/mood/profile/session routes, Whisper upload routes, and gTTS response generation.
- `chat_history.py` — JSON chat persistence and CLI export/view helpers. Simple, inspectable, plaintext storage.
- `core/memory_system.py` — profile JSON plus Chroma persistent collection, add/recall/context building, and clearing. The stub implementation is only a lightweight in-memory fallback.
- `core/router.py` — language/tier/model selection metadata. Current mappings make the tier labels more ambitious than the actual model choice.
- `core/emotion_detector.py` — keyword rules or an optional text-classification model; not a robust emotion measurement system.
- `personality/honesty_layer.py` — user personas and system-prompt assembly, with a small Hinglish context. It shapes responses; it is not a truth/safety validator.
- `personality/mood_vector.py` — persists energy/warmth/patience/sharpness values and updates them from emotion labels. These are conversational style controls.
- `personality/hinglish_polisher.py` — regex substitutions to alter phrasing; can make mistakes on legitimate words.
- `personality/hinglish_examples.json` — few-shot examples used as style context; examples can also anchor the model to unverified details.
- `voice/voice_pipeline.py` — command-line microphone capture, local Whisper transcription, and local TTS fallback. It relies on packages absent from the manifest and has cleanup/quoting concerns.
- `gesture/gesture_server.py` — camera loop, MediaPipe recognition, drawing/preview, local WebSocket broadcast, and PyAutoGUI actions.
- `gesture/face_auth.py` — Haar cascade face detection and LBPH enrollment/recognition helpers. Not connected to authorization.
- `gesture/gesture_recognizer.task` — binary MediaPipe model asset; not human-readable source.

### `akasha_electron/`: desktop shell

- `main.js` — Electron windows, tray, API health check, gesture server lifecycle, and external-link IPC. `webSecurity: false` and unrestricted external URL handoff need correction.
- `preload.js` — narrow IPC bridge exposed to the renderer; context isolation and disabled Node integration are good choices, but do not compensate for disabling web security.
- `ui/index.html` — desktop chat/profile UI. Uses text nodes for message content, which is safer than raw HTML. Current profile-switch reset deletes the newly selected profile's conversation memory; it does not erase JSON chat history.
- `ui/gesture_panel.html` — large camera/gesture UI. Displays face badge and microphone/camera controls; the badge is not an access-control signal, and stream cleanup should be fixed.
- `package.json` and `package-lock.json` — Electron scripts/dependency lock and builder configuration. The package does not include a ready Python backend/model bundle.
- `node_modules/` — vendored third-party Electron runtime and dependencies.

### `ui/`, `pwa/`, and `scripts/`

- `ui/app.py` — Streamlit version of the chat app, mood controls, profile picker, and voice upload. It runs the pipeline directly; it includes unsafe HTML rendering and external font requests.
- `pwa/index.html` — self-contained browser chat/voice interface with configurable API URL and local browser preferences.
- `pwa/manifest.json` — install metadata; icon paths currently point to missing files.
- `pwa/sw.js` — small asset cache/offline fallback; not an offline AI model or robust API-aware cache.
- `scripts/launch_akasha.bat` — Windows development launcher and cleanup. Assumes Ollama exists; may download model/packages; fixed secret and port-wide process cleanup are unsafe.
- `scripts/create_shortcut.ps1` — Windows shortcut helper; uses relative project paths.
- `scripts/enroll_admin.py` — webcam-based sample collection and LBPH training. Enrollment is separate from actual API/agent authorization.
- `scripts/test_akasha.py` — stale smoke-test harness with wrong import assumptions; not run.

### `Website/`: two independent portal prototypes

- `start_prototype_1.bat`, `start_prototype_2.bat`, `start_both_prototypes.bat` — convenience launch scripts.
- `README_TEAM_EVALUATION.md` and `prototype_1/README.md` — setup/demo instructions and declared feature claims. The “air-gapped” wording conflicts with the root product and online flows.
- Each `prototype_N/server/server.js` — Express app, static serving, middleware, rate limits, API mount, and port. `app.listen` has no host restriction.
- Each `server/db.js` — SQLite schema, bcrypt password seeds, demo users, and synthetic seed metrics/contact rows.
- Each `server/auth.js` — JWT generation/verification and auth/admin middleware. Fixed fallback signing secrets undermine token authenticity.
- Each `server/api.js` — registration/login, user/admin actions, contact inbox, download tracking, and audit records. Parameterized SQL and bcrypt are good starting points; public demo credentials and deployment defaults are not safe.
- Each `public/index.html` — long single-page marketing/auth/admin page.
- Each `public/js/app.js` — routing, startup animation, scripted terminal, download tracking/manifest, contact submission, and notices. It is not connected to the AI backend.
- Each `public/js/auth.js` — browser login/register and token/cookie UI handling.
- Each `public/js/admin.js` — admin dashboard rendering and actions; email is HTML-escaped but inserted into inline JavaScript in one delete handler, so output context should be fixed.
- Each `public/js/canvas.js` — decorative particle/radar graphics, not system telemetry.
- Each `public/css/style.css` and `admin.css` — layout, colors, responsive behavior, and animation. Presentation only; no AI or security control lives in CSS.
- Each `test_portal.js` — happy-path API smoke tests that mutate the SQLite DB; not run.
- Each `package.json` and lockfile — Express portal runtime/dependencies.
- `data/*.db`, `*-wal`, `*-shm` — SQLite demo state and write-ahead logs. Do not commit or distribute without reviewing/removing personal/demo records.
- `node_modules/` — third-party Node packages.
- `AKASHA_Website_Prototypes_ShareBundle.zip` — packaged copy of prototype materials; binary archive, not another runtime implementation.

### `extras/`, data, and other documents

- `extras/AKASHA_Database_Documentation.html` — conceptual relational schema. The implemented assistant uses Chroma and JSON; it is not the same schema.
- `extras/dfd_level_0_acknowledged.drawio`, `dfd_level_1_admin.drawio`, `dfd_level_1_user.drawio` — editable data-flow diagrams; SVG/JPG/PNG and preview HTML are renderings. Diagram claims should be compared with real routes and storage.
- `extras/AKASHA_Complete_Roadmap.pdf` — future work plan, not proof those features are implemented.
- `extras/Bibliography.docx`, `Chapter 3 (working).docx`, `Chapter_4_System_Modeling_Database_Dictionary.docx` — academic references/draft analysis and conceptual dictionaries. They describe design intent and contain draft material.
- `extras/akasha_chats_export_*.txt` — conversation exports; contain potentially sensitive content. Do not include their contents in a viva/demo.
- `extras/AKASHA_METATRONCUBE.png`, `.ico` files — visual/branding assets.
- `extras/check.py`, `convert.py`, `txt2pdf.py`, `test_out.txt`, and Draw.io backup files — scratch conversion/check/output artifacts, not part of the running assistant.
- `data/akasha_chats.json`, `data/akasha_mood.json`, `data/profiles/`, `data/chroma_db/` — ignored runtime state containing conversation/profile/memory data. Keep private and back it up only with that sensitivity in mind.
- Root PDFs/DOCX — design/manual/blueprint material. Use as proposals or manuals, not as implementation evidence where code disagrees.
- `.gitignore` — excludes main Python environment, some JSON/Chroma data, and Electron's node_modules; it does not broadly exclude `Website/**/node_modules`, portal SQLite/WAL files, or all generated artifacts. Review staging before committing.

## 7. Recommended order of work before any real release

1. Disable `run_command`, `execute_python`, arbitrary file writes, typing, and process management by default. If retained, put them behind a server-side policy engine, per-action confirmation, strict allowlists, time/resource limits, and an isolated low-privilege process.
2. Remove profile-ID and chat-string admin promotion. Add real server-side authentication, session ownership checks, and authorization on every state-changing/read-sensitive route. Remove demo secrets and fail startup if production secrets are not configured.
3. Decide and document the privacy mode. Either remove cloud TTS/search/font/model-download paths from offline mode or clearly disclose each network transfer and require the user to opt in.
4. Add retention/deletion controls for JSON, Chroma, exports, and portal databases. Make writes atomic and concurrency-safe; do not log credentials.
5. Fix UI injection/context issues, Electron origin protections, microphone-track lifecycle, and PWA API caching. Restrict allowed external URL schemes.
6. Make dependencies reproducible, separate required/optional extras, validate model/license/download hashes, and package the backend/model/runtime or document the exact development-only launch path.
7. Replace scripted website metrics and AI output with clearly labeled demo mode or real backend measurements. Remove seeded fake production-looking records and build real download delivery/checksum handling.
8. Rewrite the manuals/security audit to distinguish implemented, experimental, and planned behavior. Establish safe automated tests with mocked tools before running live desktop actions.

## 8. Viva-ready explanation

### 60-second project introduction

> “AKASHA is a local-first conversational assistant prototype. The Python pipeline connects a locally hosted Ollama model to a FastAPI API and desktop/browser interfaces. ChromaDB stores retrievable text memory, while JSON files persist profile, mood, and chat state. I also experimented with speech recognition, text-to-speech, desktop tools, hand gestures, and face recognition. The project demonstrates how these components can be integrated, but it is still a prototype: admin authorization and tool safety need redesign, some voice and setup paths use the internet, and the website prototypes contain simulated telemetry and downloads. I would not describe it as production-secure or zero-hallucination.”

### Likely viva questions and defensible answers

**Q: What problem does AKASHA solve?**  
A: It explores a personalized assistant that can run text inference locally and connect a chat model to memory, voice, and desktop actions. The current implementation is a prototype that demonstrates the integration path rather than a hardened product.

**Q: Walk me through one text request.**  
A: The UI sends JSON to FastAPI. The API selects a pipeline by `user_id`; the pipeline checks shortcut intents, detects emotion, recalls profile/vector memory, creates a persona/system prompt, selects a model route, calls Ollama, optionally dispatches tools, updates mood, and writes the exchange to disk.

**Q: Why use Ollama and a local model?**  
A: Ollama provides a convenient local inference server and model management. A local model can reduce recurring API cost and keep ordinary prompts on the device after setup. It still needs RAM/VRAM and model downloads, and it can still be wrong or unsafe.

**Q: What is RAG here?**  
A: The system stores text in ChromaDB and retrieves a few semantically related entries to add to the prompt. That is a small retrieval-augmented-generation pattern. It can improve continuity, but the retrieved content may be stale or irrelevant and does not guarantee a factual answer.

**Q: How is long-term memory different from conversation history?**  
A: Chat history is a sequential JSON transcript. Chroma is a searchable set of text snippets and profile facts. They are separate stores, so resetting one does not necessarily delete the other.

**Q: How does the “smart router” work?**  
A: It uses query characteristics and tier rules to return model/tier metadata. In the current code, every tier resolves to the same Qwen2.5 7B model and the advertised token budgets are not applied, so it is routing logic scaffolding rather than true multi-model optimization.

**Q: How does AKASHA know the user's emotion?**  
A: A basic mode looks for emotion-related words; an optional classifier mode maps a text sentiment label. This is an approximate text signal, not a diagnosis or reliable reading of a person's state. The mood vector changes response style.

**Q: Does the honesty layer prevent hallucinations?**  
A: No. It is a prompt that asks the model to be candid. A prompt cannot prove claims. To improve factual reliability, I would add grounded sources, citations, uncertainty handling, and evaluations, while still avoiding a “zero hallucination” guarantee.

**Q: Is the whole product offline?**  
A: No. Local text inference can run offline once dependencies and model files are installed, but gTTS, web search, Google Fonts, and first-time downloads use network services. The PWA can also be configured to use a remote endpoint.

**Q: How does voice work?**  
A: Audio is uploaded to a Whisper transcription route, the transcript goes through the same chat pipeline, and the API can synthesize a reply with gTTS. That synthesis is an external service, so voice mode is not fully offline. The separate CLI voice module has a local TTS fallback but has extra undeclared package requirements.

**Q: What does face authentication protect?**  
A: At present it does not protect authorization. It enrolls and recognizes a face for a UI status badge. It lacks liveness checks and is not connected to API roles or tool execution. I would call it face recognition experimentation, not authentication.

**Q: What is the highest-risk issue?**  
A: Unrestricted model-triggered shell and Python execution under the user's account without a confirmation/authorization layer. I would disable those tools until a safe policy and isolation boundary exist.

**Q: What data does the system store?**  
A: Chat JSON, profile and mood JSON, Chroma memory, and portal SQLite data. The current formats are readable local files and do not implement encryption or retention. The user should know what is stored and be able to delete it.

**Q: What is the difference between a prototype website and the AI app?**  
A: The two Express sites are separate marketing/account demos. Their terminal output is scripted, their hardware calculator is static, and download tracking produces a manifest/log entry rather than a real installer. They are not calling the AI pipeline.

**Q: What would you improve first?**  
A: First remove or sandbox unrestricted tools and implement real auth/ownership checks; next define honest offline/data-flow behavior; then add deletion/retention, safe UI handling, reproducible packaging, and mocked regression/security tests.

**Q: What did you learn?**  
A: Integrating AI features is only one part of the system. Data boundaries, tool permissions, predictable deployment, privacy disclosures, evaluation, and honest product claims are just as important as model quality.

## 9. Source files to open during the viva

- Pipeline and tool dispatch: `akasha_core/main.py`
- API and request lifecycle: `akasha_core/api/main.py`
- Vector memory: `akasha_core/core/memory_system.py`
- Routing and emotion: `akasha_core/core/router.py`, `akasha_core/core/emotion_detector.py`
- Persona and mood: `akasha_core/personality/honesty_layer.py`, `akasha_core/personality/mood_vector.py`
- Desktop shell: `akasha_electron/main.js`, `akasha_electron/preload.js`
- Browser interfaces: `pwa/index.html`, `ui/app.py`
- Gesture/face experiment: `akasha_core/gesture/gesture_server.py`, `akasha_core/gesture/face_auth.py`
- Website prototype API: `Website/prototype_1/server/api.js`, `Website/prototype_2/server/api.js`

