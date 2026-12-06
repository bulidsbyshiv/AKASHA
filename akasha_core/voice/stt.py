"""
AKASHA — Speech-to-text.

Uses faster-whisper (4x faster than openai-whisper, and decodes the browser's
.webm recordings by itself — no separate ffmpeg install needed). Tries the
NVIDIA GPU first, falls back to CPU int8 automatically. Falls back to
openai-whisper if faster-whisper isn't installed.
"""

import json
import os
import re
import subprocess
import sys
import threading

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config

# Nudges Whisper toward romanised Hinglish + AKASHA's vocabulary.
HINGLISH_PROMPT = ("Akasha, kya haal hai? Chrome kholo, notepad open karo, volume badhao, "
                   "mujhe batao aaj kya karna hai. Open YouTube, send message, remind me.")

# Whisper "hears" these in silence/noise.
HALLUCINATIONS = re.compile(r"^(thank you\.?|thanks for watching.*|subtitles by.*|you\.?|bye\.?|\.+|"
                            r"please subscribe.*|धन्यवाद\.?|शुक्रिया\.?|music|\[.*\]|\(.*\))$", re.IGNORECASE)

_model = None
_backend = None
_error = ""
_lock = threading.Lock()
_PROBE_FILE = os.path.join(config.DATA_DIR, "stt_device.json")


def _probe_cuda() -> bool:
    """
    Try Whisper on the GPU in a SEPARATE process first. A missing cuDNN/cuBLAS DLL — or a new GPU
    (RTX 50xx) that CTranslate2 has no kernels for — can crash or hang the process at the first
    transcription, which would take the whole AKASHA backend down. The answer is cached.
    """
    try:
        with open(_PROBE_FILE, "r", encoding="utf-8") as f:
            d = json.load(f)
        if d.get("model") == config.WHISPER_MODEL:
            return bool(d.get("cuda_ok"))
    except Exception:
        pass
    code = ("import numpy as np\nfrom faster_whisper import WhisperModel\n"
            f"m = WhisperModel({config.WHISPER_MODEL!r}, device='cuda', compute_type='float16')\n"
            "segs, _ = m.transcribe(np.zeros(16000, dtype=np.float32))\nlist(segs)\nprint('CUDA_OK')\n")
    print("[STT] Testing the GPU for speech recognition (one time, ~10-60 s)…")
    try:
        r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=300,
                           creationflags=0x08000000 if sys.platform == "win32" else 0)
    except subprocess.TimeoutExpired:
        print("[STT] GPU test timed out — using CPU this time.")
        return False
    ok = "CUDA_OK" in (r.stdout or "")
    if not ok:
        tail = ((r.stderr or "") + (r.stdout or "")).strip().splitlines()[-1:] or ["no output"]
        print(f"[STT] GPU not usable for Whisper ({tail[0][:160]}) — using CPU (still fast enough).")
    try:
        os.makedirs(os.path.dirname(_PROBE_FILE), exist_ok=True)
        with open(_PROBE_FILE, "w", encoding="utf-8") as f:
            json.dump({"model": config.WHISPER_MODEL, "cuda_ok": ok}, f)
    except OSError:
        pass
    return ok


def _load_faster(device: str):
    from faster_whisper import WhisperModel
    compute = "float16" if device == "cuda" else "int8"
    threads = max(4, (os.cpu_count() or 8) // 2) if device == "cpu" else 0
    return WhisperModel(config.WHISPER_MODEL, device=device, compute_type=compute, cpu_threads=threads)


def load():
    global _model, _backend, _error
    with _lock:
        if _model is not None:
            return _model
        try:
            import faster_whisper  # noqa: F401
            pref = (config.WHISPER_DEVICE or "auto").lower()
            use_cuda = pref == "cuda" or (pref == "auto" and _probe_cuda())
            for device in (["cuda", "cpu"] if use_cuda else ["cpu"]):
                try:
                    _model = _load_faster(device)
                    _backend = f"faster-whisper/{config.WHISPER_MODEL}/{device}"
                    break
                except Exception as e:
                    _error = f"{device}: {e}"
                    print(f"[STT] {device} unavailable ({e.__class__.__name__}: {e}); trying next")
        except ImportError:
            pass
        if _model is None:
            try:
                import whisper
                _model = whisper.load_model(config.WHISPER_MODEL)
                _backend = f"openai-whisper/{config.WHISPER_MODEL}"
            except ImportError:
                _error = "faster-whisper is not installed. Run: .venv\\Scripts\\pip install faster-whisper"
                raise RuntimeError(_error)
        _error = ""
        print(f"[STT] Loaded {_backend}")
        return _model


def backend() -> str:
    return _backend or "not loaded"


def last_error() -> str:
    return _error


def _fallback_to_cpu(e):
    """The GPU failed mid-transcription → remember that and reload on CPU."""
    global _model, _backend
    print(f"[STT] GPU transcription failed ({e}); switching to CPU.")
    try:
        with open(_PROBE_FILE, "w", encoding="utf-8") as f:
            json.dump({"model": config.WHISPER_MODEL, "cuda_ok": False}, f)
    except OSError:
        pass
    with _lock:
        _model = _load_faster("cpu")
        _backend = f"faster-whisper/{config.WHISPER_MODEL}/cpu"


def _faster_transcribe(model, audio, lang):
    segments, info = model.transcribe(audio, language=lang, initial_prompt=HINGLISH_PROMPT, vad_filter=True,
                                      vad_parameters={"min_silence_duration_ms": 400}, beam_size=1,
                                      condition_on_previous_text=False)
    segs = [s for s in segments if s.no_speech_prob < 0.6]
    return " ".join(s.text.strip() for s in segs).strip(), info


def transcribe(audio, language: str = None) -> tuple:
    """audio: file path or float32 numpy array at 16 kHz. Returns (text, language)."""
    model = load()
    lang = None if language in (None, "auto", "") else language
    if _backend.startswith("faster"):
        try:
            text, info = _faster_transcribe(model, audio, lang)
        except Exception as e:
            if "/cuda" not in _backend:
                raise
            _fallback_to_cpu(e)
            text, info = _faster_transcribe(_model, audio, lang)
        detected = info.language
        # Short Hinglish clips are often mis-detected (e.g. as Urdu, written in Arabic script).
        # We only expect English or Hindi → redo with whichever of the two is more likely.
        if lang is None and detected not in ("en", "hi"):
            probs = dict(getattr(info, "all_language_probs", None) or [])
            best = "hi" if probs.get("hi", 0) >= probs.get("en", 0) else "en"
            text, _ = _faster_transcribe(_model, audio, best)
            detected = best
    else:
        res = model.transcribe(audio, language=lang, initial_prompt=HINGLISH_PROMPT, fp16=False)
        text, detected = res["text"].strip(), res.get("language", "unknown")
    if not text or HALLUCINATIONS.match(text):
        return "", detected
    return text, detected
