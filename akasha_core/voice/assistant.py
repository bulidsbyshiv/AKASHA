"""
AKASHA — Hands-free voice assistant ("Jarvis mode").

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
SLEEP_WORDS = re.compile(r"\b(stop listening|go to sleep|so ja|bas karo|that's all|thats all|band karo sunna)\b|^bas$",
                         re.IGNORECASE)


def split_wake(text: str):
    """Returns (woke: bool, rest_of_command)."""
    t = re.sub(r"[,.!?।]", " ", text).strip()
    words = t.split()
    for i, w in enumerate(words[:3]):
        wl = w.lower()
        if wl in ("hey", "hi", "ok", "okay", "oye", "arre", "suno"):
            continue
        if wl in config.WAKE_WORDS or difflib.get_close_matches(wl, config.WAKE_WORDS, n=1, cutoff=0.84):
            return True, " ".join(words[i + 1:]).strip()
        break
    return False, t


class VoiceAssistant:
    def __init__(self, pipeline_provider):
        self.provider = pipeline_provider
        self.running = False
        self.state = "off"
        self.followup_until = 0.0
        self.speaking = False
        self.threshold = 0.012
        self._thread = None
        self._q = queue.Queue()
        self._gen = 0               # bumped on every start/stop so an old loop can never come back to life

    # ── Public ───────────────────────────────────────────────────────────────
    def start(self):
        if self.running:
            return
        import sounddevice  # noqa: F401  (fail early with a clear error if missing)
        self._gen += 1
        with self._q.mutex:
            self._q.queue.clear()
        self.running = True
        self._thread = threading.Thread(target=self._run, args=(self._gen,), daemon=True, name="akasha-voice")
        self._thread.start()
        threading.Thread(target=stt.load, daemon=True).start()      # warm the model

    def stop(self):
        self._gen += 1
        self.running = False
        self.state = "off"

    def _alive(self, gen: int) -> bool:
        return self.running and gen == self._gen

    def status(self) -> dict:
        return {"running": self.running, "state": self.state, "stt": stt.backend(),
                "awake": time.time() < self.followup_until}

    def say(self, text: str, style: str = "neutral"):
        self.speaking = True
        self.state = "speaking"
        try:
            tts.speak(text, style)
        finally:
            time.sleep(0.25)
            with self._q.mutex:
                self._q.queue.clear()             # drop anything the mic caught while she spoke
            self.speaking = False
            self.state = "listening"

    # ── Audio loop ───────────────────────────────────────────────────────────
    def _calibrate(self, stream):
        import numpy as np
        levels = []
        t_end = time.time() + 1.0
        while time.time() < t_end:
            data, _ = stream.read(BLOCK)
            levels.append(float(np.sqrt(np.mean(data ** 2))))
        noise = float(np.percentile(levels, 70)) if levels else 0.005
        self.threshold = max(0.010, noise * 3.0)
        print(f"[Voice] Noise floor {noise:.4f} → speech threshold {self.threshold:.4f}")

    def _run(self, gen: int):
        import numpy as np
        import sounddevice as sd
        threading.Thread(target=self._worker, args=(gen,), daemon=True).start()
        try:
            with sd.InputStream(samplerate=SR, channels=1, dtype="float32", blocksize=BLOCK) as stream:
                self._calibrate(stream)
                self.state = "listening"
                print("[Voice] Listening for 'Akasha'…")
                buf, voiced, silence = [], 0.0, 0.0
                while self._alive(gen):
                    data, _ = stream.read(BLOCK)
                    if self.speaking:
                        buf, voiced, silence = [], 0.0, 0.0
                        continue
                    level = float(np.sqrt(np.mean(data ** 2)))
                    dt = BLOCK / SR
                    if level > self.threshold:
                        buf.append(data.copy())
                        voiced += dt
                        silence = 0.0
                    elif buf:
                        buf.append(data.copy())
                        silence += dt
                        if silence >= SILENCE_END:
                            if voiced >= MIN_PHRASE:
                                self._q.put(np.concatenate(buf).flatten())
                            buf, voiced, silence = [], 0.0, 0.0
                    if voiced >= MAX_PHRASE:
                        self._q.put(np.concatenate(buf).flatten())
                        buf, voiced, silence = [], 0.0, 0.0
        except Exception as e:
            print(f"[Voice] Microphone error: {e}")
            if gen == self._gen:
                self.running = False
                self.state = f"error: {e}"

    def _worker(self, gen: int):
        while self._alive(gen):
            try:
                audio = self._q.get(timeout=0.5)
            except queue.Empty:
                continue
            try:
                self._handle(audio)
            except Exception as e:
                print(f"[Voice] Error handling phrase: {e}")
                self.state = "listening"

    def _handle(self, audio):
        self.state = "transcribing"
        text, lang = stt.transcribe(audio)
        self.state = "listening"
        if not text:
            return
        awake = time.time() < self.followup_until
        woke, rest = split_wake(text)
        print(f"[Voice] Heard ({lang}): {text!r}  wake={woke} awake={awake}")
        if not woke and not awake:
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
        if SLEEP_WORDS.search(command):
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
    ap = argparse.ArgumentParser(description="AKASHA hands-free voice mode")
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
