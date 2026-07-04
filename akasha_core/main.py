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
    return any(kw in text.lower() for kw in IDENTITY_KEYWORDS)


def is_creator_question(text: str) -> bool:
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

        self.memory.store(f"User ID: {user_id}", category="profile")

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

    def chat(self, message: str, source: str = "text") -> dict:
        """
        Full pipeline: message in → enriched response out.
        source: "text" or "voice"
        """

        print(f"\n{'─'*55}")
        print(f"  User: {message}")
        print(f"{'─'*55}")

        # ── Identity shortcuts ──────────────────────────────────────────────
        if is_identity_question(message):
            response = (
                f"I am AKASHA — आकाश. "
                f"My name means 'the infinite space where consciousness lives.' "
                f"I was built by {TEAM_NAMES} at {COLLEGE}. "
                f"I run on open-source models. I am not ChatGPT or Claude. "
                f"I am my own system. Version {VERSION}. "
                f"My purpose: to be the most honest AI ever built."
            )
            self._save(message, response, "neutral", "akasha-identity", source)
            print(f"\n  AKASHA: {response}\n{'─'*55}\n")
            return self._result(response, "neutral", 1.0, "akasha-identity", "system")

        if is_creator_question(message):
            response = (
                f"I was built by {TEAM_NAMES} at {COLLEGE}. "
                f"We are a team of 4 students who believe AI should be honest, "
                f"not just polite. Most AIs are trained to make you feel good. "
                f"We built AKASHA to tell you the truth. "
                f"This is version {VERSION} — and we are just getting started."
            )
            self._save(message, response, "neutral", "akasha-identity", source)
            print(f"\n  AKASHA: {response}\n{'─'*55}\n")
            return self._result(response, "neutral", 1.0, "akasha-identity", "system")

        # ── FAST PATH: Intent detection (skips emotion/memory/LLM) ─────────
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
        system_prompt  = self.honesty_layer.build(emotion, memory_context)
        system_prompt += f"\n\n{mood_desc}"

        # ── Step 5: Route ───────────────────────────────────────────────────
        route = self.router.route(message)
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
                    import os
                    for app in chosen:
                        ret = os.system(f'explorer shell:AppsFolder\\{app["AppID"]}')
                        if ret == 0:
                            opened_names.append(app["Name"])
                    
                    if opened_names:
                        return ("chaos", f"Embracing chaos. I just opened {len(opened_names)} random apps: {', '.join(opened_names)}.")
            except Exception as e:
                return ("chaos", f"I tried to unleash chaos, but hit an error: {e}")

        # ── Open/Launch/Start app ──────────────────────────────────────
        open_match = re.match(
            r'^(?:open|launch|start|run|chal[ao]?|khol(?:o|do)?)\s+(.+?)(?:\s+(?:please|plz|pls|karo|kar|do))?[.!]?$',
            msg, re.IGNORECASE
        )
        if open_match:
            app_name = open_match.group(1).strip().lower()
            # Remove articles
            for prefix in ["the ", "a ", "an ", "my "]:
                if app_name.startswith(prefix):
                    app_name = app_name[len(prefix):]

            if app_name in self.APP_REGISTRY or len(app_name) < 30:
                success, response = self._open_app(app_name)
                return ("app_opened" if success else "app_error", response)

        # ── Close app ──────────────────────────────────────────────────
        close_match = re.match(
            r'^(?:close|kill|quit|exit|band\s*kar(?:o|do)?)\s+(.+?)(?:\s+(?:please|plz|pls|karo|kar|do))?[.!]?$',
            msg, re.IGNORECASE
        )
        if close_match:
            app_name = close_match.group(1).strip().lower()
            # Map common names to process names
            process_map = {
                "chrome": "chrome", "firefox": "firefox", "edge": "msedge",
                "notepad": "notepad", "calculator": "calc", "calc": "calc",
                "vscode": "Code", "vs code": "Code", "explorer": "explorer",
                "spotify": "Spotify", "discord": "Discord", "teams": "Teams",
                "word": "WINWORD", "excel": "EXCEL", "powerpoint": "POWERPNT",
            }
            proc = process_map.get(app_name, app_name)
            try:
                subprocess.run(f"taskkill /IM {proc}.exe /F", shell=True,
                             capture_output=True, text=True)
                return ("app_closed", f"Done. Closed {app_name.title()}.")
            except Exception as e:
                return ("app_error", f"Couldn't close {app_name.title()}: {e}")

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
        calc_match = re.match(r'^(?:calculate|calc|what is|what\'s|kitna hai)\s+(.+)$', msg)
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
                        "description": "Run a shell/terminal command on Windows. CRITICAL: To open a file or app, you MUST use empty quotes for the title: start \"\" \"C:\\full\\path\\to\\file.pdf\". If you don't know the path, use 'dir /s /b *filename*' to find it first.",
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
                        "description": "Open an application on the user's Windows system. Use when the user asks to open, launch, or start any app.",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "app_name": {"type": "string", "description": "Name of the app to open (e.g. 'chrome', 'notepad', 'calculator', 'vscode')"}
                            },
                            "required": ["app_name"]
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
                    for tool_name, arg_key in [("execute_python", "code"), ("run_command", "command"), ("open_app", "app_name")]:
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
                for tool in tool_calls:
                    func_name = tool["function"]["name"]
                    args = tool["function"]["arguments"]

                    if func_name == "open_app":
                        app_name = args.get("app_name", "").lower()
                        print(f"  [Agent] Opening app via tool: {app_name}")
                        success, message = self._open_app(app_name)
                        output = message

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
                    else:
                        output = "Unknown tool"

                    messages.append({"role": "tool", "content": output})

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
