# AKASHA — आकाश
### The only AI that tells you the truth.

> Emotionally adaptive · Radically honest · Hindi + English · Memory-powered

---

## 🚀 Setup in 5 minutes

### Step 1 — Clone and install
```bash
git clone https://github.com/bulidsbyshiv/AKASHA.git
cd AKASHA
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

### Step 2 — Install Ollama (for real AI responses)
```bash
# Windows — download from ollama.com

# Pull the models (do once)
ollama pull qwen2.5:1.5b
ollama pull qwen2.5:7b

# Start Ollama in a terminal (keep it running)
ollama serve
```

### Step 3 — Run AKASHA
You can launch the entire AKASHA system (Backend API + Electron UI) with a single command:
```bash
.\scripts\launch_akasha.bat
```
*Alternatively, you can just double-click the **AKASHA** shortcut on your Desktop!*

---

## 🏗️ Modular Architecture (Core vs Modules)

AKASHA is built on a highly secure, microservice-inspired architecture. 
The **Core Brain** remains completely isolated, while **Modules** (like Vision or Voice) are developed independently by the team.

```text
AKASHA/
├── akasha_core/                  # 🧠 The isolated core backend (DO NOT MODIFY)
│   ├── api/                      # FastAPI endpoints
│   ├── core/                     # Routers and Emotion Detectors
│   ├── personality/              # Honesty layer & Mood tracking
│   ├── voice/                    # TTS/Voice pipelines
│   └── main.py                   # Master pipeline
│
├── akasha_electron/              # 💻 The frontend desktop app UI
├── data/                         # 🗄️ Persistent storage (ChromaDB, Chats, Mood)
├── extras/                       # 📁 Non-essential assets and scripts
├── scripts/                      # ⚙️ Launch scripts and shortcut builders
└── requirements.txt
```

### How to build a module for AKASHA:
1. Do **not** modify `akasha_core` directly.
2. Build your module in a separate GitHub repository (e.g. `AKASHA_Modules`).
3. Your module must communicate with the Core Brain entirely through the FastAPI endpoints (e.g., `http://127.0.0.1:8000/chat`).

---

## 💻 God-Mode System Automation

AKASHA is a proper **Agentic AI**. She has native tools to control your Windows PC directly:
- **File System Mastery**: Say *"find my college presentation"* and she uses a blazing-fast PowerShell sweep to locate it.
- **App Control**: She can natively launch and force-kill applications (e.g. *"Close Chrome"*).
- **Desktop Notifications**: Ask her to remind you of things, and she will send native Windows Toast Notifications directly to your screen.
- **Unrestricted Terminal**: She has root-level access to execute Python scripts, system queries, and terminal commands on your behalf.

---

## 🌟 What makes AKASHA different

| Feature | ChatGPT | Claude | AKASHA |
|---------|---------|--------|--------|
| Tells you when you're wrong | Sometimes | Sometimes | Always |
| Hindi emotional tone | No | No | Yes |
| Gujarati emotional tone | No | No | Yes |
| Permanent memory | No | No | Yes |
| Adapts tone to your mood | No | No | Yes |
| Says "I don't know" honestly | Rarely | Sometimes | Always |
| Runs locally on your device | No | No | Yes |
| True Modular Architecture | No | No | Yes |

---

## Built by
**Shivansh** & team at Ahmedabad, India.
Starting April 2026.
**"The infinite space where consciousness lives."**
**"Intelligence that flows through all things."**
