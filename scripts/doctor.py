"""
AKASHA Doctor — checks that every feature will work on THIS PC before the demo.

    .venv\\Scripts\\python scripts\\doctor.py            quick check
    .venv\\Scripts\\python scripts\\doctor.py --full     also loads Whisper, speaks, shows a toast
"""

import importlib
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "akasha_core"))
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

FULL = "--full" in sys.argv
results = []


def check(name, fn, fix=""):
    t0 = time.time()
    try:
        info = fn()
        ok = info is not False
        detail = info if isinstance(info, str) else ""
    except Exception as e:
        ok, detail = False, f"{e.__class__.__name__}: {e}"
    mark = "✅" if ok else "❌"
    print(f" {mark} {name:38s} {detail[:90]}  ({time.time() - t0:.1f}s)")
    if not ok and fix:
        print(f"      ↳ fix: {fix}")
    results.append((name, ok))
    return ok


print("\n══════════ AKASHA DOCTOR ══════════\n")
import config  # noqa: E402

check("Python 3.10+", lambda: sys.version.split()[0] if sys.version_info >= (3, 10) else False,
      "Install Python 3.11 from python.org")
check("Windows", lambda: sys.platform == "win32" or False, "OS automation features need Windows 10/11")

PKGS = [("fastapi", "fastapi"), ("uvicorn", "uvicorn"), ("requests", "requests"), ("psutil", "psutil"),
        ("chromadb", "chromadb"), ("edge_tts", "edge-tts"), ("faster_whisper", "faster-whisper"),
        ("sounddevice", "sounddevice"), ("numpy", "numpy"), ("pypdf", "pypdf"), ("docx", "python-docx"),
        ("pptx", "python-pptx"), ("PIL", "pillow"), ("win11toast", "win11toast"), ("pyttsx3", "pyttsx3"),
        ("pycaw", "pycaw"), ("multipart", "python-multipart")]
for mod, pip in PKGS:
    check(f"package {pip}", lambda m=mod: bool(importlib.import_module(m)) and "", f"pip install {pip}")

print()
from core.llm import LLM  # noqa: E402
llm = LLM()
if check("Ollama running", lambda: llm.available() or False, "Start Ollama:  ollama serve"):
    check(f"model {config.CHAT_MODEL}", lambda: llm.has_model(config.CHAT_MODEL) or False,
          f"ollama pull {config.CHAT_MODEL}")
    check(f"vision model {config.VISION_MODEL}", lambda: llm.has_model(config.VISION_MODEL) or False,
          f"ollama pull {config.VISION_MODEL}   (needed for 'what's on my screen' and photos)")

    def vision_test():
        import io
        from PIL import Image, ImageDraw
        from core.llm import vision_safe_mode
        img = Image.new("RGB", (448, 448), "white")
        ImageDraw.Draw(img).rectangle([96, 96, 352, 352], fill="red")
        buf = io.BytesIO()
        img.save(buf, "PNG")
        out = llm.vision("What colour is the big square? Answer with one word.", [buf.getvalue()])
        if "red" not in out.lower():
            return False
        return f"answered {out[:20]!r}" + ("  (safe mode: the GPU gave garbage, so pictures take ~15 s)"
                                           if vision_safe_mode() else "")
    if llm.has_model(config.VISION_MODEL):
        check("vision model answers", vision_test,
              "Restart the PC (the GPU can get stuck), then run this again. AKASHA still works in safe mode.")

    def tool_call_test():
        import tools
        msg = llm.chat([{"role": "user", "content": "open notepad"}], tools=[tools.REGISTRY["open_app"].schema()])
        calls = msg.get("tool_calls") or []
        if not calls:
            return False
        return f"model called {calls[0]['function']['name']}({calls[0]['function'].get('arguments')})"
    check("LLM tool calling works", tool_call_test, "Use qwen2.5:7b (it supports tools) and update Ollama")

print()
import tools  # noqa: E402
check("all tools registered", lambda: f"{len(tools.REGISTRY)} tools" if not tools.LOAD_ERRORS else False,
      f"Errors: {tools.LOAD_ERRORS}")


def image_model_test():
    from tools.images import image_model_ready
    return f"{config.IMAGE_GEN_MODEL} ready (offline)" if image_model_ready() else False


check("image generation model", image_model_test,
      "pip install torch diffusers \"huggingface-hub>=1.32,<2.0\"  then  python scripts\\get_image_model.py  (~2.6 GB, "
      "needed for 'draw …' and 'make it look like …')")


def edge_test():
    from voice import tts
    data, mime = tts.synthesize("Hello, I am AKASHA.", "cheerful")
    if not data:
        return False
    return f"{mime}, {len(data) // 1024} KB" + ("" if mime == "audio/mpeg" else "  (offline fallback — no internet?)")
check("text-to-speech", edge_test, "pip install edge-tts (needs internet) or pyttsx3 (offline)")


def mic_test():
    import sounddevice as sd
    dev = sd.query_devices(kind="input")
    return dev["name"]
check("microphone", mic_test, "Plug in / enable a microphone in Windows Sound settings")


# Gestures (v2.5). Found 8 Dec: "Let desktop apps access your camera" = Off blocks Python silently.
def camera_privacy_test():
    if sys.platform != "win32":
        return "not Windows"
    import winreg
    base = r"Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\webcam"
    for hive, key, what in ((winreg.HKEY_LOCAL_MACHINE, base, "camera access is off for this PC"),
                            (winreg.HKEY_CURRENT_USER, base, "camera access is off"),
                            (winreg.HKEY_CURRENT_USER, base + r"\NonPackaged", "desktop apps may not use the camera")):
        try:
            with winreg.OpenKey(hive, key) as k:
                if str(winreg.QueryValueEx(k, "Value")[0]).lower() == "deny":
                    raise RuntimeError(what)
        except OSError:
            pass
    return "desktop apps allowed"


check("camera allowed for desktop apps", camera_privacy_test,
      "Settings → Privacy & security → Camera → turn on 'Let desktop apps access your camera'")
check("package mediapipe (gestures)", lambda: importlib.import_module("mediapipe").__version__,
      "pip install mediapipe opencv-python websockets")
check("gesture model file", lambda: os.path.exists(os.path.join(config.ROOT_DIR, "akasha_core", "gesture",
                                                                 "gesture_recognizer.task")) or False,
      "Download gesture_recognizer.task from MediaPipe into akasha_core\\gesture\\")


# Faces (v2.6): webcam recognition says hello (never a login).
def face_models_test():
    sys.path.insert(0, os.path.join(config.ROOT_DIR, "akasha_core", "gesture"))
    from face_id import FaceID, models_ready
    if not models_ready():
        return False
    FaceID()
    from core import faces
    n = len(faces.list_people())
    return f"YuNet + SFace load · {n} face{'s' if n != 1 else ''} added" + ("" if n else " (Settings → Faces)")


check("face recognition models", face_models_test, "python scripts\\get_face_models.py  (≈37 MB, one time)")
if FULL:
    def camera_test():
        import cv2
        for idx in range(3):
            cap = cv2.VideoCapture(idx, cv2.CAP_DSHOW)
            ok = cap.isOpened() and cap.read()[0]
            cap.release()
            if ok:
                return f"camera {idx} gives pictures"
        return False
    check("webcam gives pictures", camera_test, "Close other apps using the camera (Teams, Zoom, Camera app)")

if FULL:
    def whisper_test():
        import numpy as np
        from voice import stt
        stt.load()
        stt.transcribe(np.zeros(16000, dtype=np.float32))    # a REAL transcription, not just loading
        return stt.backend()
    check("speech-to-text (Whisper)", whisper_test, "pip install faster-whisper  (first load downloads the model)")

print()
from security import auth  # noqa: E402
check("admin password set", lambda: auth.is_configured() or False, "python scripts\\set_admin_password.py")
if sys.platform == "win32":
    from tools.communication import read_windows_notifications
    check("read Windows notifications", lambda: f"{len(read_windows_notifications(5))} recent", "")
    from tools.apps import start_menu_apps
    check("Start Menu app list", lambda: f"{len(start_menu_apps())} apps" if start_menu_apps() else False,
          "PowerShell Get-StartApps failed")
    from tools.system import system_stats
    check("system stats", lambda: system_stats().splitlines()[1], "pip install psutil")
    if FULL:
        from tools.winapi import toast
        check("desktop notification", lambda: toast("AKASHA Doctor", "If you see this, notifications work ✅",
                                                     blocking=True) or "sent — did you see it?", "pip install win11toast")
        from voice import tts
        check("speak out loud", lambda: tts.speak("Doctor check complete. I'm ready for the demo.", "cheerful") or False,
              "Check speakers / volume")

passed = sum(ok for _, ok in results)
print(f"\n══════════ {passed}/{len(results)} checks passed ══════════")
if passed < len(results):
    print("Fix the ❌ items above, then run this again.")
