# AKASHA v2 — Setup, Demo Script & Viva Notes

## 1. One-time setup (≈15 min, needs internet once)

Open **PowerShell** in the repo folder (`C:\Users\Admin\Documents\AKASHA_Repo`):

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
ollama pull qwen2.5:7b
ollama pull qwen2.5vl:3b
.venv\Scripts\python scripts\set_admin_password.py
.venv\Scripts\python scripts\doctor.py --full
```

- `doctor.py` must show ✅ for everything you plan to demo. Every ❌ prints its fix.
- The **first** voice message downloads the Whisper `small` model (~460 MB), and the first memory use downloads ChromaDB's embedding model (~80 MB). `doctor.py --full` triggers both, so do it at home, **not** on college Wi-Fi.

Then run the real-model check (≈3–5 min):

```powershell
.venv\Scripts\python scripts\live_test.py
```

It runs 22 real scenarios against your Ollama model and saves `data\live_test_report.txt`. Fix or drop from the demo anything that shows ❌.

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
| 13 | Click 🎙️ → *"Akasha, what's the time?"* → *"and the date?"* | Hands-free Jarvis mode + follow-up without wake word |
| 14 | *"Akasha, what's on my screen?"* | Vision model reads your screen |
| 15 | `demo screen watcher` → click **Help me** on the notification | Proactive coding help that spots the error on screen |
| 16 | `read my notifications` · `remind me to drink water in 1 minute` | Assistant features |

Tip: keep a VS Code window open with a Python file that has an obvious error (e.g. `print("hi"` with a missing bracket) for steps 14–15.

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
                         40 tools: apps · files · documents · vision · system · web
                                   · notifications · WhatsApp · reminders · memory
```

Key talking points:
- **Mood model**: 4-D vector based on the PAD (Pleasure–Arousal–Dominance) model. Updates are weighted by detector confidence × intensity. It relaxes back to each user's baseline (half-life 30 min). Apologies restore patience. Krisha's profile has a warmth floor, so she is never cold to her.
- **Emotion detection**: offline rules tuned for Hinglish, with whole-word matching, negation ("khush nahi hoon"), intensifiers ("bahut"), CAPS/"!!!", emojis, insults aimed at AKASHA, and sarcasm (praise + problem word). It scores 74/74 on `tests/emotion_testset.json`. That set was written by the developers, so it shows the rules work but isn't an independent benchmark.
- **Honesty guard**: if the LLM *claims* it did something ("I've opened Chrome") without calling a tool, it is challenged and must do it or admit it. Tools report real results ("still open", "not found"), never fake success.
- **Security**: the admin password is never in code, only a salted PBKDF2 hash. 3 wrong tries lock admin for 5 min, and admin auto-locks after 30 min idle. Every risky action asks yes/no, destructive commands are blocked even for admin, and everything is written to `data/security_audit.log`. The API only listens on localhost.
- **Speed**: common commands skip the LLM entirely (instant, and they work even if Ollama is down). The LLM only sees the 3–14 tools relevant to the message, not all 40.

Run the automated tests: `.venv\Scripts\python -m unittest tests.test_akasha -v` (16 tests, no Ollama needed).

## 5. Honest limitations (say these before an examiner finds them)

- **Internet needed for:** web search, weather, edge-tts voices (falls back to the offline Windows voice), YouTube. Chat, OS control, files, vision, memory and speech-to-text run fully offline once the models are downloaded.
- **WhatsApp sending** opens the chat with the message pre-filled and presses Enter. It relies on WhatsApp Desktop being logged in, and AKASHA tells you to glance at it to confirm it went through.
- **Reading notifications** uses Windows' local notification database. It only sees apps that show Windows notifications.
- **Brightness** only works on laptop screens, not external monitors.
- **The 7B model** can still pick the wrong tool sometimes. The fast intents cover the demo commands so they don't depend on it.
