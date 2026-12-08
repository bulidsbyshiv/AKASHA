"""AKASHA gesture state machine (v2.5, 8 Dec 2026).

Pure Python: no camera, no MediaPipe. Feed it one frame at a time (time, label, score, wrist position)
and it decides when a gesture really FIRES. Because it never touches the camera it can be tested by
replaying recorded frames (tests/test_akasha.py, scripts/gesture_eval.py).

The hard problem in gesture control is not recognising a hand shape, it is the "Midas touch": every
movement of your hand looks like a command. The old server fired after 5 frames (~0.17 s), so waving at
the camera switched tabs. The rules here:

  * HOLD      a static gesture fires only after it is held for its hold time (0.4–0.6 s).
  * HYSTERESIS a label must reach ENTER_SCORE (0.70) to start a hold, but only needs EXIT_SCORE (0.50)
              to keep it; a dropout shorter than DROPOUT_S (0.15 s) doesn't reset the hold.
  * STILL     the wrist must stay within STILL_TOL while holding (a moving hand is not a command).
  * RELEASE   after a fire, the same gesture can't fire again until you drop it or change it.
  * COOLDOWN  nothing fires for COOLDOWN_S (1 s) after a fire; swipes have their own shorter one.
  * ARMING    swipes (next / previous) only work after ✌ Victory arms them. Arming ends after
              ARM_TIMEOUT_S without a swipe, or with ✊ Closed_Fist. The return stroke of a swipe
              is ignored for RETURN_IGNORE_S.

Actions it can emit: stop, yes, no, wake, arm, disarm, next, previous.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Optional

# MediaPipe label → (action, hold seconds). Pointing_Up is recognised but has no action yet.
GESTURES = {
    "Open_Palm":   ("stop", 0.50),      # 0.4 s fired when a relaxing hand opened again (live run, 8 Dec)
    "Thumb_Up":    ("yes", 0.50),
    "Thumb_Down":  ("no", 0.50),
    "ILoveYou":    ("wake", 0.60),
    "Victory":     ("arm", 0.50),
    "Closed_Fist": ("disarm", 0.40),     # only while armed
}

# What each gesture means, for the UI and the docs.
LABELS = {
    "Open_Palm":   "✋ Open palm",
    "Thumb_Up":    "👍 Thumbs up",
    "Thumb_Down":  "👎 Thumbs down",
    "ILoveYou":    "🤟 I-love-you",
    "Victory":     "✌ Victory",
    "Closed_Fist": "✊ Fist",
    "Pointing_Up": "☝ Pointing up",
    "swipe_left":  "👈 Swipe left",
    "swipe_right": "👉 Swipe right",
}

ENTER_SCORE = 0.70
ENTER_FOR = {"ILoveYou": 0.65}     # live run 8 Dec, dim room: only half of the 🤟 frames reached 0.70
EXIT_SCORE = 0.50
REPEAT_S = 4.0              # the same command can't fire again this soon (live run: both repeats were ~3 s apart)
DROPOUT_S = 0.15            # a label may vanish this long without losing the hold
STILL_TOL = 0.06            # wrist may move this much (fraction of the frame) while holding
COOLDOWN_S = 1.0            # after any fire, no static gesture for this long
ARMED_HOLD_S = 1.0          # while armed, static gestures (except ✌/✊) need a longer hold
ARM_TIMEOUT_S = 20.0        # armed swipe mode switches itself off after this long without a swipe
HAND_LOST_S = 0.30          # no hand this long → forget holds and swipe history

# Live run 8 Dec (~20 fps webcam, dim room): fast swipes blur and the hand vanishes for frames at a time, and a
# hand near the edge leaves the picture. 0.18 in 0.4 s caught none of them; the one partly tracked moved 0.16.
SWIPE_WINDOW_S = 0.50       # a swipe is a horizontal move inside this window …
SWIPE_DIST = 0.12           # … of at least this fraction of the frame width …
SWIPE_STRAIGHT = 0.6        # … with |dy| at most this × |dx|
SWIPE_COOLDOWN_S = 0.50
TRACK_GAP_S = 0.25          # hand missing longer than this → its next position starts a new track
EXIT_EDGE = 0.10            # a hand last seen this close to the left/right edge …
EXIT_DIST = 0.06            # … after moving this far toward it, then gone = a swipe out of the picture
RETURN_IGNORE_S = 2.00      # bringing the hand back is not a swipe the other way (1.2 s let returns through, live 8 Dec)
POST_SWIPE_STATIC_S = 0.80  # after a swipe, the resting hand doesn't fire a static gesture
SWIPE_LEFT_IS_NEXT = True   # like turning a page / a touchscreen: hand moves ← = next slide


@dataclass
class GestureEvent:
    action: str             # stop / yes / no / wake / arm / disarm / next / previous
    gesture: str            # MediaPipe label, or swipe_left / swipe_right
    confidence: float
    t: float                # seconds (the frame time that fired it)
    held_ms: int = 0        # how long it was held (0 for swipes)
    armed: bool = False     # swipe mode state AFTER this event

    def to_dict(self) -> dict:
        return {"action": self.action, "gesture": self.gesture, "label": LABELS.get(self.gesture, self.gesture),
                "confidence": round(float(self.confidence), 3), "t": round(self.t, 3),
                "held_ms": self.held_ms, "armed": self.armed}


@dataclass
class _Hold:
    label: str
    start: float
    last_seen: float
    anchor: tuple
    best: float
    fired: bool = False


@dataclass
class GestureStateMachine:
    swipe_left_is_next: bool = SWIPE_LEFT_IS_NEXT
    armed: bool = False
    armed_until: float = 0.0
    hold: Optional[_Hold] = None
    last_fire: float = -1e9
    last_swipe: float = -1e9
    last_swipe_dir: int = 0
    last_hand: float = -1e9
    last_action: dict = field(default_factory=dict)
    last_t: float = -1e9
    trail: deque = field(default_factory=lambda: deque(maxlen=40))
    # last frame, for the UI
    label: str = "None"
    score: float = 0.0

    # ── public ───────────────────────────────────────────────────────────────
    def reset(self):
        self.hold = None
        self.trail.clear()

    def update(self, t: float, label: Optional[str], score: float = 0.0,
               wrist: Optional[tuple] = None) -> Optional[GestureEvent]:
        """One camera frame. t in seconds (monotonic), label = MediaPipe category or None (no hand),
        wrist = (x, y) in 0..1 image coordinates (mirrored view). Returns an event when one fires."""
        if t < self.last_t:                         # clock went backwards (new camera session)
            self.reset()
        self.last_t = t
        self.label, self.score = (label or "None"), float(score or 0.0)

        if self.armed and t > self.armed_until:     # swipe mode times out by itself
            self.armed = False
            self.reset()
            return GestureEvent("disarm", "timeout", 1.0, t, armed=False)

        if wrist is None or label is None:
            ev = self._exit_swipe(t)
            if t - self.last_hand > HAND_LOST_S:
                self.reset()
            return ev
        self.last_hand = t

        ev = self._swipe(t, wrist, score)
        if ev:
            return ev
        return self._static(t, label, float(score or 0.0), wrist)

    def snapshot(self, t: float) -> dict:
        """What the UI shows: current label, hold progress 0..1, armed, cooling down."""
        prog, cand = 0.0, None
        h = self.hold
        if h and not h.fired and h.label in GESTURES:
            cand = h.label
            need = self._hold_time(h.label)
            prog = max(0.0, min(1.0, (t - h.start) / need)) if need else 0.0
        return {"label": self.label, "score": round(self.score, 3), "candidate": cand,
                "progress": round(prog, 2), "armed": self.armed,
                "armed_left": round(max(0.0, self.armed_until - t), 1) if self.armed else 0.0,
                "cooling": t - self.last_fire < COOLDOWN_S}

    # ── static gestures (hold) ───────────────────────────────────────────────
    @staticmethod
    def _enter(label: str) -> float:
        return ENTER_FOR.get(label, ENTER_SCORE)

    def _hold_time(self, label: str) -> float:
        base = GESTURES.get(label, ("", 0.5))[1]
        if self.armed and label not in ("Victory", "Closed_Fist"):
            return max(base, ARMED_HOLD_S)
        return base

    def _static(self, t, label, score, wrist) -> Optional[GestureEvent]:
        h = self.hold
        if h and h.label == label and score >= EXIT_SCORE:
            h.last_seen = t
            h.best = max(h.best, score)
        elif h and t - h.last_seen <= DROPOUT_S and not (label in GESTURES and score >= self._enter(label)
                                                        and label != h.label):
            return None                             # a short flicker: keep the hold, but don't fire on it
        elif label in GESTURES and score >= self._enter(label):
            h = self.hold = _Hold(label, t, t, tuple(wrist), score)
        else:
            self.hold = None
            return None

        if h.fired:
            return None                             # RELEASE: drop or change the gesture first
        if abs(wrist[0] - h.anchor[0]) > STILL_TOL or abs(wrist[1] - h.anchor[1]) > STILL_TOL:
            h.start, h.anchor = t, tuple(wrist)     # STILL: moving hand → start the hold again here
            return None
        if t - self.last_fire < COOLDOWN_S or t - self.last_swipe < POST_SWIPE_STATIC_S:
            h.start = t                             # COOLDOWN: the hold only counts once it's over
            return None
        if t - h.start < self._hold_time(h.label):
            return None

        action = GESTURES[h.label][0]
        if action == "disarm" and not self.armed:
            h.fired = True                          # a fist means nothing outside swipe mode
            return None
        if action == "arm" and self.armed:
            h.fired = True                          # ✌ while already armed: just extend swipe mode quietly
            self.armed_until = t + ARM_TIMEOUT_S    # (live 8 Dec it re-posted "Swipe mode on" after every swipe)
            return None
        if t - self.last_action.get(action, -1e9) < REPEAT_S and action != "arm":
            h.fired = True                          # REPEAT: the same command again so soon is a relaxing hand
            return None
        h.fired = True
        self.last_fire = t
        self.last_action[action] = t
        if action == "arm":
            self.armed = True
            self.armed_until = t + ARM_TIMEOUT_S
            self.trail.clear()
        elif action == "disarm":
            self.armed = False
        return GestureEvent(action, h.label, h.best, t, int((t - h.start) * 1000), self.armed)

    # ── swipes (only while armed) ────────────────────────────────────────────
    def _swipe(self, t, wrist, score) -> Optional[GestureEvent]:
        if self.trail and t - self.trail[-1][0] > TRACK_GAP_S:
            self.trail.clear()                      # the hand was lost and came back elsewhere: a jump, not a swipe
        self.trail.append((t, wrist[0], wrist[1]))
        while self.trail and t - self.trail[0][0] > SWIPE_WINDOW_S:
            self.trail.popleft()
        if not self.armed or len(self.trail) < 3:
            return None
        t0, x0, y0 = self.trail[0]
        dx, dy = wrist[0] - x0, wrist[1] - y0
        if abs(dx) < SWIPE_DIST or abs(dy) > SWIPE_STRAIGHT * abs(dx):
            return None
        return self._fire_swipe(t, -1 if dx < 0 else 1, score)

    def _exit_swipe(self, t) -> Optional[GestureEvent]:
        """The hand just left the picture at the left/right edge while moving toward it: that was a swipe."""
        if not self.armed or not self.trail:
            return None
        tl, xl, yl = self.trail[-1]
        if t - tl > 0.15:
            return None                             # only right after it vanished
        pts = [p for p in self.trail if tl - p[0] <= SWIPE_WINDOW_S]
        if len(pts) < 3:
            return None
        dx = xl - pts[0][1]
        if xl < EXIT_EDGE and dx <= -EXIT_DIST:
            return self._fire_swipe(t, -1, 0.6)
        if xl > 1 - EXIT_EDGE and dx >= EXIT_DIST:
            return self._fire_swipe(t, 1, 0.6)
        return None

    def _fire_swipe(self, t, direction: int, score) -> Optional[GestureEvent]:
        if t - self.last_swipe < SWIPE_COOLDOWN_S:
            return None
        if direction == -self.last_swipe_dir and t - self.last_swipe < RETURN_IGNORE_S:
            return None                             # the hand coming back
        self.last_swipe, self.last_swipe_dir = t, direction
        self.armed_until = t + ARM_TIMEOUT_S
        self.trail.clear()
        self.hold = None
        gesture = "swipe_left" if direction < 0 else "swipe_right"
        next_dir = -1 if self.swipe_left_is_next else 1
        action = "next" if direction == next_dir else "previous"
        return GestureEvent(action, gesture, max(0.5, float(score or 0.0)), t, 0, True)


def replay(frames, machine: GestureStateMachine = None) -> list:
    """Run recorded frames [(t, label, score, (x, y) or None), …] through a state machine; return the events."""
    m = machine or GestureStateMachine()
    out = []
    for f in frames:
        t, label, score, wrist = f[0], f[1], f[2], (f[3] if len(f) > 3 else None)
        ev = m.update(t, label, score, wrist)
        if ev:
            out.append(ev)
    return out
