"""
Emotion-Aware AI — Hindi / Gujarati sentiment & tone detector
Real model: cardiffnlp/twitter-xlm-roberta-base-sentiment (multilingual)
Install:    pip install transformers torch
"""


class EmotionDetector:
    _HINDI_RULES = {
        "sad":     ["dukh", "rona", "takleef", "dard", "udaas", "bura", "sad", "cry", "depress", "unhappy"],
        "happy":   ["khushi", "maza", "acha", "bahut accha", "shukriya", "pyar", "happy", "glad", "good", "great"],
        "angry":   ["gussa", "naraz", "galat", "bekar", "nahi chahiye", "angry", "mad", "hate", "frustrat"],
        "anxious": ["darr", "tension", "chinta", "ghabra", "mushkil", "anxious", "scared", "worried", "nervous"],
        "sarcasm": ["wah wah", "bilkul", "haan haan", "zaroor", "sarcastic", "whatever", "yeah right"],
    }

    def __init__(self, use_model: bool = False):
        self.use_model = use_model
        if use_model:
            from transformers import pipeline
            print("[EmotionDetector] Loading multilingual model…")
            self.pipe = pipeline(
                "text-classification",
                model="cardiffnlp/twitter-xlm-roberta-base-sentiment",
                top_k=None,
            )
        else:
            print("[EmotionDetector] Keyword-rule mode (no GPU needed).")

    def detect(self, text: str) -> dict:
        return self._model_detect(text) if self.use_model else self._rule_detect(text)

    def _model_detect(self, text: str) -> dict:
        results   = self.pipe(text)[0]
        best      = max(results, key=lambda x: x["score"])
        label_map = {"positive": "happy", "negative": "sad", "neutral": "neutral"}
        return self._build_result(label_map.get(best["label"].lower(), "neutral"),
                                  best["score"], text)

    def _rule_detect(self, text: str) -> dict:
        t = text.lower()
        scores = {e: sum(1 for kw in kws if kw in t)
                  for e, kws in self._HINDI_RULES.items()}
        best = max(scores, key=scores.get)
        conf = min(scores[best] * 0.35 + 0.4, 0.95) if scores[best] else 0.0
        if scores[best] == 0:
            best, conf = "neutral", 0.6
        return self._build_result(best, conf, text)

    def _build_result(self, emotion: str, confidence: float, text: str) -> dict:
        tones = {
            "sad":     "Respond with empathy and warmth.",
            "happy":   "Match the positive energy, be enthusiastic.",
            "angry":   "Be calm, validating, and solution-focused.",
            "anxious": "Be reassuring, clear, and step-by-step.",
            "sarcasm": "Acknowledge the humour, stay grounded.",
            "neutral": "Respond normally.",
        }
        return {"text": text, "emotion": emotion,
                "confidence": round(confidence, 2),
                "response_tone": tones.get(emotion, "Respond normally.")}


if __name__ == "__main__":
    detector = EmotionDetector(use_model=False)
    tests = [
        "Mujhe bahut dukh ho raha hai, kuch samajh nahi aa raha",
        "Wah wah, bilkul sahi kaha aapne",
        "Yeh project meri jaan le lega, bahut tension hai",
        "Aaj bahut khushi mili, project complete ho gaya!",
        "Hello, can you help me with Python?",
    ]
    print("\n" + "=" * 60)
    for text in tests:
        r = detector.detect(text)
        print(f"  Text    : {text[:52]}")
        print(f"  Emotion : {r['emotion']}  ({r['confidence']*100:.0f}% conf)")
        print(f"  Tone    : {r['response_tone']}")
        print("-" * 60)
