<div align="center">
  <h1>🌌 AKASHA (आकाश)</h1>
  <h3><i>The only AI that tells you the truth.</i></h3>

  <p>
    <b>Emotionally Adaptive</b> ⚡ <b>Radically Honest</b> ⚡ <b>Bilingual (Hindi + English)</b> ⚡ <b>Memory-Powered</b>
  </p>
</div>

---

## 🕒 Live Project Updates
<!-- START_LATEST_COMMITS -->

<div align="center">
  <table>
    <thead>
      <tr>
        <th>🕒 Date</th>
        <th>👤 Author</th>
        <th>📝 Commit Message</th>
        <th>🔗 Hash</th>
      </tr>
    </thead>
    <tbody>
      <tr>
        <td>2026-09-13</td>
        <td><b>Vedant Purohit</b></td>
        <td>feat: add gesture control, face authentication, and electron panel integration</td>
        <td><code>f372d04</code></td>
      </tr>
      <tr>
        <td>2026-09-07</td>
        <td><b>Shivansh</b></td>
        <td>feat: core fixes, feature catalog, and personality enhancements</td>
        <td><code>fa65033</code></td>
      </tr>
      <tr>
        <td>2026-08-28</td>
        <td><b>Shivansh</b></td>
        <td>feat: complete overhaul of AKASHA's persona for natural human replies and zero hallucination</td>
        <td><code>e881521</code></td>
      </tr>
      <tr>
        <td>2026-08-28</td>
        <td><b>Shivansh</b></td>
        <td>Refine Honesty Layer, PG-13 Ruthi Hui Persona, Anti-Hallucination & Extras</td>
        <td><code>26db240</code></td>
      </tr>
      <tr>
        <td>2026-08-27</td>
        <td><b>builds-by-shiv</b></td>
        <td>Update README.md</td>
        <td><code>b012907</code></td>
      </tr>
    </tbody>
  </table>
</div>

<!-- END_LATEST_COMMITS -->

---
## 🚀 Welcome to AKASHA

Forget everything you know about AI. Most assistants are trained to be polite, submissive, and tell you what you want to hear. **Not AKASHA.** 

Built from the ground up by **Shivansh** and an elite team in Ahmedabad, India, AKASHA is a next-generation Agentic AI that lives natively on your Windows PC. She is here to be your brutally honest, incredibly capable, and highly adaptive companion. Oh, and if you have the Admin Password, she might just talk to you in full Tapori slang! 😎

---

---

## 🏆 What makes AKASHA different?

| Feature | ChatGPT | Claude | AKASHA 🌌 |
|---------|---------|--------|-----------|
| **Tells you when you're wrong** | Sometimes | Sometimes | **Always** 🎯 |
| **Bilingual Emotional Tone** | No | No | **Yes (Hindi/Hinglish)** 🗣️ |
| **Permanent Memory** | Paid Tier | No | **Yes (ChromaDB)** 🧠 |
| **Adapts Tone to your Mood** | No | No | **Yes** 🎭 |
| **Locally Hosted & Private** | No | No | **Yes (100% Offline)** 🔒 |
| **Agentic Windows Control** | No | No | **Yes (Full OS Access)** 💻 |

---

## 🎭 Advanced Persona Engineering

Unlike standard LLMs that sound like polite customer service bots, AKASHA has been rigorously engineered to speak and react like a natural, authentic human colleague. This was achieved by integrating bleeding-edge AI personality research directly into her core prompt matrix:

- **The Persona Selection Model (PSM)**: Instead of rigid rules, AKASHA is locked into a deep "Character Archetype", forcing her to generate responses from the perspective of an intelligent, slightly sarcastic tech colleague rather than an AI. 
- **Few-Shot Personalization with Mis-aligned Responses**: By feeding her explicit examples of "robotic LLM-speak" (what *not* to do) versus "AKASHA-speak" (what *to* do), her hallucination rate and robotic tendencies drop to near zero.
- **Dynamic Role-Playing**: She utilizes markdown structuring (tables, bullets) and emojis naturally, adapting her wit and tone dynamically based on your current emotional state.

*(References: "The Persona Selection Model: Why AI Assistants might Behave like Humans", "Few-shot Personalization of LLMs with Mis-aligned Responses", and "Two Tales of Persona in LLMs")*

---

## 🔥 God-Mode System Automation

AKASHA isn't just a chatbot; she's a full-fledged **Agentic OS Assistant** with native Windows superpowers:

- 🌐 **Web Searching**: She silently scrapes the internet in the background to give you hallucination-free, factual answers.
- 📂 **File System Mastery**: Say *"find my college presentation"*, and she uses a blazing-fast PowerShell sweep to locate it instantly.
- ⚡ **App Control**: Native application launching, focusing, and terminating. Say *"Open Notepad and write about yourself"*, and watch her physically type out the text for you!
- 🔔 **Native Notifications**: She uses Windows UI to ping you when background tasks are complete.
- 💻 **Unrestricted Execution**: Root-level access to execute Python scripts, run terminal commands, put your PC to sleep, lock your screen, and manage your workflow. 

---

## 👑 The Admin Mode (Creator's Privilege)

AKASHA has a built-in authentication system. If you prove you are her creator (Shivansh) by providing the secret password, her entire persona shifts:

- 🔐 **Identity Verification**: She will challenge anyone claiming to be her creator. 
- 🎭 **Tapori / Bhailang Persona**: Once authenticated, she drops the formal tone and switches into full Tapori Hindi slang. Expect to be called *Boss* or *Bhidu*.
- 🚫 **No Filler Protocol**: She completely stops asking "How can I help you?" or "Kya kuch aur chahiye?". She executes commands silently and efficiently like a true root-level agent.
- 🛠️ **God-Mode Commands**: Full, unrestricted access to wipe memory, rewrite core settings, or modify the system on the fly.

---

## 🧠 The Architecture (Core vs. Modules)

AKASHA is built on a highly secure, microservice-inspired architecture. The **Core Brain** remains completely isolated, while external **Modules** (like Vision or Voice) are developed independently.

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
├── data/                         # 💾 Persistent storage (ChromaDB, Chats, Mood)
├── extras/                       # 📁 Non-essential assets and scripts
├── scripts/                      # 🛠️ Launch scripts and shortcut builders
└── requirements.txt
```

### 🧩 How to build a module for AKASHA:
1. Do **not** modify `akasha_core` directly.
2. Build your module in a separate GitHub repository (e.g., `AKASHA_Modules`).
3. Your module must communicate with the Core Brain entirely through the FastAPI endpoints (e.g., `http://127.0.0.1:8000/chat`).

---

## ⚡ Idiot-Proof Installation Guide (For the Team)
## 💻 System Requirements

Since AKASHA runs 100% locally and powers her own AI models on your hardware, she needs a capable machine to run smoothly:

| Spec | Minimum (Runs `1.5b` model) | Recommended (Runs `7b` model flawlessly) |
|------|-----------------------------|------------------------------------------|
| **OS** | Windows 10 / 11 | Windows 11 |
| **RAM** | 8 GB | 16 GB+ |
| **CPU** | Quad-core (Intel i5 / Ryzen 5) | 6-core+ modern processor |
| **GPU** | Integrated Graphics | Dedicated NVIDIA GPU (4GB+ VRAM) |
| **Disk** | 10 GB Free Space | SSD with 15 GB+ Free Space |


Not a Git wizard? Don't even know what the 'G' in GitHub stands for? No problem. 

### Method 1: The Antigravity Way (Zero Effort)
If you are using the Antigravity IDE, just open a chat and say:
> *"Hey Antigravity, please clone the AKASHA repository, set up the python environment, install the requirements, and run the backend for me."*

Antigravity will literally do everything for you automatically. Grab a coffee. ☕

### Method 2: The Manual Way (Copy & Paste)
If you want to do it yourself, just open your terminal (Command Prompt or PowerShell) and paste these commands exactly as written:

**Step 1 — Download the Code & Install Dependencies**
```bash
git clone https://github.com/bulidsbyshiv/AKASHA.git
cd AKASHA
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

**Step 2 — Install Ollama (The Brains)**
1. Go to [ollama.com](https://ollama.com) and download it for Windows.
2. Open a new Command Prompt and run these two commands to download AKASHA's brain:
```bash
ollama pull qwen2.5:1.5b
ollama pull qwen2.5:7b
```
3. Keep Ollama running in the background (`ollama serve`).

**Step 3 — Run AKASHA!**
You don't need to memorize long commands to start the app. Just run our magical batch file from the terminal:
```bash
.\scripts\launch_akasha.bat
```
*Pro Tip: You can right-click `launch_akasha.bat`, click "Send to > Desktop (create shortcut)", and now you can launch AKASHA just by double-clicking the icon on your desktop!*

---

> *"The infinite space where consciousness lives."*
> *"Intelligence that flows through all things."*

**Built with ❤️ (and radical honesty) by Shivansh & Team | Ahmedabad, India (2026)**
