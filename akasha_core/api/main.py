"""
AKASHA — FastAPI backend (v2). Backwards compatible with the Electron UI and gesture module.

Run:   python -m uvicorn akasha_core.api.main:app --host 127.0.0.1 --port 8000
Docs:  http://127.0.0.1:8000/docs

Security: bind to 127.0.0.1 (this PC only). Binding to 0.0.0.0 would let anyone on the
same Wi-Fi drive an assistant that controls this computer.
"""

import base64
import os
import sys
import tempfile
import threading
import time
from typing import Optional

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import config
from main import AKASHAPipeline, VERSION
from core.llm import LLM

app = FastAPI(title="AKASHA API", description="आकाश — The only AI that tells you the truth.", version=VERSION)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=False,
                   allow_methods=["*"], allow_headers=["*"])

_sessions: dict = {}
_sessions_lock = threading.Lock()
_active = {"user_id": "guest"}


def get_session(user_id: str, use_real: bool = True) -> AKASHAPipeline:
    user_id = (user_id or "guest").lower()
    with _sessions_lock:
        if user_id not in _sessions:
            p = AKASHAPipeline(user_id=user_id, use_real_models=use_real)
            _attach_voice(p)
            _sessions[user_id] = p
        _active["user_id"] = user_id
        return _sessions[user_id]


def active_session():
    return _sessions.get(_active["user_id"])


def _attach_voice(p):
    """Let reminders / proactive answers speak if hands-free mode is on."""
    def speak(text):
        from voice.assistant import get_assistant
        va = get_assistant()
        if va.running:
            va.say(text, p.mood.voice_style())
    p.speak = speak


ui_dir = os.path.join(config.ROOT_DIR, "akasha_electron", "ui")
if os.path.exists(ui_dir):
    app.mount("/ui", StaticFiles(directory=ui_dir, html=True), name="ui")


@app.on_event("startup")
def _startup():
    from awareness import screen_watcher
    screen_watcher.set_pipeline_provider(active_session)
    screen_watcher.start()
    threading.Thread(target=LLM().warm_up, daemon=True).start()


def clean_response(text: str) -> str:
    import re
    for tag in ("Current memory", "Memory", "System", "User said", "AKASHA replied", "Emotion", "Mood",
                "Router", "History"):
        text = re.sub(r"\[" + tag + r"[^\]]*\]", "", text, flags=re.IGNORECASE | re.DOTALL)
    text = re.sub(r"YOUR CURRENT MOOD.*?(?:\n\n|$)", "", text, flags=re.DOTALL)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def tts_b64(text: str, style: str = "neutral"):
    try:
        from voice import tts
        data, mime = tts.synthesize(text, style)
        if data:
            return base64.b64encode(data).decode("ascii"), mime
    except Exception as e:
        print(f"[TTS] {e}")
    return None, None


# ── Models ───────────────────────────────────────────────────────────────────
class ChatRequest(BaseModel):
    message: str
    user_id: Optional[str] = "guest"
    use_real_models: Optional[bool] = True
    model_family: Optional[str] = None
    speak: Optional[bool] = False


class ChatResponse(BaseModel):
    response: str
    emotion: str
    confidence: float
    mood: dict
    model: str
    tier: str
    user_id: str
    timestamp: float
    audio_base64: Optional[str] = None
    audio_mime: Optional[str] = None
    pending: bool = False
    admin: bool = False
    actions: list = []
    voice_style: str = "neutral"
    signals: list = []
    intensity: float = 0.0
    lang: str = "english"
    images: list = []          # local paths of pictures this turn made (shown in the chat via GET /image)
    memories: list = []        # long-term memories recalled for this turn (the UI's live panel)
    awaiting_password: bool = False   # the next message is the admin password: the UI masks it
    chat_id: str = ""         # the conversation this turn was saved in ("previous chats")


def _turn_images(actions: list) -> list:
    out = []
    for a in actions or []:
        p = (a.get("data") or {}).get("image")
        if a.get("ok") and p and p not in out and os.path.isfile(p):
            out.append(p)
    return out


def _to_response(result: dict, user_id: str, audio=(None, None)) -> ChatResponse:
    return ChatResponse(
        images=_turn_images(result.get("actions", [])),
        response=clean_response(result["response"]), emotion=result["emotion"],
        confidence=result["confidence"], mood=result["mood"], model=result["model"], tier=result["tier"],
        user_id=user_id, timestamp=time.time(), audio_base64=audio[0], audio_mime=audio[1],
        pending=result.get("pending", False), admin=result.get("admin", False),
        actions=result.get("actions", []), voice_style=result.get("voice_style", "neutral"),
        signals=result.get("signals", []), intensity=result.get("intensity", 0.0),
        lang=result.get("lang", "english"), memories=result.get("memories", []),
        awaiting_password=result.get("awaiting_password", False), chat_id=result.get("chat_id", ""))


# ── Core endpoints ───────────────────────────────────────────────────────────
@app.get("/")
def root():
    return {"status": "running", "name": "AKASHA API", "version": VERSION,
            "message": "आकाश — The only AI that tells you the truth."}


@app.get("/health")
def health():
    return {"status": "healthy", "sessions": len(_sessions), "version": VERSION}


@app.get("/ollama/status")
def ollama_status():
    llm = LLM()
    if not llm.available():
        return {"status": "offline"}
    return {"status": "running", "models": llm.models(), "chat_model": config.CHAT_MODEL,
            "chat_model_installed": llm.has_model(config.CHAT_MODEL),
            "vision_model_installed": llm.has_model(config.VISION_MODEL)}


@app.post("/chat", response_model=ChatResponse)
def chat(req: ChatRequest):
    if not req.message or not req.message.strip():
        raise HTTPException(400, "Message cannot be empty.")
    if len(req.message) > 4000:
        raise HTTPException(400, "Message too long. Max 4000 characters.")
    try:
        session = get_session(req.user_id, req.use_real_models)
        result = session.chat(req.message, source="text")
        audio = tts_b64(result["response"], result.get("voice_style", "neutral")) if req.speak else (None, None)
        return _to_response(result, req.user_id, audio)
    except HTTPException:
        raise
    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(500, f"{e.__class__.__name__}: {e}")


@app.get("/events/{user_id}")
def events(user_id: str, since: float = 0.0):
    """UI polls this to show voice turns, reminders and proactive messages."""
    s = _sessions.get(user_id.lower())
    return {"events": s.events_since(since) if s else [], "now": time.time()}


@app.get("/mood/{user_id}")
def get_mood(user_id: str):
    s = get_session(user_id)
    return {"user_id": user_id, "mood": s.mood.get(), "describe": s.mood.describe()}


@app.post("/mood/{user_id}/reset")
def reset_mood(user_id: str):
    get_session(user_id).mood.reset()
    return {"status": "reset", "user_id": user_id}


@app.delete("/session/{user_id}")
def clear_session(user_id: str):
    with _sessions_lock:
        if _sessions.pop(user_id.lower(), None):
            return {"status": "cleared", "user_id": user_id}
    raise HTTPException(404, f"No session for '{user_id}'.")


@app.get("/sessions")
def list_sessions():
    return {"active_sessions": len(_sessions), "user_ids": list(_sessions.keys()), "active": _active["user_id"]}


@app.get("/profiles")
def get_profiles():
    from personality.honesty_layer import USER_PROFILES
    return [{k: p[k] for k in ("id", "name", "display_name", "role", "tone_badge", "short_desc", "greeting")}
            for p in USER_PROFILES.values()]


@app.get("/greeting/{user_id}")
def get_user_greeting(user_id: str, use_real: bool = True):
    return get_session(user_id, use_real).get_greeting()


# ── Previous chats + settings (the UI's left column and ⚙ Settings) ────────
class SettingsRequest(BaseModel):
    nickname: Optional[str] = None


@app.get("/chats/{user_id}")
def chats_list(user_id: str):
    from chat_history import list_chats
    s = get_session(user_id)
    return {"chats": list_chats(s.user_id), "current": s.chat_id}


@app.post("/chats/{user_id}/new")
def chat_new(user_id: str):
    return {"chat_id": get_session(user_id).new_chat()}


@app.post("/chats/{user_id}/{chat_id}/resume")
def chat_resume(user_id: str, chat_id: str):
    msgs = get_session(user_id).resume_chat(chat_id)
    if not msgs:
        raise HTTPException(404, "No such chat.")
    return {"chat_id": chat_id, "messages": msgs}


@app.get("/settings/{user_id}")
def settings_get(user_id: str):
    return {"nickname": get_session(user_id).memory.get_nickname()}


@app.post("/settings/{user_id}")
def settings_save(user_id: str, req: SettingsRequest):
    s = get_session(user_id)
    if req.nickname is not None:
        s.memory.set_nickname(req.nickname)
    return {"nickname": s.memory.get_nickname()}


@app.get("/tools")
def list_tools():
    import tools
    return [{"name": t.name, "risk": t.risk, "always_confirm": t.always_confirm, "description": t.description}
            for t in tools.REGISTRY.values()]


# ── Images ───────────────────────────────────────────────────────────────────
IMAGE_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp",
               ".bmp": "image/bmp", ".gif": "image/gif"}
MAX_UPLOAD_MB = 20


def _image_roots() -> list:
    from tools.images import images_dir
    return [os.path.realpath(d) for d in (images_dir(), config.UPLOAD_DIR, config.SCREENSHOT_DIR)]


def _inside(path: str, roots: list) -> bool:
    rp = os.path.realpath(path)
    for r in roots:
        try:
            if os.path.commonpath([rp, r]) == r:
                return True
        except ValueError:                  # different drives
            continue
    return False


@app.get("/image")
def get_image(path: str):
    """Serve a picture AKASHA made or was given — only from its own image folders, never any other file."""
    from fastapi.responses import FileResponse
    ext = os.path.splitext(path)[1].lower()
    if ext not in IMAGE_TYPES or not _inside(path, _image_roots()) or not os.path.isfile(path):
        raise HTTPException(404, "Image not found.")
    return FileResponse(os.path.realpath(path), media_type=IMAGE_TYPES[ext])


@app.post("/upload/image")
def upload_image(file: UploadFile = File(...), user_id: str = "guest"):
    """An image dropped / pasted into the chat → saved under data/uploads and becomes 'this image'."""
    import io
    import re as _re
    from PIL import Image
    ext = os.path.splitext(file.filename or "")[1].lower() or ".png"
    if ext not in IMAGE_TYPES:
        raise HTTPException(400, "Only PNG, JPG, WEBP, BMP or GIF images.")
    data = file.file.read(MAX_UPLOAD_MB * 1024 * 1024 + 1)
    if len(data) > MAX_UPLOAD_MB * 1024 * 1024:
        raise HTTPException(413, f"That image is bigger than {MAX_UPLOAD_MB} MB.")
    try:
        Image.open(io.BytesIO(data)).verify()
    except Exception:
        raise HTTPException(400, "That file isn't a readable image.")
    stem = _re.sub(r"[^A-Za-z0-9_-]+", "_", os.path.splitext(os.path.basename(file.filename or "image"))[0])[:40]
    path = os.path.join(config.UPLOAD_DIR, f"{time.strftime('%Y%m%d_%H%M%S')}_{stem or 'image'}{ext}")
    with open(path, "wb") as f:
        f.write(data)
    session = get_session(user_id)
    session.set_last_image(path)
    return {"path": path, "name": os.path.basename(path)}


# ── Voice ────────────────────────────────────────────────────────────────────
def _save_upload(file: UploadFile) -> str:
    suffix = os.path.splitext(file.filename or "")[1] or ".webm"
    tmp = tempfile.NamedTemporaryFile(suffix=suffix, delete=False)
    tmp.write(file.file.read())
    tmp.close()
    return tmp.name


@app.post("/voice/transcribe")
def transcribe_voice(file: UploadFile = File(...), language: str = "auto"):
    from voice import stt
    path = _save_upload(file)
    try:
        text, lang = stt.transcribe(path, language)
        if not text:
            raise HTTPException(400, "Couldn't understand the audio. Speak a little louder and closer.")
        return {"text": text, "language": lang, "status": "success"}
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


@app.post("/voice/chat")
def voice_chat(file: UploadFile = File(...), user_id: str = "guest", use_real_models: bool = True,
               language: str = "auto", model_family: str = None):
    """Speech in → AKASHA → emotional speech out."""
    from voice import stt
    path = _save_upload(file)
    try:
        text, lang = stt.transcribe(path, language)
        if not text:
            raise HTTPException(400, "Couldn't understand the audio. Speak a little louder and closer.")
        result = get_session(user_id, use_real_models).chat(text, source="voice")
        audio = tts_b64(result["response"], result.get("voice_style", "neutral"))
        resp = _to_response(result, user_id, audio).dict()
        resp.update({"transcribed_text": text, "detected_language": lang})
        return resp
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, f"{e.__class__.__name__}: {e}")
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


class TTSRequest(BaseModel):
    text: str
    style: Optional[str] = "neutral"


@app.post("/tts")
def tts_endpoint(req: TTSRequest):
    b64, mime = tts_b64(req.text, req.style or "neutral")
    if not b64:
        raise HTTPException(503, "Text-to-speech unavailable (no internet for edge-tts and no offline voice).")
    return {"audio_base64": b64, "audio_mime": mime}


@app.post("/assistant/start")
def assistant_start(user_id: str = "guest"):
    from voice.assistant import get_assistant
    get_session(user_id)
    va = get_assistant(active_session)
    try:
        va.start()
    except Exception as e:
        raise HTTPException(500, f"Couldn't start the microphone: {e}")
    return va.status()


@app.post("/assistant/stop")
def assistant_stop():
    from voice.assistant import get_assistant
    va = get_assistant()
    va.stop()
    return va.status()


@app.get("/assistant/status")
def assistant_status():
    from voice.assistant import get_assistant
    return get_assistant().status()


# ── Screen awareness ─────────────────────────────────────────────────────────
@app.get("/watcher/status")
def watcher_status():
    from awareness import screen_watcher
    return screen_watcher.status()


@app.post("/watcher/{state}")
def watcher_toggle(state: str):
    from awareness import screen_watcher
    if state == "demo":
        threading.Thread(target=screen_watcher.ping_coding, args=("main.py", 15), daemon=True).start()
        return {"status": "demo notification sent"}
    screen_watcher.set_enabled(state == "on")
    return screen_watcher.status()
