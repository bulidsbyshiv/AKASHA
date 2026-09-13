"""
AKASHA Gesture Server  — MediaPipe Tasks API (v1.0+)
=====================================================
Uses mp.tasks.vision.GestureRecognizer (LIVE_STREAM mode) instead of the
old mp.solutions.hands which was removed in mediapipe 1.0.

Broadcasts gesture events to the Electron UI over WebSocket on ws://localhost:8765.
Prints [READY] once the server is bound so Electron knows it is safe to connect.

Fixes:
  - Proper cv2.destroyAllWindows() + cap.release() on stop
  - Live camera preview window with hand landmark overlay
  - Lowered SWIPE_THRESH for easier swipe detection
  - Reduced HOLD_FRAMES so gestures register faster
  - Show/hide preview window via WS message {"type":"show_preview","value":true/false}
"""

import sys, asyncio, json, collections, threading, os, signal, argparse

# Windows asyncio fix — websockets needs SelectorEventLoop
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

# ── Dependency check ──────────────────────────────────────────────────────────
def check_deps():
    missing = []
    for name, mod in [("mediapipe", "mediapipe"), ("opencv-python", "cv2"), ("websockets", "websockets")]:
        try:
            __import__(mod)
        except ImportError:
            missing.append(name)
    if missing:
        print(f"[gesture] MISSING PACKAGES: {', '.join(missing)}", flush=True)
        print(f"[gesture] Run: .venv\\Scripts\\pip install {' '.join(missing)}", flush=True)
        sys.exit(1)

check_deps()

import cv2
import mediapipe.tasks as mp_tasks
import websockets

# Face authentication module (zero extra dependencies)
try:
    from face_auth import recognize as face_recognize, draw_face_status, is_enrolled
    FACE_AUTH_AVAILABLE = True
except ImportError as e:
    print(f"[gesture] face_auth not available: {e}", flush=True)
    FACE_AUTH_AVAILABLE = False

BaseOptions          = mp_tasks.BaseOptions
GestureRecognizer    = mp_tasks.vision.GestureRecognizer
GestureRecognizerOpt = mp_tasks.vision.GestureRecognizerOptions
RunningMode          = mp_tasks.vision.RunningMode
mp_Image             = __import__("mediapipe").Image
mp_ImageFormat       = __import__("mediapipe").ImageFormat

# Selected camera index — set from --camera CLI arg before server starts
SELECTED_CAMERA_IDX: int = -1   # -1 = auto-probe

# ── Model path ────────────────────────────────────────────────────────────────
MODEL_PATH = os.path.join(os.path.dirname(__file__), "gesture_recognizer.task")

# ── Name mapping: MediaPipe → AKASHA gesture names ───────────────────────────
MP_TO_AKASHA = {
    "Open_Palm":   "Open Palm",
    "Closed_Fist": "Fist",
    "Pointing_Up": "Point Up",
    "Victory":     "Two Finger Scroll",
    "Thumb_Up":    "Pinch Out",
    "Thumb_Down":  "Pinch In",
    "ILoveYou":    "Open Palm",
    "None":        None,
}

# Gesture detection tuning — lower thresholds for easier recognition
SWIPE_FRAMES = 8          # frames to consider for swipe (was 10)
SWIPE_THRESH = 0.12       # normalized x delta to count as swipe (was 0.18)
HOLD_FRAMES  = 5          # frames to hold before firing (was 8) — ~165ms @30fps

# Preview window
PREVIEW_WIN  = "AKASHA — Camera Preview"
_show_preview = True      # default: show preview window

# ── WebSocket hub ─────────────────────────────────────────────────────────────
CLIENTS: set   = set()
_cam_active    = False
_broadcast_loop = None

def _sync_broadcast(msg: dict):
    """Thread-safe broadcast — called from MediaPipe callback thread."""
    if _broadcast_loop and CLIENTS:
        asyncio.run_coroutine_threadsafe(_async_broadcast(msg), _broadcast_loop)

async def _async_broadcast(msg: dict):
    if not CLIENTS:
        return
    data = json.dumps(msg)
    await asyncio.gather(*[c.send(data) for c in list(CLIENTS)], return_exceptions=True)

async def ws_handler(websocket):
    CLIENTS.add(websocket)
    print(f"[gesture] client connected (total: {len(CLIENTS)})", flush=True)
    try:
        await websocket.send(json.dumps({"type": "camera_status", "active": _cam_active}))
    except Exception:
        pass
    try:
        async for raw in websocket:
            # Handle control messages from UI
            try:
                msg = json.loads(raw)
                if msg.get("type") == "show_preview":
                    global _show_preview
                    _show_preview = bool(msg.get("value", True))
                    if not _show_preview:
                        try:
                            cv2.destroyWindow(PREVIEW_WIN)
                        except Exception:
                            pass
            except Exception:
                pass
    except Exception:
        pass
    finally:
        CLIENTS.discard(websocket)
        print(f"[gesture] client disconnected (total: {len(CLIENTS)})", flush=True)

# ── Landmark drawing helpers ───────────────────────────────────────────────────
HAND_CONNECTIONS = [
    (0,1),(1,2),(2,3),(3,4),          # thumb
    (0,5),(5,6),(6,7),(7,8),          # index
    (0,9),(9,10),(10,11),(11,12),     # middle
    (0,13),(13,14),(14,15),(15,16),   # ring
    (0,17),(17,18),(18,19),(19,20),   # pinky
    (5,9),(9,13),(13,17),             # palm
]

def _draw_landmarks(frame, hand_landmarks):
    """Draw hand skeleton on frame."""
    h, w = frame.shape[:2]
    pts = [(int(lm.x * w), int(lm.y * h)) for lm in hand_landmarks]

    # Draw connections
    for a, b in HAND_CONNECTIONS:
        if a < len(pts) and b < len(pts):
            cv2.line(frame, pts[a], pts[b], (40, 120, 255), 1, cv2.LINE_AA)

    # Draw joints
    for i, (x, y) in enumerate(pts):
        r = 4 if i == 0 else 3
        color = (255, 160, 40) if i in (4, 8, 12, 16, 20) else (255, 200, 100)
        cv2.circle(frame, (x, y), r, color, -1, cv2.LINE_AA)
        cv2.circle(frame, (x, y), r + 1, (0, 0, 0), 1, cv2.LINE_AA)

def _draw_overlay(frame, gesture_name: str | None, confidence: float, is_idle: bool):
    """Render HUD overlay on the preview frame."""
    h, w = frame.shape[:2]

    # Dark top bar
    overlay = frame.copy()
    cv2.rectangle(overlay, (0, 0), (w, 38), (8, 8, 16), -1)
    cv2.addWeighted(overlay, 0.75, frame, 0.25, 0, frame)

    # Title
    cv2.putText(frame, "AKASHA  Vision", (10, 24),
                cv2.FONT_HERSHEY_SIMPLEX, 0.55, (224, 90, 0), 1, cv2.LINE_AA)

    # Gesture label
    if gesture_name and not is_idle:
        pct = int(confidence * 100)
        label = f"{gesture_name}  {pct}%"
        cv2.putText(frame, label, (10, h - 14),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 140, 40), 1, cv2.LINE_AA)
        # Confidence bar
        bar_w = int((w - 20) * confidence)
        cv2.rectangle(frame, (10, h - 8), (w - 10, h - 4), (40, 40, 60), -1)
        cv2.rectangle(frame, (10, h - 8), (10 + bar_w, h - 4), (224, 90, 0), -1)
    else:
        cv2.putText(frame, "Show your hand...", (10, h - 14),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.45, (80, 80, 100), 1, cv2.LINE_AA)

    # REC dot
    cv2.circle(frame, (w - 18, 19), 6, (0, 60, 220), -1, cv2.LINE_AA)
    cv2.putText(frame, "LIVE", (w - 48, 24),
                cv2.FONT_HERSHEY_SIMPLEX, 0.38, (100, 140, 255), 1, cv2.LINE_AA)

# ── Gesture callback (called from MediaPipe internal thread) ──────────────────
_last_fired   = None
_wrist_hist   = collections.deque(maxlen=SWIPE_FRAMES)
_hold         = {}

# Shared latest frame for preview overlay
_latest_frame        = None
_latest_gesture_name = None
_latest_confidence   = 0.0
_is_idle             = True
_frame_lock          = threading.Lock()

def on_result(result, output_image, timestamp_ms):
    global _last_fired, _latest_gesture_name, _latest_confidence, _is_idle

    if not result.gestures:
        _wrist_hist.clear()
        _hold.clear()
        if _last_fired:
            _last_fired = None
            _sync_broadcast({"type": "idle"})
        _is_idle = True
        return

    # Primary gesture
    top_gesture = result.gestures[0][0]
    mp_name     = top_gesture.category_name
    confidence  = top_gesture.score
    gesture     = MP_TO_AKASHA.get(mp_name)

    # Wrist position for swipe detection
    if result.hand_landmarks:
        wrist_x = result.hand_landmarks[0][0].x
        _wrist_hist.append(wrist_x)

        if len(_wrist_hist) >= SWIPE_FRAMES:
            dx = _wrist_hist[-1] - _wrist_hist[0]
            if abs(dx) > SWIPE_THRESH:
                gesture    = "Swipe Left" if dx < 0 else "Swipe Right"
                confidence = 0.87

    # Update preview overlay info
    _latest_gesture_name = gesture if gesture else mp_name
    _latest_confidence   = confidence

    if gesture is None:
        _hold.clear()
        if _last_fired:
            _last_fired = None
            _sync_broadcast({"type": "idle"})
        _is_idle = True
        return

    _is_idle = False

    # Hold to confirm
    _hold[gesture] = _hold.get(gesture, 0) + 1
    for g in list(_hold):
        if g != gesture:
            _hold[g] = 0

    if _hold[gesture] >= HOLD_FRAMES and gesture != _last_fired:
        _last_fired = gesture
        _sync_broadcast({"type": "gesture", "name": gesture, "confidence": round(float(confidence), 3)})

        try:
            import pyautogui
            if gesture == "Swipe Left":
                pyautogui.hotkey('ctrl', 'shift', 'tab')
            elif gesture == "Swipe Right":
                pyautogui.hotkey('ctrl', 'tab')
            elif gesture == "Point Up":
                pyautogui.scroll(500)
            elif gesture == "Two Finger Scroll":
                pyautogui.scroll(-500)
            elif gesture == "Pinch In":
                pyautogui.hotkey('win', 'down')
            elif gesture == "Pinch Out":
                pyautogui.hotkey('win', 'up')
        except ImportError:
            pass

# ── Camera loop ───────────────────────────────────────────────────────────────
def camera_loop(stop: threading.Event):
    global _cam_active, _latest_frame, _show_preview

    if not os.path.exists(MODEL_PATH):
        msg = f"Model file not found: {MODEL_PATH}"
        print(f"[gesture] ERROR: {msg}", flush=True)
        _sync_broadcast({"type": "error", "message": msg})
        return

    # Notify UI about face enrollment status
    if FACE_AUTH_AVAILABLE:
        enrolled = is_enrolled()
        _sync_broadcast({"type": "face_enrollment_status", "enrolled": enrolled})
        if not enrolled:
            print("[gesture] No admin face enrolled — run scripts/enroll_admin.py", flush=True)
    else:
        enrolled = False

    # Determine which camera index to open
    # --camera N passed by Electron when user picks a device in the UI
    selected_idx = SELECTED_CAMERA_IDX   # set from argv at startup

    # Open webcam
    cap = None
    if selected_idx >= 0:
        # User explicitly chose a camera — try that index first (both backends)
        probe_list = [selected_idx]
    else:
        # Auto-probe: try indices 0-3
        probe_list = list(range(4))

    for idx in probe_list:
        for backend in [cv2.CAP_DSHOW, cv2.CAP_ANY]:
            c = cv2.VideoCapture(idx, backend)
            if c.isOpened():
                ok, _ = c.read()
                if ok:
                    cap = c
                    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
                    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
                    cap.set(cv2.CAP_PROP_FPS, 30)
                    print(f"[gesture] webcam opened (index={idx}, backend={backend})", flush=True)
                    break
            c.release()
        if cap is not None:
            break

    if cap is None:
        # If explicitly selected camera failed, fall back to auto-probe
        if selected_idx >= 0:
            print(f"[gesture] WARNING: camera {selected_idx} failed, trying auto-probe", flush=True)
            for idx in range(4):
                if idx == selected_idx:
                    continue
                for backend in [cv2.CAP_DSHOW, cv2.CAP_ANY]:
                    c = cv2.VideoCapture(idx, backend)
                    if c.isOpened():
                        ok, _ = c.read()
                        if ok:
                            cap = c
                            cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
                            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
                            cap.set(cv2.CAP_PROP_FPS, 30)
                            print(f"[gesture] fallback webcam opened (index={idx})", flush=True)
                            break
                    c.release()
                if cap is not None:
                    break

    # Final guard — all attempts failed
    if cap is None:
        print("[gesture] ERROR: cannot open any webcam", flush=True)
        _sync_broadcast({"type": "error", "message": "Cannot open webcam. Check camera permissions or select a different device."})
        return

    _cam_active = True
    _sync_broadcast({"type": "camera_status", "active": True})

    options = GestureRecognizerOpt(
        base_options=BaseOptions(model_asset_path=MODEL_PATH),
        running_mode=RunningMode.LIVE_STREAM,
        result_callback=on_result,
        num_hands=1,
        min_hand_detection_confidence=0.5,   # lowered from 0.6
        min_hand_presence_confidence=0.5,    # lowered from 0.6
        min_tracking_confidence=0.4,         # lowered from 0.5
    )

    ts = 0
    _face_tick = 0           # run face recognition every N frames
    _face_result = None      # last face recognition result
    _last_face_broadcast = None   # last broadcasted admin state (avoid spamming)
    try:
        with GestureRecognizer.create_from_options(options) as recognizer:
            while not stop.is_set():
                ok, frame = cap.read()
                if not ok:
                    continue

                frame = cv2.flip(frame, 1)  # mirror so it feels natural

                display = frame.copy()

                # ── Face recognition (every 5th frame to keep CPU load low) ──
                _face_tick += 1
                if FACE_AUTH_AVAILABLE and enrolled and _face_tick % 5 == 0:
                    _face_result = face_recognize(frame)
                    is_admin = _face_result.get("is_admin", False)
                    conf     = _face_result.get("confidence", 0.0)
                    # Only broadcast when state changes (don't flood WS)
                    if _last_face_broadcast != is_admin:
                        _last_face_broadcast = is_admin
                        _sync_broadcast({
                            "type":       "face_status",
                            "face_found": _face_result.get("face_found", False),
                            "is_admin":   is_admin,
                            "confidence": round(conf, 3),
                        })

                # ── Draw face overlay on display frame ────────────────────────
                if FACE_AUTH_AVAILABLE and enrolled and _face_result:
                    draw_face_status(display, _face_result)

                # ── Run gesture recognition ───────────────────────────────────
                rgb    = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                mp_img = mp_Image(image_format=mp_ImageFormat.SRGB, data=rgb)
                ts    += 33
                recognizer.recognize_async(mp_img, ts)

                # Draw HUD overlay on display frame
                _draw_overlay(display, _latest_gesture_name, _latest_confidence, _is_idle)

                # Store latest frame for preview
                with _frame_lock:
                    _latest_frame = display

                # Show preview window if enabled
                if _show_preview:
                    try:
                        cv2.namedWindow(PREVIEW_WIN, cv2.WINDOW_NORMAL)
                        cv2.resizeWindow(PREVIEW_WIN, 480, 360)
                        cv2.imshow(PREVIEW_WIN, display)
                        key = cv2.waitKey(1) & 0xFF
                        if key == 27:  # ESC to hide preview
                            _show_preview = False
                            cv2.destroyWindow(PREVIEW_WIN)
                    except Exception as e:
                        print(f"[gesture] preview error: {e}", flush=True)
                else:
                    # Make sure window is gone
                    try:
                        cv2.destroyWindow(PREVIEW_WIN)
                    except Exception:
                        pass
                    cv2.waitKey(1)  # Still needed to keep OpenCV happy

    except Exception as e:
        print(f"[gesture] camera loop error: {e}", flush=True)
    finally:
        # ── GUARANTEED CLEANUP ─────────────────────────────────────────
        _cam_active = False
        try:
            cap.release()
            print("[gesture] camera released", flush=True)
        except Exception as e:
            print(f"[gesture] cap.release() error: {e}", flush=True)
        try:
            cv2.destroyAllWindows()
            # Pump event loop a few times to ensure windows close
            for _ in range(5):
                cv2.waitKey(1)
            print("[gesture] cv2 windows destroyed", flush=True)
        except Exception as e:
            print(f"[gesture] destroyAllWindows error: {e}", flush=True)
        _sync_broadcast({"type": "camera_status", "active": False})
        print("[gesture] camera released", flush=True)

# ── Main ──────────────────────────────────────────────────────────────────────
async def main():
    global _broadcast_loop
    _broadcast_loop = asyncio.get_running_loop()

    stop = threading.Event()

    # Handle SIGTERM gracefully (sent by Electron's taskkill)
    def handle_signal(signum, frame):
        print(f"[gesture] signal {signum} received — shutting down", flush=True)
        stop.set()

    signal.signal(signal.SIGTERM, handle_signal)
    if hasattr(signal, 'SIGBREAK'):   # Windows-specific
        signal.signal(signal.SIGBREAK, handle_signal)

    server = await websockets.serve(ws_handler, "localhost", 8765)
    print("[gesture] [READY] ws://localhost:8765", flush=True)

    cam_thread = threading.Thread(target=camera_loop, args=(stop,), daemon=True)
    cam_thread.start()

    try:
        await asyncio.Future()
    except (KeyboardInterrupt, asyncio.CancelledError):
        pass
    finally:
        stop.set()
        server.close()
        await server.wait_closed()
        # Wait briefly for camera_loop to finish cleanup
        cam_thread.join(timeout=3.0)
        print("[gesture] shutdown complete", flush=True)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="AKASHA Gesture Server")
    parser.add_argument("--camera", type=int, default=-1,
                        help="Camera device index to use (default: auto-probe)")
    args = parser.parse_args()
    SELECTED_CAMERA_IDX = args.camera
    if SELECTED_CAMERA_IDX >= 0:
        print(f"[gesture] camera index locked to {SELECTED_CAMERA_IDX}", flush=True)
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        sys.exit(0)
