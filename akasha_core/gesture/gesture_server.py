"""
AKASHA Gesture Server v2.6 (8 Dec 2026): gestures + who is in front of the camera
================================================================================
camera → MediaPipe GestureRecognizer (LIVE_STREAM) → gesture_logic.GestureStateMachine (hold, hysteresis,
cooldown, arming) → POST http://127.0.0.1:8000/gesture → AKASHAPipeline.gesture() → tools + policy + audit log.

This process never presses keys or clicks by itself. Until v2.4 the camera callback called pyautogui
directly (Ctrl+Tab, scroll, Win+Up/Down), which skipped AKASHA's security policy and audit log, and fired
after 5 frames (~0.17 s), so waving at the camera switched tabs.

Gestures (see gesture_logic.GESTURES):
  ✋ Open palm (0.4 s)  stop speaking          👍 Thumbs up (0.5 s)   yes to the waiting question
  👎 Thumbs down        no / cancel            🤟 I-love-you (0.6 s)  listen (switches Akashvani on)
  ✌ Victory             swipe mode on (20 s)   ✊ Fist                 swipe mode off
  swipe ← / →           next / previous (only in swipe mode)

WebSocket ws://localhost:8765 (for the UI):
  → camera_status {active}, hand {pts, label, score, candidate, progress, armed, armed_left, cooling, fps},
    idle, gesture {name, action, label, confidence, armed}, gesture_result {action, ok, text, post_ms},
    error {message},
    faces {faces: [{box, id, name, role, score}], ms}, face_status {ready, people, message},
    face_enroll_progress {n, of, hint}, face_enroll_done {ok, text}
    binary: the camera picture as a small JPEG (~12 a second), only to a client that sent video {value: true}
  ← show_preview {value}, video {value}, face_id {value}, face_enroll {token, name, samples}, face_enroll_cancel
Only the AKASHA app's own pages (Origin file://) and local programs (no Origin) may connect: a web page in a
browser could otherwise open ws://localhost:8765 and watch the camera (9 Dec).

Faces (v2.6, face_id.py + face_logic.py): ~3 checks a second in their own thread. A known face that stays ~1 s is
POSTed to /face/event ("arrived" → AKASHA says hello by nickname), plus "left", a "here" heartbeat every 10 s and
"off", with how closely each face matched. The owner's face also switches admin mode on in the backend (stricter
match, locks when they leave); only this process knows data/camera.key, so nobody else can fake a face. Adding a face: the UI gets a one-time token from /faces/enroll/start (admin only) and sends it here;
this process takes the pictures and POSTs their 128-number features (never the pictures) to /faces/enroll.
Prints "[READY]" once the WebSocket is listening (Electron waits for it).

Flags: --camera N, --preview (OpenCV window), --no-face, --api URL, --no-post (UI only, nothing is sent to AKASHA),
       --record FILE (every frame as CSV for scripts/gesture_eval.py).
Every fired gesture is appended to data/gesture_log.csv with its recognition and round-trip latency.
"""

import sys, os, asyncio, json, threading, signal, argparse, time, csv, datetime, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

# Electron reads our output as UTF-8. Piped output on Windows defaults to cp1252, which turned "→" in error
# messages into a literal "→" in the chat (8 Dec).
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

# Windows asyncio fix — websockets needs SelectorEventLoop
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())


# Probing cameras 1-3 makes OpenCV log "[ERROR] obsensor … Camera index out of range"; must be set before cv2 loads.
os.environ.setdefault("OPENCV_LOG_LEVEL", "SILENT")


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
try:                                                   # 0 = silent; our own messages say what went wrong
    cv2.utils.logging.setLogLevel(cv2.utils.logging.LOG_LEVEL_SILENT)
except Exception:
    pass
import mediapipe as mp
import mediapipe.tasks as mp_tasks
import websockets

from gesture_logic import GestureStateMachine, LABELS

BaseOptions = mp_tasks.BaseOptions
GestureRecognizer = mp_tasks.vision.GestureRecognizer
GestureRecognizerOpt = mp_tasks.vision.GestureRecognizerOptions
RunningMode = mp_tasks.vision.RunningMode

MODEL_PATH = os.path.join(HERE, "gesture_recognizer.task")
DATA_DIR = os.environ.get("AKASHA_DATA_DIR") or os.path.join(os.path.dirname(os.path.dirname(HERE)), "data")
FIRE_LOG = os.path.join(DATA_DIR, "gesture_log.csv")

# Names the Gesture Control panel (gesture_panel.html) uses for its cards
PANEL_NAMES = {"Open_Palm": "Open Palm", "Closed_Fist": "Fist", "Thumb_Up": "Thumbs Up", "Thumb_Down": "Thumbs Down",
               "ILoveYou": "I Love You", "Victory": "Victory", "Pointing_Up": "Point Up",
               "swipe_left": "Swipe Left", "swipe_right": "Swipe Right", "timeout": "Fist"}

# Settings from the command line
OPT = argparse.Namespace(camera=-1, preview=False, no_face=False, api="http://127.0.0.1:8000", no_post=False, record="")

IDLE_AFTER_S = 2.0          # no hand this long → only every 3rd frame is analysed (saves CPU)
HAND_PUSH_S = 0.08          # hand updates to the UI at most ~12 per second
PREVIEW_WIN = "AKASHA — Camera Preview"
VIDEO_PUSH_S = 0.08         # camera picture for the app's hand view: ~12 a second …
VIDEO_WIDTH = 320           # … 320 px wide, JPEG quality 65 (≈10–15 KB each)
VIDEO_QUALITY = 65
# Browsers always send Origin on a WebSocket. Electron's file:// pages send "file://"; local scripts send none.
# Not "null": any web site can make a sandboxed iframe whose origin is "null".
ALLOWED_ORIGINS = {None, "file://"}

# ── WebSocket hub ─────────────────────────────────────────────────────────────
CLIENTS: set = set()
VIDEO_CLIENTS: set = set()   # clients that asked for the camera picture
_video = {"t": 0.0, "busy": None}
_cam_active = False
_broadcast_loop = None
_show_preview = False


def _error(msg: str):
    """Errors go to stderr too: Electron forwards stderr lines containing ERROR to the UI."""
    print(f"[gesture] ERROR: {msg}", file=sys.stderr, flush=True)
    _sync_broadcast({"type": "error", "message": msg})


def _sync_broadcast(msg: dict):
    """Thread-safe broadcast — called from the MediaPipe callback / camera / POST threads."""
    if _broadcast_loop and CLIENTS:
        asyncio.run_coroutine_threadsafe(_async_broadcast(msg), _broadcast_loop)


async def _async_broadcast(msg: dict):
    if not CLIENTS:
        return
    data = json.dumps(msg)
    await asyncio.gather(*[c.send(data) for c in list(CLIENTS)], return_exceptions=True)


def origin_allowed(origin) -> bool:
    return origin in ALLOWED_ORIGINS


def _check_origin(connection, request):
    """websockets process_request hook: refuse web pages before the handshake finishes."""
    origin = request.headers.get("Origin")
    if origin_allowed(origin):
        return None
    print(f"[gesture] refused a WebSocket from origin {origin!r}", flush=True)
    return connection.respond(403, "AKASHA's camera only talks to the AKASHA app.\n")


def _push_video(frame):
    """Send the (mirrored) camera picture to the clients that asked for it. Skips a frame if the last one is
    still on its way, so a slow window never builds up a queue."""
    now = time.monotonic()
    if not VIDEO_CLIENTS or now - _video["t"] < VIDEO_PUSH_S or not _broadcast_loop:
        return
    busy = _video["busy"]
    if busy is not None and not busy.done():
        return
    _video["t"] = now
    h, w = frame.shape[:2]
    small = cv2.resize(frame, (VIDEO_WIDTH, max(1, round(h * VIDEO_WIDTH / w))), interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".jpg", small, [cv2.IMWRITE_JPEG_QUALITY, VIDEO_QUALITY])
    if ok:
        _video["busy"] = asyncio.run_coroutine_threadsafe(_send_video(buf.tobytes()), _broadcast_loop)


async def _send_video(data: bytes):
    await asyncio.gather(*[c.send(data) for c in list(VIDEO_CLIENTS)], return_exceptions=True)


async def ws_handler(websocket):
    global _show_preview
    CLIENTS.add(websocket)
    print(f"[gesture] client connected (total: {len(CLIENTS)})", flush=True)
    try:
        await websocket.send(json.dumps({"type": "camera_status", "active": _cam_active}))
        async for raw in websocket:
            try:
                msg = json.loads(raw)
            except Exception:
                continue
            kind = msg.get("type")
            if kind == "show_preview":
                _show_preview = bool(msg.get("value", False))
            elif kind == "video":
                (VIDEO_CLIENTS.add if msg.get("value") else VIDEO_CLIENTS.discard)(websocket)
            elif kind == "face_id":
                _face_state["on"] = bool(msg.get("value", True))
            elif kind == "face_enroll" and msg.get("token"):
                _face_state["enroll"] = {"token": str(msg["token"]), "name": str(msg.get("name", ""))[:30],
                                         "of": max(3, min(20, int(msg.get("samples") or 8))), "taken": [],
                                         "started": time.monotonic()}
            elif kind == "face_enroll_cancel":
                _face_state["enroll"] = None
    except Exception:
        pass
    finally:
        CLIENTS.discard(websocket)
        VIDEO_CLIENTS.discard(websocket)
        print(f"[gesture] client disconnected (total: {len(CLIENTS)})", flush=True)


# ── State shared between the camera thread and the MediaPipe callback ─────────
_machine = GestureStateMachine()
_mlock = threading.Lock()
_latest = {"pts": None, "snap": {}, "fps": 0.0}
_ui = {"last_push": 0.0, "had_hand": False}
_fps_times = []
_rec_writer = None
_rec_file = None


def on_result(result, output_image, timestamp_ms):
    """MediaPipe calls this (in its own thread) for every analysed frame."""
    now = time.monotonic()
    t = timestamp_ms / 1000.0
    label, score, wrist, pts = None, 0.0, None, None
    if result.hand_landmarks:
        lm = result.hand_landmarks[0]
        wrist = (lm[0].x, lm[0].y)
        pts = [[round(p.x, 3), round(p.y, 3)] for p in lm]
        label = "None"
        if result.gestures and result.gestures[0]:
            g = result.gestures[0][0]
            label, score = (g.category_name or "None"), float(g.score)

    with _mlock:
        ev = _machine.update(t, label, score, wrist)
        snap = _machine.snapshot(t)
        _fps_times.append(now)
        while _fps_times and now - _fps_times[0] > 1.0:
            _fps_times.pop(0)
        fps = float(len(_fps_times))
        if _rec_writer:
            _rec_writer.writerow([f"{t:.3f}", label or "", f"{score:.3f}",
                                  f"{wrist[0]:.4f}" if wrist else "", f"{wrist[1]:.4f}" if wrist else ""])
    _latest.update(pts=pts, snap=snap, fps=fps)

    if pts is not None:
        if now - _ui["last_push"] >= HAND_PUSH_S or ev:
            _ui["last_push"] = now
            _sync_broadcast({"type": "hand", "pts": pts, "fps": fps, **snap})
        _ui["had_hand"] = True
    elif _ui["had_hand"]:
        _ui["had_hand"] = False
        _sync_broadcast({"type": "idle", "armed": snap.get("armed", False)})

    if ev:
        _fire(ev, recog_ms=max(0, int(now * 1000 - timestamp_ms)))


# ── A gesture fired: tell the UI, then AKASHA's backend ───────────────────────
_post_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="gesture-post")   # one at a time, in order
_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))               # never via a proxy


def _fire(ev, recog_ms: int):
    d = ev.to_dict()
    d.update(type="gesture", name=PANEL_NAMES.get(ev.gesture, ev.gesture))
    _sync_broadcast(d)
    print(f"[gesture] FIRE {ev.action:<8} {ev.gesture} conf={ev.confidence:.2f} held={ev.held_ms}ms "
          f"recog={recog_ms}ms", flush=True)
    if OPT.no_post:
        _log_fire(d, recog_ms, 0, True, "(not sent: --no-post)")
        return
    _post_pool.submit(_post, d, recog_ms)


def _post(d: dict, recog_ms: int):
    body = json.dumps({"action": d["action"], "gesture": d["gesture"], "confidence": d["confidence"]}).encode()
    req = urllib.request.Request(OPT.api.rstrip("/") + "/gesture", data=body,
                                 headers={"Content-Type": "application/json"}, method="POST")
    t0 = time.perf_counter()
    try:
        with _opener.open(req, timeout=20) as r:
            res = json.loads(r.read().decode("utf-8"))
        ok, text = bool(res.get("ok")), str(res.get("text") or "")
    except Exception as e:
        ok, text = False, f"AKASHA's backend didn't answer ({e.__class__.__name__}) — is it running?"
    post_ms = int((time.perf_counter() - t0) * 1000)
    _sync_broadcast({"type": "gesture_result", "action": d["action"], "ok": ok, "text": text, "post_ms": post_ms})
    _log_fire(d, recog_ms, post_ms, ok, text)


def _log_fire(d: dict, recog_ms: int, post_ms: int, ok: bool, text: str):
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        new = not os.path.exists(FIRE_LOG)
        with open(FIRE_LOG, "a", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            if new:
                w.writerow(["time", "action", "gesture", "confidence", "held_ms", "armed", "recog_ms", "post_ms",
                            "ok", "reply"])
            w.writerow([datetime.datetime.now().isoformat(timespec="seconds"), d["action"], d["gesture"],
                        d["confidence"], d["held_ms"], d["armed"], recog_ms, post_ms, ok, text[:120]])
    except Exception as e:
        print(f"[gesture] log failed: {e}", flush=True)


# ── Faces (v2.6): who is in front of the camera — for saying hello, never for logging in ────────────────
FACE_EVERY_S = 0.33          # ~3 face checks a second (each ≈ 10–25 ms on the CPU)
FACE_HEARTBEAT_S = 10.0      # tell AKASHA who is in view this often (so "who am I?" knows the camera is on)
ENROLL_TIMEOUT_S = 30.0
_face_state = {"on": True, "enroll": None, "frame": None, "t": 0.0}
_face_cv = threading.Condition()
_face_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="face-post")


_key = {"value": ""}


def _camera_key() -> str:
    """data/camera.key, shared with the backend (core/faces.camera_key, same create-once logic)."""
    if not _key["value"]:
        path = os.path.join(DATA_DIR, "camera.key")
        try:
            with open(path, "r", encoding="utf-8") as f:
                _key["value"] = f.read().strip()
        except OSError:
            pass
        if len(_key["value"]) < 32:
            import secrets
            os.makedirs(DATA_DIR, exist_ok=True)
            try:
                fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                with os.fdopen(fd, "w", encoding="utf-8") as f:
                    f.write(secrets.token_hex(32))
            except FileExistsError:
                pass
            with open(path, "r", encoding="utf-8") as f:
                _key["value"] = f.read().strip()
    return _key["value"]


def _api_post(path: str, body: dict, timeout: float = 10.0) -> dict:
    req = urllib.request.Request(OPT.api.rstrip("/") + path, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", "X-Akasha-Camera": _camera_key()},
                                 method="POST")
    try:
        with _opener.open(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            return {"ok": False, "text": str(json.loads(e.read().decode("utf-8")).get("detail", e))}
        except Exception:
            return {"ok": False, "text": f"AKASHA said {e.code}"}
    except Exception as e:
        return {"ok": False, "text": f"AKASHA's backend didn't answer ({e.__class__.__name__}) — is it running?"}


def _face_post(event: str, ids: list, greet: bool = True, scores: dict = None):
    if OPT.no_post:
        return None
    return _face_pool.submit(_api_post, "/face/event", {"event": event, "ids": ids, "greet": greet,
                                                        "scores": scores or {}})


def _offer_face_frame(frame):
    """Camera thread: hand the face thread a fresh frame ~3 times a second (it never waits for the result)."""
    now = time.monotonic()
    every = 0.25 if _face_state["enroll"] else FACE_EVERY_S
    if now - _face_state["t"] >= every:
        with _face_cv:
            _face_state.update(frame=frame.copy(), t=now)
            _face_cv.notify()


def _enroll_step(fid, frame, now: float, pick_sample):
    e = _face_state["enroll"]
    if now - e["started"] > ENROLL_TIMEOUT_S:
        _face_state["enroll"] = None
        _sync_broadcast({"type": "face_enroll_done", "ok": False,
                         "text": "That took too long. Try again facing the camera in good light."})
        return
    h, w = frame.shape[:2]
    found = fid.faces(frame)
    feat = None
    if len(found) == 1:
        row, box, score = found[0]
        feat = fid.embed(frame, row)
        hint = pick_sample(score, box[2] / w, 1, feat, e["taken"])
    else:
        hint = pick_sample(0.0, 0.0, len(found), None, e["taken"])
    if hint is None:
        e["taken"].append([round(float(x), 6) for x in feat])
        hint = "Got it — turn your head a little" if len(e["taken"]) < e["of"] else "Saving…"
    _sync_broadcast({"type": "face_enroll_progress", "n": len(e["taken"]), "of": e["of"], "hint": hint})
    if len(e["taken"]) >= e["of"]:
        _face_state["enroll"] = None
        res = _api_post("/faces/enroll", {"token": e["token"], "embeddings": e["taken"]}, timeout=20)
        _sync_broadcast({"type": "face_enroll_done", "ok": bool(res.get("ok")), "text": res.get("text", "")})
        print(f"[gesture] face enroll {e['name']!r}: {res.get('text', '')}", flush=True)


def face_loop(stop: threading.Event):
    try:
        from face_id import FaceID, PeopleFile, models_ready
        from face_logic import FaceTracker, best_match, pick_sample, UNKNOWN
    except Exception as e:
        print(f"[gesture] face recognition unavailable: {e}", flush=True)
        return
    if not models_ready():
        _sync_broadcast({"type": "face_status", "ready": False, "people": 0,
                         "message": "Face models missing — run scripts\\get_face_models.py"})
        return
    try:
        fid = FaceID()
    except Exception as e:
        _sync_broadcast({"type": "face_status", "ready": False, "people": 0, "message": f"Face models: {e}"})
        return
    people, tracker = PeopleFile(), FaceTracker()
    recent = {}                                   # id → its last few match scores (the median goes to AKASHA)

    def score_of(pid):
        r = sorted(recent.get(pid) or [0.0])
        return round(r[len(r) // 2], 3)
    people.refresh()
    _sync_broadcast({"type": "face_status", "ready": True, "people": len(people.people)})
    print(f"[gesture] face recognition ready ({len(people.people)} people)", flush=True)
    last_refresh = last_beat = 0.0
    had_faces = False
    while not stop.is_set():
        with _face_cv:
            if _face_state["frame"] is None:
                _face_cv.wait(timeout=0.5)
            frame, _face_state["frame"] = _face_state["frame"], None
        if frame is None:
            continue
        now = time.monotonic()
        try:
            if now - last_refresh > 2.0:
                last_refresh = now
                if people.refresh():
                    _sync_broadcast({"type": "face_status", "ready": True, "people": len(people.people)})
            if _face_state["enroll"]:
                _enroll_step(fid, frame, now, pick_sample)
                continue
            if not _face_state["on"]:
                for ev in tracker.leave_all():
                    _face_post("left", [ev["id"]])
                if had_faces:
                    _sync_broadcast({"type": "faces", "faces": [], "ms": 0})
                    had_faces = False
                continue
            t0 = time.perf_counter()
            h, w = frame.shape[:2]
            shown, ids = [], []
            for row, (x, y, bw, bh), score in fid.faces(frame)[:3]:
                if bw < 40:                               # too far away to tell people apart
                    continue
                pid, best, _ = best_match(fid.embed(frame, row), people.people)
                ids.append(pid or UNKNOWN)
                if pid:
                    recent.setdefault(pid, []).append(best)
                    del recent[pid][:-5]
                shown.append({"box": [round(x / w, 3), round(y / h, 3), round(bw / w, 3), round(bh / h, 3)],
                              "id": pid or UNKNOWN, "name": people.name_of(pid) if pid else "",
                              "role": people.role_of(pid) if pid else "unknown", "score": round(best, 2)})
            ms = int((time.perf_counter() - t0) * 1000)
            if shown or had_faces:
                _sync_broadcast({"type": "faces", "faces": shown, "ms": ms})
                had_faces = bool(shown)
            for ev in tracker.update(now, ids):
                if ev["type"] == "arrived":
                    print(f"[gesture] face arrived: {people.name_of(ev['id']) or ev['id']} "
                          f"(match {score_of(ev['id']):.2f})", flush=True)
                    _face_post("arrived", [ev["id"]], ev["greet"], {ev["id"]: score_of(ev["id"])})
                else:
                    recent.pop(ev["id"], None)
                    _face_post("left", [ev["id"]])
            if now - last_beat > FACE_HEARTBEAT_S:
                last_beat = now
                here = sorted(tracker.present)
                _face_post("here", here, scores={p: score_of(p) for p in here if p != UNKNOWN})
        except Exception as e:
            print(f"[gesture] face check failed: {e}", flush=True)
            time.sleep(0.5)
    f = _face_post("off", [])                              # the camera is off: nobody is "here" any more
    try:
        if f:
            f.result(timeout=3)
    except Exception:
        pass


# ── Preview window (only with --preview or when the panel asks) ───────────────
HAND_CONNECTIONS = [(0, 1), (1, 2), (2, 3), (3, 4), (0, 5), (5, 6), (6, 7), (7, 8), (0, 9), (9, 10), (10, 11),
                    (11, 12), (0, 13), (13, 14), (14, 15), (15, 16), (0, 17), (17, 18), (18, 19), (19, 20),
                    (5, 9), (9, 13), (13, 17)]


def _draw_preview(frame):
    h, w = frame.shape[:2]
    pts, snap = _latest.get("pts"), _latest.get("snap") or {}
    if pts:
        xy = [(int(x * w), int(y * h)) for x, y in pts]
        for a, b in HAND_CONNECTIONS:
            cv2.line(frame, xy[a], xy[b], (58, 162, 212), 2, cv2.LINE_AA)
        for i, p in enumerate(xy):
            cv2.circle(frame, p, 4 if i in (4, 8, 12, 16, 20) else 3, (122, 210, 245), -1, cv2.LINE_AA)
    cv2.rectangle(frame, (0, 0), (w, 34), (26, 11, 7), -1)
    status = "SWIPE MODE" if snap.get("armed") else "AKASHA gestures"
    cv2.putText(frame, status, (10, 23), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (58, 162, 212), 1, cv2.LINE_AA)
    cand, prog = snap.get("candidate"), snap.get("progress", 0)
    if cand:
        cv2.putText(frame, f"{cand} {int(prog * 100)}%", (10, h - 16), cv2.FONT_HERSHEY_SIMPLEX, 0.6,
                    (122, 210, 245), 1, cv2.LINE_AA)
        cv2.rectangle(frame, (10, h - 8), (10 + int((w - 20) * prog), h - 4), (58, 162, 212), -1)
    cv2.putText(frame, f"{_latest.get('fps', 0):.0f} fps", (w - 80, 23), cv2.FONT_HERSHEY_SIMPLEX, 0.5,
                (200, 200, 200), 1, cv2.LINE_AA)


# ── Camera ────────────────────────────────────────────────────────────────────
def _try_open(idx):
    for backend in (cv2.CAP_DSHOW, cv2.CAP_ANY):
        c = cv2.VideoCapture(idx, backend)
        if c.isOpened():
            ok, _ = c.read()
            if ok:
                c.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
                c.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
                c.set(cv2.CAP_PROP_FPS, 30)
                print(f"[gesture] webcam opened (index={idx}, backend={backend})", flush=True)
                return c
        c.release()
    return None


def camera_blocked_by_windows() -> bool:
    """Windows Settings → Privacy & security → Camera → "Let desktop apps access your camera" = Off blocks every
    desktop app (Python included) without an error message: OpenCV just can't open any camera. Found 8 Dec."""
    if sys.platform != "win32":
        return False
    try:
        import winreg
        base = r"Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\webcam"
        for hive, key in ((winreg.HKEY_CURRENT_USER, base + r"\NonPackaged"), (winreg.HKEY_CURRENT_USER, base),
                          (winreg.HKEY_LOCAL_MACHINE, base)):
            try:
                with winreg.OpenKey(hive, key) as k:
                    if str(winreg.QueryValueEx(k, "Value")[0]).lower() == "deny":
                        return True
            except OSError:
                continue
    except Exception:
        pass
    return False


def open_camera(selected: int):
    order = [selected] + [i for i in range(4) if i != selected] if selected >= 0 else list(range(4))
    for idx in order:
        cap = _try_open(idx)
        if cap is not None:
            if selected >= 0 and idx != selected:
                print(f"[gesture] WARNING: camera {selected} failed, using {idx}", flush=True)
            return cap
    return None


def camera_loop(stop: threading.Event):
    global _cam_active, _show_preview
    if not os.path.exists(MODEL_PATH):
        _error(f"Model file not found: {MODEL_PATH}")
        return

    cap = open_camera(OPT.camera)
    if cap is None:
        if camera_blocked_by_windows():
            _error("Windows is blocking desktop apps from using the camera. Open Settings → Privacy & security → "
                   "Camera and turn on 'Let desktop apps access your camera', then switch Gestures on again.")
        else:
            _error("Cannot open the webcam. Is another app using it? Or pick another camera in the gesture panel.")
        return

    _cam_active = True
    _sync_broadcast({"type": "camera_status", "active": True})
    options = GestureRecognizerOpt(
        base_options=BaseOptions(model_asset_path=MODEL_PATH),
        running_mode=RunningMode.LIVE_STREAM,
        result_callback=on_result,
        num_hands=1,
        min_hand_detection_confidence=0.5,
        min_hand_presence_confidence=0.5,
        min_tracking_confidence=0.5,
    )
    last_ts, frame_i, fails = 0, 0, 0
    face_stop = threading.Event()
    face_thread = None
    if not OPT.no_face:
        face_thread = threading.Thread(target=face_loop, args=(face_stop,), daemon=True, name="faces")
        face_thread.start()
    try:
        with GestureRecognizer.create_from_options(options) as recognizer:
            while not stop.is_set():
                ok, frame = cap.read()
                if not ok:
                    fails += 1
                    if fails > 90:
                        _error("The webcam stopped sending pictures.")
                        break
                    time.sleep(0.02)
                    continue
                fails = 0
                frame = cv2.flip(frame, 1)                      # mirror: your right hand moves right on screen
                frame_i += 1
                # in swipe mode every frame counts: a fast hand is only visible for a few (live run, 8 Dec)
                idle = time.monotonic() - _machine.last_hand > IDLE_AFTER_S and not _machine.armed
                if not idle or frame_i % 3 == 0:
                    ts = max(last_ts + 1, int(time.monotonic() * 1000))   # real, strictly increasing time
                    last_ts = ts
                    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                    recognizer.recognize_async(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb), ts)

                if face_thread is not None:
                    _offer_face_frame(frame)
                _push_video(frame)

                if _show_preview or OPT.preview:
                    try:
                        view = frame.copy()
                        _draw_preview(view)
                        cv2.imshow(PREVIEW_WIN, view)
                        if cv2.waitKey(1) & 0xFF == 27:         # Esc hides the preview
                            _show_preview, OPT.preview = False, False
                            cv2.destroyWindow(PREVIEW_WIN)
                    except Exception as e:
                        print(f"[gesture] preview error: {e}", flush=True)
                        _show_preview, OPT.preview = False, False
                elif frame_i % 30 == 0:
                    try:
                        if cv2.getWindowProperty(PREVIEW_WIN, cv2.WND_PROP_VISIBLE) >= 1:
                            cv2.destroyWindow(PREVIEW_WIN)
                    except Exception:
                        pass
    except Exception as e:
        _error(f"Gesture recognition stopped: {e}")
    finally:
        _cam_active = False
        face_stop.set()
        with _face_cv:
            _face_cv.notify()
        if face_thread is not None:
            face_thread.join(timeout=4.0)
        try:
            cap.release()
        except Exception:
            pass
        try:
            cv2.destroyAllWindows()
            for _ in range(5):
                cv2.waitKey(1)
        except Exception:
            pass
        _sync_broadcast({"type": "camera_status", "active": False})
        print("[gesture] camera released", flush=True)


# ── Main ──────────────────────────────────────────────────────────────────────
async def main():
    global _broadcast_loop
    _broadcast_loop = asyncio.get_running_loop()
    stop = threading.Event()

    def handle_signal(signum, frame):
        print(f"[gesture] signal {signum} received — shutting down", flush=True)
        stop.set()

    signal.signal(signal.SIGTERM, handle_signal)
    if hasattr(signal, "SIGBREAK"):
        signal.signal(signal.SIGBREAK, handle_signal)

    server = await websockets.serve(ws_handler, "localhost", 8765, process_request=_check_origin)
    print("[gesture] [READY] ws://localhost:8765", flush=True)
    cam_thread = threading.Thread(target=camera_loop, args=(stop,), daemon=True)
    cam_thread.start()
    try:
        while cam_thread.is_alive() and not stop.is_set():
            await asyncio.sleep(0.25)
        await asyncio.sleep(1.5)                    # let the last camera_status / error reach the UI
    except (KeyboardInterrupt, asyncio.CancelledError):
        pass
    finally:
        stop.set()
        server.close()
        await server.wait_closed()
        cam_thread.join(timeout=3.0)
        _post_pool.shutdown(wait=False)
        _face_pool.shutdown(wait=False)
        if _rec_file:
            _rec_file.close()
        print("[gesture] shutdown complete", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="AKASHA Gesture Server")
    parser.add_argument("--camera", type=int, default=-1, help="camera index (default: try 0-3)")
    parser.add_argument("--preview", action="store_true", help="show the OpenCV camera window")
    parser.add_argument("--no-face", action="store_true", help="don't recognise faces (gestures only)")
    parser.add_argument("--face", action="store_true", help=argparse.SUPPRESS)   # old flag: faces are on by default
    parser.add_argument("--api", default="http://127.0.0.1:8000", help="AKASHA backend URL")
    parser.add_argument("--no-post", action="store_true", help="don't send gestures to AKASHA (UI/testing only)")
    parser.add_argument("--record", default="", help="write every analysed frame to this CSV (for evaluation)")
    OPT = parser.parse_args()
    if OPT.record:
        _rec_file = open(OPT.record, "w", newline="", encoding="utf-8", buffering=1)   # line by line: a kill loses nothing
        _rec_writer = csv.writer(_rec_file)
        _rec_writer.writerow(["t", "label", "score", "wrist_x", "wrist_y"])
        print(f"[gesture] recording frames to {OPT.record}", flush=True)
    if OPT.camera >= 0:
        print(f"[gesture] camera index locked to {OPT.camera}", flush=True)
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        sys.exit(0)
