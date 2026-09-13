"""
AKASHA — Admin Face Enrollment
================================
Run this ONCE to register the admin's face.

Usage:
  cd AKASHA-main
  .venv\Scripts\python scripts\enroll_admin.py

What it does:
  1. Opens your webcam
  2. Shows a live preview — look directly at the camera
  3. Captures 60 face samples automatically (with slight variation)
  4. Trains the LBPH recognizer and saves the model
  5. Verifies the model by running recognition on a test frame

After enrollment, the gesture camera will show your admin status live.
"""

import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import cv2
import time

# Import face_auth from akasha_core
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "akasha_core", "gesture"))
from face_auth import (
    detect_faces, enroll_admin, is_enrolled, get_meta,
    _preprocess_face, ENROLL_SAMPLES, FACE_SIZE
)

GREEN  = "\033[92m"
RED    = "\033[91m"
YELLOW = "\033[93m"
ORANGE = "\033[38;5;208m"
BOLD   = "\033[1m"
RESET  = "\033[0m"

WIN = "AKASHA — Admin Enrollment"

def main():
    print(f"\n{BOLD}{ORANGE}")
    print("  ╔══════════════════════════════════════════╗")
    print("  ║   AKASHA — Admin Face Enrollment         ║")
    print("  ╚══════════════════════════════════════════╝")
    print(f"{RESET}")

    if is_enrolled():
        meta = get_meta()
        print(f"{YELLOW}⚠ Admin already enrolled ({meta.get('sample_count', '?')} samples, {meta.get('enrolled_at', '?')[:10]}){RESET}")
        ans = input("  Re-enroll? This will overwrite the existing model. [y/N]: ").strip().lower()
        if ans != 'y':
            print("  Aborted.")
            return

    # Open camera
    print(f"\n  {BOLD}Opening webcam…{RESET}")
    cap = None
    for idx in range(3):
        for backend in [cv2.CAP_DSHOW, cv2.CAP_ANY]:
            c = cv2.VideoCapture(idx, backend)
            if c.isOpened():
                ok, _ = c.read()
                if ok:
                    cap = c
                    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
                    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
                    print(f"  {GREEN}✓ Webcam opened (index={idx}){RESET}")
                    break
            c.release()
        if cap:
            break

    if cap is None:
        print(f"  {RED}✗ Cannot open webcam. Plug in a camera and try again.{RESET}")
        sys.exit(1)

    face_samples = []
    collecting   = False
    countdown    = 3
    last_tick    = time.time()
    status_msg   = "Press SPACE to start collecting — look at the camera"

    print(f"\n  {BOLD}Controls:{RESET}")
    print("   SPACE  — start collecting face samples")
    print("   ESC / Q — abort enrollment\n")

    while True:
        ok, frame = cap.read()
        if not ok:
            continue

        frame = cv2.flip(frame, 1)  # mirror
        gray  = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        faces = detect_faces(gray)

        display = frame.copy()
        h, w = display.shape[:2]

        # ── Dark header bar ────────────────────────────────────────────
        overlay = display.copy()
        cv2.rectangle(overlay, (0, 0), (w, 44), (8, 8, 20), -1)
        cv2.addWeighted(overlay, 0.8, display, 0.2, 0, display)
        cv2.putText(display, "AKASHA  Admin Enrollment", (10, 28),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.65, (224, 90, 0), 1, cv2.LINE_AA)

        # ── Progress bar ───────────────────────────────────────────────
        n = len(face_samples)
        pct = n / ENROLL_SAMPLES
        bar_w = int((w - 20) * pct)
        cv2.rectangle(display, (10, h - 28), (w - 10, h - 18), (30, 30, 50), -1)
        if bar_w > 0:
            cv2.rectangle(display, (10, h - 28), (10 + bar_w, h - 18),
                          (40, 200, 80) if n < ENROLL_SAMPLES else (224, 90, 0), -1)
        cv2.putText(display, f"{n}/{ENROLL_SAMPLES} samples", (10, h - 6),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.45, (180, 180, 200), 1, cv2.LINE_AA)

        # ── Face box(es) ───────────────────────────────────────────────
        for (fx, fy, fw, fh) in faces:
            color = (40, 200, 80) if collecting else (200, 130, 40)
            cv2.rectangle(display, (fx, fy), (fx+fw, fy+fh), color, 2, cv2.LINE_AA)
            # Corner accents
            corner = 16
            for cx, cy, dx, dy in [
                (fx, fy, 1, 1), (fx+fw, fy, -1, 1),
                (fx, fy+fh, 1, -1), (fx+fw, fy+fh, -1, -1)
            ]:
                cv2.line(display, (cx, cy), (cx + dx*corner, cy), color, 2, cv2.LINE_AA)
                cv2.line(display, (cx, cy), (cx, cy + dy*corner), color, 2, cv2.LINE_AA)

        # ── Status text ───────────────────────────────────────────────
        face_found = len(faces) > 0

        if collecting and face_found:
            # Countdown
            now = time.time()
            if countdown > 0 and (now - last_tick) >= 1.0:
                countdown -= 1
                last_tick = now

            if countdown > 0:
                status_msg = f"Get ready… {countdown}"
                txt_color  = (80, 180, 255)
            else:
                status_msg = f"Hold still — collecting  ({n}/{ENROLL_SAMPLES})"
                txt_color  = (40, 220, 80)
                # Collect sample
                if faces and n < ENROLL_SAMPLES:
                    fx, fy, fw, fh = max(faces, key=lambda r: r[2]*r[3])
                    roi = _preprocess_face(gray, fx, fy, fw, fh)
                    face_samples.append(roi)
        elif collecting and not face_found:
            status_msg = "No face detected — position yourself in frame"
            txt_color  = (40, 80, 220)
        elif not face_found:
            status_msg = "No face detected — move closer to camera"
            txt_color  = (80, 80, 180)
        else:
            status_msg = "Face detected — press SPACE to start"
            txt_color  = (200, 200, 200)

        cv2.putText(display, status_msg, (10, 68),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.55, txt_color, 1, cv2.LINE_AA)

        # ── Done? ──────────────────────────────────────────────────────
        if n >= ENROLL_SAMPLES:
            cv2.putText(display, "DONE! Training model...", (10, 95),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (224, 90, 0), 1, cv2.LINE_AA)
            cv2.imshow(WIN, display)
            cv2.waitKey(500)
            break

        cv2.imshow(WIN, display)
        key = cv2.waitKey(1) & 0xFF

        if key == ord(' ') and not collecting and face_found:
            collecting = True
            countdown  = 3
            last_tick  = time.time()
            print("  Started collecting face samples…")

        elif key in (27, ord('q'), ord('Q')):
            print(f"\n  {YELLOW}Enrollment aborted.{RESET}")
            cap.release()
            cv2.destroyAllWindows()
            return

    cap.release()
    cv2.destroyAllWindows()

    if len(face_samples) < 10:
        print(f"\n  {RED}✗ Not enough samples collected ({len(face_samples)}). Try again.{RESET}")
        sys.exit(1)

    # ── Train & save model ────────────────────────────────────────────
    print(f"\n  {BOLD}Training LBPH model on {len(face_samples)} samples…{RESET}")
    result = enroll_admin(face_samples)

    if result["ok"]:
        print(f"  {GREEN}{BOLD}✓ {result['message']}{RESET}")
        print(f"  {GREEN}  Model saved to: akasha_core/gesture/face_data/{RESET}")
        print(f"\n  {BOLD}What's next?{RESET}")
        print("   • Open the AKASHA Gesture Panel")
        print("   • Start the camera — your face will be recognized as ADMIN")
        print("   • A green badge will appear in the UI and preview window")
    else:
        print(f"  {RED}✗ Enrollment failed: {result['message']}{RESET}")
        sys.exit(1)

if __name__ == "__main__":
    main()
