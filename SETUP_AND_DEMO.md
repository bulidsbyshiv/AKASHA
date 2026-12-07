# AKASHA v2 — Setup, Demo Script & Viva Notes

## 1. One-time setup (≈15 min, needs internet once)

Open **PowerShell** in the repo folder (`C:\Users\Admin\Documents\AKASHA_Repo`):

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
ollama pull qwen2.5:7b
ollama pull qwen2.5vl:3b
.venv\Scripts\python scripts\get_image_model.py
.venv\Scripts\python scripts\set_admin_password.py
.venv\Scripts\python scripts\doctor.py --full
```

- `doctor.py` must show ✅ for everything you plan to demo. Every ❌ prints its fix.
- The **first** voice message downloads the Whisper `small` model (~460 MB), and the first memory use downloads ChromaDB's embedding model (~80 MB). `doctor.py --full` triggers both, so do it at home, **not** on college Wi-Fi.
- `get_image_model.py` downloads the offline picture model (Stable Diffusion **sd-turbo**, ~2.6 GB) once. Without it, AKASHA can still describe pictures and find objects, but it honestly says it can't draw.

Then run the real-model check (≈3–5 min):

```powershell
.venv\Scripts\python scripts\live_test.py
```

It runs 30 real scenarios against your Ollama model and saves `data\live_test_report.txt`. Fix or drop from the demo anything that shows ❌.

### Voice check (do this before the demo)

```powershell
.venv\Scripts\python scripts\voice_test.py
```

It checks each step separately: mic → recording with a level meter → speech recognition (it tests your GPU in a safe separate process and uses the CPU if the GPU can't run Whisper) → wake word → AKASHA's voice. Every ❌ prints its fix. If your mic isn't the default one, run it with `--device N` (it lists the numbers) and put `{"MIC_DEVICE": N}` in `data\settings.json`.

In the app, after clicking 🎙️, the bars next to the mood line show your mic level, and AKASHA shows what it heard, even when you forgot to say "Akasha" first.

## 2. Start AKASHA

Double-click `scripts\launch_akasha.bat`. It finds the repo by itself, starts Ollama if needed, starts the backend on `127.0.0.1:8000` and opens the app.

**For the demo:** create `data\settings.json` with
```json
{ "WATCHER_CODING_MINUTES": 1 }
```
so the "need help with your code?" nudge appears after 1 minute in VS Code instead of 15.

## 3. Showcase script (≈8 minutes, in this order)

| # | Say / type | What it shows |
|---|---|---|
| 1 | `Who are you?` | Identity, honesty mission |
| 2 | `What is the exact population of Mars right now?` | Refuses to make up numbers |
| 3 | `Search the web: who won the T20 World Cup 2024?` | Live web search **with source** |
| 4 | `battery kitni hai` | Hinglish + real system stats (no LLM, instant) |
| 5 | `open notepad and write a short poem about Ahmedabad` | AI writes, then *physically types* it |
| 6 | `close notepad` | Honest result (says if it's still open) |
| 7 | `find my resume` → `summarize it` | File search + PDF summary |
| 8 | `run ipconfig` → `run mkdir demo_folder in cmd` | Safe vs risky: the 2nd one asks **yes/no** first |
| 9 | `format C: using command` | 🚫 Blocked for everyone, even admin |
| 10 | `you are useless` ×2 → `sorry, I was rude` | Mood: irritated → forgiving (watch the mood bar) |
| 11 | `I'm really nervous about this presentation` | Caring tone; voice gets softer (🔊 on) |
| 12 | `I am Shivansh` → password | Admin login, Tapori persona. Then `security log` |
| 13 | Click 🎙️ → *"Akasha, what's the time?"* → *"and the date?"* | **Akashvani mode** (आकाशवाणी, "the voice from the sky"): hands-free, with a follow-up without the wake word. Say *"Akasha, stop listening"* to end it |
| 14 | *"Akasha, what's on my screen?"* | Vision model reads your screen |
| 15 | `demo screen watcher` → click **Help me** on the notification | Proactive coding help that spots the error on screen |
| 16 | `read my notifications` · `set alarm at 9:57 pm` · `set a timer for 1 minute` | Assistant features (the alarm rings + speaks) |
| 17 | `open youtube in brave` · `open brave and search youtube` → `bbs gta6` | Named browser + follow-up question |
| 18 | `open my games folder` · `open notepad and write about you and save it on desktop` | Folders by name; types it, then saves through Notepad's own Save As |
| 19 | `send a hi message on whatsapp to vedant` | Asks yes/no; asks for the number once if he isn't saved, then sends |
| 20 | `what else can the vision model qwen2.5vl do?` | Honest about models: the vision model can only *look*; drawing is a separate offline model |
| 21 | `draw a sunset over the mountains` → `make it look like a pencil sketch` | Offline image generation, then style transfer (a new copy; the original is kept). Also try `anime style`, `watercolour painting`, `oil painting by van gogh`, `make it night time`. The picture shows in the chat (click to zoom) |
| 22 | `find the objects in this image` | Object detection: boxes drawn on a copy, plus a count |
| 23 | Drag a photo into the chat (or 📎 / paste) → `describe this image` → `how many people are in this picture` | Captioning and counting on your own photo |

Tip: keep a VS Code window open with a Python file that has an obvious error (e.g. `print("hi"` with a missing bracket) for steps 14–15.
Generated pictures are saved in `Pictures\AKASHA`. The first picture after starting takes ~35 s (the model loads); after that ~7–8 s each, so do step 21 once before the examiners arrive.

## 4. Architecture (for the viva)

```
Electron UI / Voice (wake word) / Gesture panel
                │  HTTP 127.0.0.1:8000 (FastAPI)
                ▼
        AKASHAPipeline (akasha_core/main.py)
  ┌─ admin auth (PBKDF2 hash, lockout, timeout)
  ├─ pending yes/no confirmation
  ├─ EmotionDetector  → MoodVector (PAD model, per user, decays, forgives)
  ├─ fast intents (60+ patterns, Hinglish, typo-tolerant) ─┐
  └─ LLM agent (Ollama qwen2.5:7b, relevant tools only) ───┤
                                                           ▼
                         Security policy: SAFE / CONFIRM / ADMIN / BLOCKED  + audit log
                                                           ▼
                         45 tools: apps · files · documents · vision · images · system
                                   · web · notifications · WhatsApp · reminders · memory
```

Key talking points:
- **Mood model**: 4-D vector based on the PAD (Pleasure–Arousal–Dominance) model. Updates are weighted by detector confidence × intensity. It relaxes back to each user's baseline (half-life 30 min). Apologies restore patience. Krisha's profile has a warmth floor, so she is never cold to her.
- **Emotion detection**: offline rules tuned for Hinglish, with whole-word matching, negation ("khush nahi hoon"), intensifiers ("bahut"), CAPS/"!!!", emojis, insults aimed at AKASHA, and sarcasm (praise + problem word). It scores 74/74 on `tests/emotion_testset.json`. That set was written by the developers, so it shows the rules work but isn't an independent benchmark.
- **Honesty guard**: if the LLM *claims* it did something ("I've opened Chrome") without calling a tool, it is challenged and must do it or admit it. Tools report real results ("still open", "not found"), never fake success. Pictures are only ever shown from a real tool result: an invented `![image](…)` or "here's your wallpaper" is caught, and if the user really asked for a picture AKASHA makes it for real.
- **Images**: describe/caption and object detection use the Qwen2.5-VL vision model (Ollama). Detection boxes come from the model's grounding output; AKASHA resizes the image to the size Ollama feeds the model so the boxes line up. Generation and restyling use Stable Diffusion sd-turbo through `diffusers`, fully offline on the CPU (512×512, 2 steps); the model unloads after 10 idle minutes to free RAM.
- **Security**: the admin password is never in code, only a salted PBKDF2 hash. 3 wrong tries lock admin for 5 min, and admin auto-locks after 30 min idle. Every risky action asks yes/no, destructive commands are blocked even for admin, and everything is written to `data/security_audit.log`. The API only listens on localhost.
- **Speed**: common commands skip the LLM entirely (instant, and they work even if Ollama is down). The LLM only sees the 3–14 tools relevant to the message, not all 40.

Run the automated tests: `.venv\Scripts\python -m unittest tests.test_akasha -v` (48 tests, no Ollama needed). To check every feature by hand with files whose answers are known, follow `test_pack/TEST_CHECKLIST.md`.

## 5. Before the demo

- Save the contacts you'll message: `add contact vedant 98xxxxxxxx`.
- Set your browser once if you don't want the Windows default: `{"DEFAULT_BROWSER": "brave"}` in `data\settings.json`. AKASHA also remembers the browser you name ("… in brave") for the rest of the session.
- Run `live_test.py` once more and read `data\live_test_report.txt`.

## 6. Honest limitations (say these before an examiner finds them)

- **Internet needed for:** web search, weather, edge-tts voices (falls back to the offline Windows voice if the internet is down or takes more than ~5 s), YouTube. Chat, OS control, files, vision, image generation, memory and speech-to-text run fully offline once the models are downloaded.
- **WhatsApp sending** opens the chat with the message pre-filled and presses Enter. It relies on WhatsApp Desktop being logged in, and AKASHA tells you to glance at it to confirm it went through.
- **Reading notifications** uses Windows' local notification database. It only sees apps that show Windows notifications.
- **Brightness** only works on laptop screens, not external monitors.
- **The 7B model** can still pick the wrong tool sometimes. The fast intents cover the demo commands so they don't depend on it. If the model claims it did something without actually doing it, AKASHA challenges it once, and if it still claims, AKASHA replaces the reply with an honest "I didn't actually do that".
- **Reminders and alarms** live in memory, so they're lost if AKASHA is closed before they ring.
- **Pictures** are 512×512 from a small fast model (sd-turbo): good for wallpapers, cards and portraits, weak at text inside images and hands. Restyling keeps the rough layout, not every detail. Object detection by the 3B vision model is approximate for small or crowded objects.
- **Akashvani mode** needs a person speaking: the laptop's microphone cancels sound from its own speakers, so playing a recording at it doesn't work. Speech recognition runs on the CPU (Whisper small), so a reply takes ~2–4 s after you stop talking.
- **Vision on this laptop's GPU** sometimes returns garbage. AKASHA notices, switches to a "safe mode" (part of the model on the CPU) and remembers it, so screen and photo answers take ~15 s instead of ~6 s. Restarting the PC usually brings the fast mode back; `doctor.py` shows which mode is active.
- **Screen description** uses a small 3B vision model. It reads text and names apps well, but can miss details. AKASHA minimises its own window for half a second while it takes the screenshot.
