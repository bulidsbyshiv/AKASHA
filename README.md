# AKASHA — आकाश
### The only AI that tells you the truth.

> Emotionally adaptive · Radically honest · Hindi + English · Memory-powered

---

## Setup in 5 minutes

### Step 1 — Clone and install
```bash
git clone https://github.com/yourusername/akasha.git
cd akasha
pip install -r requirements.txt
```

### Step 2 — Install Ollama (for real AI responses)
```bash
# Mac/Linux
curl -fsSL https://ollama.com/install.sh | sh

# Windows — download from ollama.com

# Pull the model (8GB download, do once)
ollama pull llama3.1:8b

# Start Ollama in a terminal (keep it running)
ollama serve
```

### Step 3 — Run AKASHA

**Terminal chat (demo mode — no Ollama needed):**
```bash
python main.py
```

**Full AI mode (requires Ollama running):**
Edit `main.py` line → `use_real_models=True`
```bash
python main.py
```

**Browser chat UI (Streamlit):**
```bash
streamlit run ui/app.py
```
Open http://localhost:8501 in your browser.

---

## Project structure
```
akasha/
├── core/
│   ├── emotion_detector.py   # Detects Hindi + English emotion
│   ├── memory_system.py      # Persistent RAG memory
│   └── router.py             # Routes to correct model tier
├── personality/
│   ├── honesty_layer.py      # Radical honesty system prompt
│   └── mood_vector.py        # AKASHA's persistent emotional state
├── ui/
│   └── app.py                # Streamlit chat interface
├── main.py                   # Master pipeline — connects everything
└── requirements.txt
```

---

## What makes AKASHA different

| Feature | ChatGPT | Claude | AKASHA |
|---------|---------|--------|--------|
| Tells you when you're wrong | Sometimes | Sometimes | Always |
| Hindi emotional tone | No | No | Yes |
| Gujarati emotional tone | No | No | Yes |
| Permanent memory | No | No | Yes |
| Adapts tone to your mood | No | No | Yes |
| Says "I don't know" honestly | Rarely | Sometimes | Always |
| Runs locally on your device | No | No | Yes |

---

## The 4 model tiers

| Tier | Model | Price | Daily limit |
|------|-------|-------|-------------|
| AKASHA SHRUTI | Phi-3 Mini | Free | 20 msg/day |
| AKASHA BODHI | Llama 3.1 8B | Free | 40 msg/day |
| AKASHA PRAJNA | Llama 3.1 70B | Paid | Unlimited |
| AKASHA SIDDHI | Fine-tuned 70B | Premium | All features |

---

## Built by
4 students at LJ Polytechnic, Ahmedabad, India.
Starting April 2026.

**"Intelligence that flows through all things."**
