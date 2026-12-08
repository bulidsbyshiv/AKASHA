"""
The faces AKASHA knows (v2.6), in data/faces/faces.json (config.FACES_FILE).

  * Each person is stored as up to 30 lists of 128 numbers (SFace features), never as a photo, so the file can't
    be turned back into a picture of anyone. It stays on this PC (git-ignored).
  * Only the admin can add or remove people (api/main.py checks; every change is in the audit log).
  * Seeing a face changes how AKASHA says hello. The owner's face ("This is me") also switches admin mode on
    (config.FACE_UNLOCKS_ADMIN, the user's choice on 8 Dec) — an ordinary webcam can be fooled by a photo, so only
    the owner's face, a stricter match, auto-lock when they leave, and only the camera process (camera_key) may
    report faces.

The camera process (gesture/face_id.py) only reads this file.
"""

import json
import math
import os
import re
import sys
import threading
import time
import uuid

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config

DIM = 128
MIN_SAMPLES, MAX_SAMPLES = 3, 30
_lock = threading.Lock()


def key_file(path: str) -> str:
    """Read a random secret from `path`, creating it once (O_EXCL, so two processes can't write different keys)."""
    import secrets
    try:
        with open(path, "r", encoding="utf-8") as f:
            key = f.read().strip()
        if len(key) >= 32:
            return key
    except OSError:
        pass
    os.makedirs(os.path.dirname(path), exist_ok=True)
    key = secrets.token_hex(32)
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(key)
        return key
    except FileExistsError:
        with open(path, "r", encoding="utf-8") as f:
            return f.read().strip()


def camera_key() -> str:
    """Shared with the camera process (data/camera.key). A face can switch admin mode on, so /face/event only
    believes callers that know this key: a web page (the API allows any origin) can't read a file on this PC."""
    return key_file(os.path.join(config.DATA_DIR, "camera.key"))


def clean_name(text: str, limit: int = 30) -> str:
    """Same rules as the nickname: no brackets, quotes or control characters (they end up in prompts and HTML)."""
    return re.sub(r"\s+", " ", re.sub(r'[\x00-\x1f<>{}\[\]"`\\]', "", str(text or ""))).strip()[:limit]


def _load() -> dict:
    try:
        with open(config.FACES_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict) and isinstance(data.get("people"), list):
            return data
    except (OSError, ValueError):
        pass
    return {"version": 1, "people": []}


def _save(data: dict):
    os.makedirs(os.path.dirname(config.FACES_FILE), exist_ok=True)
    tmp = config.FACES_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f)
    os.replace(tmp, config.FACES_FILE)            # the camera process never sees a half-written file


def _public(p: dict) -> dict:
    return {"id": p["id"], "name": p["name"], "nickname": p.get("nickname", ""), "role": p.get("role", "team"),
            "user_id": p.get("user_id", ""), "added": p.get("added", ""), "samples": len(p.get("embeddings", []))}


def list_people() -> list:
    """Everyone AKASHA knows, without their face numbers (for the UI)."""
    with _lock:
        return [_public(p) for p in _load()["people"]]


def get(pid: str) -> dict:
    with _lock:
        p = next((p for p in _load()["people"] if p["id"] == pid), None)
        return _public(p) if p else {}


def _valid_embeddings(embeddings) -> list:
    if not isinstance(embeddings, list) or not (MIN_SAMPLES <= len(embeddings) <= MAX_SAMPLES):
        raise ValueError(f"need {MIN_SAMPLES}–{MAX_SAMPLES} face pictures")
    out = []
    for e in embeddings:
        if not isinstance(e, list) or len(e) != DIM:
            raise ValueError("each face picture must be 128 numbers")
        v = [float(x) for x in e]
        if not all(math.isfinite(x) for x in v):
            raise ValueError("face numbers must be finite")
        n = math.sqrt(sum(x * x for x in v))
        if n < 1e-6:
            raise ValueError("empty face picture")
        out.append([round(x / n, 6) for x in v])
    return out


def add_person(name: str, embeddings: list, nickname: str = "", owner: bool = False, user_id: str = "") -> dict:
    """Adds someone, or replaces the pictures of someone with the same name (adding a face again = re-taking it).
    Refuses a face that clearly belongs to another person already in the list."""
    name, nickname = clean_name(name), clean_name(nickname)
    if not name:
        raise ValueError("a name is needed")
    emb = _valid_embeddings(embeddings)
    with _lock:
        data = _load()
        same = [p for p in data["people"] if p["name"].lower() == name.lower()]
        others = [p for p in data["people"] if p not in same]
        try:
            sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "gesture"))
            from face_logic import as_matrix, too_similar
            who, score = too_similar(emb, [{"id": p["id"], "emb": as_matrix(p["embeddings"])} for p in others])
        except Exception:
            who, score = None, 0.0
        if who:
            other = next(p for p in others if p["id"] == who)
            raise ValueError(f"that face looks like {other['name']}, who is already saved "
                             f"(similarity {score:.2f}). Remove {other['name']} first if this is a mistake")
        if owner:                                  # one owner face per user: the old one is replaced
            for p in others:
                if p.get("role") == "owner" and p.get("user_id") == user_id:
                    p["role"] = "team"
        person = {"id": same[0]["id"] if same else uuid.uuid4().hex[:10], "name": name, "nickname": nickname,
                  "role": "owner" if owner else "team", "user_id": user_id if owner else "",
                  "added": time.strftime("%Y-%m-%d %H:%M"), "embeddings": emb}
        data["people"] = others + [person]
        _save(data)
        return _public(person)


def remove_person(pid: str) -> dict:
    with _lock:
        data = _load()
        gone = next((p for p in data["people"] if p["id"] == pid), None)
        if gone:
            data["people"] = [p for p in data["people"] if p["id"] != pid]
            _save(data)
        return _public(gone) if gone else {}
