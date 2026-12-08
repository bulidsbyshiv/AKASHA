"""
Webcam face recognition for the camera process (v2.6): OpenCV's YuNet finds faces, SFace turns each face into
128 numbers, face_logic decides who it is. Both models come from OpenCV's model zoo
(scripts/get_face_models.py) and run on the CPU (≈ 10–25 ms per check at 640×480).

The list of people lives in data/faces/faces.json and is written only by AKASHA's backend (admin only, see
core/faces.py). This module only reads it, and reloads it when it changes. No picture is ever saved.
Replaces face_auth.py (Haar cascade + LBPH, one "admin" only, lighting-sensitive, never enrolled).
"""

import json
import os

import numpy as np

from face_logic import as_matrix, normalise

HERE = os.path.dirname(os.path.abspath(__file__))
DET_MODEL = os.path.join(HERE, "face_detection_yunet_2023mar.onnx")
REC_MODEL = os.path.join(HERE, "face_recognition_sface_2021dec.onnx")
DATA_DIR = os.environ.get("AKASHA_DATA_DIR") or os.path.join(os.path.dirname(os.path.dirname(HERE)), "data")
FACES_FILE = os.path.join(DATA_DIR, "faces", "faces.json")


def models_ready() -> bool:
    return os.path.exists(DET_MODEL) and os.path.exists(REC_MODEL)


class FaceID:
    def __init__(self, min_score: float = 0.80):
        import cv2
        self.cv2 = cv2
        self.det = cv2.FaceDetectorYN.create(DET_MODEL, "", (320, 320), min_score, 0.3, 20)
        self.rec = cv2.FaceRecognizerSF.create(REC_MODEL, "")
        self.size = (0, 0)

    def faces(self, frame) -> list:
        """Faces in a BGR frame, biggest first: [(row, (x, y, w, h), score)]. row is YuNet's 15 numbers."""
        h, w = frame.shape[:2]
        if (w, h) != self.size:
            self.det.setInputSize((w, h))
            self.size = (w, h)
        _, dets = self.det.detect(frame)
        if dets is None:
            return []
        out = [(d, tuple(int(v) for v in d[:4]), float(d[14])) for d in dets]
        return sorted(out, key=lambda f: f[1][2] * f[1][3], reverse=True)

    def embed(self, frame, row) -> np.ndarray:
        """128 numbers for one face (aligned by its eyes, nose and mouth first)."""
        aligned = self.rec.alignCrop(frame, row)
        return normalise(self.rec.feature(aligned))


class PeopleFile:
    """data/faces/faces.json as the camera process needs it, reloaded when the backend changes it."""

    def __init__(self, path: str = FACES_FILE):
        self.path = path
        self.mtime = None
        self.people = []          # [{"id", "name", "role", "emb"}]

    def refresh(self) -> bool:
        try:
            m = os.path.getmtime(self.path)
        except OSError:
            changed = bool(self.people)
            self.people, self.mtime = [], None
            return changed
        if m == self.mtime:
            return False
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                data = json.load(f)
            self.people = [{"id": p["id"], "name": p.get("nickname") or p.get("name", "?"),
                            "role": p.get("role", "team"), "emb": as_matrix(p.get("embeddings") or [])}
                           for p in data.get("people", []) if p.get("embeddings")]
            self.mtime = m
            return True
        except Exception as e:
            print(f"[gesture] couldn't read {self.path}: {e}", flush=True)
            return False

    def name_of(self, pid: str) -> str:
        return next((p["name"] for p in self.people if p["id"] == pid), "")

    def role_of(self, pid: str) -> str:
        return next((p["role"] for p in self.people if p["id"] == pid), "")
