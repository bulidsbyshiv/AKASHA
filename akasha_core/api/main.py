"""
AKASHA — FastAPI Backend (Updated)
Fixes:
  - Hindi language hint in voice transcription
  - Upgraded to Whisper medium model
  - Better error messages
  - Filters bad transcriptions

Run:  python -m uvicorn api.main:app --reload --port 8000
Docs: http://localhost:8000/docs
"""

import sys, os, time, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from fastapi import FastAPI, HTTPException, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional
import base64
import io
from gtts import gTTS
from main import AKASHAPipeline

whisper_model = None
def get_whisper():
    global whisper_model
    if whisper_model is None:
        import whisper
        print("[AKASHA] Loading Whisper base model into memory...")
        whisper_model = whisper.load_model("base")
    return whisper_model

app = FastAPI(
    title       = "AKASHA API",
    description = "आकाश — The only AI that tells you the truth.",
    version     = "0.1.1",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins     = ["*"],
    allow_credentials = True,
    allow_methods     = ["*"],
    allow_headers     = ["*"],
)

_sessions: dict = {}

HINDI_PROMPT = (
    "नमस्ते। मैं हिंदी या गुजराती में बात कर रहा हूं। "
    "Common words: mujhe, bahut, aaj, kya, hai, nahi, kyun, "
    "tension, dukh, khushi, theek, accha, kem cho, su che."
)

BAD_TRANSCRIPTIONS = [
    "inaudible", "unintelligible", "background noise",
    "[music]", "[applause]", "(music)", "..."
]

def is_bad(text):
    if not text or len(text.strip()) < 2:
        return True
    return any(b in text.lower() for b in BAD_TRANSCRIPTIONS)

def get_session(user_id: str, use_real: bool = False) -> AKASHAPipeline:
    if user_id not in _sessions:
        _sessions[user_id] = AKASHAPipeline(
            user_id=user_id, use_real_models=use_real)
    return _sessions[user_id]

class ChatRequest(BaseModel):
    message:         str
    user_id:         Optional[str]  = "default_user"
    use_real_models: Optional[bool] = True
    model_family:    Optional[str]  = "gemma"

class ChatResponse(BaseModel):
    response: str; emotion: str; confidence: float
    mood: dict; model: str; tier: str; user_id: str; timestamp: float
    audio_base64: Optional[str] = None

def detect_tts_lang(text: str) -> str:
    """Auto-detect if text is mostly Hindi or English for TTS."""
    # Check for Devanagari characters (Hindi/Sanskrit)
    hindi_chars = sum(1 for c in text if '\u0900' <= c <= '\u097F')
    if hindi_chars > len(text) * 0.15:
        return "hi"
    return "en"

def generate_tts_base64(text: str, lang: str = "auto") -> str:
    try:
        clean_text = text.replace("*", "").replace("#", "").replace("[", "").replace("]", "")
        if not clean_text.strip():
            return None
        if lang == "auto":
            lang = detect_tts_lang(clean_text)
        tts = gTTS(text=clean_text, lang=lang)
        fp = io.BytesIO()
        tts.write_to_fp(fp)
        fp.seek(0)
        return base64.b64encode(fp.read()).decode("utf-8")
    except Exception as e:
        print(f"TTS Error: {e}")
        return None

from fastapi.staticfiles import StaticFiles
import os
ui_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "akasha_electron", "ui")
if os.path.exists(ui_dir):
    app.mount("/ui", StaticFiles(directory=ui_dir, html=True), name="ui")

def clean_response(text: str) -> str:
    """Strip leaked internal/system data from LLM responses."""
    import re
    # Remove [Current memory: ...], [Memory: ...], [System: ...] blocks
    text = re.sub(r'\[Current memory:.*?\]', '', text, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r'\[Memory:.*?\]', '', text, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r'\[System:.*?\]', '', text, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r'\[User said:.*?\]', '', text, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r'\[AKASHA replied:.*?\]', '', text, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r'\[Emotion:.*?\]', '', text, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r'\[Mood:.*?\]', '', text, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r'\[Router.*?\]', '', text, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r'\[History.*?\]', '', text, flags=re.DOTALL | re.IGNORECASE)
    # Clean up extra whitespace/newlines left behind
    text = re.sub(r'\n{3,}', '\n\n', text)
    return text.strip()

@app.get("/")
def root():
    return {"status": "running", "name": "AKASHA API", "version": "0.1.1",
            "message": "आकाश — The only AI that tells you the truth."}

@app.get("/health")
def health():
    return {"status": "healthy", "sessions": len(_sessions)}

import requests
@app.get("/ollama/status")
def ollama_status():
    try:
        r = requests.get("http://127.0.0.1:11434/api/version", timeout=1)
        if r.status_code == 200:
            return {"status": "running"}
    except:
        pass
    return {"status": "offline"}

@app.post("/chat", response_model=ChatResponse)
def chat(req: ChatRequest):
    if not req.message or not req.message.strip():
        raise HTTPException(400, "Message cannot be empty.")
    if len(req.message) > 2000:
        raise HTTPException(400, "Message too long. Max 2000 characters.")
    try:
        session = get_session(req.user_id, req.use_real_models)
        result  = session.chat(req.message, source="text", model_family=req.model_family)
        
        # Clean leaked internal data from LLM response
        clean = clean_response(result["response"])
        
        # No TTS for text chat — voice replies only on voice input
        return ChatResponse(
            response=clean, emotion=result["emotion"],
            confidence=result["confidence"], mood=result["mood"],
            model=result["model"], tier=result["tier"],
            user_id=req.user_id, timestamp=time.time(),
            audio_base64=None
        )
    except Exception as e:
        raise HTTPException(500, str(e))

@app.get("/mood/{user_id}")
def get_mood(user_id: str):
    if user_id not in _sessions:
        raise HTTPException(404, f"No session for '{user_id}'. Chat first.")
    return {"user_id": user_id, "mood": _sessions[user_id].mood.get()}

@app.post("/mood/{user_id}/reset")
def reset_mood(user_id: str):
    if user_id in _sessions:
        _sessions[user_id].mood.reset()
        return {"status": "reset", "user_id": user_id}
    raise HTTPException(404, f"No session for '{user_id}'.")

@app.delete("/session/{user_id}")
def clear_session(user_id: str):
    if user_id in _sessions:
        del _sessions[user_id]
        return {"status": "cleared", "user_id": user_id}
    raise HTTPException(404, f"No session for '{user_id}'.")

@app.get("/sessions")
def list_sessions():
    return {"active_sessions": len(_sessions), "user_ids": list(_sessions.keys())}

@app.get("/profiles")
def get_profiles():
    try:
        from personality.honesty_layer import USER_PROFILES
    except ImportError:
        from akasha_core.personality.honesty_layer import USER_PROFILES
    return [
        {
            "id": p["id"],
            "name": p["name"],
            "display_name": p["display_name"],
            "role": p["role"],
            "tone_badge": p["tone_badge"],
            "short_desc": p["short_desc"],
            "greeting": p["greeting"],
        }
        for p in USER_PROFILES.values()
    ]

@app.get("/greeting/{user_id}")
def get_user_greeting(user_id: str, use_real: bool = False):
    session = get_session(user_id, use_real)
    return session.get_greeting()

@app.post("/voice/transcribe")
def transcribe_voice(
    file:     UploadFile = File(...),
    language: str        = "hi",
):
    """
    Upload audio → get transcribed text.
    language: "hi"=Hindi/Gujarati, "en"=English, "auto"=auto-detect
    """
    try: import whisper
    except ImportError:
        raise HTTPException(501, "Run: pip install openai-whisper")

    suffix = os.path.splitext(file.filename)[1] or ".wav"
    tmp    = tempfile.NamedTemporaryFile(suffix=suffix, delete=False)
    try:
        tmp.write(file.file.read()); tmp.close()
        model  = get_whisper()
        result = model.transcribe(
            tmp.name,
            fp16           = False,
            language       = None if language == "auto" else language,
            initial_prompt = HINDI_PROMPT,
        )
        text = result["text"].strip()
        if is_bad(text):
            raise HTTPException(400, "Could not understand audio. Speak louder and clearly.")
        return {"text": text, "language": result.get("language","unknown"), "status": "success"}
    except HTTPException: raise
    except Exception as e:
        raise HTTPException(500, str(e))
    finally:
        try: os.unlink(tmp.name)
        except: pass

@app.post("/voice/chat")
def voice_chat(
    file:            UploadFile = File(...),
    user_id:         str        = "default_user",
    use_real_models: bool       = True,
    language:        str        = "hi",
    model_family:    str        = "gemma",
):
    """
    Full voice pipeline: Upload audio → transcribe → AKASHA responds.
    language: "hi"=Hindi/Gujarati (default), "en"=English, "auto"=auto
    """
    try: import whisper
    except ImportError:
        raise HTTPException(501, "Run: pip install openai-whisper")

    suffix = os.path.splitext(file.filename)[1] or ".wav"
    tmp    = tempfile.NamedTemporaryFile(suffix=suffix, delete=False)
    try:
        tmp.write(file.file.read()); tmp.close()
        model       = get_whisper()
        transcribed = model.transcribe(
            tmp.name,
            fp16           = False,
            language       = None if language == "auto" else language,
            initial_prompt = HINDI_PROMPT,
        )
        text = transcribed["text"].strip()
        if is_bad(text):
            raise HTTPException(400, "Could not transcribe. Speak louder and clearly.")

        result = get_session(user_id, use_real_models).chat(text, source="voice", model_family=model_family)
        clean = clean_response(result["response"])
        audio_b64 = generate_tts_base64(clean)
        
        return {
            "transcribed_text":  text,
            "detected_language": transcribed.get("language","unknown"),
            "response":          clean,
            "emotion":           result["emotion"],
            "confidence":        result["confidence"],
            "mood":              result["mood"],
            "model":             result["model"],
            "tier":              result["tier"],
            "user_id":           user_id,
            "timestamp":         time.time(),
            "audio_base64":      audio_b64,
        }
    except HTTPException: raise
    except Exception as e:
        raise HTTPException(500, str(e))
    finally:
        try: os.unlink(tmp.name)
        except: pass
