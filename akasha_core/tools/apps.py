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
import config
from tools.base import tool, ToolResult, SAFE
from tools.winapi import (IS_WINDOWS, CREATE_NO_WINDOW, focus_window, close_windows, run_ps,
                          window_snapshot, focus_later)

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

BROWSERS = {"chrome": "chrome", "google chrome": "chrome", "brave": "brave", "edge": "msedge",
            "microsoft edge": "msedge", "firefox": "firefox", "opera": "opera"}
BROWSER_RX = r"(google chrome|chrome|brave|microsoft edge|edge|firefox|opera)"
# words that appear in each app's window title (used to bring it to the front)
WINDOW_HINTS = {"chrome": "chrome", "msedge": "edge", "brave": "brave", "firefox": "firefox", "opera": "opera",
                "notepad": "notepad", "code": "visual studio code", "calc": "calculator", "winword": "word",
                "excel": "excel", "powerpnt": "powerpoint", "spotify:": "spotify", "whatsapp:": "whatsapp",
                "ms-settings:": "settings", "explorer": "file explorer", "taskmgr": "task manager",
                "mspaint": "paint", "cmd": "cmd.exe", "powershell": "powershell", "wt": "terminal",
                "discord:": "discord", "telegram:": "telegram", "vlc": "vlc", "obs64": "obs"}

_start_apps = None


def browser_exe(name: str):
    """Path to an installed browser's exe ('brave' → C:\\…\\brave.exe), or None."""
    target = BROWSERS.get((name or "").lower().strip())
    if not target or not IS_WINDOWS:
        return None
    path = _app_path(target) or shutil.which(target)
    if path:
        return path
    sub = {"chrome": r"Google\Chrome\Application\chrome.exe",
           "brave": r"BraveSoftware\Brave-Browser\Application\brave.exe",
           "msedge": r"Microsoft\Edge\Application\msedge.exe",
           "firefox": r"Mozilla Firefox\firefox.exe", "opera": r"Opera\opera.exe"}.get(target)
    for base in (os.environ.get("PROGRAMFILES", ""), os.environ.get("PROGRAMFILES(X86)", ""),
                 os.environ.get("LOCALAPPDATA", "")):
        cand = os.path.join(base, sub) if base and sub else ""
        if cand and os.path.exists(cand):
            return cand
    return None


def preferred_browser(ctx=None, explicit: str = None) -> str:
    """The browser the user named now, or the one they used last in this session, or ''."""
    b = (explicit or "").lower().strip()
    pipe = getattr(ctx, "pipeline", None)
    if b in BROWSERS:
        if pipe is not None:
            pipe.browser = b                     # remember for the rest of the session
        return b
    return (getattr(pipe, "browser", "") or config.DEFAULT_BROWSER or "").lower()


def open_url(url: str, browser: str = "") -> str:
    """Open a URL in the named browser (or the default one). Returns the browser label used."""
    exe = browser_exe(browser) if browser else None
    before = window_snapshot()
    if exe:
        subprocess.Popen([exe, url], creationflags=CREATE_NO_WINDOW)
        label = browser.title()
        focus_later([WINDOW_HINTS.get(BROWSERS[browser.lower()], browser)], before)
    else:
        webbrowser.open(url)
        label = "your browser"
        focus_later(["chrome", "edge", "brave", "firefox", "opera"], before)
    return label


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


def open_target(name: str, browser: str = "") -> ToolResult:
    name = (name or "").strip().strip('"').strip("'")
    if not name:
        return ToolResult(False, "Which app should I open?")
    low = name.lower()
    if re.match(r"^my\s+", low) and IS_WINDOWS:   # "my games" → prefer a folder with (almost) that exact name
        from tools.files import find_folders, open_path
        mine = find_folders(low, min_score=0.97)
        if mine:
            return open_path(mine[0])
    low = re.sub(r"^(?:the|my)\s+", "", low)

    if low in WEBSITES:
        where = open_url(WEBSITES[low], browser)
        return ToolResult(True, f"Opened {low.title()} in {where}.")
    if _is_url(low) or re.match(r"^[a-z][\w+.-]*:", low) and not re.match(r"^[a-z]:\\", low):
        url = name if re.match(r"^[a-z][\w+.-]*:", low) else "https://" + name
        if url.startswith("http"):
            where = open_url(url, browser)
            return ToolResult(True, f"Opened {name} in {where}.")
        if IS_WINDOWS:
            if not scheme_registered(url):
                return ToolResult(False, f"No app on this PC can open '{name}'.")
            os.startfile(url)
            return ToolResult(True, f"Opened {name}.")
        return ToolResult(False, "Opening apps only works on Windows.")
    if browser:                                   # "open cricket score in brave" → search it there
        import urllib.parse
        where = open_url("https://www.google.com/search?q=" + urllib.parse.quote_plus(name), browser)
        return ToolResult(True, f"Searched Google for '{name}' in {where}.")

    if not IS_WINDOWS:
        return ToolResult(False, "Opening desktop apps only works on Windows.")

    before = window_snapshot()
    alias = resolve_alias(low)
    if alias:
        target = APPS[alias][0]
        hint = WINDOW_HINTS.get(target, alias)
        try:
            if target.endswith(":") or "://" in target:
                if scheme_registered(target):
                    os.startfile(target)
                    focus_later([hint], before)
                    return ToolResult(True, f"Opening {alias.title()}.")
            else:
                path = _app_path(target) or shutil.which(target)
                if path:
                    os.startfile(path)          # no console flash for .cmd launchers (VS Code), detached from AKASHA
                    focus_later([hint], before)
                    return ToolResult(True, f"Opening {alias.title()}.")
        except Exception:
            pass
        low = alias   # fall through to Start Menu search with the clean name

    app = _best_start_app(low) or (_best_start_app(low) if start_menu_apps(refresh=True) else None)
    if app:
        subprocess.Popen(["explorer.exe", f"shell:AppsFolder\\{app['AppID']}"])
        focus_later([app["Name"].lower().split()[0]], before)
        return ToolResult(True, f"Opening {app['Name']}.")

    # Not an app — maybe it's a folder ("open my games", "open AKASHA_Repo")
    from tools.files import find_folders, open_path
    folders = find_folders(name)
    if folders:
        return open_path(folders[0], before)
    return ToolResult(False, f"I couldn't find an app or folder called '{name}' on this PC. Is it installed?")


@tool("open_app", "Open an application, website or URL on the user's PC. Examples: 'chrome', 'notepad', "
      "'spotify', 'youtube', 'https://www.youtube.com/results?search_query=lofi'.",
      params={"app_name": ("string", "App name, website name or full URL"),
              "browser": ("string", "Optional browser to use for websites: chrome, brave, edge, firefox")},
      required=["app_name"], summary=lambda a: f"open {a.get('app_name')}")
def open_app(args, ctx):
    return open_target(args.get("app_name", ""), preferred_browser(ctx, args.get("browser")))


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
              "site": ("string", "google or youtube", ["google", "youtube"]),
              "browser": ("string", "Optional browser: chrome, brave, edge, firefox")},
      required=["query"], summary=lambda a: f"search {a.get('site', 'google')} for {a.get('query')}")
def search_in_browser(args, ctx):
    import urllib.parse
    query = (args.get("query") or "").strip()
    q = urllib.parse.quote_plus(query)
    site = (args.get("site") or "google").lower()
    url = (f"https://www.youtube.com/results?search_query={q}" if site == "youtube"
           else f"https://www.google.com/search?q={q}")
    where = open_url(url, preferred_browser(ctx, args.get("browser")))
    return ToolResult(True, f"Searching {site.title()} for '{query}' in {where}.")


def youtube_top_video(q: str):
    import urllib.parse
    import urllib.request
    req = urllib.request.Request("https://www.youtube.com/results?search_query=" + urllib.parse.quote_plus(q),
                                 headers={"User-Agent": "Mozilla/5.0", "Accept-Language": "en-US,en;q=0.9"})
    html = urllib.request.urlopen(req, timeout=6).read().decode("utf-8", "ignore")
    m = re.search(r'"videoRenderer":\{"videoId":"([\w-]{11})"', html) or re.search(r'"videoId":"([\w-]{11})"', html)
    return m.group(1) if m else None


@tool("play_youtube", "Play the top YouTube video for a query (e.g. 'play kesariya song').",
      params={"query": ("string", "Song or video to play"),
              "browser": ("string", "Optional browser: chrome, brave, edge, firefox")},
      required=["query"], summary=lambda a: f"play {a.get('query')} on YouTube")
def play_youtube(args, ctx):
    import urllib.parse
    q = args.get("query", "")
    browser = preferred_browser(ctx, args.get("browser"))
    try:
        vid = youtube_top_video(q)
        if vid:
            where = open_url(f"https://www.youtube.com/watch?v={vid}", browser)
            return ToolResult(True, f"Playing '{q}' on YouTube in {where}.")
    except Exception:
        pass
    where = open_url("https://www.youtube.com/results?search_query=" + urllib.parse.quote_plus(q), browser)
    return ToolResult(True, f"Couldn't grab the top video directly, so I opened YouTube results for '{q}' in {where}.")
