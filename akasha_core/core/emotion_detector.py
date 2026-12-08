"""
AKASHA — Emotion Detector (v2)
Hinglish / Hindi / English emotion + tone detector.

How it works (fast, offline, no GPU):
  1. Tokenise the message (Latin + Devanagari + emoji).
  2. Match a weighted lexicon with WORD BOUNDARIES (so "made" no longer
     counts as "mad", and "goodbye" no longer counts as "good").
  3. Handle negation  ("not happy", "khush nahi hoon")  and
     intensifiers     ("very sad", "bahut gussa").
  4. Add style signals: ALL CAPS, "!!!", "???", emojis, insults aimed at AKASHA.
  5. Optional: blend in a transformer sentiment model for polarity
     (use_model=True). If the model can't load (offline / not installed),
     we fall back to rules instead of crashing.

Output (backwards compatible — 'emotion', 'confidence', 'response_tone' kept):
  {
    "text": ..., "emotion": "angry", "confidence": 0.82,
    "intensity": 0.9,            # 0..1, how strongly it was expressed
    "secondary": "sad",          # runner-up emotion or None
    "scores": {...},             # raw per-emotion scores (for debugging / UI)
    "signals": [...],            # human-readable reasons (great for the viva demo)
    "response_tone": "..."
  }
"""

import math
import re

EMOTIONS = ("happy", "sad", "angry", "anxious", "rude", "sarcasm",
            "grateful", "apologetic", "confused", "neutral")

# ── Weighted lexicon ─────────────────────────────────────────────────────────
# Single words are matched against whole tokens; phrases (with spaces) are
# matched with word boundaries against the full text.
# Weight ~1.0 = clear signal, 0.5 = weak hint, 2.0 = very strong.
LEXICON = {
    "happy": {
        "happy": 1.0, "glad": 1.0, "great": 0.7, "awesome": 1.0, "amazing": 1.0,
        "excited": 1.2, "love": 0.8, "loved": 0.8, "yay": 1.2, "woohoo": 1.2,
        "fantastic": 1.0, "nice": 0.5, "cool": 0.4, "good": 0.5, "best": 0.6,
        "perfect": 0.8, "wonderful": 1.0, "finally": 0.4, "lol": 0.5, "haha": 0.6,
        "hehe": 0.5, "lmao": 0.6, "khush": 1.2, "khushi": 1.2, "maza": 1.0,
        "mazaa": 1.0, "mast": 0.8, "badhiya": 1.0, "zabardast": 1.2, "accha": 0.4,
        "achha": 0.4, "acha": 0.4, "sahi": 0.4, "jhakaas": 1.2, "kamaal": 1.0,
        "ekdum": 0.4, "op": 0.5,
        "ek number": 1.0, "bahut accha": 1.2, "mood is good": 1.2, "made my day": 1.5,
        "खुश": 1.2, "खुशी": 1.2, "मज़ा": 1.0, "मजा": 1.0, "बढ़िया": 1.0,
        "😀": 1.0, "😃": 1.0, "😄": 1.0, "😁": 1.0, "😊": 0.8, "🥳": 1.4, "🎉": 1.2,
        "❤️": 0.8, "😍": 1.0, "🔥": 0.6, "😂": 0.7, "🤣": 0.7,
    },
    "sad": {
        "sad": 1.2, "unhappy": 1.2, "depressed": 1.6, "depression": 1.4, "lonely": 1.4,
        "alone": 0.8, "cry": 1.2, "crying": 1.3, "cried": 1.2, "hurt": 1.0,
        "heartbroken": 1.6, "broken": 0.8, "miss": 0.6, "lost": 0.5, "tired": 0.5,
        "hopeless": 1.6, "worthless": 1.4, "empty": 0.8, "failed": 0.9, "fail": 0.7,
        "dukh": 1.3, "dukhi": 1.3, "udaas": 1.3, "udas": 1.3, "rona": 1.2, "ro": 0.4,
        "takleef": 1.0, "dard": 1.0, "akela": 1.2, "akeli": 1.2, "bura": 0.6,
        "toot": 0.6, "haar": 0.6,
        "feel low": 1.3, "feeling low": 1.3, "feeling down": 1.3, "not okay": 1.2,
        "give up": 1.0, "mann nahi": 1.0, "dil toot": 1.6, "rona aa raha": 1.6,
        "mood off": 1.4, "mood kharab": 1.4, "mood is off": 1.3, "mood kharaab": 1.4, "dil nahi lag": 1.3,
        "दुख": 1.3, "दुखी": 1.3, "उदास": 1.3, "रोना": 1.2, "अकेला": 1.2, "दर्द": 1.0,
        "😢": 1.3, "😭": 1.5, "😞": 1.1, "😔": 1.1, "💔": 1.4, "🥺": 0.8, "☹️": 1.0,
    },
    "angry": {
        "angry": 1.4, "mad": 1.1, "furious": 1.8, "annoyed": 1.1, "annoying": 1.0,
        "irritated": 1.2, "irritating": 1.0, "frustrated": 1.3, "frustrating": 1.2,
        "hate": 1.2, "pissed": 1.5, "fed": 0.3, "ugh": 0.8, "wtf": 1.0, "seriously": 0.4,
        "gussa": 1.5, "gusse": 1.5, "naraz": 1.3, "naraaz": 1.3, "chid": 1.0,
        "pareshan": 0.7, "dimag": 0.4, "bakwaas": 1.0, "bakwas": 1.0, "faltu": 0.8,
        "fed up": 1.3, "sick of": 1.3, "had enough": 1.3, "for the last time": 1.2,
        "dimag kharab": 1.6, "dimaag kharab": 1.6, "kitni baar": 1.0, "kab se": 0.5,
        "still not working": 1.2, "doesn't work": 0.8, "not working": 0.7,
        "गुस्सा": 1.5, "नाराज़": 1.3, "नाराज": 1.3, "बकवास": 1.0,
        "😠": 1.4, "😡": 1.6, "🤬": 1.8, "😤": 1.1,
    },
    "anxious": {
        "anxious": 1.4, "anxiety": 1.4, "worried": 1.3, "worry": 1.1, "nervous": 1.3,
        "scared": 1.3, "afraid": 1.2, "fear": 1.0, "panic": 1.5, "panicking": 1.6,
        "stressed": 1.3, "stress": 1.0, "overwhelmed": 1.4, "deadline": 0.6,
        "exam": 0.4, "viva": 0.5, "presentation": 0.3, "tomorrow": 0.2,
        "tension": 1.2, "chinta": 1.3, "darr": 1.2, "dar": 0.6, "ghabrahat": 1.4,
        "ghabra": 1.3, "ghabraya": 1.3, "mushkil": 0.6, "pressure": 0.8,
        "what if": 0.8, "freaking out": 1.6, "don't know what to do": 1.2,
        "samajh nahi aa raha kya karu": 1.4, "kya hoga": 1.0, "jaan le lega": 1.0,
        "चिंता": 1.3, "डर": 1.2, "घबराहट": 1.4, "टेंशन": 1.2,
        "😰": 1.4, "😟": 1.1, "😨": 1.3, "😬": 0.8, "😥": 1.0,
    },
    "rude": {
        # Insults / profanity. Directed insults get a further boost below.
        "stupid": 1.3, "idiot": 1.5, "dumb": 1.3, "useless": 1.4, "trash": 1.2,
        "garbage": 1.2, "pathetic": 1.4, "moron": 1.6, "loser": 1.3, "shut": 0.6,
        "stfu": 1.8, "fuck": 1.6, "fucking": 1.4, "shit": 1.0, "bitch": 1.8,
        "bastard": 1.8, "crap": 0.8, "dumbass": 1.8, "dumbest": 1.5, "stupidest": 1.5,
        "idiotic": 1.3, "brainless": 1.4, "clown": 0.8,
        "pagal": 1.0, "bewakoof": 1.3, "bevkoof": 1.3, "gadha": 1.3, "gadhi": 1.3,
        "nalayak": 1.4, "nikamma": 1.4, "nikammi": 1.4, "chup": 0.7, "kamina": 1.6,
        "kamini": 1.6, "ullu": 1.2, "bekaar": 0.9, "bekar": 0.9, "chutiya": 2.0,
        "bc": 1.5, "mc": 1.5, "bkl": 1.8,
        "shut up": 1.5, "chup kar": 1.3, "chup ho ja": 1.3, "dimag mat kha": 1.3,
        "you suck": 1.6, "go to hell": 1.6, "bhaad me ja": 1.6, "bhad mein ja": 1.6,
        "पागल": 1.0, "बेवकूफ": 1.3, "चुप": 0.7, "नालायक": 1.4,
        "🖕": 2.0,
    },
    "sarcasm": {
        "yeah right": 1.6, "sure sure": 1.2, "oh great": 1.2, "oh wow": 0.8,
        "wow thanks": 1.0, "thanks a lot": 0.6, "as if": 1.0, "totally": 0.4,
        "obviously": 0.6, "big brain": 1.0, "genius": 0.6, "wah wah": 1.5,
        "wah kya baat": 1.2, "haan haan": 1.2, "bada aaya": 1.4, "badi aayi": 1.4,
        "kya baat hai": 0.6, "slow clap": 1.5, "good job genius": 1.8,
        "🙄": 1.6, "🙃": 1.2, "😏": 1.0, "👏": 0.5,
    },
    "grateful": {
        "thanks": 1.0, "thank": 1.0, "thankyou": 1.0, "thx": 0.9, "ty": 0.7,
        "appreciate": 1.2, "grateful": 1.3, "helpful": 0.7, "shukriya": 1.2,
        "dhanyavad": 1.2, "dhanyawad": 1.2, "lifesaver": 1.4,
        "thank you": 1.2, "you're the best": 1.4, "you are the best": 1.4,
        "you saved me": 1.4, "means a lot": 1.2,
        "धन्यवाद": 1.2, "शुक्रिया": 1.2, "🙏": 1.0,
    },
    "apologetic": {
        "sorry": 1.4, "apologies": 1.4, "apologize": 1.5, "apologise": 1.5,
        "maafi": 1.5, "maaf": 1.3, "galti": 1.0, "oops": 0.6,
        "my bad": 1.3, "my mistake": 1.3, "didn't mean": 1.2, "i was wrong": 1.4,
        "maaf karo": 1.6, "maaf kar do": 1.6, "galti ho gayi": 1.5,
        "माफ़": 1.4, "माफ": 1.4, "सॉरी": 1.4,
    },
    "confused": {
        "confused": 1.4, "confusing": 1.1, "understand": 0.4, "unclear": 1.0,
        "lost": 0.4, "huh": 1.0, "hmm": 0.4, "what": 0.15,
        "samajh": 0.4, "matlab": 0.3,
        "don't understand": 1.4, "dont understand": 1.4, "doesn't make sense": 1.3,
        "makes no sense": 1.3, "what do you mean": 1.2, "samajh nahi aaya": 1.5,
        "samajh nahi aa raha": 1.4, "kya matlab": 1.1, "kuch samajh nahi": 1.4,
        "🤔": 1.0, "😕": 1.1, "🤷": 0.8,
    },
}

# Words that flip / cancel the emotion of a nearby word.
NEGATORS_BEFORE = {"not", "no", "never", "dont", "don't", "isnt", "isn't", "wasnt",
                   "wasn't", "aint", "ain't", "hardly", "barely", "without", "na", "mat"}
NEGATORS_AFTER = {"nahi", "nahin", "nai", "na", "नहीं", "मत"}   # Hindi: "khush nahi hoon"

INTENSIFIERS = {"very": 1.5, "so": 1.4, "really": 1.4, "extremely": 1.8, "super": 1.5,
                "too": 1.3, "totally": 1.3, "fucking": 1.6, "bahut": 1.5, "bohot": 1.5,
                "bahot": 1.5, "itna": 1.4, "itni": 1.4, "kaafi": 1.3, "ekdum": 1.4,
                "bilkul": 1.3, "sach": 1.2, "बहुत": 1.5}

# When a positive emotion is negated it usually means the opposite.
NEGATION_FLIP = {"happy": "sad", "grateful": "angry"}

# Insults aimed at AKASHA ("you are useless", "tu pagal hai") are much stronger.
DIRECTED_RE = re.compile(
    r"\b(you|you're|youre|u|ur|tu|tum|tumhara|tera|teri|aap|akasha)\b"
    r"(?:\W+\w+){0,3}?\W+"
    r"(stupid|stupidest|idiot|dumb|dumbest|useless|trash|garbage|pathetic|moron|loser|pagal|bewakoof|"
    r"bevkoof|gadha|gadhi|nalayak|nikamma|nikammi|bekar|bekaar|worst|suck|ullu)\b",
    re.IGNORECASE,
)

TOKEN_RE = re.compile(r"[ऀ-ॿ]+|[a-zA-Z']+|[^\w\s]", re.UNICODE)

TONES = {
    "sad":        "Respond with warmth. Acknowledge the feeling in one line, then help.",
    "happy":      "Match the positive energy, be enthusiastic but stay useful.",
    "angry":      "Stay calm and solution-focused. Short sentences. Fix the problem.",
    "anxious":    "Be steady and reassuring, give clear step-by-step guidance.",
    "rude":       "Stay composed. Set a calm boundary once, don't grovel, don't escalate.",
    "sarcasm":    "Acknowledge the sarcasm with light wit, then answer for real.",
    "grateful":   "Accept the thanks briefly and naturally. No gushing.",
    "apologetic": "Accept the apology gracefully, reset the tone, move on.",
    "confused":   "Re-explain more simply, use an example, check the core point.",
    "neutral":    "Respond normally.",
}


class EmotionDetector:
    def __init__(self, use_model: bool = False):
        self.use_model = False
        self.pipe = None
        # Pre-split lexicon into single tokens vs multi-word phrases.
        self._single = {e: {} for e in LEXICON}
        self._phrases = []   # (compiled_regex, emotion, weight)
        for emo, words in LEXICON.items():
            for w, wt in words.items():
                if " " in w:
                    self._phrases.append(
                        (re.compile(r"(?<!\w)" + re.escape(w) + r"(?!\w)", re.IGNORECASE), emo, wt))
                else:
                    self._single[emo][w.lower()] = wt

        if use_model:
            try:
                from transformers import pipeline
                print("[EmotionDetector] Loading multilingual sentiment model (hybrid mode)…")
                self.pipe = pipeline(
                    "text-classification",
                    model="cardiffnlp/twitter-xlm-roberta-base-sentiment",
                    top_k=None,
                )
                self.use_model = True
            except Exception as e:
                print(f"[EmotionDetector] Model unavailable ({e.__class__.__name__}). Using rules only.")
        if not self.use_model:
            print("[EmotionDetector] Rule mode (offline, no GPU needed).")

    # ── Public API ───────────────────────────────────────────────────────────
    def detect(self, text: str) -> dict:
        text = (text or "").strip()
        if not text:
            return self._build_result("neutral", 0.6, 0.0, text, {}, None, [])

        scores, signals = self._rule_scores(text)

        if self.use_model:
            self._blend_model(text, scores, signals)

        ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
        best, best_score = ranked[0] if ranked else ("neutral", 0.0)
        second, second_score = ranked[1] if len(ranked) > 1 else (None, 0.0)

        if best_score < 0.5:
            return self._build_result("neutral", 0.6, 0.0, text, scores, None, signals)

        # Confidence: how strong the winner is AND how clearly it beats the runner-up.
        margin = (best_score - second_score) / best_score if best_score else 0
        confidence = min(0.97, 0.40 + 0.35 * (1 - math.exp(-best_score / 1.5)) + 0.22 * margin)
        intensity = min(1.0, best_score / 3.0)
        secondary = second if second_score >= 0.6 else None
        return self._build_result(best, confidence, intensity, text, scores, secondary, signals)

    # ── Internals ────────────────────────────────────────────────────────────
    def _rule_scores(self, text: str):
        scores = {e: 0.0 for e in LEXICON}
        signals = []
        lower = text.lower()
        tokens = [t.lower() for t in TOKEN_RE.findall(text)]

        # 1. Single-token matches with negation + intensifier windows.
        for i, tok in enumerate(tokens):
            for emo, words in self._single.items():
                wt = words.get(tok)
                if not wt:
                    continue
                before = tokens[max(0, i - 3):i]
                after = tokens[i + 1:i + 3]
                mult = 1.0
                for b in before[-2:]:
                    mult = max(mult, INTENSIFIERS.get(b, 1.0))
                negated = any(b in NEGATORS_BEFORE for b in before) or \
                          any(a in NEGATORS_AFTER for a in after)
                if negated and emo in ("happy", "grateful"):
                    flip = NEGATION_FLIP[emo]
                    # "not happy WITH this answer" is dissatisfaction, not sadness.
                    if emo == "happy" and "with" in after:
                        flip = "angry"
                    scores[flip] += wt * 0.8 * mult
                    signals.append(f"negated '{tok}' → {flip}")
                elif negated and emo in ("sad", "angry", "anxious", "confused"):
                    # "not sad", "tension nahi hai" → cancels, slight reassurance
                    signals.append(f"negated '{tok}'")
                    continue
                else:
                    scores[emo] += wt * mult
                    signals.append(f"'{tok}' → {emo}" + (f" ×{mult}" if mult > 1 else ""))

        # 2. Phrase matches.
        for rx, emo, wt in self._phrases:
            if rx.search(lower):
                scores[emo] += wt
                signals.append(f"phrase '{rx.pattern[6:-5]}' → {emo}".replace("\\", ""))

        # 3. Directed insults are much worse than general swearing.
        if DIRECTED_RE.search(text):
            scores["rude"] += 1.5
            signals.append("insult directed at AKASHA → rude")

        # 4. Style signals.
        letters = [c for c in text if c.isalpha() and c.isascii()]
        caps_ratio = (sum(c.isupper() for c in letters) / len(letters)) if len(letters) >= 6 else 0
        if caps_ratio > 0.7:
            # Shouting amplifies whatever negative emotion is present, else reads as anger.
            neg = max(("angry", "rude"), key=lambda e: scores[e])
            scores[neg] = scores[neg] * 1.4 + 0.8
            signals.append("ALL CAPS → shouting")
        excl = text.count("!")
        if excl >= 2:
            top = max(("happy", "angry", "rude"), key=lambda e: scores[e])
            if scores[top] > 0:
                scores[top] += 0.3 * min(excl, 5)
                signals.append(f"{excl}× '!' → stronger {top}")
        if text.count("?") >= 3:
            scores["confused"] += 0.8
            signals.append("'???' → confused")
        if re.search(r"\.{3,}\s*$", text) and scores["sad"] > 0:
            scores["sad"] += 0.3

        # 5. Sarcasm heuristic: praise words next to a complaint or a problem word
        #    ("oh great, another error", "perfect, it crashed again").
        praise = re.search(r"\b(great|awesome|perfect|wonderful|amazing|nice|wah|fantastic|brilliant)\b", lower)
        problem = re.search(r"\b(error|errors|crash|crashed|crashes|broke|broken|bug|bugs|failed|fail|again|"
                            r"phir se|fir se|stuck|lag|lagging|hang|hanged)\b", lower)
        if praise and (scores["angry"] > 0 or scores["sad"] > 0 or problem):
            scores["sarcasm"] += 1.0 + (0.5 if problem and scores["happy"] > 0 else 0)
            signals.append("praise + problem → sarcasm")

        # 6. Feelings outrank confusion: "dukh ho raha hai, kuch samajh nahi aa raha"
        #    is sadness, not a request for clarification.
        if scores["confused"] > 0 and max(scores["sad"], scores["anxious"], scores["angry"]) > 0:
            scores["confused"] *= 0.5

        # 7. Apology and thanks usually soften rudeness in the same message.
        if scores["apologetic"] > 0 and scores["rude"] > 0:
            scores["rude"] *= 0.5

        return {e: round(s, 3) for e, s in scores.items() if s > 0}, signals

    def _blend_model(self, text: str, scores: dict, signals: list):
        try:
            res = self.pipe(text[:512])[0]
            probs = {r["label"].lower(): r["score"] for r in res}
            neg, pos = probs.get("negative", 0), probs.get("positive", 0)
        except Exception:
            return
        if not scores:
            # Rules found nothing — use polarity only if the model is confident.
            if neg > 0.80:
                scores["sad"] = 0.6 + neg * 0.4
                signals.append(f"model: negative {neg:.2f}")
            elif pos > 0.85:
                scores["happy"] = 0.6 + pos * 0.4
                signals.append(f"model: positive {pos:.2f}")
            return
        # Rules found something — model nudges agreeing emotions up.
        for emo in list(scores):
            if emo in ("happy", "grateful"):
                scores[emo] *= 0.8 + 0.4 * pos
            elif emo in ("sad", "angry", "anxious", "rude"):
                scores[emo] *= 0.8 + 0.4 * neg

    def _build_result(self, emotion, confidence, intensity, text, scores, secondary, signals):
        return {
            "text":          text,
            "emotion":       emotion,
            "confidence":    round(confidence, 2),
            "intensity":     round(intensity, 2),
            "secondary":     secondary,
            "scores":        scores,
            "signals":       signals[:8],
            "response_tone": TONES.get(emotion, TONES["neutral"]),
        }


if __name__ == "__main__":
    detector = EmotionDetector(use_model=False)
    tests = [
        "Mujhe bahut dukh ho raha hai, kuch samajh nahi aa raha",
        "Wah wah, bilkul sahi kaha aapne 🙄",
        "Yeh project meri jaan le lega, bahut tension hai",
        "Aaj bahut khushi mili, project complete ho gaya!",
        "Hello, can you help me with Python?",
        "I made a new folder",
        "I am not happy with this answer",
        "you are so useless",
        "WHY IS THIS STILL NOT WORKING",
        "sorry yaar, I was rude earlier",
        "thank you so much, you saved me",
        "khush nahi hoon aaj",
        "what do you mean???",
        "oh great, it crashed again",
    ]
    print("\n" + "=" * 64)
    for t in tests:
        r = detector.detect(t)
        print(f"  {t[:50]:50s} → {r['emotion']:10s} {r['confidence']:.2f}  int={r['intensity']:.2f}")
    print("=" * 64)
