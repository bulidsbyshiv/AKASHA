"""
AKASHA — Speech-to-text.

Uses faster-whisper (4x faster than openai-whisper, and decodes the browser's
.webm recordings by itself — no separate ffmpeg install needed). Tries the
NVIDIA GPU first, falls back to CPU int8 automatically. Falls back to
openai-whisper if faster-whisper isn't installed.
"""

import os
import re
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
_lock = threading.Lock()


def _probe(model):
    """Run one tiny real transcription. On Windows a CUDA model can LOAD fine and then fail on first use
    with 'cublas64_12.dll is not found' (CUDA 12 runtime not installed) — catch that here, not mid-demo."""
    import numpy as np
    segments, _ = model.transcribe(np.zeros(16000, dtype=np.float32), language="en", beam_size=1,
                                   vad_filter=False, condition_on_previous_text=False)
    list(segments)                                   # the encoder only runs when segments are consumed


def load(force_cpu: bool = False):
    global _model, _backend
    with _lock:
        if _model is not None and not force_cpu:
            return _model
        _model = None
        try:
            from faster_whisper import WhisperModel
            devices = [("cuda", "float16"), ("cpu", "int8")] \
                if config.WHISPER_DEVICE in ("auto", "cuda") and not force_cpu else [("cpu", "int8")]
            for device, compute in devices:
                try:
                    extra = {"cpu_threads": min(8, os.cpu_count() or 4)} if device == "cpu" else {}
                    m = WhisperModel(config.WHISPER_MODEL, device=device, compute_type=compute, **extra)
                    if device == "cuda":
                        _probe(m)
                    _model = m
                    _backend = f"faster-whisper/{config.WHISPER_MODEL}/{device}"
                    break
                except Exception as e:
                    print(f"[STT] {device} unavailable ({e.__class__.__name__}: {str(e)[:120]}); trying next")
        except ImportError:
            pass
        if _model is None:
            import whisper
            _model = whisper.load_model(config.WHISPER_MODEL)
            _backend = f"openai-whisper/{config.WHISPER_MODEL}"
        print(f"[STT] Loaded {_backend}")
        return _model


def backend() -> str:
    return _backend or "not loaded"


def transcribe(audio, language: str = None) -> tuple:
    """audio: file path or float32 numpy array at 16 kHz. Returns (text, language)."""
    model = load()
    lang = None if language in (None, "auto", "") else language
    if _backend.startswith("faster"):
        def run(m):
            segments, info = m.transcribe(audio, language=lang, initial_prompt=HINGLISH_PROMPT,
                                          vad_filter=True, beam_size=1, condition_on_previous_text=False)
            return [s for s in segments if s.no_speech_prob < 0.6], info
        try:
            segs, info = run(model)
        except RuntimeError as e:
            if "/cuda" not in _backend:
                raise
            print(f"[STT] GPU failed mid-use ({str(e)[:100]}) — switching to CPU")
            segs, info = run(load(force_cpu=True))
        text = " ".join(s.text.strip() for s in segs).strip()
        detected = info.language
    else:
        res = model.transcribe(audio, language=lang, initial_prompt=HINGLISH_PROMPT, fp16=False)
        text, detected = res["text"].strip(), res.get("language", "unknown")
    if not text or HALLUCINATIONS.match(text):
        return "", detected
    return text, detected
