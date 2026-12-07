"""
AKASHA VOICE TEST — finds out exactly which part of voice mode fails on this PC.

    .venv\\Scripts\\python scripts\\voice_test.py            (default mic)
    .venv\\Scripts\\python scripts\\voice_test.py --device 3 (a specific mic from the list)

Steps: packages → microphones → record 4 s (live level meter) → speech recognition (GPU test
included) → wake word → text-to-speech. Each step prints ✅ / ❌ and the fix.
"""

import argparse
import os
import sys
import time
import wave

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "akasha_core"))
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

import config  # noqa: E402

OK, BAD, WARN = "✅", "❌", "⚠️ "
problems = []


def step(title):
    print(f"\n── {title} " + "─" * max(0, 60 - len(title)))


def fail(msg, fix):
    problems.append((msg, fix))
    print(f" {BAD} {msg}\n    → {fix}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--device", type=int, default=None, help="microphone number from the list")
    ap.add_argument("--seconds", type=float, default=4.0)
    args = ap.parse_args()
    device = args.device if args.device is not None else config.MIC_DEVICE

    step("1. Packages")
    mods = {}
    for name, pip in (("numpy", "numpy"), ("sounddevice", "sounddevice"), ("faster_whisper", "faster-whisper"),
                      ("edge_tts", "edge-tts"), ("pyttsx3", "pyttsx3")):
        try:
            mods[name] = __import__(name)
            print(f" {OK} {name}")
        except Exception as e:
            fail(f"{name} missing ({e.__class__.__name__})", f".venv\\Scripts\\pip install {pip}")
    if "sounddevice" not in mods or "numpy" not in mods:
        return summary()
    import numpy as np
    import sounddevice as sd

    step("2. Microphones")
    try:
        devs = sd.query_devices()
        default_in = sd.default.device[0] if isinstance(sd.default.device, (list, tuple)) else sd.default.device
        for i, d in enumerate(devs):
            if d["max_input_channels"] > 0:
                mark = "  ← default" if i == default_in else ""
                print(f"   [{i:2d}] {d['name'][:55]:55s} {int(d['default_samplerate'])} Hz{mark}")
        info = sd.query_devices(device, "input")
        print(f" {OK} Using: {info['name']}")
    except Exception as e:
        fail(f"No microphone available: {e}",
             "Plug in / enable a mic. Windows Settings → Privacy & security → Microphone → allow desktop apps.")
        return summary()

    step(f"3. Record {args.seconds:.0f} s — say: \"Akasha, what's the time?\"")
    rate = 16000
    try:
        sd.check_input_settings(device=device, samplerate=16000, channels=1)
    except Exception:
        rate = int(info["default_samplerate"])
        print(f" {WARN} Mic doesn't do 16 kHz directly — recording at {rate} Hz and converting (that's fine).")
    for c in (3, 2, 1):
        print(f"   starting in {c}…", end="\r")
        time.sleep(0.7)
    frames, levels = [], []
    try:
        with sd.InputStream(samplerate=rate, channels=1, dtype="float32", device=device,
                            blocksize=int(rate * 0.05)) as st:
            t_end = time.time() + args.seconds
            while time.time() < t_end:
                data, _ = st.read(int(rate * 0.05))
                data = data.reshape(-1)
                frames.append(data.copy())
                lv = float(np.sqrt(np.mean(data ** 2)))
                levels.append(lv)
                bar = "█" * min(40, int(lv * 400))
                print(f"   🎙️ {bar:40s} {lv:.4f}", end="\r")
        print(" " * 70, end="\r")
    except Exception as e:
        fail(f"Could not record: {e}", "Close other apps using the mic (Zoom/Discord) and allow mic access in Windows Privacy settings.")
        return summary()
    audio = np.concatenate(frames)
    if rate != 16000:
        audio = np.interp(np.linspace(0, len(audio) - 1, int(len(audio) * 16000 / rate)),
                          np.arange(len(audio)), audio).astype("float32")
    noise, peak = float(np.percentile(levels, 20)), float(np.percentile(levels, 95))
    print(f"   background ≈ {noise:.4f}   speech peak ≈ {peak:.4f}")
    if peak < 0.0005:
        fail("The mic recorded silence.", "It's muted, blocked, or the wrong device. Try --device N from the list above.")
    elif peak < max(config.MIC_MIN_THRESHOLD, noise * 2.5) * 1.3:
        fail("Your voice is barely louder than the background — hands-free won't notice you speaking.",
             f"Speak closer/louder, raise mic volume in Windows Sound settings, or put "
             f"{{\"MIC_MIN_THRESHOLD\": {max(0.002, peak / 3):.4f}}} in data\\settings.json")
    else:
        print(f" {OK} Mic level is good (hands-free will trigger above ≈ {max(config.MIC_MIN_THRESHOLD, noise * 2.5):.4f})")
    os.makedirs(config.DATA_DIR, exist_ok=True)
    wav_path = os.path.join(config.DATA_DIR, "voice_test.wav")
    with wave.open(wav_path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes((np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes())
    print(f"   saved {wav_path} (play it to hear what the mic heard)")

    step("4. Speech recognition (Whisper)")
    text = ""
    if "faster_whisper" not in mods:
        fail("faster-whisper not installed", ".venv\\Scripts\\pip install faster-whisper")
    else:
        from voice import stt
        t0 = time.time()
        try:
            stt.load()
            print(f" {OK} Loaded {stt.backend()} in {time.time() - t0:.1f}s")
            if stt.backend().endswith("/cpu"):
                print("    (CPU mode — the GPU test failed or was skipped. That's OK: ~1-2 s per command.)")
            t0 = time.time()
            text, lang = stt.transcribe(audio)
            print(f" {OK if text else BAD} Heard ({lang}, {time.time() - t0:.1f}s): {text!r}")
            if not text:
                fail("Whisper heard nothing.", "Speak during the recording, closer to the mic. Check the saved WAV.")
        except Exception as e:
            fail(f"Speech recognition failed: {e.__class__.__name__}: {e}",
                 "First run downloads the model (~460 MB) — needs internet. If it's a CUDA/cuDNN error, put "
                 "{\"WHISPER_DEVICE\": \"cpu\"} in data\\settings.json")

    step("5. Wake word")
    if text:
        from voice.assistant import split_wake
        woke, rest = split_wake(text)
        if woke:
            print(f" {OK} Wake word detected. Command = {rest!r}")
        else:
            fail(f"No wake word in {text!r}",
                 "Start with \"Akasha\" clearly, with a tiny pause. If Whisper keeps spelling it differently, "
                 "add that spelling to WAKE_WORDS in data\\settings.json — or set {\"REQUIRE_WAKE_WORD\": false}.")
    else:
        print("   (skipped — nothing was transcribed)")

    step("6. Text-to-speech")
    try:
        from voice import tts
        t0 = time.time()
        data, mime = tts.synthesize("Voice test complete. I can hear you, and you can hear me.", "warm")
        engine = "edge-tts (online neural voice)" if mime == "audio/mpeg" else "offline Windows voice"
        note = tts.last_engine_note()
        print(f" {OK} {engine}, {len(data) // 1024} KB in {time.time() - t0:.1f}s — playing it now…"
              + (f"\n    ({note}; the internet was slow — AKASHA never waits more than "
                 f"~{config.TTS_EDGE_TIMEOUT:.0f} s for it)" if note else ""))
        tts.speak("Voice test complete. I can hear you, and you can hear me.", "warm")
    except Exception as e:
        fail(f"Text-to-speech failed: {e}", "edge-tts needs internet; pyttsx3 is the offline fallback (pip install pyttsx3).")
    summary()


def summary():
    print("\n" + "═" * 64)
    if not problems:
        print(f" {OK} Voice works on this PC. In the app click 🎙️ and say \"Akasha, what's the time?\"")
    else:
        print(f" {len(problems)} problem(s):")
        for m, f in problems:
            print(f"  {BAD} {m}\n     → {f}")
    print("═" * 64)


if __name__ == "__main__":
    main()
