"""
AKASHA — Central configuration.

Every module reads paths and model names from here, so nothing depends on the
folder AKASHA was launched from. Any value can be overridden without touching
code by creating  data/settings.json  e.g.

    { "CHAT_MODEL": "qwen2.5:7b", "VISION_MODEL": "qwen2.5vl:3b",
      "WHISPER_MODEL": "small", "WATCHER_ENABLED": true }
"""

import json
import os
import sys

IS_WINDOWS = sys.platform == "win32"

# ── Paths ────────────────────────────────────────────────────────────────────
CORE_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(CORE_DIR)
DATA_DIR = os.environ.get("AKASHA_DATA_DIR") or os.path.join(ROOT_DIR, "data")
os.makedirs(DATA_DIR, exist_ok=True)

MOOD_FILE      = os.path.join(DATA_DIR, "akasha_mood.json")
ADMIN_FILE     = os.path.join(DATA_DIR, "admin_auth.json")
CONTACTS_FILE  = os.path.join(DATA_DIR, "contacts.json")
SLANG_FILE     = os.path.join(DATA_DIR, "slang_rules.json")
CHROMA_DIR     = os.path.join(DATA_DIR, "chroma_db")
AUDIT_LOG      = os.path.join(DATA_DIR, "security_audit.log")
SETTINGS_FILE  = os.path.join(DATA_DIR, "settings.json")
SCREENSHOT_DIR = os.path.join(DATA_DIR, "screenshots")
UPLOAD_DIR     = os.path.join(DATA_DIR, "uploads")       # images dropped/pasted into the chat window

HOME = os.path.expanduser("~")

# ── Models (Ollama) ──────────────────────────────────────────────────────────
OLLAMA_URL    = "http://127.0.0.1:11434"
CHAT_MODEL    = "qwen2.5:7b"        # main brain, supports tool calling
FAST_MODEL    = "qwen2.5:7b"        # used for short background jobs (notifications)
VISION_MODEL  = "qwen2.5vl:3b"      # screen / photo understanding (ollama pull qwen2.5vl:3b)
# 7 Dec, RTX 5050: fully on the GPU the vision model sometimes outputs only "@@@@" (Ollama: "token repeat limit
# reached") while text works. Keeping a few layers off the GPU runs the image encoder on the CPU: correct, ~15 s.
# AKASHA switches to this "safe mode" by itself after the first garbage answer and remembers it for a while.
VISION_SAFE_GPU_LAYERS = 34         # num_gpu in safe mode (the 3B model has 37)
VISION_SAFE_HOURS = 12              # how long safe mode is remembered (data/vision_gpu_state.json)
VISION_NUM_GPU = None               # set a number to always use it (e.g. 34), None = automatic
NUM_CTX       = 8192                # context window for the LLM
KEEP_ALIVE    = "24h"
LLM_TIMEOUT   = 120                 # seconds

# ── Images ───────────────────────────────────────────────────────────────────
# The vision model only LOOKS at images. Making / restyling pictures needs a separate diffusion model:
# Stable Diffusion Turbo via the `diffusers` package, fully offline after a one-time ≈2.6 GB download
# into the Hugging Face cache. It runs on the CPU (no VRAM fight with Ollama): ~5-15 s per image.
IMAGE_GEN_MODEL  = "stabilityai/sd-turbo"
IMAGE_GEN_SIZE   = 512              # sd-turbo is trained at 512×512
IMAGE_GEN_STEPS  = 2                # 1-4; more = a little sharper, slower
IMAGE_EDIT_STRENGTH = 0.65          # 0.3 keeps the photo close, 0.8 redraws it almost completely
IMAGE_GEN_IDLE_UNLOAD = 600         # free the ~5 GB of RAM after this many idle seconds
IMAGES_DIR       = ""               # where new pictures go; "" → Pictures\AKASHA (data/images in tests)

# ── Voice ────────────────────────────────────────────────────────────────────
WHISPER_MODEL   = "small"           # tiny/base/small/medium. 'small' is the sweet spot for Hindi
WHISPER_DEVICE  = "auto"            # auto → cuda if it works, else cpu
TTS_VOICE_EN    = "en-IN-NeerjaNeural"   # Indian-English female (reads Hinglish well)
TTS_VOICE_HI    = "hi-IN-SwaraNeural"    # Hindi female (for Devanagari text)
TTS_EDGE_TIMEOUT = 5.0                   # s (+1 s per 100 chars) before the offline voice takes over (slow Wi-Fi)
TTS_EDGE_RETRY_AFTER = 60                # after a slow/failed online voice, use the offline one for this many s
TTS_OFFLINE_VOICES = ["Heera", "Zira"]   # offline Windows voice to use (female, like the online one), in order
WAKE_WORDS      = ["akasha", "aakasha", "akaasha", "akash", "aakash", "akasa", "akaasa", "okasha", "akashaa",
                   "aakaash", "akashi", "आकाश", "आकाशा", "अकाशा", "आकाषा"]
FOLLOWUP_WINDOW = 10.0              # seconds you can keep talking without the wake word
MIC_DEVICE      = None              # None = Windows default mic; or a device number from scripts/voice_test.py
MIC_MIN_THRESHOLD = 0.006           # lowest speech level (RMS) — lower it if a quiet mic never triggers
REQUIRE_WAKE_WORD = True            # False → every phrase is a command while hands-free mode is on

# ── Apps ─────────────────────────────────────────────────────────────────────
DEFAULT_BROWSER = ""                # "" = Windows default; or "brave" / "chrome" / "edge" / "firefox"
SCREEN_HIDE_SELF = True             # minimise the AKASHA window while taking a screenshot to describe

# ── Screen awareness ────────────────────────────────────────────────────────
WATCHER_ENABLED        = True
WATCHER_INTERVAL       = 20         # seconds between active-window checks
WATCHER_CODING_MINUTES = 15         # coding this long continuously → "need help?"
WATCHER_COOLDOWN       = 600        # min seconds between proactive pings

# ── Security ─────────────────────────────────────────────────────────────────
ADMIN_USER             = "shivansh"
ADMIN_SESSION_MINUTES  = 30         # admin auto-logout after this much inactivity
ADMIN_MAX_ATTEMPTS     = 3
ADMIN_LOCKOUT_MINUTES  = 5
CONFIRM_TIMEOUT        = 90         # seconds a pending "yes/no" confirmation stays valid

# ── Faces (v2.6): the webcam knows who you are and says hello; the owner's face also unlocks admin mode
#    (FACE_UNLOCKS_ADMIN). An ordinary webcam can be fooled by a photo, hence the safeguards below.
FACES_FILE             = os.path.join(DATA_DIR, "faces", "faces.json")   # 128 numbers per picture, never a photo
FACE_SAMPLES           = 8          # pictures taken when a face is added
FACE_ENROLL_SECONDS    = 120        # an "add a face" token is valid this long
FACE_GREET_GAP_S       = 120        # greet the same person at most this often
FACE_STALE_S           = 45         # no word from the camera this long → nobody is "here" any more
FACE_UNLOCKS_ADMIN     = True       # the owner's face ("This is me") switches admin mode on (user's choice, 8 Dec;
                                    # a photo of the owner could too). Team faces only get a hello.
FACE_ADMIN_MATCH       = 0.55       # match needed to unlock (stricter than the 0.42 for saying hello)
FACE_ADMIN_AWAY_S      = 60         # face-unlocked admin mode locks when the owner is out of view this long


def _apply_overrides():
    if not os.path.exists(SETTINGS_FILE):
        return
    try:
        with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
            overrides = json.load(f)
        mod = sys.modules[__name__]
        for k, v in overrides.items():
            if k.isupper() and hasattr(mod, k):
                setattr(mod, k, v)
    except Exception as e:
        print(f"[Config] Could not read settings.json: {e}")


_apply_overrides()
os.makedirs(SCREENSHOT_DIR, exist_ok=True)
os.makedirs(UPLOAD_DIR, exist_ok=True)

# ── Emotion ──────────────────────────────────────────────────────────────────
# Rules are fast, offline and tuned for Hinglish. The transformer blend needs a
# one-time internet download from HuggingFace — keep False for the demo.
EMOTION_USE_MODEL = False
_apply_overrides()
