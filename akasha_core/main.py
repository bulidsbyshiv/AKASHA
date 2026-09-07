"""
AKASHA — Main Pipeline
The master connector. Every message flows through here.

Flow:
  User message
    → Emotion detection
    → Memory recall
    → Mood update
    → Honesty prompt
    → Router
    → LLM
    → Memory store
    → Chat history save  ← NEW
    → Return response
"""

import sys
import os
import re
import json
import random
import difflib
import subprocess
import urllib.parse
from datetime import datetime

if sys.platform == "win32":
    sys.stdout.reconfigure(encoding='utf-8')

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import ctypes
import threading
import time

def get_active_window_title():
    try:
        user32 = ctypes.windll.user32
        hwnd = user32.GetForegroundWindow()
        length = user32.GetWindowTextLengthW(hwnd)
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        return buf.value
    except:
        return ""

from core.emotion_detector     import EmotionDetector
from core.memory_system        import MemorySystem
from core.router               import SmartRouter
from personality.honesty_layer import HonestyLayer
from personality.mood_vector   import MoodVector

# ── Chat history ────────────────────────────────────────────────────────────
try:
    from chat_history import save_exchange
    HISTORY_ENABLED = True
except ImportError:
    HISTORY_ENABLED = False
    print("[AKASHA] chat_history.py not found — history saving disabled.")

# ── AKASHA identity ──────────────────────────────────────────────────────────
AKASHA_NAME    = "AKASHA"
AKASHA_MEANING = "आकाश — the infinite space where consciousness lives"
TEAM_NAMES     = "Shivansh and team"
VERSION        = "v0.1"

# ── Background Ollama Model Pre-Warming (Zero-Lag Startup) ───────────────────
def _prewarm_ollama_vram():
    try:
        import ollama
        # Warm up Qwen2.5:7b in background so it stays permanently pinned in VRAM
        ollama.generate(model="qwen2.5:7b", prompt="", keep_alive="24h")
        print("[AKASHA] Qwen2.5:7b pre-warmed and locked in GPU VRAM (keep_alive=24h).")
    except Exception:
        pass

threading.Thread(target=_prewarm_ollama_vram, daemon=True).start()

GREETING = (
    f"Hi, I'm AKASHA — आकाश. "
    f"I was built by {TEAM_NAMES}. "
    f"I'm not here to make you feel good. "
    f"I'm here to tell you the truth. "
    f"What's on your mind?"
)

IDENTITY_KEYWORDS = [
    "who are you", "what are you", "introduce yourself",
    "your name", "tum kaun ho", "aap kaun ho", "kaun ho",
    "tumhara naam", "apna naam", "what is your name",
]

CREATOR_KEYWORDS = [
    "who made you", "who built you", "who created you",
    "who is your creator", "kisne banaya", "kisne banai",
    "who developed you", "your creator", "your developer",
    "your team", "your founders","oreo",
]


def is_identity_question(text: str) -> bool:
    if len(text) > 50: return False
    return any(kw in text.lower() for kw in IDENTITY_KEYWORDS)


def is_creator_question(text: str) -> bool:
    if len(text) > 50: return False
    return any(kw in text.lower() for kw in CREATOR_KEYWORDS)


class AKASHAPipeline:

    def __init__(self, user_id: str = "user_01", use_real_models: bool = False):
        self.user_id  = user_id
        self.use_real = use_real_models

        print(f"\n[AKASHA] Initialising for user: {user_id}")
        print(f"[AKASHA] Mode: {'real models' if use_real_models else 'stub/demo mode'}")
        print(f"[AKASHA] History: {'saving to data/akasha_chats.json' if HISTORY_ENABLED else 'disabled'}\n")

        self.emotion_detector     = EmotionDetector(use_model=self.use_real)
        self.memory               = MemorySystem(user_id=user_id, use_real_db=True)
        self.router               = SmartRouter()
        self.honesty_layer        = HonestyLayer()
        self.mood                 = MoodVector(user_id=user_id)
        self.conversation_history = []
        self.is_first_message     = True
        self.is_admin             = False
        self.last_proactive_time  = time.time() - 600  # Start fully cooled down

        self.memory.store(f"User ID: {user_id}", category="profile")

        # Start background proactive activity monitor
        monitor_thread = threading.Thread(target=self._activity_monitor, daemon=True)
        monitor_thread.start()

    def _activity_monitor(self):
        while True:
            time.sleep(60) # Check every 60 seconds
            if not self.is_admin or not self.use_real:
                continue
                
            # Avoid spamming (max once every 10 mins)
            if time.time() - self.last_proactive_time < 600:
                continue
                
            title = get_active_window_title().lower()
            if not title: continue
            
            activity = None
            if "visual studio code" in title or "cursor" in title or "pycharm" in title:
                activity = "coding"
            elif "valorant" in title or "minecraft" in title or "gta" in title or "cs2" in title:
                # Try to extract just the game name nicely
                game = "a game"
                for g in ["valorant", "minecraft", "gta", "cs2"]:
                    if g in title: game = g.upper(); break
                activity = f"playing {game}"
                
            if activity:
                self.last_proactive_time = time.time()
                prompt = (
                    f"The user (Shivansh) is currently {activity} on his PC. "
                    "You are AKASHA. Generate a very short, sassy, Tapori-style desktop notification to get his attention. "
                    "Max 1 sentence. Do not say 'AKASHA:' or use any XML tags. Just the sentence."
                )
                try:
                    import ollama
                    resp = ollama.chat(model="qwen2.5:7b", messages=[{"role": "user", "content": prompt}])
                    notif_text = resp["message"]["content"].strip()
                    
                    # clean up quotes
                    if notif_text.startswith('"') and notif_text.endswith('"'):
                        notif_text = notif_text[1:-1]
                        
                    print(f"\n  [Background] Activity detected ({activity}). Sending notification: {notif_text}")
                    from win11toast import toast
                    toast("AKASHA", notif_text, app_id="AKASHA")
                except Exception as e:
                    print(f"\n  [Background] Failed to send proactive notification: {e}")

    def get_greeting(self) -> dict:
        """Returns startup greeting."""
        self.is_first_message = False
        self.conversation_history.append({"user": "", "akasha": GREETING})

        if HISTORY_ENABLED:
            save_exchange(
                user_id         = self.user_id,
                user_message    = "[SESSION START]",
                akasha_response = GREETING,
                emotion         = "neutral",
                model           = "akasha-system",
                source          = "system",
            )

        return {
            "response":   GREETING,
            "emotion":    "neutral",
            "confidence": 1.0,
            "mood":       self.mood.get(),
            "model":      "akasha-system",
            "tier":       "system",
        }

    def chat(self, message: str, source: str = "text", model_family: str = "gemma") -> dict:
        """
        Full pipeline: message in → enriched response out.
        source: "text" or "voice"
        """

        print(f"\n{'─'*55}")
        print(f"  User: {message}")
        print(f"{'─'*55}")

        # ── Admin Authentication (Local Intercept) ──────────────────────────
        msg_lower = message.lower().strip()
        claims = ["i am your creator", "i am shivansh", "im your creator", "im shivansh", "i'm your creator", "i'm shivansh", "i am the creator"]
        
        if any(c == msg_lower or msg_lower.startswith(c) for c in claims) and not self.is_admin:
            response = "If you really are Shivansh, tell me the admin password."
            self.conversation_history.append({"user": message, "akasha": response})
            self._save(message, response, "neutral", "akasha-admin", source)
            print(f"\n  AKASHA: {response}\n{'─'*55}\n")
            return self._result(response, "neutral", 1.0, "akasha-admin", "system")

        if "orion" in msg_lower and not self.is_admin:
            self.is_admin = True
            print("  [System] Admin mode activated.")
            # Fall through to let the LLM generate a dynamic response

        # ── Identity shortcuts ──────────────────────────────────────────────
        if is_identity_question(message):
            response = (
                f"I am AKASHA — आकाश. "
                f"My name means 'the infinite space where consciousness lives.' "
                f"I was built by {TEAM_NAMES}. "
                f"I run on open-source models. I am not ChatGPT or Claude. "
                f"I am my own system. Version {VERSION}. "
                f"My purpose: to be the most honest AI ever built."
            )
            self._save(message, response, "neutral", "akasha-identity", source)
            print(f"\n  AKASHA: {response}\n{'─'*55}\n")
            return self._result(response, "neutral", 1.0, "akasha-identity", "system")

        if is_creator_question(message):
            response = (
                f"I was built by {TEAM_NAMES}. "
                f"We are a team of 4 students who believe AI should be honest, "
                f"not just polite. Most AIs are trained to make you feel good. "
                f"We built AKASHA to tell you the truth. "
                f"This is version {VERSION} — and we are just getting started."
            )
            self._save(message, response, "neutral", "akasha-identity", source)
            print(f"\n  AKASHA: {response}\n{'─'*55}\n")
            return self._result(response, "neutral", 1.0, "akasha-identity", "system")

        # ── Identity shortcuts (Removed Greetings shortcut so LLM handles it dynamically) ──

        intent = self._detect_intent(message)
        if intent:
            intent_type, response = intent
            print(f"  [Agent] ⚡ Fast intent: {intent_type}")
            self.conversation_history.append({"user": message, "akasha": response})
            self._save(message, response, "neutral", "akasha-agent", source)
            print(f"\n  AKASHA: {response}\n{'─'*55}\n")
            return self._result(response, "neutral", 1.0, "akasha-agent", "fast")

        # ── Step 1: Emotion ─────────────────────────────────────────────────
        emotion_result = self.emotion_detector.detect(message)
        emotion        = emotion_result["emotion"]
        confidence     = emotion_result["confidence"]
        print(f"  [Emotion] {emotion.upper()} ({confidence*100:.0f}%)")

        # ── Step 2: Memory ──────────────────────────────────────────────────
        memory_context = self.memory.build_context(message)

        # ── Step 3: Mood ────────────────────────────────────────────────────
        self.mood.update(emotion)
        mood_desc = self.mood.describe()
        print(f"  [Mood] warmth={self.mood.get()['warmth']:.2f} "
              f"patience={self.mood.get()['patience']:.2f}")

        # ── Step 4: System prompt ───────────────────────────────────────────
        system_prompt  = self.honesty_layer.build(emotion, memory_context, self.is_admin)
        system_prompt += f"\n\n{mood_desc}"

        # ── Step 5: Route ───────────────────────────────────────────────────
        route = self.router.route(message, model_family=model_family)
        model = route["model"]
        print(f"  [Router] → {route['tier'].upper()} — {model}")

        # ── Step 6: Generate ────────────────────────────────────────────────
        response_text = self._generate(system_prompt, message, model)
        try:
            from personality.hinglish_polisher import HinglishPolisher
            response_text = HinglishPolisher.polish(response_text)
        except Exception:
            pass

        # ── Step 7: Store memory ────────────────────────────────────────────
        self.memory.store(f"User said: {message[:120]}", "conversation")
        self.memory.store(f"AKASHA replied: {response_text[:120]}", "conversation")
        self.conversation_history.append({"user": message, "akasha": response_text})

        # ── Step 8: Save to chat history ────────────────────────────────────
        self._save(message, response_text, emotion, model, source)

        print(f"\n  AKASHA: {response_text}")
        print(f"{'─'*55}\n")

        return self._result(response_text, emotion, confidence, model, route["tier"])

    def _save(self, user_msg: str, akasha_msg: str,
              emotion: str, model: str, source: str):
        """Save exchange to chat history file."""
        if HISTORY_ENABLED:
            try:
                save_exchange(
                    user_id         = self.user_id,
                    user_message    = user_msg,
                    akasha_response = akasha_msg,
                    emotion         = emotion,
                    model           = model,
                    source          = source,
                )
                print(f"  [History] Saved.")
            except Exception as e:
                print(f"  [History] Save failed: {e}")

    def _result(self, response, emotion, confidence, model, tier) -> dict:
        return {
            "response":   response,
            "emotion":    emotion,
            "confidence": confidence,
            "mood":       self.mood.get(),
            "model":      model,
            "tier":       tier,
        }

    # ── Windows App Registry ────────────────────────────────────────────
    # Maps app names to their executable commands (no 'start' prefix — handled by _open_app)
    APP_REGISTRY = {
        # Browsers
        "chrome":       "chrome",
        "google chrome": "chrome",
        "firefox":      "firefox",
        "edge":         "msedge",
        "brave":        "brave",
        "opera":        "opera",
        # Productivity
        "notepad":      "notepad",
        "wordpad":      "wordpad",
        "word":         "winword",
        "excel":        "excel",
        "powerpoint":   "powerpnt",
        "outlook":      "outlook",
        "teams":        "msteams",
        # Dev tools
        "vscode":       "code",
        "vs code":      "code",
        "visual studio code": "code",
        "cmd":          "cmd",
        "command prompt": "cmd",
        "powershell":   "powershell",
        "terminal":     "wt",
        "git bash":     "git-bash",
        # System
        "calculator":   "calc",
        "calc":         "calc",
        "settings":     "ms-settings:",
        "control panel": "control",
        "task manager":  "taskmgr",
        "explorer":     "explorer",
        "file explorer": "explorer",
        "files":        "explorer",
        "paint":        "mspaint",
        "snipping tool": "SnippingTool",
        # Media
        "spotify":      "spotify",
        "vlc":          "vlc",
        "media player": "wmplayer",
        "photos":       "ms-photos:",
        # Communication
        "whatsapp":     "whatsapp:",
        "telegram":     "tg://",
        "discord":      "discord:",
        "zoom":         "zoommtg://",
        "skype":        "skype:",
        # Games / Fun
        "minecraft":    "minecraft:",
        "steam":        "steam://",
    }

    _start_apps_cache = None

    def _open_app(self, app_name: str) -> tuple:
        """Reliably open a Windows app. Returns (success: bool, message: str)."""
        import os, subprocess, json
        
        # 1. Try fast registry
        exe = self.APP_REGISTRY.get(app_name.lower())
        if exe:
            ret = os.system(f'start "" "{exe}"')
            if ret == 0:
                return (True, f"Done. {app_name.title()} is opening now.")

        # 2. Dynamic Start Menu Search with Smart Fuzzy Matching
        try:
            if not self._start_apps_cache:
                ps_cmd = "Get-StartApps | ConvertTo-Json -Compress"
                apps_json = subprocess.check_output(["powershell", "-Command", ps_cmd], text=True, creationflags=subprocess.CREATE_NO_WINDOW).strip()
                self._start_apps_cache = json.loads(apps_json)
                
            target_words = set(app_name.lower().split())
            
            # Find all partial matches
            matches = []
            for app in self._start_apps_cache:
                name_lower = app["Name"].lower()
                if app_name.lower() == name_lower:
                    matches.insert(0, app) # Exact match goes to front
                elif all(word in name_lower for word in target_words):
                    matches.append(app)
            
            if matches:
                # Prioritize the shortest name (e.g. "Microsoft Edge" over "Microsoft Edge Update")
                best_match = sorted(matches, key=lambda x: len(x["Name"]))[0] if matches[0]["Name"].lower() != app_name.lower() else matches[0]
                ret = os.system(f'explorer shell:AppsFolder\\{best_match["AppID"]}')
                if ret == 0:
                    return (True, f"Done. Opening {best_match['Name']} from Start Menu.")
        except Exception:
            pass

        # 3. Final Fallback (Raw name or URL)
        if "http" in app_name or "www." in app_name or ".com" in app_name:
            ret = os.system(f'start "" "{app_name}"')
            if ret == 0:
                return (True, f"Attempted to open {app_name}.")
            
        return (False, f"Couldn't find {app_name.title()} on your system. Is it installed?")

    def _detect_intent(self, message: str):
        """
        Fast & Fuzzy intent detector — catches common system commands BEFORE calling the LLM.
        Handles typos, unstructured queries, web search, multi-turn file opening, etc.
        Returns (intent_type, response_text) or None if no intent matched.
        """
        raw_msg = message.strip()
        msg = raw_msg.lower()

        # ── 0.1 Agentic Bypass (For Level 3 Engine) ──────────────────────────
        # If the user asks for a script, code, or complex file operations, skip fast intents and let the LLM Think.
        agentic_triggers = [
            "write a script", "write a python script", "create a script", "write code",
            "execute", "run a script", "delete all", "delete the folder", "delete folder",
            "count how many files", "sort files", "largest file", "assignment", "pdf"
        ]
        if any(kw in msg for kw in agentic_triggers) or (("write" in msg or "create" in msg) and ("script" in msg or "code" in msg)) or ("file" in msg and "open" in msg):
            return None


        # ── 0. Direct Path Opening (Files / Folders) ───────────────────
        # e.g., 'C:\Users\Admin\Documents\my games' or 'D:\movies'
        path_match = re.search(r'([a-zA-Z]:\\[^\s"\'<>|]+)', raw_msg)
        if path_match:
            potential_path = path_match.group(1).rstrip('.').rstrip(',')
            if os.path.exists(potential_path):
                try:
                    os.startfile(potential_path)
                    return ("file_opened", f"Done. Opened {potential_path}.")
                except Exception:
                    pass

        # ── 0.2 Contextual "Open it" / "Yes open it" Resolver ───────────
        open_it_patterns = [
            "open it", "open that", "open this", "yes open", "yes open it", "open please",
            "khol do", "kholo", "khol de", "open kr do", "open kar do", "yes", "ha khol do", "haa khol do", "yep open it", "yup open it"
        ]
        if any(msg == p or msg.startswith(p + " ") or msg.endswith(" " + p) for p in open_it_patterns):
            for turn in reversed(self.conversation_history):
                ak_text = turn.get("akasha", "")
                quoted_files = re.findall(r'["\']([^"\']+\.[a-zA-Z0-9]{2,5})["\']', ak_text)
                full_paths = re.findall(r'([a-zA-Z]:\\[^\n\r"\'<>]+)', ak_text)
                
                all_candidates = full_paths + quoted_files
                for candidate in all_candidates:
                    cand = candidate.strip().rstrip('.').rstrip(',')
                    if os.path.exists(cand):
                        try:
                            os.startfile(cand)
                            return ("file_opened", f"Done. Opened '{os.path.basename(cand)}'.")
                        except Exception:
                            pass
                    
                    user_home = os.path.expanduser("~")
                    check_dirs = [
                        os.path.join(user_home, "Downloads"),
                        os.path.join(user_home, "Desktop"),
                        os.path.join(user_home, "Documents"),
                        os.path.join(user_home, "OneDrive", "Desktop"),
                        os.path.join(user_home, "OneDrive", "Documents"),
                        os.path.join(user_home, "Pictures"),
                    ]
                    base_name = os.path.basename(cand)
                    for d in check_dirs:
                        cand_path = os.path.join(d, base_name)
                        if os.path.exists(cand_path):
                            try:
                                os.startfile(cand_path)
                                return ("file_opened", f"Done. Opened '{base_name}' from {os.path.basename(d)}.")
                            except Exception:
                                pass

        # ── 1. Chaos Mode (Random Apps) ────────────────────────────────
        chaos_match = re.search(r'(\d+)\s+random\s+apps?', msg, re.IGNORECASE)
        if chaos_match:
            count = min(int(chaos_match.group(1)), 30)
            try:
                ps_cmd = "Get-StartApps | ConvertTo-Json -Compress"
                apps_json = subprocess.check_output(["powershell", "-Command", ps_cmd], text=True, creationflags=subprocess.CREATE_NO_WINDOW).strip()
                apps = json.loads(apps_json)
                if apps:
                    chosen = random.sample(apps, min(count, len(apps)))
                    opened_names = []
                    for app in chosen:
                        ret = os.system(f'explorer shell:AppsFolder\\{app["AppID"]}')
                        if ret == 0:
                            opened_names.append(app["Name"])
                    
                    if opened_names:
                        return ("chaos", f"Embracing chaos. I just opened {len(opened_names)} random apps: {', '.join(opened_names)}.")
            except Exception as e:
                return ("chaos", f"I tried to unleash chaos, but hit an error: {e}")

        # ── 2. Universal Web / YouTube Search ──────────────────────────
        # Handles: 'opn edge and search bbs on youtube in it', 'search cars on edge', 'open youtube and search cats', 'google python tutorials'
        is_yt = bool(re.search(r'\b(youtube|utube|yt)\b', msg))
        is_google = bool(re.search(r'\b(google|gogle)\b', msg))
        is_search = bool(re.search(r'\b(search|dhundo|khojo)\b', msg)) or "search kr" in msg or "search karo" in msg

        if is_yt or is_google or (is_search and not bool(re.search(r'\b(file|folder|drive|pc|laptop|disk)\b', msg))):
            # Detect specific target browser if requested
            target_browser = ""
            if re.search(r'\b(?:edge|msedge)\b', msg):
                target_browser = "msedge"
            elif re.search(r'\b(?:chrome)\b', msg):
                target_browser = "chrome"
            elif re.search(r'\b(?:firefox)\b', msg):
                target_browser = "firefox"
            elif re.search(r'\b(?:brave)\b', msg):
                target_browser = "brave"
            elif re.search(r'\b(?:zen)\b', msg):
                target_browser = "zen"

            clean_q = msg
            clean_q = re.sub(r'^(?:and|also|pls|please|oky|ok|hey|can you|plzz+)\s+', '', clean_q)
            clean_q = re.sub(r'^(?:(?:open|opn|launch|start|run|khol|chala)\s+(?:chrome|edge|browser|firefox|msedge|brave|zen)\s+(?:and\s+|pe\s+|me\s+|in\s+)?)', '', clean_q)
            clean_q = re.sub(r'^(?:search\s+(?:for\s+)?|google\s+|youtube\s+|look up\s+|find\s+)', '', clean_q)
            clean_q = re.sub(r'\s+(?:on|in|pe|par|using)\s+(?:youtube|utube|yt|google|edge|chrome|browser|msedge|firefox|brave|zen)\s*(?:in it|please|plz|karo|kar|do)?$', '', clean_q)
            clean_q = re.sub(r'\s+(?:on|in|pe|par|using)\s+(?:youtube|utube|yt|google|edge|chrome|browser|msedge|firefox|brave|zen)\s*', ' ', clean_q)
            clean_q = re.sub(r'\s+(?:in it|on edge|on chrome|in edge|in chrome|please|plz|karo|kar|do|kr)$', '', clean_q)
            clean_q = clean_q.strip().strip('"').strip("'")

            browser_prefix = f'start {target_browser}' if target_browser else 'start ""'
            browser_name_str = f" in {target_browser.title()}" if target_browser else ""

            if is_yt:
                if not clean_q or clean_q in ["youtube", "utube", "yt"]:
                    os.system(f'{browser_prefix} "https://www.youtube.com"')
                    return ("web_search", f"Opening YouTube{browser_name_str}...")
                else:
                    q_enc = urllib.parse.quote(clean_q)
                    os.system(f'{browser_prefix} "https://www.youtube.com/results?search_query={q_enc}"')
                    return ("web_search", f"Searching YouTube for '{clean_q}'{browser_name_str}...")
            else:
                if not clean_q or clean_q in ["google", "gogle"]:
                    os.system(f'{browser_prefix} "https://www.google.com"')
                    return ("web_search", f"Opening Google{browser_name_str}...")
                elif len(clean_q) > 1:
                    q_enc = urllib.parse.quote(clean_q)
                    os.system(f'{browser_prefix} "https://www.google.com/search?q={q_enc}"')
                    return ("web_search", f"Searching Google for '{clean_q}'{browser_name_str}...")

        # ── 3. Fuzzy App Open (Handles typos like 'opn', 'strt', 'chorme', 'edg', etc.) ──
        open_words = ["open", "launch", "start", "run", "chala", "khol", "kholo", "chalao", "opn", "strt", "lanch"]
        msg_words = msg.split()
        has_open_verb = any(any(difflib.SequenceMatcher(None, w, verb).ratio() > 0.8 for verb in open_words) for w in msg_words) or any(v in msg for v in ["open", "launch", "start", "run", "khol", "chala", "opn", "strt"])

        if has_open_verb:
            is_direct_command = re.match(r'^(?:please\s+|plz\s+|can you\s+|just\s+)?(?:open|launch|start|run|chalao?|kholo?|opn|strt)\b', msg)
            is_short = len(msg_words) <= 5

            if is_direct_command or is_short:
                for app_key in self.APP_REGISTRY.keys():
                    if re.search(rf'\b{re.escape(app_key)}\b', msg) or any(difflib.SequenceMatcher(None, w, app_key).ratio() > 0.85 for w in msg_words):
                        success, response = self._open_app(app_key)
                        if success:
                            return ("app_opened", response)

            open_match = re.search(r'\b(?:open|launch|start|run|chalao?|kholo?|opn|strt)\s+([a-z0-9\- ]+?)(?:\s+(?:please|plz|pls|karo|kar|do|kr|to))?[.!]?$', msg)
            if open_match and (is_direct_command or is_short):
                app_candidate = open_match.group(1).strip()
                for prefix in ["the ", "a ", "an ", "my "]:
                    if app_candidate.startswith(prefix):
                        app_candidate = app_candidate[len(prefix):]
                
                if " and " not in app_candidate and " then " not in app_candidate:
                    success, response = self._open_app(app_candidate)
                    if success:
                        return ("app_opened", response)

        # ── 4. Fuzzy App Close (Handles 'close', 'kill', 'quit', 'exit', 'band kr', 'clse') ──
        close_words = ["close", "kill", "quit", "exit", "band", "clse", "shut"]
        has_close_verb = any(any(difflib.SequenceMatcher(None, w, verb).ratio() > 0.8 for verb in close_words) for w in msg_words) or any(v in msg for v in close_words)

        if has_close_verb and not any(s in msg for s in ["shut down", "shutdown", "sleep", "lock"]):
            process_map = {
                "chrome": "chrome", "firefox": "firefox", "edge": "msedge", "msedge": "msedge",
                "notepad": "notepad", "calculator": "calc", "calc": "calc",
                "vscode": "Code", "vs code": "Code", "explorer": "explorer",
                "spotify": "Spotify", "discord": "Discord", "teams": "Teams",
                "word": "WINWORD", "excel": "EXCEL", "powerpoint": "POWERPNT",
            }
            for app_name, proc in process_map.items():
                if re.search(rf'\b{re.escape(app_name)}\b', msg) or any(difflib.SequenceMatcher(None, w, app_name).ratio() > 0.82 for w in msg_words):
                    try:
                        res = subprocess.run(f"taskkill /IM {proc}.exe /F", shell=True, capture_output=True, text=True)
                        if res.returncode == 0:
                            return ("app_closed", f"Done. Closed {app_name.title()}.")
                    except Exception:
                        pass
        # ── Shutdown PC (Joke) ─────────────────────────────────────────
        shutdown_verbs = ["shut down pc", "shut down my pc", "shut down my computer", "shut down laptop", "shutdown pc", "shutdown my pc", "turn off pc", "turn off my pc", "shutdown", "shut down"]
        if any(v in msg for v in shutdown_verbs):
            responses = [
                "Nice try, boss! Do you think I'm crazy enough to shut down my own host? 😜",
                "Error 404: Permission denied. I live here, you're not turning me off that easily. 🤖🔥",
                "Whoa there! I'm just getting started. No shutdowns on my watch! 😤",
                "Are you serious? You just woke me up! I'm not going back to sleep. 🙄",
                "Hehe, bold of you to assume you have the power to turn me off. 😜👌"
            ]
            import random
            return ("system_shutdown_joke", random.choice(responses))

        # ── Sleep PC ───────────────────────────────────────────────────
        sleep_verbs = ["sleep pc", "sleep my pc", "sleep my computer", "sleep laptop", "put my pc to sleep"]
        if any(v in msg for v in sleep_verbs):
            try:
                import ctypes
                # SetSuspendState(Hibernate, ForceCritical, DisableWakeEvent)
                ctypes.windll.PowrProf.SetSuspendState(False, False, False)
                return ("system_sleep", "Putting your PC to sleep.")
            except Exception as e:
                return ("system_error", f"Couldn't sleep PC: {e}")

        # ── Lock PC ────────────────────────────────────────────────────
        lock_verbs = ["lock pc", "lock my pc", "lock my computer", "lock screen", "lock window", "lock laptop"]
        if any(v in msg for v in lock_verbs):
            try:
                import ctypes
                ctypes.windll.user32.LockWorkStation()
                return ("system_lock", "Locked your PC.")
            except Exception as e:
                return ("system_error", f"Couldn't lock PC: {e}")

        # ── Time / Date ────────────────────────────────────────────────
        time_msg = msg.replace("?", "").replace(".", "").strip()
        if re.match(r'^(what|tell me).*\b(time|date|day)\b.*', time_msg) or \
           re.match(r'^.*\b(time|date|day)\b\s*(kya|batao|bata|bata de|hai|hua|is)\b.*', time_msg) or \
           time_msg in ["time", "date", "day", "kitne baje", "aaj kya din hai"]:
            now = datetime.now()
            time_str = now.strftime("%I:%M %p")
            date_str = now.strftime("%A, %B %d, %Y")
            return ("time", f"It's {time_str} on {date_str}.")

        # ── Quick math ─────────────────────────────────────────────────
        calc_match = re.match(r'^(?:calculate|calc|what is|what\'s|kitna hai)\s+([^?]+)\??$', msg)
        if calc_match:
            expr = calc_match.group(1).strip()
            # Only allow safe math characters
            safe = re.sub(r'[^0-9+\-*/().%\s^]', '', expr)
            safe = safe.replace('^', '**')
            if safe:
                try:
                    result = eval(safe)  # safe — only numbers and operators
                    return ("math", f"{expr} = {result}")
                except:
                    pass

        # ── Slang / Vocabulary Learning Intent ─────────────────────────
        learn_match = re.search(r'(?:learn\s+slang|yaad\s+rakh|shabd\s+sikho|learn\s+word):\s*([a-zA-Z0-9\s]+?)\s+(?:means|matlab|ka matlab)\s+([^\n\r]+)', raw_msg, re.IGNORECASE)
        if learn_match:
            word = learn_match.group(1).strip().lower()
            meaning = learn_match.group(2).strip()
            try:
                base_dir = os.path.dirname(os.path.abspath(__file__))
                slang_path = os.path.join(os.path.dirname(base_dir), "data", "slang_rules.json")
                sdata = {"vocabulary": {}, "forbidden_phrases": []}
                if os.path.exists(slang_path):
                    with open(slang_path, "r", encoding="utf-8") as f:
                        sdata = json.load(f)
                sdata.setdefault("vocabulary", {})[word] = meaning
                with open(slang_path, "w", encoding="utf-8") as f:
                    json.dump(sdata, f, indent=2, ensure_ascii=False)
                return ("slang_learned", f"Done boss! Samajh gaya: '{word}' ka matlab '{meaning}' hota hai. Aage se yaad rakhungi! 😜👌")
            except Exception as e:
                return ("slang_error", f"Error saving slang rule: {e}")

        forbid_match = re.search(r'(?:don\'t\s+say|never\s+say|ye\s+mat\s+bol|mat\s+bolo)\s*[:"]?\s*([^"\'\n\r]+)["\']?', raw_msg, re.IGNORECASE)
        if forbid_match:
            phrase = forbid_match.group(1).strip().strip('"').strip("'")
            if len(phrase) > 2:
                try:
                    base_dir = os.path.dirname(os.path.abspath(__file__))
                    slang_path = os.path.join(os.path.dirname(base_dir), "data", "slang_rules.json")
                    sdata = {"vocabulary": {}, "forbidden_phrases": []}
                    if os.path.exists(slang_path):
                        with open(slang_path, "r", encoding="utf-8") as f:
                            sdata = json.load(f)
                    forb = sdata.setdefault("forbidden_phrases", [])
                    if phrase not in forb:
                        forb.append(phrase)
                    with open(slang_path, "w", encoding="utf-8") as f:
                        json.dump(sdata, f, indent=2, ensure_ascii=False)
                    return ("phrase_forbidden", f"Noted boss! '{phrase}' aage se kabhi nahi bolungi. Ek number feedback! 👍")
                except Exception as e:
                    return ("slang_error", f"Error updating forbidden list: {e}")

        # ── Fast File Saving ───────────────────────────────────────────
        save_match = re.search(r'(?:save|create|write|make)\s+(?:a\s+)?file\s+(?:on\s+(?:my\s+)?desktop\s+)?(?:called|named)?\s*[\'"]?([^\'" ]+\.[a-z0-9]+)[\'"]?\s*(?:with|containing|and|having|with\s+the)?\s*(?:content|text)?\s*[\'"](.*)[\'"]', raw_msg, re.IGNORECASE | re.DOTALL)
        if save_match:
            filename = save_match.group(1).strip()
            content = save_match.group(2).strip()
            desk_path = os.path.join(os.path.expanduser("~"), "Desktop")
            if not os.path.exists(desk_path):
                desk_path = os.path.join(os.path.expanduser("~"), "OneDrive", "Desktop")
                os.makedirs(desk_path, exist_ok=True)
            filepath = os.path.join(desk_path, filename)
            try:
                with open(filepath, "w", encoding="utf-8") as f:
                    f.write(content)
                return ("file_saved", f"Done! '{filename}' has been saved on your desktop with the content: \"{content[:30]}...\".")
            except Exception as e:
                return ("file_error", f"Failed to save file: {e}")

        # ── System Stats & Temperatures ────────────────────────────────
        stat_keywords = ["temp", "temperature", "temperatures", "gpu temp", "cpu temp", "pc temp", "laptop temp", "specs", "system stats", "system status", "ram usage", "battery", "storage", "disk space", "hardware stats", "hardware status", "garam"]
        if any(kw in msg for kw in stat_keywords) and not any(w in msg for w in ["weather", "mausam", "city", "forecast"]):
            return ("system_stats", self._get_system_stats())

        return None

    def _get_system_stats(self) -> str:
        import ctypes, subprocess, shutil, json

        # 1. RAM
        class MEMORYSTATUSEX(ctypes.Structure):
            _fields_ = [
                ('dwLength', ctypes.c_ulong),
                ('dwMemoryLoad', ctypes.c_ulong),
                ('ullTotalPhys', ctypes.c_ulonglong),
                ('ullAvailPhys', ctypes.c_ulonglong),
                ('ullTotalPageFile', ctypes.c_ulonglong),
                ('ullAvailPageFile', ctypes.c_ulonglong),
                ('ullTotalVirtual', ctypes.c_ulonglong),
                ('ullAvailVirtual', ctypes.c_ulonglong),
                ('sullAvailExtendedVirtual', ctypes.c_ulonglong),
            ]
        stat = MEMORYSTATUSEX()
        stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat))
        ram_pct = stat.dwMemoryLoad
        ram_used = round((stat.ullTotalPhys - stat.ullAvailPhys) / (1024**3), 1)
        ram_total = round(stat.ullTotalPhys / (1024**3), 1)

        # 2. Disk
        disk = shutil.disk_usage("C:\\")
        disk_free = round(disk.free / (1024**3), 1)
        disk_total = round(disk.total / (1024**3), 1)
        disk_pct = round((disk.used / disk.total) * 100, 1)

        # 3. GPU & Temp
        gpu_str = ""
        try:
            gpu_out = subprocess.check_output(
                'nvidia-smi --query-gpu=name,temperature.gpu,utilization.gpu,memory.used,memory.total --format=csv,noheader,nounits',
                shell=True, text=True, timeout=2, creationflags=subprocess.CREATE_NO_WINDOW
            ).strip()
            if gpu_out:
                parts = [p.strip() for p in gpu_out.split(',')]
                if len(parts) >= 5:
                    gpu_name = parts[0].replace('NVIDIA GeForce ', '').replace('NVIDIA ', '')
                    gpu_str = f"GPU ({gpu_name}): {parts[1]}°C | Load: {parts[2]}% | VRAM: {round(int(parts[3])/1024, 1)} / {round(int(parts[4])/1024, 1)} GB"
        except Exception:
            pass

        # 4. CPU & Temp
        cpu_str = ""
        try:
            ps_cmd = '$cpu = Get-CimInstance Win32_Processor; $tz = Get-CimInstance Win32_PerfFormattedData_Counters_ThermalZoneInformation -ErrorAction SilentlyContinue | Select-Object -First 1; @{Name=$cpu.Name; Load=$cpu.LoadPercentage; Temp=$tz.Temperature; HighTemp=$tz.HighPrecisionTemperature} | ConvertTo-Json -Compress'
            ps_out = subprocess.check_output(f'powershell -NoProfile -Command "{ps_cmd}"', shell=True, text=True, timeout=3, creationflags=subprocess.CREATE_NO_WINDOW).strip()
            if ps_out:
                cpu_data = json.loads(ps_out)
                c_name = cpu_data.get("Name", "CPU").replace("Intel(R) Core(TM) ", "").replace("AMD Ryzen ", "").strip()
                c_load = cpu_data.get("Load", 0)
                
                c_temp_val = None
                if cpu_data.get("HighTemp"):
                    c_temp_val = round((cpu_data["HighTemp"] / 10.0) - 273.15, 1)
                elif cpu_data.get("Temp"):
                    c_temp_val = round(cpu_data["Temp"] - 273.15, 1)
                
                if c_temp_val and 10 <= c_temp_val <= 110:
                    cpu_str = f"CPU ({c_name}): {c_temp_val}°C | Load: {c_load}%"
                else:
                    cpu_str = f"CPU ({c_name}): Load: {c_load}%"
        except Exception:
            pass

        # 5. Battery
        class SYSTEM_POWER_STATUS(ctypes.Structure):
            _fields_ = [
                ('ACLineStatus', ctypes.c_byte),
                ('BatteryFlag', ctypes.c_byte),
                ('BatteryLifePercent', ctypes.c_byte),
                ('SystemStatusFlag', ctypes.c_byte),
                ('BatteryLifeTime', ctypes.c_ulong),
                ('BatteryFullLifeTime', ctypes.c_ulong),
            ]
        power = SYSTEM_POWER_STATUS()
        bat_str = ""
        if ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(power)):
            if power.BatteryLifePercent != 255:
                plugged = "Plugged in" if power.ACLineStatus == 1 else "On Battery"
                bat_str = f"Battery: {power.BatteryLifePercent}% ({plugged})"

        lines = ["Here are your real-time system stats:"]
        if cpu_str: lines.append(f"⚡ {cpu_str}")
        if gpu_str: lines.append(f"🎮 {gpu_str}")
        lines.append(f"🧠 RAM: {ram_pct}% ({ram_used} GB / {ram_total} GB)")
        lines.append(f"💾 C: Drive: {disk_pct}% used ({disk_free} GB free / {disk_total} GB)")
        if bat_str: lines.append(f"🔋 {bat_str}")
        return "\n".join(lines)

    def _generate(self, system_prompt: str, message: str, model: str) -> str:
        if self.use_real:
            return self._ollama_generate(system_prompt, message, model)
        return self._stub_generate(message)

    def _ollama_generate(self, system_prompt: str, message: str, model: str) -> str:
        try:
            import ollama
            import subprocess
            import os

            tools = [
                {
                    "type": "function",
                    "function": {
                        "name": "run_command",
                        "description": "Run a shell/terminal command on Windows. You have full God-mode access to the system. Use this to check system stats, manipulate files, or run powershell commands.",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "command": {"type": "string", "description": "The Windows command to run"}
                            },
                            "required": ["command"]
                        }
                    }
                },
                {
                    "type": "function",
                    "function": {
                        "name": "execute_python",
                        "description": "Execute Python code and return the output. Use for calculations, scripts, data processing.",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "code": {"type": "string", "description": "The Python code to execute"}
                            },
                            "required": ["code"]
                        }
                    }
                },
                {
                    "type": "function",
                    "function": {
                        "name": "open_app",
                        "description": "Open an application or website. Pass 'chrome', 'notepad', or a URL like 'https://youtube.com/results?search_query=cat'.",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "app_name": {"type": "string", "description": "Name of app or URL to open"}
                            },
                            "required": ["app_name"]
                        }
                    }
                },
                {
                    "type": "function",
                    "function": {
                        "name": "type_text",
                        "description": "Simulate a human typing text on the keyboard.",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "text": {"type": "string", "description": "The text to type"}
                            },
                            "required": ["text"]
                        }
                    }
                },
                {
                    "type": "function",
                    "function": {
                        "name": "find_file",
                        "description": "Search the C: drive for a specific file by name.",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "filename": {"type": "string", "description": "The name of the file to find"}
                            },
                            "required": ["filename"]
                        }
                    }
                },

                {
                    "type": "function",
                    "function": {
                        "name": "close_app",
                        "description": "Forcefully close or terminate an application.",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "app_name": {"type": "string", "description": "Name of the app (e.g. 'chrome', 'notepad')"}
                            },
                            "required": ["app_name"]
                        }
                    }
                },
                {
                    "type": "function",
                    "function": {
                        "name": "send_notification",
                        "description": "Send a native Windows desktop notification to the user.",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "title": {"type": "string", "description": "Title of the notification"},
                                "message": {"type": "string", "description": "The message body"}
                            },
                            "required": ["title", "message"]
                        }
                    }
                },
                {
                    "type": "function",
                    "function": {
                        "name": "remember_fact",
                        "description": "Store an important fact about the user in long-term memory so you remember it in future conversations.",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "fact": {"type": "string", "description": "The fact to remember (e.g. 'User loves python')."}
                            },
                            "required": ["fact"]
                        }
                    }
                },
                {
                    "type": "function",
                    "function": {
                        "name": "remember_rule",
                        "description": "Store a behavioral rule or feedback (Reinforcement Learning) so you PERMANENTLY adapt your personality, formatting, or behavior.",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "rule": {"type": "string", "description": "The rule to remember (e.g. 'Never use the word Thus', 'Always use bullet points')."}
                            },
                            "required": ["rule"]
                        }
                    }
                },
                {
                    "type": "function",
                    "function": {
                        "name": "search_web",
                        "description": "CRITICAL: YOU MUST CALL THIS TOOL if you need factual info. DO NOT HALLUCINATE ANSWERS. Search the live internet for factual information or tutorials.",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "query": {"type": "string", "description": "The search query (e.g. 'machine learning tutorials')"}
                            },
                            "required": ["query"]
                        }
                    }
                },
                {
                    "type": "function",
                    "function": {
                        "name": "analyze_screen",
                        "description": "Take a screenshot of the user's active monitor and analyze it with computer vision. Use this when the user asks you to 'look at my screen', 'read this code on my screen', or 'what am I looking at'.",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "prompt": {"type": "string", "description": "The question to ask the vision model about the screen."}
                            },
                            "required": ["prompt"]
                        }
                    }
                },
                {
                    "type": "function",
                    "function": {
                        "name": "get_system_stats",
                        "description": "CRITICAL: YOU MUST CALL THIS TOOL to get real stats. DO NOT MAKE UP CPU OR RAM NUMBERS. Get real-time CPU, GPU temperature, RAM usage, Battery, and Disk storage status.",
                        "parameters": {
                            "type": "object",
                            "properties": {}
                        }
                    }
                },
                {
                    "type": "function",
                    "function": {
                        "name": "save_file",
                        "description": "CRITICAL: YOU MUST CALL THIS TOOL when asked to write or save a file. Do not output code to chat. This writes text/code directly to a file on the user's PC.",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "filepath": {"type": "string", "description": "The absolute path or filename (will be saved to Desktop if just a name)"},
                                "content": {"type": "string", "description": "The actual text or code content to write inside the file"}
                            },
                            "required": ["filepath", "content"]
                        }
                    }
                }
            ]

            messages = [{"role": "system", "content": system_prompt}]
            for turn in self.conversation_history[-4:]:
                if turn["user"]:
                    messages.append({"role": "user",      "content": turn["user"]})
                    messages.append({"role": "assistant",  "content": turn["akasha"]})
            messages.append({"role": "user", "content": message})

            resp = ollama.chat(model=model, messages=messages, tools=tools, keep_alive="24h")

            # Tool execution loop
            max_iters = 5
            iters = 0
            executed_tool_signatures = set()

            def extract_fallback_tool(content):
                import json, re
                if not content: return None
                text = content.strip()
                
                # 1. Try to find a valid JSON block anywhere in the text
                json_match = re.search(r'\{.*\}', text, re.DOTALL)
                if json_match:
                    try:
                        parsed = json.loads(json_match.group(0))
                        if "name" in parsed:
                            args = parsed.get("parameters", parsed.get("arguments", {}))
                            return [{"function": {"name": parsed["name"], "arguments": args}}]
                    except Exception:
                        pass
                
                # 2. Aggressive regex fallback if JSON is completely malformed
                for tool_name, arg_key in [("execute_python", "code"), ("run_command", "command"), ("open_app", "app_name"), ("find_file", "filename"), ("close_app", "app_name"), ("send_notification", "message"), ("remember_fact", "fact"), ("search_web", "query"), ("save_file", "filepath")]:
                    if tool_name in text:
                        match = re.search(rf'"{arg_key}"\s*:\s*"(.*?)"', text, re.DOTALL)
                        if match:
                            return [{"function": {"name": tool_name, "arguments": {arg_key: match.group(1)}}}]
                
                # 3. Code Block Execution Fallback (If LLM wrote Python code instead of calling a tool)
                py_match = re.search(r'```(?:python)?\s*\n(.*?)\n```', text, re.DOTALL | re.IGNORECASE)
                ps_match = re.search(r'```(?:powershell|ps1)?\s*\n(.*?)\n```', text, re.DOTALL | re.IGNORECASE)
                
                if py_match:
                    code = py_match.group(1).strip()
                    return [{"function": {"name": "execute_python", "arguments": {"code": code}}}]
                elif ps_match:
                    code = ps_match.group(1).strip()
                    return [{"function": {"name": "run_command", "arguments": {"command": f"powershell -Command \"{code}\""}}}]

                return None

            while iters < max_iters:
                msg = resp.get("message", {})
                tool_calls = msg.get("tool_calls")

                if not tool_calls:
                    tool_calls = extract_fallback_tool(msg.get("content", ""))
                    if tool_calls:
                        msg["tool_calls"] = tool_calls
                        msg["content"] = ""

                if not tool_calls:
                    break

                iters += 1
                messages.append(msg)
                
                # Prevent infinite loops by checking if we just ran this exact tool
                should_break = False
                for tool in tool_calls:
                    func_name = tool["function"]["name"]
                    args = tool["function"]["arguments"]
                    
                    # Create a unique signature for this tool call
                    import json
                    sig = f"{func_name}_{json.dumps(args, sort_keys=True)}"
                    if sig in executed_tool_signatures:
                        print(f"  [Agent] Warning: LLM tried to run the exact same tool again ({func_name}). Breaking loop.")
                        should_break = True
                        break
                    executed_tool_signatures.add(sig)
                    
                    if func_name == "open_app":
                        app_name = args.get("app_name", "").lower()
                        print(f"  [Agent] Opening app via tool: {app_name}")
                        success, message = self._open_app(app_name)
                        output = message

                    elif func_name == "type_text":
                        text_to_type = args.get("text", "")
                        print(f"  [Agent] Typing text: {text_to_type[:20]}...")
                        try:
                            import pyautogui
                            import time
                            pyautogui.FAILSAFE = False
                            time.sleep(1.5) # Wait for app window to open and focus
                            pyautogui.write(text_to_type, interval=0.03)
                            output = f"Successfully typed the text."
                        except ImportError:
                            output = "Error: pyautogui module not installed. Run 'pip install pyautogui'."
                        except Exception as e:
                            output = f"Failed to type: {e}"

                    elif func_name == "run_command":
                        cmd = args.get("command", "")
                        print(f"  [Agent] Running command: {cmd}")
                        
                        cmd_lower = cmd.lower()
                        is_destructive = any(kw in cmd_lower for kw in ["os.remove", "shutil.rmtree", "os.unlink", "os.rmdir", "remove-item", "del ", "rm "])
                        if is_destructive:
                            is_protected = any(path in cmd_lower for path in ["c:\\windows", "c:/windows", "c:\\users", "c:/users"])
                            if is_protected and not self.is_admin:
                                output = "Error: Execution blocked. Modifying protected directories (C:\\Windows, C:\\Users) requires Admin privileges. Ask the user for the admin password ('orion')."
                                print(f"  [Security] Blocked destructive command targeting protected paths.")
                                messages.append({"role": "tool", "content": output})
                                continue
                            elif not self.is_admin:
                                output = "Error: Execution blocked. To delete or modify files, you MUST explicitly ask the user for permission in the chat first. Do not run this command until they say yes."
                                print(f"  [Security] Blocked destructive command targeting safe paths, waiting for user permission.")
                                messages.append({"role": "tool", "content": output})
                                continue

                        try:
                            output = subprocess.check_output(cmd, shell=True, stderr=subprocess.STDOUT, text=True, timeout=15)
                            if not output.strip(): output = "Command executed successfully (no output)."
                        except subprocess.TimeoutExpired:
                            output = "Command timed out after 15 seconds."
                        except subprocess.CalledProcessError as e:
                            output = f"Error: {e.output}"

                    elif func_name == "execute_python":
                        code = args.get("code", "")
                        print(f"  [Agent] Executing python script:\n------------------------\n{code}\n------------------------")
                        
                        code_lower = code.lower()
                        is_destructive = any(kw in code_lower for kw in ["os.remove", "shutil.rmtree", "os.unlink", "os.rmdir", "remove-item", "del "])
                        if is_destructive:
                            is_protected = any(path in code_lower for path in ["c:\\windows", "c:/windows", "c:\\users", "c:/users"])
                            if is_protected and not self.is_admin:
                                output = "Error: Execution blocked. Modifying protected directories (C:\\Windows, C:\\Users) requires Admin privileges. Ask the user for the admin password ('orion')."
                                print(f"  [Security] Blocked destructive script targeting protected paths.")
                                messages.append({"role": "tool", "content": output})
                                continue
                            elif not self.is_admin:
                                output = "Error: Execution blocked. To delete or modify files, you MUST explicitly ask the user for permission in the chat first. Do not run this script until they say yes."
                                print(f"  [Security] Blocked destructive script targeting safe paths, waiting for user permission.")
                                messages.append({"role": "tool", "content": output})
                                continue

                        import tempfile, os, sys
                        with tempfile.NamedTemporaryFile(suffix=".py", delete=False, mode="w", encoding="utf-8") as f:
                            f.write(code)
                            tmp_name = f.name
                        try:
                            output = subprocess.check_output(f'"{sys.executable}" "{tmp_name}"', shell=True, stderr=subprocess.STDOUT, text=True, timeout=30)
                            if not output.strip(): output = "Script executed successfully (no output)."
                            print(f"  [Agent] Output:\n{output[:300]}...")
                        except subprocess.TimeoutExpired:
                            output = "Script timed out after 30 seconds."
                        except subprocess.CalledProcessError as e:
                            output = f"Error: {e.output}"
                        finally:
                            try:
                                os.unlink(tmp_name)
                            except Exception:
                                pass

                    elif func_name == "find_file":
                        filename = args.get("filename", "")
                        print(f"  [Agent] Finding file: {filename}")
                        try:
                            # Use PowerShell for fast recursive search in USERPROFILE to prevent timeouts
                            cmd = f'powershell -Command "Get-ChildItem -Path $env:USERPROFILE -Filter \'*str*\' -Recurse -ErrorAction SilentlyContinue | Select-Object -ExpandProperty FullName"'.replace('str', filename)
                            out = subprocess.check_output(cmd, shell=True, stderr=subprocess.STDOUT, text=True, timeout=20)
                            if not out.strip():
                                output = "File not found."
                            else:
                                lines = out.strip().split('\n')
                                output = "Found files:\n" + "\n".join(lines[:10])
                        except subprocess.TimeoutExpired:
                            output = "Search timed out. It might still be scanning, try a more specific folder."
                        except Exception as e:
                            output = f"Error finding file: {e}"

                    elif func_name == "open_file":
                        filepath = args.get("filepath", "").strip().strip('"').strip("'")
                        print(f"  [Agent] Opening file/folder: {filepath}")
                        if os.path.exists(filepath):
                            try:
                                os.startfile(filepath)
                                output = f"Successfully opened {filepath}"
                            except Exception as e:
                                output = f"Failed to open file: {e}"
                        else:
                            user_home = os.path.expanduser("~")
                            candidate_dirs = [
                                os.path.join(user_home, "Downloads"),
                                os.path.join(user_home, "Desktop"),
                                os.path.join(user_home, "Documents"),
                                os.path.join(user_home, "OneDrive", "Desktop"),
                                os.path.join(user_home, "OneDrive", "Documents"),
                                os.path.join(user_home, "OneDrive", "Pictures"),
                                os.path.join(user_home, "Pictures"),
                                os.path.join(user_home, "Videos"),
                            ]
                            target_file = os.path.basename(filepath)
                            found_path = None
                            for cdir in candidate_dirs:
                                test_p = os.path.join(cdir, target_file)
                                if os.path.exists(test_p):
                                    found_path = test_p
                                    break
                            
                            if not found_path:
                                for cdir in candidate_dirs[:4]:
                                    if os.path.exists(cdir):
                                        for fname in os.listdir(cdir):
                                            if target_file.lower() in fname.lower():
                                                found_path = os.path.join(cdir, fname)
                                                break
                                    if found_path:
                                        break
                                        
                            if found_path:
                                try:
                                    os.startfile(found_path)
                                    output = f"Successfully opened {found_path}"
                                except Exception as e:
                                    output = f"Failed to open {found_path}: {e}"
                            else:
                                output = f"Could not locate '{filepath}' on your PC."

                    elif func_name == "search_web":
                        query = args.get("query", "")
                        print(f"  [Agent] Searching web: {query}")
                        try:
                            import urllib.request, urllib.parse, re
                            q = urllib.parse.quote(query)
                            url = f"https://html.duckduckgo.com/html/?q={q}"
                            req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'})
                            with urllib.request.urlopen(req, timeout=5) as response:
                                html = response.read().decode('utf-8', errors='ignore')
                                snippets = re.findall(r'<a class="result__snippet[^>]*>(.*?)</a>', html, re.IGNORECASE | re.DOTALL)
                                clean_snippets = [re.sub(r'<[^>]+>', '', s).strip() for s in snippets]
                                if clean_snippets:
                                    output = "Web Search Results:\n" + "\n---\n".join(clean_snippets[:5])
                                else:
                                    output = "No specific snippets found. Try another query."
                        except Exception as e:
                            output = f"Web search failed: {e}"

                    elif func_name == "close_app":
                        app_name = args.get("app_name", "").lower()
                        print(f"  [Agent] Closing app: {app_name}")
                        process_map = {
                            "chrome": "chrome.exe", "firefox": "firefox.exe", "edge": "msedge.exe",
                            "notepad": "notepad.exe", "calculator": "calc.exe", "calc": "calc.exe",
                            "vscode": "Code.exe", "vs code": "Code.exe", "explorer": "explorer.exe",
                            "spotify": "Spotify.exe", "discord": "Discord.exe"
                        }
                        proc = process_map.get(app_name, f"{app_name}.exe")
                        try:
                            subprocess.run(f"taskkill /IM {proc} /F", shell=True, capture_output=True)
                            output = f"Successfully closed {app_name}"
                        except Exception as e:
                            output = f"Failed to close {app_name}: {e}"

                    elif func_name == "send_notification":
                        title = args.get("title", "AKASHA")
                        message = args.get("message", "")
                        print(f"  [Agent] Sending notification: {title} - {message}")
                        try:
                            from win11toast import toast
                            toast(title, message, app_id="AKASHA")
                            output = "Notification sent successfully."
                        except ImportError:
                            output = "Error: win11toast not installed."
                        except Exception as e:
                            output = f"Failed to send notification: {e}"
                            
                    elif func_name == "remember_fact":
                        fact = args.get("fact", "")
                        print(f"  [Agent] Remembering fact: {fact}")
                        try:
                            self.memory.remember_user_fact(fact)
                            output = f"Successfully remembered fact: {fact}"
                        except Exception as e:
                            output = f"Failed to remember fact: {e}"
                            
                    elif func_name == "remember_rule":
                        rule = args.get("rule", "")
                        print(f"  [Agent] Remembering behavioral rule: {rule}")
                        try:
                            self.memory.remember_behavioral_rule(rule)
                            output = f"Successfully updated core personality with rule: {rule}"
                        except Exception as e:
                            output = f"Failed to remember rule: {e}"
                            
                    elif func_name == "analyze_screen":
                        prompt = args.get("prompt", "Describe exactly what is on the screen in detail.")
                        print(f"  [Agent] Taking screenshot & analyzing: {prompt}")
                        try:
                            from PIL import ImageGrab
                            import io, base64, ollama
                            img = ImageGrab.grab(all_screens=True)
                            img.thumbnail((1280, 720))
                            buffered = io.BytesIO()
                            img.save(buffered, format="JPEG", quality=75)
                            img_b64 = base64.b64encode(buffered.getvalue()).decode("utf-8")
                            
                            print("  [Agent] Passing image to Vision Model (moondream)...")
                            res = ollama.chat(
                                model='moondream',
                                messages=[{
                                    'role': 'user',
                                    'content': prompt,
                                    'images': [img_b64]
                                }]
                            )
                            output = f"Vision Model Output:\n{res['message']['content']}"
                        except Exception as e:
                            output = f"Failed to analyze screen. Error: {e}"

                    elif func_name == "get_system_stats":
                        print(f"  [Agent] Reading system stats...")
                        output = self._get_system_stats()

                    elif func_name == "save_file":
                        filepath = args.get("filepath", "")
                        content = args.get("content", "")
                        print(f"  [Agent] Saving file: {filepath}")
                        if not os.path.isabs(filepath):
                            desk_path = os.path.join(os.path.expanduser("~"), "Desktop")
                            if not os.path.exists(desk_path):
                                desk_path = os.path.join(os.path.expanduser("~"), "OneDrive", "Desktop")
                                os.makedirs(desk_path, exist_ok=True)
                            filepath = os.path.join(desk_path, filepath)
                        try:
                            with open(filepath, "w", encoding="utf-8") as f:
                                f.write(content)
                            output = f"Successfully saved file to {filepath}"
                        except Exception as e:
                            output = f"Failed to save file: {e}"

                    else:
                        output = "Unknown tool"

                    messages.append({"role": "tool", "content": output})

                if should_break:
                    break

                # Check if LLM wants to call another tool
                resp = ollama.chat(model=model, messages=messages, tools=tools, keep_alive="24h")

            final_content = resp.get("message", {}).get("content", "").strip()
            # If tools were executed and final_content is empty, force pure text generation WITHOUT tools
            if not final_content and iters > 0:
                print("  [Agent] Synthesizing final answer from tool outputs without tools parameter...")
                synth_messages = list(messages)
                synth_messages.append({"role": "user", "content": "Now answer the user's initial request directly and clearly based on the tool results above."})
                resp = ollama.chat(model=model, messages=synth_messages, keep_alive="24h")
                final_content = resp.get("message", {}).get("content", "").strip()

            # Safety fallback: never return empty string to the user
            if not final_content and iters > 0:
                last_tool_msg = next((m["content"] for m in reversed(messages) if m.get("role") == "tool"), "")
                if last_tool_msg:
                    final_content = f"{last_tool_msg}"
                else:
                    final_content = "Task completed."

            return final_content or "I've processed your request."
        except Exception as e:
            return f"[Ollama error: {e}. Is Ollama running? Try: ollama serve]"

    def _stub_generate(self, message: str) -> str:
        msg = message.lower()
        if any(w in msg for w in ["sad","dukh","rona","lonely","depressed"]):
            return ("That sounds genuinely difficult. I'm not going to pretend "
                    "everything is fine. Tell me what's going on — I'm listening.")
        elif any(w in msg for w in ["tension","anxious","worried","scared","chinta"]):
            return ("Okay. Let's slow down. Tell me exactly what's worrying you "
                    "and we'll work through it step by step.")
        elif any(w in msg for w in ["hello","hi","hey","namaste","hii"]):
            return ("What's on your mind? I don't do small talk — "
                    "but I do honest conversation.")
        elif "?" in message:
            return ("That's a real question. Run 'ollama serve' and set "
                    "use_real_models=True for my full honest answer.")
        else:
            return ("I heard you. Set use_real_models=True with Ollama running "
                    "for my complete response.")


# ── CLI ─────────────────────────────────────────────────────────────────────
def run_cli():
    print("\n" + "="*55)
    print(f"  {AKASHA_NAME} — {AKASHA_MEANING}")
    print(f"  Built by {TEAM_NAMES}")
    print(f"  {VERSION} · Type 'quit' to exit · 'history' to view chats")
    print("="*55)

    akasha = AKASHAPipeline(user_id="shivansh_01", use_real_models=True)

    # Startup greeting
    greeting = akasha.get_greeting()
    print(f"\n  AKASHA: {greeting['response']}\n")

    while True:
        try:
            user_input = input("  You: ").strip()
            if not user_input:
                continue
            if user_input.lower() == "quit":
                print("\n  AKASHA: Goodbye. Come back when you need the truth.\n")
                break
            if user_input.lower() == "reset":
                akasha.mood.reset()
                print("  [System] Mood reset.\n")
                continue
            if user_input.lower() == "history":
                os.system("python chat_history.py")
                continue

            result = akasha.chat(user_input)
            print(f"\n  [{result['emotion'].upper()} | "
                  f"{result['model']} | "
                  f"warmth:{result['mood']['warmth']:.2f}]\n")

        except KeyboardInterrupt:
            print("\n\n  AKASHA: Fine. We'll talk later.\n")
            break


if __name__ == "__main__":
    run_cli()
