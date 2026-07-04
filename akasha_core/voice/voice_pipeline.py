"""
AKASHA — Voice Pipeline (Clean)
No language forcing. No initial prompt. Pure auto-detection.

Run: python voice/voice_pipeline.py
"""

import sys, os, tempfile, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from main import AKASHAPipeline

GREEN  = "\033[92m"
ORANGE = "\033[38;5;208m"
BLUE   = "\033[94m"
RED    = "\033[91m"
BOLD   = "\033[1m"
RESET  = "\033[0m"


def record_audio(seconds=6, sample_rate=16000):
    import sounddevice as sd
    import soundfile as sf

    print(f"\n{ORANGE}[Voice] Recording for {seconds} seconds...{RESET}")
    print(f"[Voice] Speak NOW!")
    for i in range(3, 0, -1):
        print(f"         {i}...")
        time.sleep(1)

    audio = sd.rec(int(seconds * sample_rate),
                   samplerate=sample_rate, channels=1, dtype="float32")
    sd.wait()
    print("[Voice] Recording done.")

    tmp = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
    sf.write(tmp.name, audio, sample_rate)
    return tmp.name


def transcribe(audio_path, model):
    import whisper
    print("[Voice] Transcribing...")

    result = model.transcribe(audio_path, fp16=False)

    text = result["text"].strip()
    lang = result.get("language", "unknown")
    print(f"[Voice] Language : {lang}")
    print(f"[Voice] You said : \"{text}\"")

    try: os.unlink(audio_path)
    except: pass

    return text, lang


def is_bad(text):
    if not text or len(text.strip()) < 2:
        return True
    bad = ["inaudible", "unintelligible", "[music]", "(music)"]
    return any(b in text.lower() for b in bad)


def speak(text):
    try:
        import pyttsx3
        engine = pyttsx3.init()
        engine.setProperty("rate", 160)
        engine.say(text[:300])
        engine.runAndWait()
    except Exception:
        safe = text[:200].replace("'", " ").replace('"', " ")
        os.system(
            f'powershell -Command "Add-Type -AssemblyName System.speech; '
            f'$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; '
            f'$s.Speak(\'{safe}\');"'
        )


if __name__ == "__main__":
    import whisper

    USE_REAL_MODELS = True   # True = Llama 3.1, False = demo
    RECORD_SECONDS  = 6
    WHISPER_SIZE    = "medium"
    TTS             = True

    akasha = AKASHAPipeline(user_id="voice_user", use_real_models=USE_REAL_MODELS)

    print(f"\n[Voice] Loading Whisper {WHISPER_SIZE}...")
    wmodel = whisper.load_model(WHISPER_SIZE)
    print(f"[Voice] Whisper ready.")

    print(f"\n{BOLD}{ORANGE}")
    print("  ╔══════════════════════════════════════╗")
    print("  ║   AKASHA Voice Chat — आकाश           ║")
    print("  ║   Hindi · Gujarati · English          ║")
    print("  ║   Press CTRL+C to exit                ║")
    print("  ╚══════════════════════════════════════╝")
    print(f"{RESET}")

    turn = 0
    while True:
        try:
            turn += 1
            print(f"\n{BOLD}─── Turn {turn} ───────────────────────────{RESET}")
            input("  Press ENTER to speak...")

            audio_path = record_audio(seconds=RECORD_SECONDS)
            text, lang = transcribe(audio_path, wmodel)

            if is_bad(text):
                print(f"{RED}[Voice] Could not understand. Speak louder.{RESET}")
                continue

            result = akasha.chat(text)

            print(f"\n  {BOLD}You     :{RESET} {text}")
            print(f"  {BOLD}Lang    :{RESET} {lang}")
            print(f"  {BOLD}Emotion :{RESET} {ORANGE}{result['emotion'].upper()}{RESET}")
            print(f"  {BOLD}Model   :{RESET} {result['model']}")
            print(f"  {GREEN}{BOLD}AKASHA  :{RESET} {result['response']}")
            print(f"  {BLUE}Mood    : warmth={result['mood']['warmth']:.2f} patience={result['mood']['patience']:.2f}{RESET}")

            if TTS:
                speak(result["response"])

        except KeyboardInterrupt:
            print(f"\n\n  {ORANGE}AKASHA: Until next time.{RESET}\n")
            break
        except Exception as e:
            print(f"\n{RED}[Voice] Error: {e}{RESET}")
            continue
