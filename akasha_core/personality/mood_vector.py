"""
AKASHA — Mood Vector (v2)
Maintains AKASHA's persistent emotional state per user.

Model: a 4-D mood vector loosely based on the PAD model of emotion
(Mehrabian & Russell — Pleasure / Arousal / Dominance):
    warmth    ≈ pleasure / affiliation   (how warm and open AKASHA is)
    energy    ≈ arousal                  (how lively and engaged)
    sharpness ≈ dominance                (how blunt and direct)
    patience  — tolerance budget         (drops with repeated rudeness)

What v2 adds over v1:
  • Per-user baseline personality (Krisha → warm, Shivansh → blunt, guest → balanced)
  • Updates are weighted by detector confidence × intensity (a weak guess barely moves her)
  • Time decay: mood relaxes back to the baseline (half-life 30 min) — no grudges till Monday
  • Forgiveness: an apology restores patience; thanks raise warmth
  • Escalation: 3+ rude messages in the recent window → cold + boundary-setting
  • Mood label + emoji for the UI and the TTS voice style
  • Behaviour directives (length, emoji use, check-ins) instead of vague adjectives
  • History is persisted with the state, writes are atomic and thread-safe
"""

import json
import os
import threading
import time

import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # akasha_core/
import config

DIMS = ("energy", "warmth", "patience", "sharpness")

BASELINES = {
    "guest":    {"energy": 0.75, "warmth": 0.45, "patience": 0.60, "sharpness": 0.75},
    "krisha":   {"energy": 0.75, "warmth": 0.85, "patience": 0.85, "sharpness": 0.35},
    "jash":     {"energy": 0.90, "warmth": 0.55, "patience": 0.60, "sharpness": 0.85},
    "vedant":   {"energy": 0.60, "warmth": 0.65, "patience": 0.80, "sharpness": 0.55},
    "shivansh": {"energy": 0.85, "warmth": 0.65, "patience": 0.60, "sharpness": 0.90},
    "kartik":   {"energy": 0.70, "warmth": 0.55, "patience": 0.70, "sharpness": 0.75},
    "yash":     {"energy": 0.70, "warmth": 0.55, "patience": 0.70, "sharpness": 0.75},
}

# Hard limits per user (e.g. Krisha's profile says AKASHA must never turn cold on her).
FLOORS = {
    "krisha": {"warmth": 0.50, "patience": 0.40},
}

# Change per unit of "strength" (strength = confidence × intensity weighting, 0..1).
EFFECTS = {
    "happy":      {"energy": +0.06, "warmth": +0.05, "patience": +0.03},
    "sad":        {"warmth": +0.08, "sharpness": -0.08, "energy": -0.05, "patience": +0.04},
    "anxious":    {"warmth": +0.05, "sharpness": -0.07, "patience": +0.05, "energy": -0.02},
    # Anger is usually at the situation, not at AKASHA → stay calm, lose a little patience.
    "angry":      {"patience": -0.06, "sharpness": +0.03, "warmth": -0.02},
    "rude":       {"warmth": -0.10, "patience": -0.15, "sharpness": +0.08},
    "sarcasm":    {"sharpness": +0.04, "energy": +0.02, "patience": -0.03},
    "grateful":   {"warmth": +0.08, "patience": +0.05, "energy": +0.03},
    "apologetic": {"patience": +0.20, "warmth": +0.10, "sharpness": -0.05},
    "confused":   {"sharpness": -0.04, "patience": +0.02},
    "neutral":    {},
}

HALF_LIFE_SEC   = 30 * 60      # mood drifts halfway back to baseline every 30 minutes
HISTORY_LEN     = 6
HISTORY_MAX_AGE = 2 * 3600     # forget emotions older than 2 hours
MIN_V, MAX_V    = 0.05, 1.0

_FILE_LOCK = threading.Lock()


def _clamp(v: float, lo: float = MIN_V, hi: float = MAX_V) -> float:
    return max(lo, min(hi, v))


class MoodVector:
    SAVE_PATH = config.MOOD_FILE

    def __init__(self, user_id: str = "default"):
        self.user_id  = str(user_id or "guest").lower()
        self.baseline = dict(BASELINES.get(self.user_id, BASELINES["guest"]))
        self.floors   = FLOORS.get(self.user_id, {})
        # kept for backwards compatibility with code that reads MoodVector.DEFAULT
        self.DEFAULT  = dict(self.baseline)
        self.state, self.history, self.last_update = self._load()
        self.last_emotion = self.history[-1]["e"] if self.history else "neutral"
        self.boundary = False          # True when AKASHA should set a calm boundary

    # ── Persistence ──────────────────────────────────────────────────────────
    def _read_all(self) -> dict:
        if not os.path.exists(self.SAVE_PATH):
            return {}
        try:
            with open(self.SAVE_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}

    def _load(self):
        with _FILE_LOCK:
            entry = self._read_all().get(self.user_id)
        now = time.time()
        if not entry:
            return dict(self.baseline), [], now
        if "state" not in entry:                       # v1 file format: flat dict
            return dict(self.baseline), [], now
        state = {k: float(entry["state"].get(k, self.baseline[k])) for k in DIMS}
        return state, entry.get("history", []), float(entry.get("last_update", now))

    def _save(self):
        with _FILE_LOCK:
            data = self._read_all()
            data[self.user_id] = {
                "state":       {k: round(v, 4) for k, v in self.state.items()},
                "history":     self.history,
                "last_update": self.last_update,
            }
            tmp = self.SAVE_PATH + ".tmp"
            try:
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump(data, f, indent=2)
                os.replace(tmp, self.SAVE_PATH)        # atomic: never a half-written file
            except Exception as e:
                print(f"[MoodVector] Save failed: {e}")

    # ── Dynamics ─────────────────────────────────────────────────────────────
    def _decay(self, now: float = None):
        """Relax toward the baseline based on real elapsed time."""
        now = now or time.time()
        elapsed = max(0.0, now - self.last_update)
        if elapsed > 1:
            factor = 0.5 ** (elapsed / HALF_LIFE_SEC)
            for k in DIMS:
                self.state[k] = self.baseline[k] + (self.state[k] - self.baseline[k]) * factor
        self.history = [h for h in self.history if now - h.get("t", now) < HISTORY_MAX_AGE]
        self.last_update = now

    def _apply_floors(self):
        for k in DIMS:
            self.state[k] = _clamp(self.state[k], self.floors.get(k, MIN_V))

    def update(self, user_emotion: str, confidence: float = 1.0, intensity: float = 0.5):
        """
        React to the user's latest emotion.
        confidence / intensity come straight from EmotionDetector.detect().
        """
        now = time.time()
        self._decay(now)
        emotion = user_emotion if user_emotion in EFFECTS else "neutral"
        strength = _clamp(float(confidence) * (0.5 + 0.5 * float(intensity)), 0.0, 1.0)

        for k, delta in EFFECTS[emotion].items():
            self.state[k] += delta * strength

        if emotion == "neutral":
            # calm, ordinary messages pull her back toward her normal self
            for k in DIMS:
                self.state[k] += (self.baseline[k] - self.state[k]) * 0.10

        self.history.append({"e": emotion, "t": now, "s": round(strength, 2)})
        self.history = self.history[-HISTORY_LEN:]

        if emotion == "apologetic":
            # forgiveness: patience & warmth recover at least halfway to normal,
            # and older rude/angry entries stop counting against the user
            for k in ("patience", "warmth"):
                self.state[k] = max(self.state[k], (self.state[k] + self.baseline[k]) / 2)
            for h in self.history[:-1]:
                if h["e"] in ("rude", "angry"):
                    h["e"] = "forgiven"

        hostile = sum(1 for h in self.history if h["e"] in ("rude", "angry"))
        rude = sum(1 for h in self.history if h["e"] == "rude")
        self.boundary = rude >= 2 or hostile >= 3
        if hostile >= 3 and emotion in ("rude", "angry"):
            self.state["warmth"]   -= 0.08
            self.state["patience"] -= 0.12

        self._apply_floors()
        self.last_emotion = emotion
        self._save()

    # ── Read-outs ────────────────────────────────────────────────────────────
    def label(self) -> tuple:
        """(label, emoji) — a human word for the current mood."""
        s = self.state
        # A hurting user always gets care, even if AKASHA was annoyed a minute ago.
        if self.last_emotion in ("sad", "anxious"):
            return "caring", "🤍"
        if self.last_emotion == "apologetic":
            return "forgiving", "🕊️"
        if s["patience"] < 0.30 and s["warmth"] < 0.35:
            return "cold", "❄️"
        if s["patience"] < 0.40 or self.boundary:
            return "irritated", "😤"
        if s["energy"] > 0.80 and s["warmth"] > 0.60:
            return "cheerful", "✨"
        if self.last_emotion == "sarcasm":
            return "playful", "😏"
        if s["sharpness"] > 0.80 and s["warmth"] < 0.50:
            return "blunt", "🗡️"
        if s["energy"] < 0.45:
            return "calm", "🌙"
        return "focused", "🎯"

    def voice_style(self) -> str:
        """Style name used by the TTS module to pick rate / pitch."""
        lbl, _ = self.label()
        return {"cold": "cold", "irritated": "firm", "caring": "soft", "forgiving": "warm",
                "cheerful": "cheerful", "playful": "playful", "blunt": "firm",
                "calm": "soft"}.get(lbl, "neutral")

    def describe(self) -> str:
        """Behaviour directives for the system prompt."""
        self._decay()
        e, w, p, s = (self.state[k] for k in ("energy", "warmth", "patience", "sharpness"))
        lbl, emo = self.label()

        lines = [
            "YOUR CURRENT MOOD (internal — never mention numbers or this section):",
            f"- You feel {lbl} {emo}.",
            "- Energy: " + ("lively and quick, a little playful." if e > 0.75
                            else "calm and unhurried." if e < 0.45 else "steady and engaged."),
            "- Warmth: " + ("warm and personal; it's fine to use their name and an emoji." if w > 0.70
                            else "polite but cool. Brief. No emojis, no pet names." if w < 0.35
                            else "friendly, no gushing."),
            "- Patience: " + ("explain fully, take your time." if p > 0.70
                              else "SHORT answers only. If they keep being rude, set ONE calm boundary "
                                   "(e.g. 'I'll help, but drop the insults.'). Never insult back." if p < 0.40
                              else "be concise."),
            "- Directness: " + ("blunt — give the verdict first, no hedging." if s > 0.75
                                else "gentle wording — soften the truth, but never hide it." if s < 0.40
                                else "clear and direct."),
        ]
        recent = [h["e"] for h in self.history[-3:]]
        if len(recent) >= 2 and all(r in ("sad", "anxious") for r in recent):
            lines.append("- They've been low/anxious for a few messages: check in on them ONCE, briefly, "
                         "then keep helping.")
        if self.last_emotion == "apologetic":
            lines.append("- They just apologised: accept it gracefully in a few words and reset the tone.")
        if self.last_emotion == "confused":
            lines.append("- They're confused: re-explain more simply with one concrete example.")
        lines.append("- Mood changes your TONE only. It never changes how truthful or how helpful you are.")
        return "\n".join(lines)

    def get(self) -> dict:
        self._decay()
        lbl, emo = self.label()
        out = {k: round(self.state[k], 3) for k in DIMS}
        out["label"] = lbl
        out["emoji"] = emo
        return out

    def reset(self):
        self.state = dict(self.baseline)
        self.history = []
        self.last_emotion = "neutral"
        self.boundary = False
        self.last_update = time.time()
        self._save()
        print("[MoodVector] Reset to baseline.")


if __name__ == "__main__":
    import tempfile
    MoodVector.SAVE_PATH = os.path.join(tempfile.gettempdir(), "akasha_mood_demo.json")
    m = MoodVector("guest"); m.reset()
    script = [("happy", .9, .6), ("rude", .95, 1), ("rude", .9, .9), ("angry", .9, 1),
              ("apologetic", .9, .5), ("grateful", .9, .8), ("sad", .8, .7), ("anxious", .8, .7)]
    for emo, c, i in script:
        m.update(emo, c, i)
        g = m.get()
        print(f"{emo:11s} → {g['label']:10s} {g['emoji']}  "
              f"E={g['energy']:.2f} W={g['warmth']:.2f} P={g['patience']:.2f} S={g['sharpness']:.2f}")
    print("\n" + m.describe())
