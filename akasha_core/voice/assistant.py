"""
AKASHA — Akashvani mode (आकाशवाणी, "the voice from the sky"): the hands-free voice assistant.

    "Akasha, open Chrome"          → does it, answers out loud
    "Akasha" … (beep) "what's the time?"
    follow-ups within 8 s need no wake word: "and the date?"
    "Akasha, stop listening" / "bas" → back to sleep

How it works (all offline except the edge-tts voice):
  mic → energy-based voice activity detection (auto-calibrated to the room)
      → each spoken phrase transcribed by Whisper
      → fuzzy wake-word check ("akasha", "aakash", "आकाश" …)
      → AKASHAPipeline.chat(source="voice") → emotional TTS reply
  The mic is ignored while AKASHA is speaking, so she never wakes herself up.

Run standalone:   python -m akasha_core.voice.assistant --user shivansh
Or from the app:  POST /assistant/start   (the API does this for the Electron UI)
"""

import argparse
import difflib
import os
import queue
import re
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config
from voice import stt, tts

SR = 16000
BLOCK = 480                 # 30 ms
SILENCE_END = 0.75          # seconds of silence that ends a phrase
MIN_PHRASE = 0.35
MAX_PHRASE = 15.0
PREROLL = 0.5               # seconds of audio kept from BEFORE the level crossed the threshold — the soft
                            # start of "A-kasha" is below it (tested on this PC: without it Whisper heard only
                            # "What's the time?" and the wake word was lost)
SILENT_WARN_AFTER = 12.0    # no sound at all for this long → tell the user the mic may be muted
FOLLOWUP_GRACE = 0.6        # a follow-up may start this long after the window closes (people pause to think)
SLEEP_WORDS = re.compile(r"\b(stop listening|go to sleep|so ja|bas karo|that's all|thats all|band karo sunna)\b|^bas$",
                         re.IGNORECASE)


def _is_wake(word: str) -> bool:
    wl = word.lower().strip("'\"-")
    return wl in config.WAKE_WORDS or bool(difflib.get_close_matches(wl, config.WAKE_WORDS, n=1, cutoff=0.84))


def split_wake(text: str):
    """Returns (woke: bool, rest_of_command). Handles 'Akasha, …', 'Hey Akasha …', 'A kasha …'."""
    # The command keeps its own punctuation: "Chrome kholo, notepad open karo, volume badhao" is split into three
    # commands by the pipeline (live 7 Dec: with the commas removed only "volume badhao" ran).
    src = (text or "").strip()
    spans = list(re.finditer(r"[^\s,.!?।]+", src))
    words = [m.group(0) for m in spans]

    def rest_after(k):
        return src[spans[k].end():].lstrip(" ,.!?।-").strip() if k < len(spans) else ""
    for i, w in enumerate(words[:3]):
        wl = w.lower()
        if wl in ("hey", "hi", "ok", "okay", "oye", "arre", "suno", "hello", "ae", "ay"):
            continue
        if _is_wake(wl):
            return True, rest_after(i)
        if i + 1 < len(words) and _is_wake(wl + words[i + 1].lower()):      # "a kasha" → "akasha"
            return True, rest_after(i + 1)
        break
    return False, src


class VoiceAssistant:
    def __init__(self, pipeline_provider):
        self.provider = pipeline_provider
        self.running = False
        self.state = "off"
        self.followup_until = 0.0
        self.speaking = False
        self.threshold = 0.012
        self.level = 0.0                     # live mic level (RMS) — shown in the UI so you can see the mic works
        self.last_heard = ""
        self.last_error = ""
        self.mic_name = ""
        self._thread = None
        self._q = queue.Queue()
        self._gen = 0               # bumped on every start/stop so an old loop can never come back to life
        self._last_hint = 0.0
        self._phrase_start = 0.0    # when the phrase being recorded right now started (0 = none)

    # ── Public ───────────────────────────────────────────────────────────────
    def start(self):
        if self.running:
            return
        import sounddevice  # noqa: F401  (fail early with a clear error if missing)
        self._gen += 1
        with self._q.mutex:
            self._q.queue.clear()
        self.running = True
        self.last_error = ""
        self.state = "starting"
        self._thread = threading.Thread(target=self._run, args=(self._gen,), daemon=True, name="akasha-voice")
        self._thread.start()
        threading.Thread(target=self._warm_stt, daemon=True).start()

    def _warm_stt(self):
        self._emit("status", "⏳ Loading speech recognition (first time can take a minute)…")
        try:
            stt.load()
            self._emit("status", f"🎙️ Ready ({stt.backend().split('/')[-1].upper()}) — say \"Akasha, …\"")
        except Exception as e:
            self.last_error = f"Speech recognition failed to load: {e}"
            self._emit("error", f"🎙️ {self.last_error}")
            print(f"[Voice] {self.last_error}")

    def stop(self):
        self._gen += 1
        self.running = False
        self.state = "off"

    def _alive(self, gen: int) -> bool:
        return self.running and gen == self._gen

    def in_window(self, t: float) -> bool:
        """Does a phrase that STARTED at time t count as a follow-up (no wake word needed)?"""
        return t < self.followup_until + FOLLOWUP_GRACE

    def status(self) -> dict:
        # Still "awake" while you finish a sentence you started inside the window.
        awake = time.time() < self.followup_until or bool(self._phrase_start and self.in_window(self._phrase_start))
        return {"running": self.running, "state": self.state, "stt": stt.backend(),
                "awake": awake, "level": round(self.level, 4),
                "threshold": round(self.threshold, 4), "last_heard": self.last_heard,
                "error": self.last_error or stt.last_error(), "mic": self.mic_name}

    def _emit(self, kind: str, text: str):
        try:
            p = self.provider()
            if p is not None:
                p.emit({"kind": "voice_state" if kind == "status" else kind, "text": text})
        except Exception:
            pass

    def say(self, text: str, style: str = "neutral"):
        self.speaking = True
        self.state = "speaking"
        try:
            tts.speak(text, style)
        except Exception as e:
            print(f"[Voice] TTS failed: {e}")
        finally:
            time.sleep(0.25)
            with self._q.mutex:
                self._q.queue.clear()             # drop anything the mic caught while she spoke
            self.speaking = False
            self.state = "listening"

    # ── Audio loop ───────────────────────────────────────────────────────────
    def _open_stream(self):
        """16 kHz mono if the mic supports it, else its native rate (resampled to 16 kHz in _read)."""
        import sounddevice as sd
        dev = config.MIC_DEVICE
        try:
            info = sd.query_devices(dev, "input")
            self.mic_name = info.get("name", "")
        except Exception as e:
            raise RuntimeError(f"No microphone found ({e}). Check Windows Settings → Privacy → Microphone.")
        try:
            stream = sd.InputStream(samplerate=SR, channels=1, dtype="float32", blocksize=BLOCK, device=dev)
            self._rate = SR
        except Exception:
            rate = int(info.get("default_samplerate") or 48000)
            stream = sd.InputStream(samplerate=rate, channels=1, dtype="float32",
                                    blocksize=int(rate * BLOCK / SR), device=dev)
            self._rate = rate
        print(f"[Voice] Mic: {self.mic_name} @ {self._rate} Hz")
        return stream

    def _read(self, stream):
        import numpy as np
        data, _ = stream.read(int(self._rate * BLOCK / SR))
        data = data.reshape(-1)
        if self._rate != SR:
            n = BLOCK
            data = np.interp(np.linspace(0, len(data) - 1, n), np.arange(len(data)), data).astype("float32")
        return data

    def _calibrate(self, stream):
        import numpy as np
        levels = []
        t_end = time.time() + 1.0
        while time.time() < t_end:
            data = self._read(stream)
            levels.append(float(np.sqrt(np.mean(data ** 2))))
        noise = float(np.percentile(levels, 70)) if levels else 0.004
        self.threshold = max(config.MIC_MIN_THRESHOLD, noise * 2.5)
        # A noise floor of 0 is normal on mics with a driver noise gate (this PC's Realtek array zeroes a quiet
        # room) — so "muted?" is only reported later, if nothing at all is heard (see _run).
        print(f"[Voice] Noise floor {noise:.4f} → speech threshold {self.threshold:.4f}")

    def _run(self, gen: int):
        import numpy as np
        from collections import deque
        threading.Thread(target=self._worker, args=(gen,), daemon=True).start()
        try:
            with self._open_stream() as stream:
                self._calibrate(stream)
                self.state = "listening"
                print("[Voice] Listening for 'Akasha'…")
                buf, voiced, silence = [], 0.0, 0.0
                dt = BLOCK / SR
                pre = deque(maxlen=max(1, int(PREROLL / dt)))
                started, peak, warned = time.time(), 0.0, False
                carry, carry_until = 0.0, 0.0            # a sentence cut at MAX_PHRASE keeps its start
                while self._alive(gen):
                    data = self._read(stream)
                    if self.speaking:
                        buf, voiced, silence = [], 0.0, 0.0
                        self._phrase_start = 0.0
                        pre.clear()                          # never prepend AKASHA's own voice
                        continue
                    level = float(np.sqrt(np.mean(data ** 2)))
                    self.level = 0.8 * self.level + 0.2 * level
                    peak = max(peak, level)
                    if not warned and peak < 0.0015 and time.time() - started > SILENT_WARN_AFTER:
                        warned = True
                        self._emit("error", "🎙️ I haven't heard any sound from the microphone yet — is it muted "
                                            "(mic key on the keyboard), or blocked in Windows Privacy settings? "
                                            "(Run scripts\\voice_test.py to check.)")
                    if level > self.threshold:
                        if not buf:
                            buf.extend(pre)                  # the quiet start of the first word
                            self._phrase_start = carry if time.time() < carry_until else time.time() - len(pre) * dt
                        buf.append(data.copy())
                        voiced += dt
                        silence = 0.0
                    elif buf:
                        buf.append(data.copy())
                        silence += dt
                        if silence >= SILENCE_END:
                            if voiced >= MIN_PHRASE:
                                self._q.put((np.concatenate(buf).flatten(), self._phrase_start))
                            buf, voiced, silence = [], 0.0, 0.0
                            self._phrase_start = 0.0
                            pre.clear()
                    else:
                        # slowly adapt to fan noise etc. so the threshold never sits below the room
                        self.threshold = max(config.MIC_MIN_THRESHOLD, 0.995 * self.threshold + 0.005 * level * 2.5)
                    if not buf:
                        pre.append(data.copy())
                    if voiced >= MAX_PHRASE:
                        self._q.put((np.concatenate(buf).flatten(), self._phrase_start))
                        buf, voiced, silence = [], 0.0, 0.0
                        carry, carry_until = self._phrase_start, time.time() + SILENCE_END
                        self._phrase_start = 0.0
                        pre.clear()
        except Exception as e:
            print(f"[Voice] Microphone error: {e}")
            if gen == self._gen:                     # a stopped/replaced loop must not overwrite the new one's state
                self.last_error = f"Microphone error: {e}"
                self._emit("error", f"🎙️ {self.last_error}")
                self.running = False
                self.state = "error"

    def _worker(self, gen: int):
        while self._alive(gen):
            try:
                item = self._q.get(timeout=0.5)
            except queue.Empty:
                continue
            audio, started = item if isinstance(item, tuple) else (item, time.time())
            try:
                self._handle(audio, started)
            except Exception as e:
                print(f"[Voice] Error handling phrase: {e}")
                self.last_error = f"{e.__class__.__name__}: {e}"
                self._emit("error", f"🎙️ Voice error: {self.last_error}")
                self.state = "listening"

    def _handle(self, audio, started: float = None):
        """started: when the phrase began. The follow-up window is checked against THAT moment, not against now:
        live 8 Dec, a 5-second follow-up started inside the 10 s window was rejected with "say Akasha first",
        because the check ran only after the sentence ended and Whisper (CPU, ~3 s) had transcribed it."""
        started = time.time() if started is None else started
        self.state = "transcribing"
        text, lang = stt.transcribe(audio)
        self.state = "listening"
        if not text:
            return
        self.last_heard = text
        awake = self.in_window(started)
        woke, rest = split_wake(text)
        if not config.REQUIRE_WAKE_WORD and not woke:
            woke, rest = True, text
        print(f"[Voice] Heard ({lang}): {text!r}  wake={woke} awake={awake}")
        if not woke and not awake:
            if time.time() - self._last_hint > 6:          # show it, so the user knows the mic works
                self._last_hint = time.time()
                self._emit("status", f"👂 Heard \"{text[:50]}\" — start with \"Akasha…\" to give a command")
            return
        pipeline = self.provider()
        if pipeline is None:
            return
        command = rest if woke else text
        if woke and not command:
            self.followup_until = time.time() + config.FOLLOWUP_WINDOW
            pipeline.emit({"kind": "voice_state", "text": "👂 Listening…"})
            self.say("Haan?" if pipeline.last_lang == "hindi" else "Yes?", "warm")
            self.followup_until = time.time() + config.FOLLOWUP_WINDOW
            return
        if SLEEP_WORDS.search(command.strip(" .,!?।").lower()):
            self.followup_until = 0
            self.say("Okay, I'll be here.", "warm")
            return
        self.state = "thinking"
        pipeline.emit({"kind": "voice_state", "text": f"🎤 {command}"})
        result = pipeline.chat(command, source="handsfree")
        self.say(result["response"], result.get("voice_style", "neutral"))
        self.followup_until = time.time() + config.FOLLOWUP_WINDOW


_assistant = None


def get_assistant(provider=None) -> VoiceAssistant:
    global _assistant
    if _assistant is None:
        _assistant = VoiceAssistant(provider or (lambda: None))
    elif provider is not None:
        _assistant.provider = provider
    return _assistant


def main():
    ap = argparse.ArgumentParser(description="AKASHA Akashvani mode (hands-free voice)")
    ap.add_argument("--user", default="guest")
    args = ap.parse_args()
    from main import AKASHAPipeline
    pipeline = AKASHAPipeline(user_id=args.user, use_real_models=True)
    va = get_assistant(lambda: pipeline)
    pipeline.speak = lambda t: va.say(t)
    va.start()
    print("Say 'Akasha …'  (Ctrl+C to quit)")
    try:
        while va.running:
            time.sleep(0.5)
    except KeyboardInterrupt:
        va.stop()


if __name__ == "__main__":
    main()
