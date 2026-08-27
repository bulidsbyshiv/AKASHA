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
            response = "Welcome back, boss (Shivansh). Admin mode activated. Ek number 😜👌 Bolo kya chal raa hai?"
            self.conversation_history.append({"user": message, "akasha": response})
            self._save(message, response, "happy", "akasha-admin", source)
            print(f"\n  AKASHA: {response}\n{'─'*55}\n")
            return self._result(response, "happy", 1.0, "akasha-admin", "system")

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
            best_match_id = None
            
            for app in self._start_apps_cache:
                name_lower = app["Name"].lower()
                # Exact match is best
                if app_name.lower() == name_lower:
                    best_match_id = app["AppID"]
                    break
                # Partial match: all words present
                if all(word in name_lower for word in target_words):
                    best_match_id = app["AppID"]
            
            if best_match_id:
                ret = os.system(f'explorer shell:AppsFolder\\{best_match_id}')
                if ret == 0:
                    return (True, f"Done. Opening {app_name.title()} from Start Menu.")
        except Exception:
            pass

        # 3. Final Fallback (Raw name)
        ret = os.system(f'start "" "{app_name}"')
        if ret == 0:
            return (True, f"Attempted to open {app_name.title()}.")
            
        return (False, f"Couldn't find {app_name.title()} on your system. Is it installed?")

    def _detect_intent(self, message: str):
        """
        Fast intent detector — catches common system commands BEFORE calling the LLM.
        Returns (intent_type, response_text) or None if no intent matched.
        """
        import subprocess, re, random
        from datetime import datetime
        msg = message.lower().strip()

        # ── Chaos Mode (Random Apps) ───────────────────────────────────
        chaos_match = re.search(r'(\d+)\s+random\s+apps?', msg, re.IGNORECASE)
        if chaos_match:
            count = min(int(chaos_match.group(1)), 30) # Cap at 30 to prevent total crashing
            try:
                ps_cmd = "Get-StartApps | ConvertTo-Json -Compress"
                apps_json = subprocess.check_output(["powershell", "-Command", ps_cmd], text=True, creationflags=subprocess.CREATE_NO_WINDOW).strip()
                import json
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

        # ── Open/Launch/Start app ──────────────────────────────────────
        open_verbs = ["open", "launch", "start", "run", "chala", "khol"]
        if any(v in msg for v in open_verbs):
            # Skip fast intent if it's a multi-step command (e.g., 'open notepad and write')
            if " and " not in msg and " then " not in msg:
                # 1. Check known apps (handles Hinglish SOV like 'chrome open kr')
                for app in self.APP_REGISTRY.keys():
                    if re.search(rf'\b{re.escape(app)}\b', msg):
                        success, response = self._open_app(app)
                        return ("app_opened" if success else "app_error", response)
                
                # 2. Regex fallback for SVO (e.g. 'open [unknown app]')
                open_match = re.search(r'\b(?:open|launch|start|run|chalao?|kholo?)\s+([a-z0-9\- ]+?)(?:\s+(?:please|plz|pls|karo|kar|do|kr|to))?[.!]?$', msg)
                if open_match:
                    app_name = open_match.group(1).strip()
                    for prefix in ["the ", "a ", "an ", "my "]:
                        if app_name.startswith(prefix):
                            app_name = app_name[len(prefix):]
                    
                    if " and " not in app_name and " then " not in app_name and " to " not in app_name:
                        success, response = self._open_app(app_name)
                        return ("app_opened" if success else "app_error", response)

        # ── Web Search / YouTube ───────────────────────────────────────
        web_match = re.match(
            r'^(?:open\s+(?:chrome|edge|browser|firefox)\s+and\s+)?(?:google\s+|youtube\s+)(.+)$',
            msg, re.IGNORECASE
        )
        if web_match:
            query = web_match.group(1).strip()
            import urllib.parse
            
            # Clean up query if they said "search youtube for X"
            if query.lower().startswith("youtube for "):
                query = query[12:].strip()
            elif query.lower().startswith("youtube"):
                query = query[7:].strip()
                
            if not query or query.lower() == "on youtube":
                # They just asked to open youtube or search youtube without a query
                if "youtube" in msg.lower():
                    os.system('start "" "https://www.youtube.com"')
                    return ("web_search", "Opening YouTube...")
                else:
                    os.system('start "" "https://www.google.com"')
                    return ("web_search", "Opening Google...")
            
            if "youtube" in msg.lower():
                # Strip trailing " on youtube"
                clean_query = re.sub(r'\s*on youtube\s*$', '', query, flags=re.IGNORECASE)
                q = urllib.parse.quote(clean_query)
                os.system(f'start "" "https://www.youtube.com/results?search_query={q}"')
                return ("web_search", f"Searching YouTube for '{clean_query}'...")
            else:
                q = urllib.parse.quote(query)
                os.system(f'start "" "https://www.google.com/search?q={q}"')
                return ("web_search", f"Searching Google for '{query}'...")

        # ── Close app ──────────────────────────────────────────────────
        close_verbs = ["close", "kill", "quit", "exit", "band"]
        if any(v in msg for v in close_verbs):
            process_map = {
                "chrome": "chrome", "firefox": "firefox", "edge": "msedge",
                "notepad": "notepad", "calculator": "calc", "calc": "calc",
                "vscode": "Code", "vs code": "Code", "explorer": "explorer",
                "spotify": "Spotify", "discord": "Discord", "teams": "Teams",
                "word": "WINWORD", "excel": "EXCEL", "powerpoint": "POWERPNT",
            }
            for app in process_map.keys():
                if re.search(rf'\b{re.escape(app)}\b', msg):
                    proc = process_map[app]
                    try:
                        subprocess.run(f"taskkill /IM {proc}.exe /F", shell=True, capture_output=True, text=True)
                        return ("app_closed", f"Done. Closed {app.title()}.")
                    except Exception as e:
                        return ("app_error", f"Couldn't close {app.title()}: {e}")
            
            # Fallback regex for unknown apps
            close_match = re.search(r'\b(?:close|kill|quit|exit|band\s*kar(?:o|do)?)\s+([a-z0-9\- ]+?)(?:\s+(?:please|plz|pls|karo|kar|do|kr))?[.!]?$', msg)
            if close_match:
                app_name = close_match.group(1).strip()
                proc = process_map.get(app_name, app_name)
                try:
                    subprocess.run(f"taskkill /IM {proc}.exe /F", shell=True, capture_output=True, text=True)
                    return ("app_closed", f"Done. Closed {app_name.title()}.")
                except Exception as e:
                    return ("app_error", f"Couldn't close {app_name.title()}: {e}")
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

        return None

    def _generate(self, system_prompt: str, message: str, model: str) -> str:
        if self.use_real:
            return self._ollama_generate(system_prompt, message, model)
        return self._stub_generate(message)

    def _ollama_generate(self, system_prompt: str, message: str, model: str) -> str:
        try:
            import ollama
            import subprocess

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
                        "name": "open_file",
                        "description": "Open a file using its full absolute path.",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "filepath": {"type": "string", "description": "The full path to the file"}
                            },
                            "required": ["filepath"]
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
                        "description": "Store an important fact, preference, or pattern about the user in long-term memory so you remember it in future conversations.",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "fact": {"type": "string", "description": "The fact to remember (e.g. 'User loves python', 'User wants me to be sarcastic')."}
                            },
                            "required": ["fact"]
                        }
                    }
                },
                {
                    "type": "function",
                    "function": {
                        "name": "search_web",
                        "description": "Search the live internet for factual information or tutorials.",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "query": {"type": "string", "description": "The search query (e.g. 'machine learning tutorials')"}
                            },
                            "required": ["query"]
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

            resp = ollama.chat(model=model, messages=messages, tools=tools)

            # Tool execution loop
            max_iters = 5
            iters = 0
            executed_tool_signatures = set()

            def extract_fallback_tool(content):
                import json, re
                if not content: return None
                text = content.strip()
                # Look for JSON tool call in the response
                if text.startswith("{") and "name" in text and ("parameters" in text or "arguments" in text):
                    try:
                        parsed = json.loads(text)
                        if "name" in parsed:
                            args = parsed.get("parameters", parsed.get("arguments", {}))
                            return [{"function": {"name": parsed["name"], "arguments": args}}]
                    except Exception:
                        pass
                    # Regex fallback for malformed JSON
                    for tool_name, arg_key in [("execute_python", "code"), ("run_command", "command"), ("open_app", "app_name"), ("find_file", "filename"), ("open_file", "filepath"), ("close_app", "app_name"), ("send_notification", "message"), ("remember_fact", "fact"), ("search_web", "query")]:
                        if tool_name in text:
                            match = re.search(rf'"{arg_key}"\s*:\s*"(.*?)"\s*\}}', text, re.DOTALL)
                            if match:
                                return [{"function": {"name": tool_name, "arguments": {arg_key: match.group(1)}}}]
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
                        try:
                            output = subprocess.check_output(cmd, shell=True, stderr=subprocess.STDOUT, text=True, timeout=10)
                        except subprocess.TimeoutExpired:
                            output = "Command timed out after 10 seconds. (Note: Do not run interactive commands that wait for user input)."
                        except subprocess.CalledProcessError as e:
                            output = f"Error: {e.output}"

                    elif func_name == "execute_python":
                        code = args.get("code", "")
                        print(f"  [Agent] Executing python script")
                        import tempfile, os
                        with tempfile.NamedTemporaryFile(suffix=".py", delete=False, mode="w", encoding="utf-8") as f:
                            f.write(code)
                            tmp_name = f.name
                        try:
                            output = subprocess.check_output(f"python {tmp_name}", shell=True, stderr=subprocess.STDOUT, text=True, timeout=30)
                        except subprocess.TimeoutExpired:
                            output = "Script timed out after 30 seconds."
                        except subprocess.CalledProcessError as e:
                            output = f"Error: {e.output}"
                        finally:
                            os.unlink(tmp_name)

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
                        filepath = args.get("filepath", "")
                        print(f"  [Agent] Opening file: {filepath}")
                        try:
                            os.startfile(filepath)
                            output = f"Successfully opened {filepath}"
                        except Exception as e:
                            output = f"Failed to open file: {e}"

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
                            self.memory.store(fact, "user_fact")
                            output = f"Successfully remembered fact: {fact}"
                        except Exception as e:
                            output = f"Failed to remember fact: {e}"
                            
                    else:
                        output = "Unknown tool"

                    messages.append({"role": "tool", "content": output})

                if should_break:
                    break

                # Ask LLM to generate final response with tool outputs
                resp = ollama.chat(model=model, messages=messages, tools=tools)

            return resp["message"]["content"]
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
