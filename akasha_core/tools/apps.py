"""
AKASHA — App control: open / close / focus apps, open URLs.

Open strategy (no "Windows cannot find…" error popups during the demo):
  1. URL / URI scheme            → os.startfile
  2. Known alias (chrome, vscode…) → App Paths registry → PATH → URI
  3. Start Menu apps (Get-StartApps) with fuzzy matching (Store apps too)
  4. Otherwise say honestly it isn't installed.
"""

import difflib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import webbrowser

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tools.base import tool, ToolResult, SAFE
from tools.winapi import IS_WINDOWS, CREATE_NO_WINDOW, focus_window, close_windows, run_ps

# alias → (launch target, process image for closing)
APPS = {
    "chrome":             ("chrome", "chrome.exe"),
    "google chrome":      ("chrome", "chrome.exe"),
    "edge":               ("msedge", "msedge.exe"),
    "microsoft edge":     ("msedge", "msedge.exe"),
    "firefox":            ("firefox", "firefox.exe"),
    "brave":              ("brave", "brave.exe"),
    "opera":              ("opera", "opera.exe"),
    "notepad":            ("notepad", "notepad.exe"),
    "wordpad":            ("wordpad", "wordpad.exe"),
    "word":               ("winword", "WINWORD.EXE"),
    "ms word":            ("winword", "WINWORD.EXE"),
    "excel":              ("excel", "EXCEL.EXE"),
    "powerpoint":         ("powerpnt", "POWERPNT.EXE"),
    "ppt":                ("powerpnt", "POWERPNT.EXE"),
    "outlook":            ("outlook", "OUTLOOK.EXE"),
    "teams":              ("msteams:", "ms-teams.exe"),
    "vscode":             ("code", "Code.exe"),
    "vs code":            ("code", "Code.exe"),
    "visual studio code": ("code", "Code.exe"),
    "code":               ("code", "Code.exe"),
    "cmd":                ("cmd", "cmd.exe"),
    "command prompt":     ("cmd", "cmd.exe"),
    "powershell":         ("powershell", "powershell.exe"),
    "terminal":           ("wt", "WindowsTerminal.exe"),
    "calculator":         ("calc", "CalculatorApp.exe"),
    "calc":               ("calc", "CalculatorApp.exe"),
    "settings":           ("ms-settings:", "SystemSettings.exe"),
    "control panel":      ("control", None),
    "task manager":       ("taskmgr", "Taskmgr.exe"),
    "file explorer":      ("explorer", None),
    "explorer":           ("explorer", None),
    "files":              ("explorer", None),
    "paint":              ("mspaint", "mspaint.exe"),
    "snipping tool":      ("ms-screenclip:", "SnippingTool.exe"),
    "camera":             ("microsoft.windows.camera:", "WindowsCamera.exe"),
    "spotify":            ("spotify:", "Spotify.exe"),
    "vlc":                ("vlc", "vlc.exe"),
    "media player":       ("wmplayer", "wmplayer.exe"),
    "photos":             ("ms-photos:", "Photos.exe"),
    "whatsapp":           ("whatsapp:", "WhatsApp.exe"),
    "telegram":           ("tg://", "Telegram.exe"),
    "discord":            ("discord:", "Discord.exe"),
    "zoom":               ("zoommtg://", "Zoom.exe"),
    "steam":              ("steam://", "steam.exe"),
    "obs":                ("obs64", "obs64.exe"),
    "clock":              ("ms-clock:", "Time.exe"),
    "alarms":             ("ms-clock:", "Time.exe"),
    "store":              ("ms-windows-store:", "WinStore.App.exe"),
    "mail":               ("outlookmail:", "olk.exe"),
}

WEBSITES = {
    "youtube": "https://www.youtube.com", "google": "https://www.google.com",
    "gmail": "https://mail.google.com", "github": "https://github.com",
    "instagram": "https://www.instagram.com", "chatgpt": "https://chat.openai.com",
    "linkedin": "https://www.linkedin.com", "netflix": "https://www.netflix.com",
    "amazon": "https://www.amazon.in", "flipkart": "https://www.flipkart.com",
    "whatsapp web": "https://web.whatsapp.com", "maps": "https://maps.google.com",
    "twitter": "https://x.com", "x": "https://x.com", "wikipedia": "https://www.wikipedia.org",
}

_start_apps = None


def _is_url(s: str) -> bool:
    return bool(re.match(r"^(https?://|www\.)", s)) or bool(re.match(r"^[\w-]+(\.[\w-]+)+(/.*)?$", s) and " " not in s
                                                            and s.split(".")[-1].split("/")[0] in
                                                            ("com", "in", "org", "net", "io", "dev", "ai", "co", "edu", "gov"))


def _app_path(exe: str):
    """Look up HKLM/HKCU App Paths (where chrome.exe, winword.exe etc. register)."""
    if not IS_WINDOWS:
        return None
    import winreg
    name = exe if exe.lower().endswith(".exe") else exe + ".exe"
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(hive, rf"Software\Microsoft\Windows\CurrentVersion\App Paths\{name}") as k:
                val, _ = winreg.QueryValueEx(k, "")
                if val and os.path.exists(val.strip('"')):
                    return val.strip('"')
        except OSError:
            continue
    return None


def start_menu_apps(refresh: bool = False) -> list:
    global _start_apps
    if _start_apps is None or refresh:
        try:
            out = run_ps("Get-StartApps | Select-Object Name, AppID | ConvertTo-Json -Compress", timeout=25)
            data = json.loads(out) if out else []
            _start_apps = data if isinstance(data, list) else [data]
        except Exception:
            _start_apps = []
    return _start_apps


def _best_start_app(name: str):
    apps = start_menu_apps()
    name_l = name.lower().strip()
    if not apps:
        return None
    exact = [a for a in apps if a["Name"].lower() == name_l]
    if exact:
        return exact[0]
    words = name_l.split()
    contains = [a for a in apps if all(w in a["Name"].lower() for w in words)]
    if contains:
        return sorted(contains, key=lambda a: len(a["Name"]))[0]
    scored = sorted(((difflib.SequenceMatcher(None, name_l, a["Name"].lower()).ratio(), a) for a in apps),
                    key=lambda x: x[0], reverse=True)
    if scored and scored[0][0] >= 0.72:
        return scored[0][1]
    return None


def scheme_registered(target: str) -> bool:
    """True if a URI scheme like 'spotify:' has an app registered (avoids Windows' 'get an app' popup)."""
    if not IS_WINDOWS:
        return False
    scheme = target.split(":", 1)[0]
    if scheme in ("http", "https", "ms-settings", "ms-photos", "ms-clock", "ms-screenclip", "ms-windows-store"):
        return True
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, scheme) as k:
            winreg.QueryValueEx(k, "URL Protocol")
            return True
    except OSError:
        return False


def resolve_alias(name: str):
    """Fuzzy-match a spoken/typoed app name to a known alias ('chorme' → 'chrome')."""
    n = name.lower().strip()
    if n in APPS:
        return n
    match = difflib.get_close_matches(n, APPS.keys(), n=1, cutoff=0.8)
    return match[0] if match else None


def open_target(name: str) -> ToolResult:
    name = (name or "").strip().strip('"').strip("'")
    if not name:
        return ToolResult(False, "Which app should I open?")
    low = name.lower()

    if low in WEBSITES:
        webbrowser.open(WEBSITES[low])
        return ToolResult(True, f"Opened {name.title()} in your browser.")
    if _is_url(low) or re.match(r"^[a-z][\w+.-]*:", low) and not re.match(r"^[a-z]:\\", low):
        url = name if re.match(r"^[a-z][\w+.-]*:", low) else "https://" + name
        if IS_WINDOWS:
            if not url.startswith("http") and not scheme_registered(url):
                return ToolResult(False, f"No app on this PC can open '{name}'.")
            os.startfile(url)
        else:
            webbrowser.open(url)
        return ToolResult(True, f"Opened {name}.")

    if not IS_WINDOWS:
        return ToolResult(False, "Opening desktop apps only works on Windows.")

    alias = resolve_alias(low)
    if alias:
        target = APPS[alias][0]
        try:
            if target.endswith(":") or "://" in target:
                if scheme_registered(target):
                    os.startfile(target)
                    return ToolResult(True, f"Opening {alias.title()}.")
            else:
                path = _app_path(target) or shutil.which(target)
                if path:
                    os.startfile(path)          # no console flash for .cmd launchers (VS Code), detached from AKASHA
                    return ToolResult(True, f"Opening {alias.title()}.")
        except Exception:
            pass
        low = alias   # fall through to Start Menu search with the clean name

    app = _best_start_app(low) or (_best_start_app(low) if start_menu_apps(refresh=True) else None)
    if app:
        subprocess.Popen(["explorer.exe", f"shell:AppsFolder\\{app['AppID']}"])
        return ToolResult(True, f"Opening {app['Name']}.")
    return ToolResult(False, f"I couldn't find an app called '{name}' on this PC. Is it installed?")


@tool("open_app", "Open an application, website or URL on the user's PC. Examples: 'chrome', 'notepad', "
      "'spotify', 'youtube', 'https://www.youtube.com/results?search_query=lofi'.",
      params={"app_name": ("string", "App name, website name or full URL")},
      summary=lambda a: f"open {a.get('app_name')}")
def open_app(args, ctx):
    return open_target(args.get("app_name", ""))


def _running(image: str) -> bool:
    try:
        import psutil
        return any((p.info["name"] or "").lower() == image.lower() for p in psutil.process_iter(["name"]))
    except ImportError:
        out = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {image}"], capture_output=True, text=True,
                             creationflags=CREATE_NO_WINDOW).stdout
        return image.lower() in out.lower()


def _find_images(name: str) -> list:
    """Process images whose name contains `name` (for apps not in the alias table)."""
    try:
        import psutil
        n = name.lower().replace(" ", "")
        return sorted({p.info["name"] for p in psutil.process_iter(["name"])
                       if p.info["name"] and n in p.info["name"].lower().replace(" ", "")})
    except ImportError:
        return [f"{name}.exe"]


@tool("close_app", "Close an application that is running. Use force=true only if the user says force/kill.",
      params={"app_name": ("string", "App name e.g. chrome, notepad, spotify"),
              "force": ("boolean", "Force kill (may lose unsaved work)")},
      required=["app_name"], summary=lambda a: f"close {a.get('app_name')}")
def close_app(args, ctx):
    if not IS_WINDOWS:
        return ToolResult(False, "Closing apps only works on Windows.")
    name = (args.get("app_name") or "").lower().strip()
    force = bool(args.get("force"))
    alias = resolve_alias(name)
    if alias in ("explorer", "file explorer", "files"):
        return ToolResult(False, "I won't kill Explorer — that would take down your taskbar too. "
                                 "Close the folder window instead.")
    images = [APPS[alias][1]] if alias and APPS[alias][1] else _find_images(name)
    images = [i for i in images if i and _running(i)]
    if not images:
        # Store apps (e.g. Settings on newer Windows builds) may show a window with no matching process
        # image — close the window by its title instead.
        hint = alias or name
        if close_windows([], title_hint=hint):
            time.sleep(1.5)
            from tools.winapi import list_windows
            if not any(hint in t.lower() for _, t in list_windows()):
                return ToolResult(True, f"Closed {name.title()}.")
            return ToolResult(False, f"I asked {name.title()} to close, but its window is still open.")
        return ToolResult(False, f"{name.title()} isn't running.")
    if force:
        for img in images:
            subprocess.run(["taskkill", "/F", "/IM", img], capture_output=True, text=True,
                           creationflags=CREATE_NO_WINDOW)
    else:
        # Like clicking X on its windows (also works for Store apps such as Calculator, whose
        # window belongs to ApplicationFrameHost.exe and ignores 'taskkill /IM CalculatorApp.exe').
        asked = close_windows(images, title_hint=alias or name)
        if not asked:
            for img in images:
                subprocess.run(["taskkill", "/IM", img], capture_output=True, text=True,
                               creationflags=CREATE_NO_WINDOW)
    deadline = time.time() + (3 if force else 6)            # Win11 Notepad/Store apps take a few seconds
    while time.time() < deadline and any(_running(i) for i in images):
        time.sleep(0.3)
    still = [i for i in images if _running(i)]
    if still and not force:
        return ToolResult(False, f"I asked {name.title()} to close, but it's still open — it may be waiting "
                                 f"for you to save something. Say 'force close {name}' to kill it "
                                 f"(unsaved work would be lost).")
    if still:
        return ToolResult(False, f"Couldn't close {name.title()} (it may need admin rights).")
    return ToolResult(True, f"Closed {name.title()}.")


@tool("focus_app", "Switch to / bring to front a window that is already open.",
      params={"app_name": ("string", "Part of the window title, e.g. 'chrome', 'notepad'")},
      summary=lambda a: f"switch to {a.get('app_name')}")
def focus_app(args, ctx):
    title = focus_window(args.get("app_name", ""))
    if title:
        return ToolResult(True, f"Switched to {title}.")
    return ToolResult(False, f"No open window matches '{args.get('app_name')}'.")


@tool("search_in_browser", "Open a Google or YouTube search in the browser (when the user wants to SEE results).",
      params={"query": ("string", "What to search"),
              "site": ("string", "google or youtube", ["google", "youtube"])},
      required=["query"], summary=lambda a: f"search {a.get('site', 'google')} for {a.get('query')}")
def search_in_browser(args, ctx):
    import urllib.parse
    q = urllib.parse.quote_plus(args.get("query", ""))
    site = (args.get("site") or "google").lower()
    url = (f"https://www.youtube.com/results?search_query={q}" if site == "youtube"
           else f"https://www.google.com/search?q={q}")
    webbrowser.open(url)
    return ToolResult(True, f"Searching {site.title()} for '{args.get('query')}'.")


@tool("play_youtube", "Play the top YouTube video for a query (e.g. 'play kesariya song').",
      params={"query": ("string", "Song or video to play")}, summary=lambda a: f"play {a.get('query')} on YouTube")
def play_youtube(args, ctx):
    import urllib.parse
    import urllib.request
    q = args.get("query", "")
    try:
        req = urllib.request.Request("https://www.youtube.com/results?search_query=" + urllib.parse.quote_plus(q),
                                     headers={"User-Agent": "Mozilla/5.0"})
        html = urllib.request.urlopen(req, timeout=6).read().decode("utf-8", "ignore")
        m = re.search(r'"videoId":"([\w-]{11})"', html)
        if m:
            webbrowser.open(f"https://www.youtube.com/watch?v={m.group(1)}")
            return ToolResult(True, f"Playing '{q}' on YouTube.")
    except Exception:
        pass
    webbrowser.open("https://www.youtube.com/results?search_query=" + urllib.parse.quote_plus(q))
    return ToolResult(True, f"Couldn't grab the top video directly, so I opened YouTube results for '{q}'.")
