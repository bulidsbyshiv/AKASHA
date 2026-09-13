"""
AKASHA Face Auth — Admin Recognition
======================================
Uses OpenCV Haar cascade + LBPH face recognizer to:
  1. Enroll the admin (capture 60 face samples from live camera)
  2. Recognize admin in real-time during gesture camera sessions

All data stored in:
  akasha_core/gesture/face_data/
    admin_model.yml   -- trained LBPH model
    meta.json         -- enrollment metadata (date, sample count)

No external dependencies beyond what's already installed (opencv-python).
"""

import cv2
import os
import json
import numpy as np
from datetime import datetime

# ── Paths ─────────────────────────────────────────────────────────────────────
_HERE      = os.path.dirname(os.path.abspath(__file__))
_DATA_DIR  = os.path.join(_HERE, "face_data")
_MODEL_PATH = os.path.join(_DATA_DIR, "admin_model.yml")
_META_PATH  = os.path.join(_DATA_DIR, "meta.json")

# ── Constants ─────────────────────────────────────────────────────────────────
ADMIN_LABEL     = 1           # LBPH label for admin
UNKNOWN_LABEL   = 0
FACE_SIZE       = (100, 100)  # normalize all faces to this size
CONFIDENCE_GATE = 80          # LBPH confidence < this = ADMIN (lower = more similar)
ENROLL_SAMPLES  = 60          # number of face samples to capture during enrollment

os.makedirs(_DATA_DIR, exist_ok=True)

# ── Cascade ───────────────────────────────────────────────────────────────────
_cascade_path = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
_eye_cascade_path = cv2.data.haarcascades + "haarcascade_eye.xml"

def _get_cascade():
    cascade = cv2.CascadeClassifier(_cascade_path)
    if cascade.empty():
        raise RuntimeError(f"Cannot load face cascade from {_cascade_path}")
    return cascade

def _get_eye_cascade():
    eye = cv2.CascadeClassifier(_eye_cascade_path)
    return eye

# ── Public API ────────────────────────────────────────────────────────────────

def is_enrolled() -> bool:
    """Returns True if an admin face model has been saved."""
    return os.path.exists(_MODEL_PATH) and os.path.exists(_META_PATH)


def get_meta() -> dict:
    """Returns enrollment metadata, or empty dict if not enrolled."""
    if not os.path.exists(_META_PATH):
        return {}
    with open(_META_PATH) as f:
        return json.load(f)


def detect_faces(gray_frame: np.ndarray):
    """
    Detect faces in a grayscale frame.
    Returns list of (x, y, w, h) rectangles.
    """
    cascade = _get_cascade()
    faces = cascade.detectMultiScale(
        gray_frame,
        scaleFactor=1.1,
        minNeighbors=5,
        minSize=(60, 60),
        flags=cv2.CASCADE_SCALE_IMAGE,
    )
    if len(faces) == 0:
        return []
    return list(faces)


def _preprocess_face(gray_frame: np.ndarray, x, y, w, h) -> np.ndarray:
    """Crop, resize, equalize histogram for a detected face ROI."""
    roi = gray_frame[y:y+h, x:x+w]
    roi = cv2.resize(roi, FACE_SIZE)
    roi = cv2.equalizeHist(roi)
    return roi


def enroll_admin(frames_gray: list[np.ndarray]) -> dict:
    """
    Train the LBPH recognizer on the provided grayscale face-crop frames.
    frames_gray: list of preprocessed face images (100×100 equalized gray)
    Returns: {"ok": bool, "samples": int, "message": str}
    """
    if len(frames_gray) < 10:
        return {"ok": False, "samples": 0, "message": "Need at least 10 face samples"}

    labels = [ADMIN_LABEL] * len(frames_gray)
    recognizer = cv2.face.LBPHFaceRecognizer_create(
        radius=1, neighbors=8, grid_x=8, grid_y=8, threshold=CONFIDENCE_GATE * 1.5
    )
    recognizer.train(frames_gray, np.array(labels))
    recognizer.save(_MODEL_PATH)

    meta = {
        "enrolled_at": datetime.now().isoformat(),
        "sample_count": len(frames_gray),
        "confidence_gate": CONFIDENCE_GATE,
    }
    with open(_META_PATH, "w") as f:
        json.dump(meta, f, indent=2)

    return {"ok": True, "samples": len(frames_gray), "message": "Admin enrolled successfully"}


def recognize(frame_bgr: np.ndarray) -> dict:
    """
    Attempt to recognize the admin in a BGR camera frame.
    Returns:
        {
          "face_found": bool,
          "is_admin": bool,
          "confidence": float,   # 0.0–1.0 (higher = more confident admin)
          "face_rect": (x,y,w,h) | None,
        }
    """
    if not is_enrolled():
        return {"face_found": False, "is_admin": False, "confidence": 0.0, "face_rect": None}

    gray = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY)
    faces = detect_faces(gray)

    if not faces:
        return {"face_found": False, "is_admin": False, "confidence": 0.0, "face_rect": None}

    # Use the largest detected face
    x, y, w, h = max(faces, key=lambda r: r[2] * r[3])

    roi = _preprocess_face(gray, x, y, w, h)

    # Load recognizer and predict
    recognizer = cv2.face.LBPHFaceRecognizer_create()
    recognizer.read(_MODEL_PATH)

    label, dist = recognizer.predict(roi)
    # dist is LBPH confidence: lower = more similar
    # Convert to 0–1 confidence score (inverted and clamped)
    confidence = float(np.clip(1.0 - dist / CONFIDENCE_GATE, 0.0, 1.0))
    is_admin = (label == ADMIN_LABEL and dist < CONFIDENCE_GATE)

    return {
        "face_found": True,
        "is_admin": is_admin,
        "confidence": round(confidence, 3),
        "face_rect": (int(x), int(y), int(w), int(h)),
        "raw_dist": round(float(dist), 2),
    }


def draw_face_status(frame_bgr: np.ndarray, result: dict) -> np.ndarray:
    """Draw face recognition overlay on a BGR frame (in-place)."""
    if not result.get("face_found"):
        return frame_bgr

    x, y, w, h = result["face_rect"]
    is_admin   = result["is_admin"]
    conf       = result["confidence"]

    # Box color: green for admin, red for unknown
    color  = (40, 200, 80) if is_admin else (40, 40, 220)
    label  = f"ADMIN  {int(conf * 100)}%" if is_admin else "Unknown"
    thick  = 2 if is_admin else 1

    # Draw rectangle
    cv2.rectangle(frame_bgr, (x, y), (x + w, y + h), color, thick, cv2.LINE_AA)

    # Corner accents (nicer than plain rect)
    corner = 14
    for cx, cy, dx, dy in [
        (x, y, 1, 1), (x+w, y, -1, 1), (x, y+h, 1, -1), (x+w, y+h, -1, -1)
    ]:
        cv2.line(frame_bgr, (cx, cy), (cx + dx*corner, cy), color, 2, cv2.LINE_AA)
        cv2.line(frame_bgr, (cx, cy), (cx, cy + dy*corner), color, 2, cv2.LINE_AA)

    # Label badge above face box
    (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
    badge_y1 = max(0, y - th - 10)
    badge_y2 = y - 2
    badge_x2 = x + tw + 12
    cv2.rectangle(frame_bgr, (x, badge_y1), (badge_x2, badge_y2), color, -1)
    cv2.putText(frame_bgr, label, (x + 6, badge_y2 - 4),
                cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1, cv2.LINE_AA)

    return frame_bgr
