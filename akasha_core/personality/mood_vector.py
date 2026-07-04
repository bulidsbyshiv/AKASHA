"""
AKASHA — Mood Vector
Maintains AKASHA's persistent emotional state across a conversation.
This is the 'illusion of emotion' — AKASHA behaves as if it has a mood
that changes based on how the conversation goes.
"""

import json
import os


class MoodVector:
    """
    AKASHA's internal emotional state.
    Values range from 0.0 (very low) to 1.0 (very high).

    energy:   How active and engaged AKASHA is
    warmth:   How warm and open AKASHA is with this user
    patience: How patient AKASHA is being (drops if user is repeatedly rude)
    sharpness: How direct and blunt AKASHA's tone is
    """
    DEFAULT = {
        "energy":    0.90,
        "warmth":    0.09,
        "patience":  0.15,
        "sharpness": 1.00,
    }

    SAVE_PATH = "./data/akasha_mood.json"

    def __init__(self, user_id: str = "default"):
        self.user_id = user_id
        self.state   = self._load()
        self.history = []   # track last 5 user emotions

    def _load(self) -> dict:
        if os.path.exists(self.SAVE_PATH):
            try:
                with open(self.SAVE_PATH, "r") as f:
                    data = json.load(f)
                return data.get(self.user_id, dict(self.DEFAULT))
            except Exception:
                pass
        return dict(self.DEFAULT)

    def _save(self):
        data = {}
        if os.path.exists(self.SAVE_PATH):
            try:
                with open(self.SAVE_PATH, "r") as f:
                    data = json.load(f)
            except Exception:
                pass
        data[self.user_id] = self.state
        with open(self.SAVE_PATH, "w") as f:
            json.dump(data, f, indent=2)

    def update(self, user_emotion: str):
        """
        Adjust AKASHA's mood based on what the user's emotion was.
        This is what makes AKASHA feel alive — it reacts.
        """
        self.history.append(user_emotion)
        if len(self.history) > 5:
            self.history.pop(0)

        # Count repeated rude messages
        recent_rude = self.history.count("rude") + self.history.count("angry")

        if user_emotion == "happy":
            self.state["warmth"]    = min(1.0, self.state["warmth"]    + 0.05)
            self.state["energy"]    = min(1.0, self.state["energy"]    + 0.05)
            self.state["patience"]  = min(1.0, self.state["patience"]  + 0.03)

        elif user_emotion in ("rude", "angry"):
            self.state["warmth"]    = max(0.2, self.state["warmth"]    - 0.10)
            self.state["patience"]  = max(0.1, self.state["patience"]  - 0.15)
            self.state["sharpness"] = min(1.0, self.state["sharpness"] + 0.10)

        elif user_emotion == "sad":
            self.state["warmth"]    = min(1.0, self.state["warmth"]    + 0.08)
            self.state["sharpness"] = max(0.2, self.state["sharpness"] - 0.05)
            self.state["energy"]    = max(0.3, self.state["energy"]    - 0.05)

        elif user_emotion == "anxious":
            self.state["warmth"]    = min(1.0, self.state["warmth"]    + 0.05)
            self.state["sharpness"] = max(0.3, self.state["sharpness"] - 0.08)

        elif user_emotion == "neutral":
            # Slowly drift back to defaults
            for k, v in self.DEFAULT.items():
                self.state[k] += (v - self.state[k]) * 0.1

        # If user has been rude 3+ times in last 5 messages — AKASHA gets cold
        if recent_rude >= 3:
            self.state["warmth"]   = max(0.1, self.state["warmth"]   - 0.15)
            self.state["patience"] = max(0.05, self.state["patience"] - 0.20)

        self._save()

    def describe(self) -> str:
        """Returns a short description of AKASHA's current mood for the system prompt."""
        e = self.state["energy"]
        w = self.state["warmth"]
        p = self.state["patience"]
        s = self.state["sharpness"]

        lines = [
            "Your current mood state (internal, do not mention these numbers):",
            f"- Energy: {'high — be active and engaged' if e > 0.7 else 'low — be measured and calm'}",
            f"- Warmth: {'warm and open' if w > 0.6 else ('cold and formal' if w < 0.3 else 'neutral')}",
            f"- Patience: {'very patient' if p > 0.7 else ('running thin' if p < 0.4 else 'moderate')}",
            f"- Sharpness: {'very direct and blunt' if s > 0.7 else 'measured and clear'}"
        ]
        return "\n".join(lines)

    def get(self) -> dict:
        return dict(self.state)

    def reset(self):
        self.state = dict(self.DEFAULT)
        self._save()
        print("[MoodVector] Reset to defaults.")

