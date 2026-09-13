"""
AKASHA — Complete Test Runner
Run this FIRST. It tells you exactly what is working and what is broken.

Run with:  python test_akasha.py
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

GREEN = "\033[92m"; RED = "\033[91m"; YELLOW = "\033[93m"
BLUE  = "\033[94m"; ORANGE = "\033[38;5;208m"; BOLD = "\033[1m"; RESET = "\033[0m"

passed = 0; failed = 0

def ok(label, detail=""):
    global passed; passed += 1
    print(f"{GREEN}  ✓ PASS{RESET}  {label}")
    if detail: print(f"         {BLUE}→ {detail}{RESET}")

def fail(label, err):
    global failed; failed += 1
    print(f"{RED}  ✗ FAIL{RESET}  {label}")
    print(f"         {RED}→ {err}{RESET}")

def section(title):
    print(f"\n{BOLD}{ORANGE}{'═'*55}{RESET}")
    print(f"{BOLD}{ORANGE}  {title}{RESET}")
    print(f"{BOLD}{ORANGE}{'═'*55}{RESET}")

print(f"\n{BOLD}{ORANGE}")
print("  ╔═══════════════════════════════════════╗")
print("  ║      AKASHA — आकाश  Test Runner       ║")
print("  ╚═══════════════════════════════════════╝")
print(f"{RESET}")

section("TEST 1 — All files exist")
files = [
    ("main.py","Main pipeline"),("core/emotion_detector.py","Emotion detector"),
    ("core/memory_system.py","Memory system"),("core/router.py","Smart router"),
    ("core/__init__.py","Core package init"),("personality/honesty_layer.py","Honesty layer"),
    ("personality/mood_vector.py","Mood vector"),("personality/__init__.py","Personality init"),
    ("ui/app.py","Streamlit UI"),("requirements.txt","Requirements"),
]
for path, label in files:
    if os.path.exists(path): ok(label, f"{os.path.getsize(path)} bytes")
    else: fail(label, f"MISSING: {path}")

section("TEST 2 — Imports work")
for cls, mod in [("EmotionDetector","core.emotion_detector"),("MemorySystem","core.memory_system"),
                 ("SmartRouter","core.router"),("HonestyLayer","personality.honesty_layer"),
                 ("MoodVector","personality.mood_vector")]:
    try: __import__(mod, fromlist=[cls]); ok(f"Import {cls}")
    except Exception as e: fail(f"Import {cls}", e)

section("TEST 3 — EmotionDetector (Hindi + English)")
# pyrefly: ignore [missing-import]
from core.emotion_detector import EmotionDetector
d = EmotionDetector(use_model=False)
for msg, expected, label in [
    ("Mujhe bahut dukh ho raha hai","sad","Hindi sad"),
    ("Aaj bahut khushi mili!","happy","Hindi happy"),
    ("Bahut tension hai mujhe","anxious","Hindi anxious"),
    ("Wah wah, bilkul sahi kaha","sarcasm","Hindi sarcasm"),
    ("Hello, can you help me?","neutral","English neutral"),
    ("gussa aa raha hai mujhe","angry","Hindi angry"),
]:
    r = d.detect(msg)
    if r["emotion"] == expected: ok(f"{label} → {r['emotion'].upper()}", f"conf={r['confidence']*100:.0f}%  tone={r['response_tone'][:38]}")
    else: fail(label, f"Expected '{expected}' got '{r['emotion']}'")
r = d.detect("test")
if 0.0<=r["confidence"]<=1.0: ok("Confidence in 0–1", f"got {r['confidence']}")
else: fail("Confidence range", f"got {r['confidence']}")
if "response_tone" in r: ok("response_tone key present", r["response_tone"])
else: fail("response_tone key","missing")

section("TEST 4 — MemorySystem")
# pyrefly: ignore [missing-import]
from core.memory_system import MemorySystem
m = MemorySystem(user_id="test_01", use_real_db=False)
try:
    cid = m.store("User is AIML student from Ahmedabad","profile"); ok("store() works", f"chunk_id={cid}")
except Exception as e: fail("store()", e)
try:
    m.store("User is building AKASHA AI","project"); m.store("User loves ghazals","interest"); ok("store() multiple chunks","3 total")
except Exception as e: fail("store() multiple", e)
try:
    mems = m.recall("help with project", top_k=3)
    if isinstance(mems, list): ok("recall() returns list", f"got {len(mems)} item(s)")
    else: fail("recall() type", f"got {type(mems)}")
except Exception as e: fail("recall()", e)
try:
    ctx = m.build_context("help with my game")
    if ctx and len(ctx)>10: ok("build_context() works", f"{len(ctx)} chars")
    else: fail("build_context()","empty or too short")
except Exception as e: fail("build_context()", e)

section("TEST 5 — SmartRouter")
# pyrefly: ignore [missing-import]
from core.router import SmartRouter
r = SmartRouter()
for query, ulevel, expected, label in [
    ("Hi","standard","lite","Short → LITE"),
    ("What is machine learning?","standard","standard","Medium → STANDARD"),
    ("Analyse the causal relationship between X and Y in India deeply","standard","pro","Long → PRO"),
    ("Hello","pro","pro","Pro user level → PRO"),
]:
    res = r.route(query, ulevel)
    if res["tier"]==expected: ok(label, f"tier={res['tier']}  model={res['model']}  max_tokens={res['max_tokens']}")
    else: fail(label, f"Expected '{expected}' got '{res['tier']}'")

section("TEST 6 — HonestyLayer")
# pyrefly: ignore [missing-import]
from personality.honesty_layer import HonestyLayer
h = HonestyLayer()
for emotion in ["sad","happy","angry","anxious","sarcasm","neutral","rude"]:
    try:
        p = h.build(emotion)
        if len(p)>200: ok(f"build('{emotion}') → valid prompt", f"{len(p)} chars")
        else: fail(f"build('{emotion}')", f"Too short: {len(p)} chars")
    except Exception as e: fail(f"build('{emotion}')", e)
try:
    p = h.build("neutral","User loves coding and ghazals")
    if "ghazals" in p: ok("Memory context injected","found in prompt")
    else: fail("Memory context","not found in prompt")
except Exception as e: fail("Memory context injection", e)
try:
    p = h.build("neutral")
    if "radical honesty" in p.lower() or "truth" in p.lower(): ok("Honesty instruction present","found in prompt")
    else: fail("Honesty instruction","keyword missing")
except Exception as e: fail("Honesty check", e)

section("TEST 7 — MoodVector")
# pyrefly: ignore [missing-import]
from personality.mood_vector import MoodVector
mv = MoodVector(user_id="test_runner"); mv.reset()
s = mv.get()
if all(k in s for k in ["energy","warmth","patience","sharpness"]): ok("All mood keys present", f"energy={s['energy']:.2f} warmth={s['warmth']:.2f} patience={s['patience']:.2f}")
else: fail("Mood keys", "missing keys")
for emotion, key, direction, label in [("happy","warmth","up","Happy → warmth ↑"),("rude","patience","down","Rude → patience ↓"),("sad","warmth","up","Sad → warmth ↑")]:
    mv.reset(); before=mv.get()[key]; mv.update(emotion); after=mv.get()[key]
    if (direction=="up" and after>=before) or (direction=="down" and after<=before): ok(label, f"{before:.2f} → {after:.2f}")
    else: fail(label, f"{before:.2f} → {after:.2f} wrong direction")
desc = mv.describe()
if len(desc)>50: ok("describe() works", f"{len(desc)} chars")
else: fail("describe()","too short")
mv.reset()
for _ in range(10): mv.update("rude")
s = mv.get()
if all(0.0<=v<=1.0 for v in s.values()): ok("Values in 0–1 after stress", f"patience={s['patience']:.2f}")
else: fail("Values in range", str(s))

section("TEST 8 — Full pipeline (main.py)")
# pyrefly: ignore [missing-import]
from main import AKASHAPipeline
pipeline = AKASHAPipeline(user_id="test", use_real_models=False); ok("Pipeline initialises")
result = pipeline.chat("Hello AKASHA")
missing = [k for k in ["response","emotion","confidence","mood","model","tier"] if k not in result]
if not missing: ok("chat() returns all keys", f"emotion={result['emotion']}  tier={result['tier']}  model={result['model']}")
else: fail("chat() keys", f"Missing: {missing}")
if result["response"] and len(result["response"])>5: ok("Response non-empty", result["response"][:70]+"...")
else: fail("Response content","empty")
result2 = pipeline.chat("Mujhe bahut dukh ho raha hai")
if result2["emotion"]=="sad": ok("Hindi sad in pipeline", f"conf={result2['confidence']*100:.0f}%")
else: fail("Hindi emotion", f"Expected 'sad' got '{result2['emotion']}'")
if 0.0<=result2["confidence"]<=1.0: ok("Confidence valid", f"{result2['confidence']*100:.0f}%")
else: fail("Confidence", str(result2["confidence"]))

section("TEST 9 — Optional packages")
for pkg, name, purpose in [("ollama","Ollama","real AI"),("streamlit","Streamlit","browser UI"),
                             ("chromadb","ChromaDB","real memory"),("transformers","Transformers","emotion model"),("torch","PyTorch","training")]:
    try: __import__(pkg); print(f"{GREEN}  ✓ INSTALLED{RESET}  {name}")
    except ImportError:
        print(f"{YELLOW}  ⚠ MISSING  {RESET}  {name} — install: pip install {pkg}")

total = passed+failed; pct = int(100*passed/total) if total else 0
print(f"\n{BOLD}{ORANGE}{'═'*55}{RESET}")
print(f"{BOLD}{ORANGE}  FINAL SUMMARY{RESET}")
print(f"{BOLD}{ORANGE}{'═'*55}{RESET}")
print(f"\n  {BOLD}Tests run :  {total}{RESET}")
print(f"  {GREEN}{BOLD}Passed    :  {passed}{RESET}")
print(f"  {RED}{BOLD}Failed    :  {failed}{RESET}")
print(f"  {BOLD}Score     :  {pct}%{RESET}\n")
if failed==0:
    print(f"  {GREEN}{BOLD}✓ ALL TESTS PASSED — AKASHA is working!{RESET}")
    print(f"\n  {BOLD}Next steps:{RESET}")
    print(f"  1. Terminal chat  →  {BLUE}python main.py{RESET}")
    print(f"  2. Browser UI     →  {BLUE}streamlit run ui/app.py{RESET}")
    print(f"  3. Real AI mode   →  install Ollama + run 'ollama serve'")
    print(f"                       then set use_real_models=True in main.py")
elif pct>=80: print(f"  {YELLOW}{BOLD}⚠ MOSTLY WORKING ({pct}%) — fix failed tests{RESET}")
else: print(f"  {RED}{BOLD}✗ NEEDS FIXING ({pct}%) — check failed tests above{RESET}")
print(f"\n{'═'*55}\n")
