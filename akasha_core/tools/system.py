"""
AKASHA — System control: stats, power, volume, media, brightness, screenshots,
keyboard automation, terminal commands and Python execution.
"""

import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config
from tools.base import tool, ToolResult, SAFE, CONFIRM
from tools.winapi import IS_WINDOWS, CREATE_NO_WINDOW, press_keys, type_text as _type, focus_window, run_ps, \
    insert_text


# ── Stats ────────────────────────────────────────────────────────────────────
def _gpu_line() -> str:
    try:
        out = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,temperature.gpu,utilization.gpu,memory.used,memory.total",
             "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=3,
            creationflags=CREATE_NO_WINDOW).stdout.strip()
        if out:
            name, temp, util, used, total = [p.strip() for p in out.splitlines()[0].split(",")]
            name = name.replace("NVIDIA GeForce ", "").replace("NVIDIA ", "")
            return f"🎮 GPU ({name}): {temp}°C · load {util}% · VRAM {int(used) / 1024:.1f}/{int(total) / 1024:.1f} GB"
    except Exception:
        pass
    return ""


def _cpu_temp():
    if not IS_WINDOWS:
        return None
    try:
        out = run_ps("(Get-CimInstance -Namespace root/wmi -ClassName MSAcpi_ThermalZoneTemperature "
                     "-ErrorAction SilentlyContinue | Select-Object -First 1).CurrentTemperature", timeout=4)
        if out:
            c = round(float(out.splitlines()[0]) / 10 - 273.15, 1)
            if 10 <= c <= 110:
                return c
    except Exception:
        pass
    return None


def system_stats(focus: str = "") -> str:
    """All stats, or only one part: focus = battery | cpu | ram | gpu | disk | temp | uptime."""
    import psutil
    focus = (focus or "").lower().strip()
    parts = {}
    if focus in ("", "cpu", "temp"):
        cpu = psutil.cpu_percent(interval=0.6)
        temp = _cpu_temp()
        freq = psutil.cpu_freq()
        parts["cpu"] = (f"⚡ CPU: {cpu:.0f}% load" + (f" · {temp}°C" if temp else "")
                        + (f" · {freq.current / 1000:.1f} GHz" if freq else "")
                        + f" · {psutil.cpu_count()} threads")
    if focus in ("", "gpu", "temp"):
        gpu = _gpu_line()
        if gpu:
            parts["gpu"] = gpu
        elif focus == "gpu":
            parts["gpu"] = "🎮 GPU: I couldn't read it (no NVIDIA GPU / nvidia-smi found)."
    if focus in ("", "ram"):
        vm = psutil.virtual_memory()
        parts["ram"] = f"🧠 RAM: {vm.percent:.0f}% used ({vm.used / 1024 ** 3:.1f} / {vm.total / 1024 ** 3:.1f} GB)"
    if focus in ("", "disk"):
        disk = shutil.disk_usage("C:\\" if IS_WINDOWS else "/")
        parts["disk"] = (f"💾 Disk: {disk.used / disk.total * 100:.0f}% used · {disk.free / 1024 ** 3:.0f} GB free "
                         f"of {disk.total / 1024 ** 3:.0f} GB")
    if focus in ("", "battery"):
        bat = psutil.sensors_battery() if hasattr(psutil, "sensors_battery") else None
        if bat:
            state = "charging" if bat.power_plugged else "on battery"
            left = ""
            if not bat.power_plugged and bat.secsleft not in (psutil.POWER_TIME_UNLIMITED, psutil.POWER_TIME_UNKNOWN):
                left = f" · about {bat.secsleft // 3600}h {bat.secsleft % 3600 // 60}m left"
            full = " — fully charged" if bat.power_plugged and bat.percent >= 99 else ""
            parts["battery"] = f"🔋 Battery: {bat.percent:.0f}% ({state}{left}){full}"
        elif focus == "battery":
            parts["battery"] = "🔋 This PC doesn't report a battery (desktop, or the driver hides it)."
    if focus in ("", "uptime"):
        up = time.time() - psutil.boot_time()
        parts["uptime"] = f"⏱️ Uptime: {int(up // 3600)}h {int(up % 3600 // 60)}m"
    if focus == "temp" and "°C" not in parts.get("cpu", "") + parts.get("gpu", ""):
        parts["note"] = "(Windows doesn't expose the CPU temperature on this PC without extra tools.)"
    if focus:
        return "\n".join(parts.values())
    top = sorted(psutil.process_iter(["name", "memory_info"]),
                 key=lambda p: p.info["memory_info"].rss if p.info["memory_info"] else 0, reverse=True)[:3]
    parts["top"] = "🔝 Top RAM: " + ", ".join(
        f"{p.info['name']} ({p.info['memory_info'].rss / 1024 ** 2:.0f} MB)" for p in top if p.info["memory_info"])
    return "Real-time system stats:\n" + "\n".join(parts.values())


@tool("get_system_stats", "Get REAL CPU, GPU, temperature, RAM, disk, battery and uptime numbers. "
      "Never make these numbers up — always call this tool.",
      params={"focus": ("string", "Only this part (optional)", ["battery", "cpu", "ram", "gpu", "disk", "temp", "uptime"])},
      required=[], summary=lambda a: "read system stats")
def get_system_stats(args, ctx):
    return ToolResult(True, system_stats(args.get("focus", "")))


# ── Power ────────────────────────────────────────────────────────────────────
@tool("lock_pc", "Lock the computer screen.", params={}, summary=lambda a: "lock the PC")
def lock_pc(args, ctx):
    if not IS_WINDOWS:
        return ToolResult(False, "Locking only works on Windows.")
    import ctypes
    ctypes.windll.user32.LockWorkStation()
    return ToolResult(True, "Locked your PC.")


@tool("sleep_pc", "Put the computer to sleep.", params={}, risk=CONFIRM, summary=lambda a: "put the PC to sleep")
def sleep_pc(args, ctx):
    if not IS_WINDOWS:
        return ToolResult(False, "Sleep only works on Windows.")
    import ctypes
    ctypes.windll.powrprof.SetSuspendState(False, True, False)
    return ToolResult(True, "Putting your PC to sleep.")


@tool("power", "Shut down, restart, sign out, hibernate, or cancel a pending shutdown.",
      params={"action": ("string", "What to do", ["shutdown", "restart", "logoff", "hibernate", "cancel"])},
      risk=CONFIRM, always_confirm=True,
      risk_fn=lambda a: SAFE if a.get("action") == "cancel" else CONFIRM,
      summary=lambda a: {"shutdown": "SHUT DOWN the PC in 30 seconds", "restart": "RESTART the PC in 30 seconds",
                         "logoff": "sign you out", "hibernate": "hibernate the PC",
                         "cancel": "cancel the shutdown"}.get(a.get("action"), str(a)))
def power(args, ctx):
    if not IS_WINDOWS:
        return ToolResult(False, "Power control only works on Windows.")
    act = args.get("action")
    flags = {"shutdown": ["/s", "/t", "30"], "restart": ["/r", "/t", "30"], "logoff": ["/l"],
             "hibernate": ["/h"], "cancel": ["/a"]}.get(act)
    if not flags:
        return ToolResult(False, f"Unknown power action '{act}'.")
    r = subprocess.run(["shutdown"] + flags, capture_output=True, text=True, creationflags=CREATE_NO_WINDOW)
    if r.returncode != 0 and act != "cancel":
        return ToolResult(False, f"Windows refused: {r.stderr.strip() or r.stdout.strip()}")
    msg = {"shutdown": "Shutting down in 30 seconds. Say 'cancel shutdown' to stop it.",
           "restart": "Restarting in 30 seconds. Say 'cancel shutdown' to stop it.",
           "logoff": "Signing you out.", "hibernate": "Hibernating.",
           "cancel": "Cancelled the shutdown." if r.returncode == 0 else "There was no shutdown scheduled."}[act]
    return ToolResult(True, msg)


# ── Volume / media / brightness ──────────────────────────────────────────────
def _endpoint_volume():
    """IAudioEndpointVolume of the default speakers. Works with old and new (2024+) pycaw APIs.
    Called from API worker threads, so COM is initialised for the current thread first."""
    try:
        import comtypes
        comtypes.CoInitialize()
    except Exception:
        pass
    from pycaw.pycaw import AudioUtilities
    dev = AudioUtilities.GetSpeakers()
    if hasattr(dev, "EndpointVolume"):                     # pycaw ≥ 2024: AudioDevice wrapper
        return dev.EndpointVolume
    from ctypes import cast, POINTER                       # older pycaw: raw IMMDevice
    from comtypes import CLSCTX_ALL
    from pycaw.pycaw import IAudioEndpointVolume
    return cast(dev.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None), POINTER(IAudioEndpointVolume))


def get_volume():
    """(level 0-100, muted) or (None, None) if the audio device can't be read."""
    try:
        vol = _endpoint_volume()
        return round(vol.GetMasterVolumeLevelScalar() * 100), bool(vol.GetMute())
    except Exception:
        return None, None


def _set_volume_exact(level: int) -> bool:
    try:
        vol = _endpoint_volume()
        vol.SetMute(0, None)
        vol.SetMasterVolumeLevelScalar(max(0, min(100, level)) / 100.0, None)
        return True
    except Exception as e:
        print(f"[Volume] exact set failed ({e.__class__.__name__}: {e}) — using volume keys")
        return False


@tool("set_volume", "Change the system volume: up, down, mute, unmute, or an exact level 0-100.",
      params={"action": ("string", "up / down / mute / unmute / set", ["up", "down", "mute", "unmute", "set"]),
              "level": ("integer", "Target level 0-100 (for 'set') or step size in % (for up/down)")},
      required=["action"], summary=lambda a: f"volume {a.get('action')} {a.get('level', '')}")
def set_volume(args, ctx):
    act = (args.get("action") or "up").lower()
    level = args.get("level")
    try:
        level = int(level) if level not in (None, "") else None
    except (TypeError, ValueError):
        level = None
    if act in ("mute", "unmute"):
        want = act == "mute"
        try:
            _endpoint_volume().SetMute(1 if want else 0, None)
        except Exception:
            _, muted = get_volume()
            if muted is None or muted != want:          # the key only TOGGLES, so press it only if needed
                press_keys("volumemute")
        _, muted = get_volume()
        if muted is not None and muted != want:
            return ToolResult(False, f"I tried to {act}, but Windows still reports it as {'muted' if muted else 'unmuted'}.")
        return ToolResult(True, "Muted." if want else "Unmuted.")
    if act == "set" and level is not None:
        level = max(0, min(100, level))
        if not _set_volume_exact(level):
            press_keys("volumedown", times=50)           # fallback: each key press = 2%
            press_keys("volumeup", times=round(level / 2))
        now, _ = get_volume()
        return ToolResult(True, f"Volume set to {now if now is not None else level}%.")
    steps = max(1, round((level or 10) / 2))
    before, _ = get_volume()
    press_keys("volumeup" if act == "up" else "volumedown", times=steps)
    now, _ = get_volume()
    if now is None:
        return ToolResult(True, f"Volume {'up' if act == 'up' else 'down'}.")
    if now == before and before in (0, 100):
        return ToolResult(True, f"Volume is already at {now}%.")
    return ToolResult(True, f"Volume {'up' if act == 'up' else 'down'} — now {now}%.")


@tool("media_control", "Control music/video playback (Spotify, YouTube, any player).",
      params={"action": ("string", "play/pause, next or previous", ["playpause", "next", "previous", "stop"])},
      summary=lambda a: f"media {a.get('action')}")
def media_control(args, ctx):
    act = args.get("action", "playpause")
    press_keys({"playpause": "playpause", "next": "nexttrack", "previous": "prevtrack", "stop": "stop"}.get(act, "playpause"))
    return ToolResult(True, {"playpause": "Toggled play/pause.", "next": "Next track.",
                             "previous": "Previous track.", "stop": "Stopped playback."}.get(act, "Done."))


@tool("set_brightness", "Set screen brightness 0-100 (laptop screens).",
      params={"level": ("integer", "Brightness 0-100")}, summary=lambda a: f"brightness {a.get('level')}%")
def set_brightness(args, ctx):
    lvl = max(0, min(100, int(args.get("level", 50))))
    run_ps(f"(Get-WmiObject -Namespace root/WMI -Class WmiMonitorBrightnessMethods).WmiSetBrightness(1,{lvl})")
    now = run_ps("(Get-WmiObject -Namespace root/WMI -Class WmiMonitorBrightness).CurrentBrightness")
    if now.strip().isdigit():
        return ToolResult(True, f"Brightness set to {now.strip()}%.")
    return ToolResult(False, "This display doesn't allow brightness control from software (external monitor?).")


@tool("take_screenshot", "Take a screenshot and save it to the Pictures/Screenshots folder.", params={},
      summary=lambda a: "take a screenshot")
def take_screenshot(args, ctx):
    from PIL import ImageGrab
    from tools.files import known_folder
    folder = os.path.join(known_folder("pictures"), "Screenshots")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, time.strftime("AKASHA_%Y-%m-%d_%H-%M-%S.png"))
    ImageGrab.grab().save(path)
    return ToolResult(True, f"Screenshot saved as {os.path.basename(path)} in Pictures › Screenshots.", {"path": path})


@tool("minimize_all", "Show the desktop (minimise all windows).", params={}, summary=lambda a: "show desktop")
def minimize_all(args, ctx):
    press_keys("win+d")
    return ToolResult(True, "Showing the desktop.")


@tool("empty_recycle_bin", "Permanently empty the Recycle Bin.", params={}, risk=CONFIRM, always_confirm=True,
      summary=lambda a: "PERMANENTLY empty the Recycle Bin")
def empty_recycle_bin(args, ctx):
    run_ps("Clear-RecycleBin -Force -ErrorAction SilentlyContinue")
    return ToolResult(True, "Recycle Bin emptied.")


@tool("get_clipboard", "Read the text currently copied to the clipboard.", params={},
      summary=lambda a: "read the clipboard")
def get_clipboard(args, ctx):
    txt = run_ps("Get-Clipboard -Raw")
    return ToolResult(bool(txt), f"Clipboard:\n{txt[:4000]}" if txt else "The clipboard is empty.")


# ── Keyboard automation ──────────────────────────────────────────────────────
@tool("type_text", "Type text into the focused window (or into a given app first), like a human typing. "
      "Use after open_app when the user says 'open notepad and write …'. Supports Hindi too.",
      params={"text": ("string", "Exact text to type"),
              "app": ("string", "Optional app/window to switch to before typing")},
      required=["text"], summary=lambda a: f"type {len(a.get('text', ''))} characters")
def type_text(args, ctx):
    app = (args.get("app") or "").strip()
    if app:
        from tools.apps import APPS, resolve_alias
        alias = resolve_alias(app)
        images = [APPS[alias][1]] if alias and APPS[alias][1] else []
        title = ""
        for _ in range(4):                     # app may still be starting (up to ~6 s)
            title = focus_window(app, images)
            if title:
                break
            time.sleep(1.5)
        if not title:
            return ToolResult(False, f"I couldn't find an open {app} window, so I didn't type anything "
                                     f"(otherwise it would have gone into the wrong app).")
    time.sleep(0.8)
    text = args.get("text", "")
    # Text boxes like Notepad's get the words inserted (Notepad's autocorrect garbled key-by-key Hinglish);
    # other apps (VS Code, browsers, terminals) are typed into key by key.
    if not insert_text(text):
        _type(text)
    return ToolResult(True, "Typed it.")


@tool("press_keys", "Press a keyboard shortcut, e.g. 'ctrl+s', 'alt+tab', 'win+e', 'enter', 'ctrl+shift+esc'.",
      params={"keys": ("string", "Key combo joined with +"), "times": ("integer", "How many times")},
      required=["keys"], summary=lambda a: f"press {a.get('keys')}")
def press(args, ctx):
    press_keys(args.get("keys", ""), int(args.get("times") or 1))
    return ToolResult(True, f"Pressed {args.get('keys')}.")


# ── Terminal / Python (guarded by the security policy) ───────────────────────
def _clip(s: str, n: int = 3000) -> str:
    s = (s or "").strip()
    return s if len(s) <= n else s[:n] + f"\n…[{len(s) - n} more characters]"


@tool("run_command", "Run a Windows terminal command (cmd or PowerShell) and return its output. "
      "Read-only commands run directly; anything that changes the system asks the user first.",
      params={"command": ("string", "The command")}, risk=CONFIRM, summary=lambda a: f"run: {a.get('command')}")
def run_command(args, ctx):
    cmd = args.get("command", "").strip()
    if not IS_WINDOWS:
        argv = ["bash", "-lc", cmd]
    elif re.match(r"^(get|set|new|remove|test|start|stop|invoke|select|where)-\w+", cmd, re.IGNORECASE) \
            or cmd.lower().startswith("powershell"):
        ps = re.sub(r"^powershell(\.exe)?\s+(-command\s+)?", "", cmd, flags=re.I)
        argv = ["powershell", "-NoProfile", "-Command",
                "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; " + ps]
    else:
        argv = ["cmd", "/c", "chcp 65001 >nul & " + cmd]     # UTF-8 output so non-English text isn't garbled
    si = None
    if IS_WINDOWS:
        # Hidden window instead of CREATE_NO_WINDOW: the child then shares AKASHA's console
        # (UTF-8 via the launcher's chcp 65001), so 'chcp 65001' above actually takes effect.
        si = subprocess.STARTUPINFO()
        si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        si.wShowWindow = 0
    try:
        r = subprocess.run(argv, capture_output=True, timeout=30, cwd=config.HOME, startupinfo=si)
    except subprocess.TimeoutExpired:
        return ToolResult(False, "The command timed out after 30 seconds (interactive commands aren't supported).")
    stdout, stderr = _decode(r.stdout), _decode(r.stderr)
    out = _clip(stdout + (("\n" + stderr) if stderr.strip() else ""))
    return ToolResult(r.returncode == 0, f"Exit code {r.returncode}\n{out or '(no output)'}")


def _decode(b: bytes) -> str:
    """Console output is UTF-8 when chcp 65001 worked, otherwise the OEM code page (e.g. cp437)."""
    if not b:
        return ""
    try:
        return b.decode("utf-8")
    except UnicodeDecodeError:
        enc = "mbcs"
        if IS_WINDOWS:
            import ctypes
            enc = f"cp{ctypes.windll.kernel32.GetOEMCP()}"
        return b.decode(enc, errors="replace")


@tool("execute_python", "Run a short Python script and return its printed output (calculations, data work, "
      "file processing). Asks the user first.",
      params={"code": ("string", "Python code. Use print() for output.")}, risk=CONFIRM,
      summary=lambda a: "run this Python code:\n" + a.get("code", "")[:400])
def execute_python(args, ctx):
    code = args.get("code", "")
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False, encoding="utf-8") as f:
        f.write(code)
        tmp = f.name
    try:
        r = subprocess.run([sys.executable, tmp], capture_output=True, text=True, timeout=45,
                           cwd=tempfile.gettempdir(), creationflags=CREATE_NO_WINDOW,
                           encoding="utf-8", errors="replace")
        out = _clip((r.stdout or "") + (("\n" + r.stderr) if r.stderr else ""))
        return ToolResult(r.returncode == 0, out or "(no output)")
    except subprocess.TimeoutExpired:
        return ToolResult(False, "Script timed out after 45 seconds.")
    finally:
        try:
            os.unlink(tmp)
        except OSError:
            pass
