"""
AKASHA — Low-level Windows helpers (ctypes, no extra dependencies).

  • type_text()      — types ANY Unicode text (Hindi/Devanagari/emoji too) via SendInput.
                       pyautogui.write() silently drops non-ASCII characters.
  • press_keys()     — "ctrl+s", "win+d", "alt+tab", "volumeup", "playpause" …
  • window helpers   — active window title, list / focus windows
  • toast()          — native notification (win11toast, falls back to PowerShell)
  • play_audio()     — plays an mp3/wav through Windows MCI (no pygame needed)
"""

import os
import re
import subprocess
import sys
import threading
import time

IS_WINDOWS = sys.platform == "win32"
CREATE_NO_WINDOW = 0x08000000 if IS_WINDOWS else 0


class NotWindowsError(RuntimeError):
    pass


def _need_windows():
    if not IS_WINDOWS:
        raise NotWindowsError("This feature only works on Windows.")


if IS_WINDOWS:
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32", use_last_error=True)

    INPUT_KEYBOARD = 1
    KEYEVENTF_KEYUP = 0x0002
    KEYEVENTF_UNICODE = 0x0004
    ULONG_PTR = ctypes.c_size_t

    class KEYBDINPUT(ctypes.Structure):
        _fields_ = (("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                    ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR))

    class MOUSEINPUT(ctypes.Structure):
        _fields_ = (("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                    ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR))

    class HARDWAREINPUT(ctypes.Structure):
        _fields_ = (("uMsg", wintypes.DWORD), ("wParamL", wintypes.WORD), ("wParamH", wintypes.WORD))

    class _INPUTUNION(ctypes.Union):
        _fields_ = (("ki", KEYBDINPUT), ("mi", MOUSEINPUT), ("hi", HARDWAREINPUT))

    class INPUT(ctypes.Structure):
        _anonymous_ = ("u",)
        _fields_ = (("type", wintypes.DWORD), ("u", _INPUTUNION))

    user32.SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int)

    def _send(inputs):
        arr = (INPUT * len(inputs))(*inputs)
        user32.SendInput(len(inputs), arr, ctypes.sizeof(INPUT))

    def _key(vk, up=False):
        return INPUT(type=INPUT_KEYBOARD, ki=KEYBDINPUT(wVk=vk, wScan=0,
                                                        dwFlags=KEYEVENTF_KEYUP if up else 0,
                                                        time=0, dwExtraInfo=0))

    def _uni(code_unit, up=False):
        flags = KEYEVENTF_UNICODE | (KEYEVENTF_KEYUP if up else 0)
        return INPUT(type=INPUT_KEYBOARD, ki=KEYBDINPUT(wVk=0, wScan=code_unit, dwFlags=flags,
                                                        time=0, dwExtraInfo=0))


VK = {
    "ctrl": 0x11, "control": 0x11, "alt": 0x12, "shift": 0x10, "win": 0x5B, "windows": 0x5B,
    "enter": 0x0D, "return": 0x0D, "tab": 0x09, "esc": 0x1B, "escape": 0x1B, "space": 0x20,
    "backspace": 0x08, "delete": 0x2E, "del": 0x2E, "home": 0x24, "end": 0x23,
    "pageup": 0x21, "pagedown": 0x22, "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27,
    "printscreen": 0x2C, "capslock": 0x14,
    "volumemute": 0xAD, "mute": 0xAD, "volumedown": 0xAE, "volumeup": 0xAF,
    "nexttrack": 0xB0, "next": 0xB0, "prevtrack": 0xB1, "previous": 0xB1, "prev": 0xB1,
    "stop": 0xB2, "playpause": 0xB3, "play": 0xB3, "pause": 0xB3,
}
VK.update({f"f{i}": 0x6F + i for i in range(1, 13)})
VK.update({chr(c).lower(): c for c in range(0x41, 0x5B)})   # a-z
VK.update({str(d): 0x30 + d for d in range(10)})            # 0-9


def press_keys(combo: str, times: int = 1):
    """press_keys('ctrl+shift+esc'), press_keys('volumeup', times=5)"""
    _need_windows()
    names = [k.strip().lower() for k in combo.replace(" ", "").split("+") if k.strip()]
    codes = []
    for n in names:
        if n not in VK:
            raise ValueError(f"Unknown key '{n}'")
        codes.append(VK[n])
    for _ in range(max(1, times)):
        _send([_key(c) for c in codes] + [_key(c, up=True) for c in reversed(codes)])
        time.sleep(0.03)


def type_text(text: str, interval: float = 0.012):
    """Type Unicode text into the focused window. Newlines become Enter."""
    _need_windows()
    for ch in text:
        if ch == "\n":
            _send([_key(0x0D), _key(0x0D, up=True)])
        else:
            data = ch.encode("utf-16-le")
            units = [int.from_bytes(data[i:i + 2], "little") for i in range(0, len(data), 2)]
            _send([_uni(u) for u in units] + [_uni(u, up=True) for u in units])
        if interval:
            time.sleep(interval)


if IS_WINDOWS:
    class GUITHREADINFO(ctypes.Structure):
        _fields_ = (("cbSize", wintypes.DWORD), ("flags", wintypes.DWORD), ("hwndActive", wintypes.HWND),
                    ("hwndFocus", wintypes.HWND), ("hwndCapture", wintypes.HWND), ("hwndMenuOwner", wintypes.HWND),
                    ("hwndMoveSize", wintypes.HWND), ("hwndCaret", wintypes.HWND), ("rcCaret", wintypes.RECT))

    _SendMessageTimeoutW = user32.SendMessageTimeoutW
    _SendMessageTimeoutW.argtypes = (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM, wintypes.UINT,
                                     wintypes.UINT, ctypes.POINTER(ctypes.c_size_t))
    _SendMessageTimeoutW.restype = ctypes.c_size_t


def focused_control():
    """(hwnd, class name) of the control with keyboard focus in the foreground window."""
    _need_windows()
    fg = user32.GetForegroundWindow()
    info = GUITHREADINFO(cbSize=ctypes.sizeof(GUITHREADINFO))
    if not fg or not user32.GetGUIThreadInfo(user32.GetWindowThreadProcessId(fg, None), ctypes.byref(info)):
        return None, ""
    h = info.hwndFocus
    buf = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(h, buf, 256)
    return h, buf.value


def _msg(hwnd, msg, wparam=0, lparam=0, timeout_ms=2000):
    res = ctypes.c_size_t(0)
    ok = _SendMessageTimeoutW(hwnd, msg, wparam, lparam, 0x0002, timeout_ms, ctypes.byref(res))   # SMTO_ABORTIFHUNG
    return res.value if ok else None


def insert_text(text: str, words_per_step: int = 3, delay: float = 0.05, hwnd=None) -> bool:
    """
    Put text into the focused Edit/RichEdit control (Notepad, classic editors) with EM_REPLACESEL, a few words at a
    time so it still appears as if typed. Live 7 Dec: typing key by key into Windows 11 Notepad garbled Hinglish
    ("hain. Main English bol sakta" → "iiin.iiiin iiiiiish lll kkkta") — Notepad's autocorrect rewrote the
    "misspelled" words while our keys kept arriving. Inserted text never triggers autocorrect, and SendMessage is
    synchronous, so nothing can interleave. Returns False (nothing inserted) when the focused control isn't a
    text box that accepts it; the caller then types key by key.
    """
    if hwnd:
        h, buf = hwnd, ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(h, buf, 256)
        cls = buf.value
    else:
        h, cls = focused_control()
    if not h or "edit" not in cls.lower():
        return False
    WM_GETTEXTLENGTH, EM_REPLACESEL = 0x000E, 0x00C2
    body = (text or "").replace("\r\n", "\n").replace("\n", "\r\n")
    tokens = re.findall(r"\S+\s*|\s+", body)
    steps = ["".join(tokens[i:i + words_per_step]) for i in range(0, len(tokens), words_per_step)]
    before = _msg(h, WM_GETTEXTLENGTH)
    for n, piece in enumerate(steps):
        buf = ctypes.create_unicode_buffer(piece)
        if _msg(h, EM_REPLACESEL, 1, ctypes.addressof(buf)) is None:
            if n == 0:
                return False
            type_text("".join(steps[n:]).replace("\r\n", "\n"))     # it stopped answering: finish key by key
            return True
        if n == 0:
            after = _msg(h, WM_GETTEXTLENGTH)
            if before is None or after is None or after <= before:
                return False                      # the control ignored it: let the caller type instead
        if delay:
            time.sleep(delay)
    return True


# ── Windows ──────────────────────────────────────────────────────────────────
def active_window_title() -> str:
    if not IS_WINDOWS:
        return ""
    try:
        hwnd = user32.GetForegroundWindow()
        n = user32.GetWindowTextLengthW(hwnd)
        buf = ctypes.create_unicode_buffer(n + 1)
        user32.GetWindowTextW(hwnd, buf, n + 1)
        return buf.value
    except Exception:
        return ""


def list_windows() -> list:
    """[(hwnd, title)] of visible top-level windows."""
    _need_windows()
    out = []
    EnumProc = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)

    def cb(hwnd, _):
        if user32.IsWindowVisible(hwnd):
            n = user32.GetWindowTextLengthW(hwnd)
            if n:
                buf = ctypes.create_unicode_buffer(n + 1)
                user32.GetWindowTextW(hwnd, buf, n + 1)
                out.append((hwnd, buf.value))
        return True

    user32.EnumWindows(EnumProc(cb), 0)
    return out


def _window_image(hwnd) -> str:
    """Process image name (e.g. 'code.exe') that owns a window, lower-case, or ''."""
    try:
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        import psutil
        return (psutil.Process(pid.value).name() or "").lower()
    except Exception:
        return ""


def close_windows(images: list, title_hint: str = "") -> int:
    """
    Politely ask an app to close (WM_CLOSE to its visible windows), like clicking the X.
    Store apps (Calculator, Photos, Settings…) draw their window inside ApplicationFrameHost.exe,
    so for those the frame window is matched by title. Returns how many windows were asked.
    """
    _need_windows()
    imgs = {i.lower() for i in images if i}
    hint = (title_hint or "").lower().strip()
    n = 0
    for hwnd, title in list_windows():
        img = _window_image(hwnd)
        if img in imgs or (hint and img == "applicationframehost.exe" and hint in title.lower()):
            user32.PostMessageW(hwnd, 0x0010, 0, 0)          # WM_CLOSE
            n += 1
    return n


_OWN_TITLE_RE = re.compile(r"^\s*akasha(?:\s*[—–-]|\s*$)", re.IGNORECASE)


def is_akasha_window(title: str) -> bool:
    """AKASHA's own Electron windows ('AKASHA — आकाश', 'AKASHA — Gesture Control'), not e.g. an 'AKASHA_Repo' folder."""
    return bool(_OWN_TITLE_RE.match(title or ""))


# Screen-capture overlays that take the focus while you record (live 8 Dec: swipes went into Snipping Tool's
# "Recording toolbar" instead of the slides behind it). Keys sent there do nothing useful.
_OVERLAY_TITLE_RE = re.compile(r"^\s*(recording toolbar|snipping tool|(xbox )?game bar|screen clip(ping)?)\s*$",
                               re.IGNORECASE)


def is_overlay_window(title: str) -> bool:
    """A recording/snipping toolbar that is in front only because you just clicked it."""
    return bool(_OVERLAY_TITLE_RE.match(title or ""))


def _focus_hwnd(hwnd):
    """Bring a window to the front without un-maximising it."""
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 9)               # SW_RESTORE (only when minimised)
    else:
        user32.ShowWindow(hwnd, 5)               # SW_SHOW
    _send([_key(0x12)])                          # Alt DOWN unlocks SetForegroundWindow…
    user32.SetForegroundWindow(hwnd)
    user32.BringWindowToTop(hwnd)
    _send([_key(0x12, up=True)])                 # …Alt UP after the switch, so no menu bar opens


def focus_window(name: str, images: list = None) -> str:
    """
    Bring the first window whose title contains `name` — or whose process image is in
    `images` / contains `name` (so 'vscode' finds 'Visual Studio Code' via Code.exe) —
    to the front. Never picks AKASHA's own window. Returns its title, or '' if no window
    matched OR it couldn't be brought to the front (callers must not type/press keys into
    whatever else is focused then).
    """
    _need_windows()
    name = (name or "").lower().strip()
    if not name:
        return ""
    wins = [(h, t) for h, t in list_windows() if not is_akasha_window(t)]
    imgs = {i.lower() for i in (images or []) if i}
    target = next(((h, t) for h, t in wins if name in t.lower()), None)
    if not target:
        squashed = name.replace(" ", "")
        for h, t in wins:
            img = _window_image(h)
            if img and (img in imgs or squashed in img.replace(".exe", "")):
                target = (h, t)
                break
    if not target:
        return ""
    hwnd, title = target
    _focus_hwnd(hwnd)
    for _ in range(10):                              # confirm it really is in front
        if user32.GetForegroundWindow() == hwnd:
            return title
        time.sleep(0.05)
    return ""


def window_snapshot() -> dict:
    """{hwnd: title} of the visible windows right now (call before launching something)."""
    if not IS_WINDOWS:
        return {}
    try:
        return dict(list_windows())
    except Exception:
        return {}


def wait_and_focus(hints, before: dict = None, timeout: float = 4.0) -> str:
    """
    Wait for a NEW (or re-titled) window whose title contains one of `hints` and bring it to
    the front. Apps launched by AKASHA's background process otherwise open BEHIND the AKASHA
    window, so the user thinks nothing happened. Falls back to any matching window.
    """
    if not IS_WINDOWS:
        return ""
    hints = [h.lower() for h in (hints if isinstance(hints, (list, tuple)) else [hints]) if h]
    if not hints:
        return ""
    before = before or {}
    end = time.time() + timeout
    while True:
        try:
            wins = list_windows()
        except Exception:
            return ""
        fresh = [(h, t) for h, t in wins if before.get(h) != t]
        for hwnd, title in fresh:
            tl = title.lower()
            if any(x in tl for x in hints) and not is_akasha_window(title):
                _focus_hwnd(hwnd)
                return title
        if time.time() >= end:
            break
        time.sleep(0.25)
    for hwnd, title in wins:
        tl = title.lower()
        if any(x in tl for x in hints) and not is_akasha_window(title):
            _focus_hwnd(hwnd)
            return title
    return ""


def focus_later(hints, before: dict = None, timeout: float = 4.0):
    """wait_and_focus in a background thread, so the reply isn't delayed."""
    if IS_WINDOWS:
        threading.Thread(target=wait_and_focus, args=(hints, before, timeout), daemon=True).start()


def hide_own_windows() -> list:
    """Minimise AKASHA's own windows (so a screenshot shows the user's screen, not the chat)."""
    if not IS_WINDOWS:
        return []
    hidden = []
    try:
        for hwnd, title in list_windows():
            if is_akasha_window(title) and not user32.IsIconic(hwnd):
                user32.ShowWindow(hwnd, 6)       # SW_MINIMIZE
                hidden.append(hwnd)
    except Exception:
        pass
    if hidden:
        time.sleep(0.45)                         # let the minimise animation finish
    return hidden


def restore_windows(hwnds: list):
    for h in hwnds or []:
        try:
            user32.ShowWindow(h, 9)              # SW_RESTORE → back to its previous size
        except Exception:
            pass


def foreground_title() -> str:
    return active_window_title()


# ── Notifications ────────────────────────────────────────────────────────────
_PS_AUMID = r"{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe"


def toast(title: str, message: str, buttons: list = None, on_button=None, blocking: bool = False):
    """
    Show a native Windows notification. With buttons, on_button(label) is called
    with the clicked label (runs in a background thread unless blocking=True).
    """
    _need_windows()

    def _show():
        try:
            from win11toast import toast as w11
            kwargs = {"app_id": "AKASHA"}
            if buttons:
                kwargs["buttons"] = buttons
            res = w11(title, message, **kwargs)
            if buttons and on_button and res:
                text = str(res.get("arguments", "")) if isinstance(res, dict) else str(res)
                for b in buttons:
                    if b.lower() in text.lower():
                        on_button(b)
                        break
            return
        except ImportError:
            pass
        except Exception as e:
            print(f"[toast] win11toast failed ({e}); using PowerShell fallback")
        t = title.replace("'", "''")
        m = message.replace("'", "''")
        ps = (
            "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] > $null;"
            "$x = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02);"
            f"$t = $x.GetElementsByTagName('text'); $t.Item(0).AppendChild($x.CreateTextNode('{t}')) > $null;"
            f"$t.Item(1).AppendChild($x.CreateTextNode('{m}')) > $null;"
            "$n = [Windows.UI.Notifications.ToastNotification]::new($x);"
            f"[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('{_PS_AUMID}').Show($n)"
        )
        subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True,
                       creationflags=CREATE_NO_WINDOW, timeout=15)

    if blocking:
        _show()
    else:
        threading.Thread(target=_show, daemon=True).start()


# ── Audio ────────────────────────────────────────────────────────────────────
_audio_lock = threading.Lock()
_audio_stop = threading.Event()


def play_audio(path: str):
    """Playback of mp3/wav through the Windows MCI API. Blocks until the sound ends or stop_audio() is called
    (v2.5: ✋ open palm stops AKASHA mid-sentence; "play … wait" couldn't be interrupted)."""
    _need_windows()
    winmm = ctypes.WinDLL("winmm")
    mci = winmm.mciSendStringW
    alias = f"akasha{int(time.time() * 1000) % 100000}"
    with _audio_lock:
        _audio_stop.clear()
        if mci(f'open "{path}" type mpegvideo alias {alias}', None, 0, 0) != 0:
            raise RuntimeError("MCI could not open the audio file")
        try:
            if mci(f"play {alias}", None, 0, 0) != 0:
                return
            buf = ctypes.create_unicode_buffer(64)
            started, deadline = time.time(), time.time() + 600
            while not _audio_stop.wait(0.05) and time.time() < deadline:
                buf.value = ""
                rc = mci(f"status {alias} mode", buf, 64, 0)
                mode = buf.value.strip().lower()
                if rc != 0 or (mode in ("stopped", "") and time.time() - started > 0.15):
                    break
        finally:
            mci(f"stop {alias}", None, 0, 0)
            mci(f"close {alias}", None, 0, 0)


def stop_audio() -> bool:
    """Stop AKASHA's speech right now. True if something was playing."""
    playing = _audio_lock.locked()
    _audio_stop.set()
    return playing


def run_ps(script: str, timeout: int = 20) -> str:
    """Run a PowerShell snippet and return stdout (stripped)."""
    _need_windows()
    # Force UTF-8 output, otherwise PowerShell uses the ANSI code page and Hindi / emoji
    # (clipboard text, app names, notification text) come back as '???'.
    script = "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; $OutputEncoding = [System.Text.Encoding]::UTF8; " + script
    r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script],
                       capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=timeout, creationflags=CREATE_NO_WINDOW)
    return (r.stdout or "").strip()
