"""
Who is in front of the camera — the pure part (numpy only: no camera, no OpenCV), so it can be tested by replay.

The webcam's face model (SFace) turns each face into 128 numbers. Two pictures of the same person point in nearly
the same direction (cosine similarity ≈ 0.5–0.9); different people usually stay below ≈ 0.3 (OpenCV's suggested
cut-off is 0.363). A face counts as a known person only when
  * it is close enough to one of their stored pictures (MATCH),
  * it is clearly closer to them than to anybody else (MARGIN), and
  * it matched in CONFIRM_N checks without a long gap (one lucky frame never greets anyone).

Known faces get a hello. The owner's face also switches admin mode on in the backend (main.py, stricter match
FACE_ADMIN_MATCH, locks when the owner leaves); an ordinary webcam can be fooled by a photo, hence those limits.
"""

from typing import Optional

import numpy as np

DIM = 128
MATCH = 0.42          # cosine similarity needed (OpenCV suggests 0.363 for SFace; a bit stricter for a demo room)
MARGIN = 0.06         # ... and this much better than the second-best person
CONFIRM_N = 3         # matched this many checks (≈ 1 s at 3 checks/s) before someone counts as here
LOST_S = 3.0          # not seen this long → no longer here
AWAY_S = 30.0         # back after this long away → "arrived" again (the backend decides whether to greet)
UNKNOWN = "unknown"


def normalise(v) -> np.ndarray:
    a = np.asarray(v, dtype=np.float32).reshape(-1)
    n = float(np.linalg.norm(a))
    return a / n if n > 1e-9 else a


def as_matrix(embeddings) -> np.ndarray:
    """A person's stored pictures as an (n, 128) array of unit vectors."""
    m = np.asarray(embeddings, dtype=np.float32).reshape(-1, DIM)
    n = np.linalg.norm(m, axis=1, keepdims=True)
    return m / np.maximum(n, 1e-9)


def best_match(feature, people: list, match: float = MATCH, margin: float = MARGIN) -> tuple:
    """people = [{"id": ..., "emb": (n,128) unit vectors}, ...].
    Returns (person_id or None, best score, second-best score). Each person's score is their closest picture."""
    if not people:
        return None, 0.0, 0.0
    f = normalise(feature)
    scores = sorted(((float(np.max(p["emb"] @ f)), p["id"]) for p in people if len(p["emb"])), reverse=True)
    if not scores:
        return None, 0.0, 0.0
    best, pid = scores[0]
    second = scores[1][0] if len(scores) > 1 else 0.0
    if best >= match and best - second >= margin:
        return pid, best, second
    return None, best, second


def too_similar(new_embeddings, people: list, limit: float = 0.50) -> tuple:
    """Adding a face that already belongs to someone else (e.g. Aman's face saved as "Shivansh")?
    Returns (person_id, score) of the closest other person if they're above `limit`, else (None, score)."""
    new = as_matrix(new_embeddings)
    best, who = 0.0, None
    for p in people:
        if len(p["emb"]):
            s = float(np.median(np.max(new @ p["emb"].T, axis=1)))    # typical, not one lucky picture
            if s > best:
                best, who = s, p["id"]
    return (who, best) if best >= limit else (None, best)


class FaceTracker:
    """Turns per-check matches into "who is here" and says when someone has arrived or left.

    update(t, ids) gets the ids matched in one check (UNKNOWN for a face nobody knows; [] for no face) and returns
    events: {"type": "arrived", "id", "greet"} — greet is False when they were here less than AWAY_S ago —
    and {"type": "left", "id"}."""

    def __init__(self, confirm_n: int = CONFIRM_N, lost_s: float = LOST_S, away_s: float = AWAY_S):
        self.confirm_n, self.lost_s, self.away_s = confirm_n, lost_s, away_s
        self.hits: dict = {}
        self.seen_t: dict = {}
        self.present: set = set()
        self.left_t: dict = {}

    def update(self, t: float, ids: list) -> list:
        events = []
        for pid in dict.fromkeys(i for i in ids if i):
            if t - self.seen_t.get(pid, -1e9) > self.lost_s:
                self.hits[pid] = 0                        # a long gap starts the count again
            self.hits[pid] = self.hits.get(pid, 0) + 1
            self.seen_t[pid] = t
            if pid not in self.present and self.hits[pid] >= self.confirm_n:
                self.present.add(pid)
                events.append({"type": "arrived", "id": pid,
                               "greet": t - self.left_t.get(pid, -1e9) > self.away_s})
        for pid in sorted(self.present):
            if t - self.seen_t.get(pid, -1e9) > self.lost_s:
                self.present.discard(pid)
                self.left_t[pid] = self.seen_t[pid]
                self.hits[pid] = 0
                events.append({"type": "left", "id": pid})
        return events

    def leave_all(self) -> list:
        """The camera is switching off: everyone who was here has left."""
        events = [{"type": "left", "id": pid} for pid in sorted(self.present)]
        for pid in self.present:
            self.left_t[pid] = self.seen_t.get(pid, 0.0)
        self.present.clear()
        self.hits.clear()
        return events


def known_people(present: set) -> list:
    """The ids in `present` that are real people (not UNKNOWN)."""
    return [p for p in sorted(present) if p != UNKNOWN]


def pick_sample(score: float, box_w_frac: float, n_faces: int, feature, taken: list,
                min_score: float = 0.80, min_width: float = 0.11, max_same: float = 0.985) -> Optional[str]:
    # live 8 Dec (dim room, 640×480): YuNet scored the user's face 0.87–0.88 and it was 102–111 px wide, so the
    # first limits (0.90, 14 %) would have refused every picture
    """Adding a face: is this frame a good picture? Returns None if yes, else what to tell the person."""
    if n_faces == 0:
        return "Look at the camera"
    if n_faces > 1:
        return "Only one face in the picture, please"
    if box_w_frac < min_width:
        return "Come a little closer"
    if score < min_score:
        return "Face the camera and hold still"
    f = normalise(feature)
    if taken and max(float(np.dot(f, normalise(x))) for x in taken) > max_same:
        return "Turn your head a little"                # nearly the same picture again teaches nothing new
    return None
