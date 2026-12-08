"""
AKASHA — Emotional text-to-speech (edge-tts).

AKASHA's mood decides HOW she sounds:
    caring/soft  → slower, lower, quieter      cheerful → faster, brighter
    firm         → steady, slightly lower      cold     → clipped, low
    playful      → quick, bright               warm     → relaxed, a touch brighter
Hindi (Devanagari) text uses a Hindi voice; English/Hinglish uses an Indian-English voice.

edge-tts needs internet (Microsoft's neural voices). If it fails, AKASHA falls
back to the offline Windows voice (pyttsx3 / SAPI), so she never goes mute.
"""

import asyncio
import ntpath
import os
import re
import sys
import tempfile
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config

# style → (rate, pitch, volume)
STYLES = {
    "neutral":  ("+0%",  "+0Hz",  "+0%"),
    "cheerful": ("+8%",  "+6Hz",  "+0%"),
    "warm":     ("-3%",  "+2Hz",  "+0%"),
    "soft":     ("-10%", "-4Hz",  "-8%"),
    "firm":     ("+0%",  "-3Hz",  "+0%"),
    "cold":     ("+5%",  "-8Hz",  "-5%"),
    "playful":  ("+6%",  "+5Hz",  "+0%"),
}

_EMOJI_RE = re.compile("[\U0001F000-\U0001FAFF☀-➿️‍]+")


_FILE_EXT = r"(?:png|jpe?g|webp|gif|bmp|txt|md|pdf|docx?|pptx?|xlsx?|csv|py|js|html|json|log|mp3|mp4|wav|zip)"


def _spoken_file(name: str) -> str:
    """'akasha_20261208_064429_wallpaper_of_a_llama.png' → 'wallpaper of a llama'."""
    stem = re.sub(r"\.\w{1,5}$", "", name)
    stem = re.sub(r"^akasha_\d{8}_\d{6}_", "", stem, flags=re.IGNORECASE)
    stem = re.sub(r"[_\-]+", " ", stem).strip()
    return stem or name


def _code_on_screen(code: str) -> str:
    """Short inline code is read; a command or an ID is not ("Get-ChildItem … | Where-Object { … }", hashes)."""
    c = code.strip()
    if len(c) > 30 or re.search(r"[|{}$<>\\;=]", c) or re.fullmatch(r"[0-9a-fA-F\-]{16,}", c):
        return " (shown on screen) "
    return c


def clean_for_speech(text: str, max_chars: int = 700) -> str:
    """What is SAID for a reply: commands, paths, IDs and markup stay on screen only (live 8 Dec: a whole
    PowerShell command and 'C:\\Users\\…\\akasha_20261208_…png' were read out loud)."""
    t = text or ""
    # Lines starting with "▸" are a command shown for a yes/no confirmation — never read out.
    t = re.sub(r"^[ \t]*▸.*(?:\n|$)", "", t, flags=re.MULTILINE)
    t = re.sub(r"\(\s*(?:yes|haan)\s*/\s*(?:no|nahi)\s*\)", "", t, flags=re.IGNORECASE)
    t = re.sub(r"```.*?```", " (code shown on screen) ", t, flags=re.DOTALL)
    t = re.sub(r"`([^`]*)`", lambda m: _code_on_screen(m.group(1)), t)
    t = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", t)               # markdown links
    t = re.sub(r"https?://\S+", "a link", t)
    t = re.sub(r"[A-Za-z]:\\[^\s,;)]*", lambda m: ntpath.basename(m.group(0).rstrip("\\.")) or "a folder", t)
    t = re.sub(r"\b[\w\-]+\." + _FILE_EXT + r"\b", lambda m: _spoken_file(m.group(0)), t, flags=re.IGNORECASE)
    t = re.sub(r"\b[0-9a-fA-F]{16,}\b", "a long ID", t)
    t = t.replace(" › ", " ")
    t = re.sub(r"^\s*[-*•]\s+", "", t, flags=re.MULTILINE)
    t = re.sub(r"^\s*#+\s*", "", t, flags=re.MULTILINE)
    t = re.sub(r"\|", " ", t)
    t = t.replace("**", "").replace("__", "").replace("*", "").replace(" · ", ", ")
    t = _EMOJI_RE.sub("", t)
    t = re.sub(r"\(\s*\)", "", t)
    # A line break without punctuation is a pause (lists, the status report), not a run-on sentence.
    t = re.sub(r"(?<=[\w%)°])[ \t]*\n+", ". ", t)
    t = re.sub(r"\s+", " ", t).strip()
    t = re.sub(r"\s+([,.!?])", r"\1", t)
    if len(t) > max_chars:                                         # cut at a sentence boundary
        cut = max(t.rfind(". ", 0, max_chars), t.rfind("? ", 0, max_chars), t.rfind("! ", 0, max_chars))
        t = t[: cut + 1 if cut > max_chars // 2 else max_chars] + " … the rest is on screen."
    return t


def pick_voice(text: str) -> str:
    dev = sum(1 for c in text if "ऀ" <= c <= "ॿ")
    return config.TTS_VOICE_HI if dev > max(3, len(text) * 0.15) else config.TTS_VOICE_EN


async def _edge(text: str, voice: str, rate: str, pitch: str, volume: str) -> bytes:
    import edge_tts
    comm = edge_tts.Communicate(text, voice, rate=rate, pitch=pitch, volume=volume)
    buf = bytearray()
    async for chunk in comm.stream():
        if chunk.get("type") == "audio":
            buf.extend(chunk["data"])
    return bytes(buf)


def _chunks_for_speech(text: str, size: int = 220, most: int = 6) -> list:
    """Sentence-sized pieces (at most `most`), so a long reply is fetched in parallel instead of in one slow call."""
    parts = [p for p in re.split(r"(?<=[.!?।])\s+", text) if p.strip()]
    out = []
    for p in parts:
        if out and len(out[-1]) + len(p) < size:
            out[-1] += " " + p
        else:
            out.append(p)
    while len(out) > most:                       # merge the two shortest neighbours until few enough
        i = min(range(len(out) - 1), key=lambda k: len(out[k]) + len(out[k + 1]))
        out[i:i + 2] = [out[i] + " " + out[i + 1]]
    return out


async def _edge_parallel(text: str, voice: str, rate: str, pitch: str, volume: str) -> bytes:
    """Live 7 Dec: a 450-character reply took longer than the time limit in one call, so the offline (male, robotic)
    voice took over mid-conversation. Sentences are fetched at the same time and joined (MP3 frames concatenate)."""
    pieces = _chunks_for_speech(text)
    if len(pieces) == 1:
        return await _edge(text, voice, rate, pitch, volume)
    parts = await asyncio.gather(*[_edge(p, voice, rate, pitch, volume) for p in pieces])
    if not all(parts):
        raise RuntimeError("a part of the online voice came back empty")
    return b"".join(parts)


def _run_async(coro):
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    box = {}
    th = threading.Thread(target=lambda: box.setdefault("r", asyncio.run(coro)))
    th.start()
    th.join()
    return box.get("r")


def _sapi_wav(text: str) -> bytes:
    """
    Offline Windows voice → WAV bytes. Uses SAPI directly with COM objects created in the CALLING
    thread. (pyttsx3 caches one engine per process; reusing it from another API/reminder thread
    deadlocks — verified on Windows 11 with two overlapping requests.)
    """
    fd, path = tempfile.mkstemp(prefix="akasha_tts_", suffix=".wav")
    os.close(fd)
    try:
        if sys.platform == "win32":
            import pythoncom
            import win32com.client
            pythoncom.CoInitialize()
            try:
                stream = win32com.client.Dispatch("SAPI.SpFileStream")
                stream.Format.Type = 22                      # SAFT22kHz16BitMono
                stream.Open(path, 3)                         # SSFMCreateForWrite
                voice = win32com.client.Dispatch("SAPI.SpVoice")
                # AKASHA's online voice is female; the Windows default (David) is male and robotic, so the switch
                # was jarring (live 7 Dec). Prefer an Indian-English female voice, then any female voice.
                try:
                    tokens = list(voice.GetVoices())
                    pick = next((t for want in getattr(config, "TTS_OFFLINE_VOICES", ["Heera", "Zira"])
                                 for t in tokens if want.lower() in t.GetDescription().lower()), None) \
                        or next((t for t in tokens if t.GetAttribute("Gender") == "Female"), None)
                    if pick is not None:
                        voice.Voice = pick
                    del tokens, pick                         # COM objects must go before CoUninitialize
                except Exception:
                    pass
                voice.AudioOutputStream = stream
                voice.Rate = 1
                voice.Speak(text)
                stream.Close()
                del voice, stream
            finally:
                pythoncom.CoUninitialize()
        else:
            import pyttsx3
            eng = pyttsx3.init()
            eng.setProperty("rate", 175)
            eng.save_to_file(text, path)
            eng.runAndWait()
        with open(path, "rb") as f:
            data = f.read()
        if len(data) < 100:
            raise RuntimeError("offline voice produced no audio")
        return data
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


_edge_off_until = 0.0        # after a slow or failed online voice, skip it for a while (offline / slow Wi-Fi)


def last_engine_note() -> str:
    """Why the offline voice is being used right now ('' when the online voice is in use)."""
    left = _edge_off_until - time.time()
    return f"online voice paused for {left:.0f} s after it was slow or failed" if left > 0 else ""


def synthesize(text: str, style: str = "neutral", voice: str = None):
    """Returns (audio_bytes, mime) or (None, None)."""
    global _edge_off_until
    spoken = clean_for_speech(text)
    if not spoken:
        return None, None
    rate, pitch, volume = STYLES.get(style, STYLES["neutral"])
    if time.time() >= _edge_off_until:
        # Live 7 Dec: one edge-tts reply took 11.6 s on a slow connection (normally 1–3 s). A spoken reply that
        # late feels broken, and the offline voice takes 0.2 s — so cap the wait.
        limit = float(getattr(config, "TTS_EDGE_TIMEOUT", 5.0)) + len(spoken) / 100
        try:
            data = _run_async(asyncio.wait_for(_edge_parallel(spoken, voice or pick_voice(spoken), rate, pitch,
                                                              volume), timeout=limit))
            if data:
                return data, "audio/mpeg"
        except (asyncio.TimeoutError, TimeoutError):
            _edge_off_until = time.time() + float(getattr(config, "TTS_EDGE_RETRY_AFTER", 60))
            print(f"[TTS] edge-tts took longer than {limit:.0f} s — using the offline voice for a while")
        except Exception as e:
            _edge_off_until = time.time() + float(getattr(config, "TTS_EDGE_RETRY_AFTER", 60))
            print(f"[TTS] edge-tts failed ({e.__class__.__name__}: {e}) — using offline voice")
    try:
        return _sapi_wav(spoken), "audio/wav"
    except Exception as e:
        print(f"[TTS] offline voice failed too: {e}")
        return None, None


_speak_lock = threading.Lock()


def speak(text: str, style: str = "neutral") -> bool:
    """Speak out loud on this PC (blocking). Used by the voice assistant and reminders."""
    data, mime = synthesize(text, style)
    if not data:
        return False
    ext = ".mp3" if mime == "audio/mpeg" else ".wav"
    path = os.path.join(tempfile.gettempdir(), f"akasha_say_{threading.get_ident()}{ext}")
    with _speak_lock:
        with open(path, "wb") as f:
            f.write(data)
        try:
            from tools.winapi import play_audio
            play_audio(path)
            return True
        except Exception as e:
            print(f"[TTS] playback failed: {e}")
            return False
        finally:
            try:
                os.unlink(path)
            except OSError:
                pass
