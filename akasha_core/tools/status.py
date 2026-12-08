"""
AKASHA — Windows Update check and the Jarvis-style status report.

Live 8 Dec 2026: "check whether my windows updates are ready to install" made the LLM ask to run
`Get-ChildItem C:\\Windows\\SoftwareDistribution\\Download …` and then read out a folder hash. Windows has a real
API for this: the Windows Update Agent COM objects. `check_windows_update` asks it (read-only: it never downloads
or installs anything), and `status_report` ("what's the update on my system?") puts battery, CPU/RAM/GPU, disk,
Windows Update, notifications, reminders and weather into one short briefing.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, wait
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tools.base import tool, ToolResult, SAFE
from tools.winapi import IS_WINDOWS, CREATE_NO_WINDOW

# Read-only Windows Update Agent query. Online=$false uses what Windows found at its own last scan (fast, ~5–10 s);
# Online=$true asks Microsoft's servers now (can take a minute or two). Nothing is downloaded or installed.
_WU_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
$o = [ordered]@{ ok = $true; updates = @(); reboot = $null; last_search = $null; last_install = $null; err = '' }
try {
  $s = New-Object -ComObject Microsoft.Update.Session
  $q = $s.CreateUpdateSearcher()
  $q.Online = $__ONLINE__
  $r = $q.Search("IsInstalled=0 and IsHidden=0")
  foreach ($u in $r.Updates) {
    $o.updates += [ordered]@{ title = $u.Title; downloaded = [bool]$u.IsDownloaded;
      kb = ($u.KBArticleIDs -join ','); severity = "$($u.MsrcSeverity)";
      category = "$(($u.Categories | Select-Object -First 1).Name)" }
  }
} catch { $o.ok = $false; $o.err = $_.Exception.Message }
try { $o.reboot = [bool](New-Object -ComObject Microsoft.Update.SystemInfo).RebootRequired } catch {}
try {
  $a = (New-Object -ComObject Microsoft.Update.AutoUpdate).Results
  if ($a.LastSearchSuccessDate) { $o.last_search = $a.LastSearchSuccessDate.ToLocalTime().ToString('yyyy-MM-dd HH:mm') }
  if ($a.LastInstallationSuccessDate) { $o.last_install = $a.LastInstallationSuccessDate.ToLocalTime().ToString('yyyy-MM-dd HH:mm') }
} catch {}
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$o | ConvertTo-Json -Depth 4 -Compress
"""

WU_CACHE_SECONDS = 30 * 60
_wu_cache = {"t": 0.0, "data": None, "online": False}
_wu_lock = threading.Lock()


def windows_update_status(online: bool = False, max_age: float = WU_CACHE_SECONDS) -> dict:
    """{'ok', 'updates': [{title, downloaded, kb, severity, category}], 'reboot', 'last_search', 'last_install', 'err'}"""
    with _wu_lock:
        c = _wu_cache
        if c["data"] is not None and time.time() - c["t"] < max_age and (c["online"] or not online):
            return c["data"]
        if not IS_WINDOWS:
            return {"ok": False, "updates": [], "err": "Windows Update only exists on Windows."}
        script = _WU_SCRIPT.replace("$__ONLINE__", "$true" if online else "$false")
        try:
            r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script],
                               capture_output=True, timeout=180 if online else 60, creationflags=CREATE_NO_WINDOW)
            out = (r.stdout or b"").decode("utf-8", "replace").strip()
            data = json.loads(out[out.find("{"):]) if "{" in out else {"ok": False, "err": "no answer"}
        except subprocess.TimeoutExpired:
            data = {"ok": False, "err": "Windows Update didn't answer in time"}
        except Exception as e:
            data = {"ok": False, "err": f"{e.__class__.__name__}: {e}"}
        ups = data.get("updates") or []
        data["updates"] = [ups] if isinstance(ups, dict) else list(ups)   # one update → PowerShell gives an object
        if data.get("ok"):
            _wu_cache.update(t=time.time(), data=data, online=online)
        return data


def _short_title(title: str) -> str:
    t = re.sub(r"\s*\((?:KB\d+|[\d.]+)\)", "", title or "").strip()   # "(KB5032190)", "(10.1.2.321)"
    t = re.sub(r"^\d{4}-\d{2}\s+", "", t)                 # "2026-12 Cumulative Update …" → "Cumulative Update …"
    t = re.sub(r"\s+(?:COMPUTER\s+)?(?:INC|Inc|Corporation|Corp|Ltd|LTD|Co)\.?(?=\s)", "", t)   # "ASUSTeK COMPUTER INC."
    return t[:70] + ("…" if len(t) > 70 else "")


def _when(stamp: str) -> str:
    """'2026-12-08 05:30' → 'today at 5:30 AM' / 'yesterday at …' / '5 Dec'."""
    try:
        d = datetime.strptime(stamp, "%Y-%m-%d %H:%M")
    except (TypeError, ValueError):
        return ""
    days = (datetime.now().date() - d.date()).days
    clock = d.strftime("%I:%M %p").lstrip("0")
    if days == 0:
        return f"today at {clock}"
    if days == 1:
        return f"yesterday at {clock}"
    return d.strftime("%d %b").lstrip("0")


def update_summary(d: dict, detailed: bool = False) -> str:
    """What Windows Update says, in plain words (one line, or a list when detailed)."""
    if not d.get("ok"):
        return f"I couldn't read Windows Update ({d.get('err') or 'no answer'})."
    ups = d.get("updates") or []
    ready = [u for u in ups if u.get("downloaded")]
    waiting = [u for u in ups if not u.get("downloaded")]
    restart = " A restart is pending to finish installing updates." if d.get("reboot") else ""
    checked = _when(d.get("last_search"))
    checked = f" (Windows last checked {checked}.)" if checked else ""
    if not ups:
        return "You're up to date — no updates waiting." + restart + ("" if not detailed else checked)
    n = len(ups)
    if not waiting:
        state = "all downloaded and ready to install" if n > 1 else "downloaded and ready to install"
    elif not ready:
        state = "none downloaded yet" if n > 1 else "not downloaded yet"
    else:
        state = f"{len(ready)} ready to install, {len(waiting)} not downloaded yet"
    head = f"{n} update{'s' if n != 1 else ''} waiting, {state}"
    if not detailed:
        names = " and ".join(_short_title(u.get("title")) for u in ups[:2]) + (" …" if n > 2 else "")
        return f"{head} ({names}).{restart}"
    lines = [head + ":"]
    for u in ups[:8]:
        state = "ready to install" if u.get("downloaded") else "not downloaded yet"
        sev = f", {u['severity'].lower()} security fix" if u.get("severity") else ""
        lines.append(f"• {_short_title(u.get('title'))} — {state}{sev}")
    if len(ups) > 8:
        lines.append(f"• … and {len(ups) - 8} more")
    if restart:
        lines.append(restart.strip())
    last = _when(d.get("last_install"))
    if last:
        lines.append(f"Last update installed {last}.")
    if checked:
        lines.append(checked.strip(" ()"))
    lines.append("Say 'open windows update' and I'll open the page where you can install them.")
    return "\n".join(lines)


@tool("check_windows_update", "Check Windows Update: which updates are waiting, whether they're downloaded and "
      "ready to install, and whether a restart is pending. Read-only. action='open' opens the Windows Update page in "
      "Settings so the user can install. online=true asks Microsoft's servers now (slow, 1–2 minutes).",
      params={"action": ("string", "check (default) or open", ["check", "open"]),
              "online": ("boolean", "Search online now instead of using Windows' last scan (slow)")},
      required=[], summary=lambda a: "open Windows Update in Settings" if a.get("action") == "open"
      else "check Windows Update")
def check_windows_update(args, ctx):
    if (args.get("action") or "check") == "open":
        if not IS_WINDOWS:
            return ToolResult(False, "Windows Update only exists on Windows.")
        os.startfile("ms-settings:windowsupdate")
        return ToolResult(True, "Opened Windows Update in Settings — click 'Download & install' or 'Restart now' "
                                "there. (Installing is your call, so I don't press those buttons myself.)")
    online = bool(args.get("online"))
    if ctx:
        ctx.event("status", "Asking Windows Update" + (" online — this can take a minute…" if online else "…"))
    d = windows_update_status(online=online, max_age=0 if online else WU_CACHE_SECONDS)
    return ToolResult(bool(d.get("ok")), update_summary(d, detailed=True), {"windows_update": d})


# ── Status report ────────────────────────────────────────────────────────────
def _gpu_temp():
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=temperature.gpu,utilization.gpu",
                              "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=3,
                             creationflags=CREATE_NO_WINDOW).stdout.strip()
        temp, util = [int(float(x)) for x in out.splitlines()[0].split(",")[:2]]
        return temp, util
    except Exception:
        return None


def _hardware() -> dict:
    import psutil
    h = {"cpu": psutil.cpu_percent(interval=0.5), "ram": psutil.virtual_memory().percent}
    disk = shutil.disk_usage("C:\\" if IS_WINDOWS else "/")
    h["disk_free_gb"], h["disk_pct"] = disk.free / 1024 ** 3, disk.used / disk.total * 100
    bat = psutil.sensors_battery() if hasattr(psutil, "sensors_battery") else None
    if bat:
        h["battery"], h["plugged"] = bat.percent, bat.power_plugged
    g = _gpu_temp()
    if g:
        h["gpu_temp"], h["gpu_load"] = g
    return h


def _notifications() -> dict:
    from tools.communication import read_windows_notifications
    items = read_windows_notifications(30, since_minutes=12 * 60)
    by_app = {}
    for n in items:
        by_app[n["app"]] = by_app.get(n["app"], 0) + 1
    return {"count": len(items), "apps": sorted(by_app.items(), key=lambda kv: -kv[1])[:3]}


def _reminders() -> list:
    from tools.communication import _reminders as live
    now = datetime.now()
    return sorted((r for r in live if r["when"] > now and r["timer"].is_alive()), key=lambda r: r["when"])


def _weather(ctx) -> str:
    from tools.base import execute
    res = execute("get_weather", {}, ctx)
    return res.output.strip() if res.ok else ""


def status_report_text(ctx=None, hindi: bool = False, name: str = "", budget: float = 14.0) -> str:
    """Gather everything at the same time; whatever isn't back within `budget` seconds is left out (and said so)."""
    jobs = {"hw": _hardware, "notes": _notifications, "rem": _reminders}
    if IS_WINDOWS:
        jobs["wu"] = windows_update_status
        jobs["weather"] = lambda: _weather(ctx)
    pool = ThreadPoolExecutor(max_workers=len(jobs))
    futs = {k: pool.submit(f) for k, f in jobs.items()}
    wait(list(futs.values()), timeout=budget)
    pool.shutdown(wait=False)
    got = {}
    for k, f in futs.items():
        if f.done() and not f.exception():
            got[k] = f.result()

    lines, warn = [], []
    hw = got.get("hw")
    if hw:
        if "battery" in hw:
            b = hw["battery"]
            state = "plugged in" if hw["plugged"] else "on battery"
            lines.append(f"🔋 Battery {b:.0f}%, {state}")
            if b < 20 and not hw["plugged"]:
                warn.append("battery is low — plug in soon")
        perf = f"⚡ CPU {hw['cpu']:.0f}% · RAM {hw['ram']:.0f}% used"
        if "gpu_temp" in hw:
            perf += f" · GPU {hw['gpu_temp']}°C"
            if hw["gpu_temp"] >= 85:
                warn.append(f"GPU is hot ({hw['gpu_temp']}°C)")
        lines.append(perf)
        if hw["ram"] >= 90:
            warn.append("RAM is almost full")
        lines.append(f"💾 C: drive {hw['disk_free_gb']:.0f} GB free")
        if hw["disk_pct"] >= 90:
            warn.append("C: drive is nearly full")
    wu = got.get("wu")
    if wu:
        lines.append("🪟 Windows Update: " + update_summary(wu))
        if wu.get("reboot"):
            warn.append("restart to finish installing updates")
    elif "wu" in jobs:
        lines.append("🪟 Windows Update: still checking — ask me 'check windows update' in a moment.")
    notes = got.get("notes")
    if notes is not None:
        if notes["count"]:
            apps = ", ".join(f"{a} {n}" for a, n in notes["apps"])
            lines.append(f"🔔 {notes['count']} notification{'s' if notes['count'] != 1 else ''} in the last 12 hours"
                         + (f" ({apps})" if apps else "") + " — say 'read my notifications' for details")
        else:
            lines.append("🔔 No new notifications")
    rem = got.get("rem")
    if rem is not None:
        if rem:
            nxt = rem[0]
            lines.append(f"⏰ {len(rem)} reminder{'s' if len(rem) != 1 else ''} pending — next at "
                         f"{nxt['when'].strftime('%I:%M %p').lstrip('0')}: {nxt['message']}")
        else:
            lines.append("⏰ No reminders pending")
    if got.get("weather"):
        lines.append("🌤 " + got["weather"])

    who = f", {name}" if name else ""
    if hindi:
        head = f"Ye raha system ka update{who}:"
        tail = ("Dhyaan do: " + "; ".join(warn) + ".") if warn else "Sab kuch theek chal raha hai. ✅"
    else:
        head = f"Here's your system update{who}:"
        tail = ("Heads-up: " + "; ".join(warn) + ".") if warn else "All systems normal. ✅"
    return "\n".join([head] + lines + [tail])


@tool("status_report", "A short Jarvis-style status update of the PC: battery, CPU/RAM/GPU, disk, Windows Update, "
      "notifications, reminders and weather. Use for 'what's the update', 'status report', 'how is my system'.",
      params={}, required=[], summary=lambda a: "give a system status update")
def status_report(args, ctx):
    p = getattr(ctx, "pipeline", None)
    name = ""
    try:
        name = p.memory.get_nickname() or ""
    except Exception:
        pass
    if ctx:
        ctx.event("status", "Checking your system…")
    hindi = getattr(p, "last_lang", "") == "hindi"
    return ToolResult(True, status_report_text(ctx, hindi=hindi, name=name))
