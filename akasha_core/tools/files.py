"""
AKASHA — File system tools: find, open, read, save, delete (to Recycle Bin), list.

find_file uses the Windows Search index first (instant), then falls back to a
time-boxed walk of your folders, ranked by name match and recency.
"""

import difflib
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config
from tools.base import tool, ToolResult, SAFE, CONFIRM, friendly_name, short_dir
from tools.winapi import IS_WINDOWS, run_ps, window_snapshot, focus_later

SKIP_DIRS = {"appdata", "node_modules", ".git", "__pycache__", ".venv", "venv", "site-packages",
             "$recycle.bin", "windows", "program files", "program files (x86)", "programdata",
             ".cache", ".gradle", ".m2", ".nuget", "system volume information", "chroma_db", ".idea"}

TEXT_EXT = {".txt", ".md", ".py", ".js", ".ts", ".json", ".csv", ".log", ".html", ".css", ".xml",
            ".yaml", ".yml", ".ini", ".cfg", ".java", ".c", ".cpp", ".h", ".cs", ".bat", ".ps1",
            ".sql", ".tsx", ".jsx", ".rs", ".go", ".kt", ".php", ".rb", ".sh", ".toml", ".env.example"}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"}


# ── Known folders (handles OneDrive-redirected Desktop/Documents) ────────────
_SHELL_KEYS = {"desktop": "Desktop", "documents": "Personal", "pictures": "My Pictures",
               "videos": "My Video", "music": "My Music",
               "downloads": "{374DE290-123F-4565-9164-39C4925E467B}"}


def known_folder(name: str) -> str:
    name = name.lower()
    if IS_WINDOWS and name in _SHELL_KEYS:
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as k:
                val, _ = winreg.QueryValueEx(k, _SHELL_KEYS[name])
                path = os.path.expandvars(val)
                if os.path.isdir(path):
                    return path
        except OSError:
            pass
    for cand in (os.path.join(config.HOME, "OneDrive", name.title()), os.path.join(config.HOME, name.title())):
        if os.path.isdir(cand):
            return cand
    return os.path.join(config.HOME, name.title())


def search_roots() -> list:
    roots = [known_folder(n) for n in ("desktop", "downloads", "documents", "pictures", "videos", "music")]
    roots.append(config.HOME)
    if IS_WINDOWS:
        for d in "DEFGH":
            if os.path.isdir(f"{d}:\\"):
                roots.append(f"{d}:\\")
    seen, out = set(), []
    for r in roots:
        if os.path.isdir(r) and r.lower() not in seen:
            seen.add(r.lower())
            out.append(r)
    return out


def _score(query: str, filename: str) -> float:
    q = query.lower().strip()
    f = filename.lower()
    stem = os.path.splitext(f)[0]
    if f == q or stem == q:
        return 1.0
    words = [w for w in re.split(r"[\s_\-.]+", q) if w]
    if words and all(w in f for w in words):
        return 0.85 + (0.1 if f.startswith(words[0]) else 0)
    return difflib.SequenceMatcher(None, q, stem).ratio() * 0.8


def _windows_index_search(query: str, limit: int = 25) -> list:
    if not IS_WINDOWS:
        return []
    safe = re.sub(r"[^\w\s.\-]", "", query).strip()
    if not safe:
        return []
    like = "%" + "%".join(safe.split()) + "%"
    scope = config.HOME.replace("\\", "/")
    ps = (
        "$c = New-Object -ComObject ADODB.Connection; $r = New-Object -ComObject ADODB.Recordset;"
        "$c.Open(\"Provider=Search.CollatorDSO;Extended Properties='Application=Windows';\");"
        f"$r.Open(\"SELECT TOP {limit} System.ItemPathDisplay FROM SYSTEMINDEX WHERE System.FileName LIKE '{like}' "
        f"AND SCOPE='file:{scope}'\", $c);"
        "while(-not $r.EOF){ $r.Fields.Item('System.ItemPathDisplay').Value; $r.MoveNext() }"
    )
    try:
        out = run_ps(ps, timeout=8)
        return [l.strip() for l in out.splitlines() if l.strip() and os.path.exists(l.strip())]
    except Exception:
        return []


def find_files(query: str, limit: int = 10, budget: float = 8.0, folders_too: bool = True) -> list:
    query = query.strip().strip('"').strip("'")
    if not query:
        return []
    candidates = set(_windows_index_search(query))
    if len(candidates) < 3:
        deadline = time.time() + budget
        for root in search_roots():
            for dirpath, dirnames, filenames in os.walk(root):
                if time.time() > deadline:
                    break
                dirnames[:] = [d for d in dirnames if d.lower() not in SKIP_DIRS and not d.startswith(".")]
                names = filenames + (dirnames if folders_too else [])
                for fn in names:
                    if _score(query, fn) >= 0.62:
                        candidates.add(os.path.join(dirpath, fn))
            if time.time() > deadline:
                break
    ranked = []
    for p in candidates:
        try:
            mtime = os.path.getmtime(p)
        except OSError:
            continue
        ranked.append((_score(query, os.path.basename(p)), mtime, p))
    ranked.sort(key=lambda x: (round(x[0], 2), x[1]), reverse=True)
    return [p for _, _, p in ranked[:limit]]


_FOLDER_ALIASES = {"download": "downloads", "downloads": "downloads", "desktop": "desktop",
                   "documents": "documents", "document": "documents", "docs": "documents",
                   "pictures": "pictures", "photos": "pictures", "videos": "videos", "music": "music"}


def find_folders(query: str, limit: int = 5, budget: float = 4.0, max_depth: int = 5, min_score: float = 0.8) -> list:
    """Folders whose name matches `query` ('my games' → Documents\\My Games). Walks folders only — fast."""
    q = (query or "").strip().strip('"').strip("'").lower()
    q = re.sub(r"\s+folder$", "", q).strip()
    if not q:
        return []
    alias = _FOLDER_ALIASES.get(re.sub(r"^(?:my|the)\s+", "", q))
    if alias:
        return [known_folder(alias)]
    queries = [q] + ([re.sub(r"^(?:my|the)\s+", "", q)] if re.match(r"^(?:my|the)\s+", q) else [])
    found = {}
    deadline = time.time() + budget
    for root in search_roots():
        base_depth = root.rstrip("\\/").count(os.sep)
        for dirpath, dirnames, _ in os.walk(root):
            if time.time() > deadline:
                break
            dirnames[:] = [d for d in dirnames if d.lower() not in SKIP_DIRS and not d.startswith((".", "$"))]
            if dirpath.count(os.sep) - base_depth >= max_depth:
                dirnames[:] = []
            for d in dirnames:
                sc = max(_score(x, d) for x in queries)
                dl = d.lower()
                if dl in queries:
                    sc = 1.0
                elif dl.replace(" ", "") in [x.replace(" ", "") for x in queries]:
                    sc = 0.97                        # "mygames" ↔ "My Games"
                if sc >= min_score:
                    full = os.path.join(dirpath, d)
                    found[full] = max(sc, found.get(full, 0))
        if time.time() > deadline or any(v >= 0.97 for v in found.values()):
            break                                    # exact match found in an earlier (likelier) root
    ranked = sorted(found.items(), key=lambda kv: (kv[1], -kv[0].count(os.sep)), reverse=True)
    return [p for p, _ in ranked[:limit]]


def open_path(path: str, before: dict = None) -> ToolResult:
    """Open a file/folder with its default app and bring the new window to the front."""
    if not IS_WINDOWS:
        return ToolResult(False, "Opening files only works on Windows.")
    before = before if before is not None else window_snapshot()
    os.startfile(path)
    name = os.path.basename(path.rstrip("\\/")) or path
    focus_later([name.lower(), os.path.splitext(name)[0].lower()], before)
    if os.path.isdir(path):
        return ToolResult(True, f"Opened the {friendly_name(path)} folder.", {"path": path})
    return ToolResult(True, f"Opened {friendly_name(path)} (from {short_dir(path)}).", {"path": path})


def _remember(ctx, paths):
    if ctx and ctx.pipeline is not None:
        ctx.pipeline.last_files = list(paths)


def resolve_path(text: str, ctx=None):
    """A full path, '~/x', 'desktop/x', a number from the last search ('2'), or a file name."""
    t = (text or "").strip().strip('"').strip("'")
    if not t:
        return None
    last = getattr(getattr(ctx, "pipeline", None), "last_files", None) or []
    m = re.fullmatch(r"(?:#|no\.?\s*|number\s*)?(\d{1,2})(?:st|nd|rd|th)?", t.lower())
    if m and last and 1 <= int(m.group(1)) <= len(last):
        return last[int(m.group(1)) - 1]
    if t.lower() in ("it", "that", "this", "first", "the first one", "pehla", "wo", "woh") and last:
        return last[0]
    t = os.path.expanduser(t)
    if os.path.exists(t):
        return os.path.abspath(t)
    parts = re.split(r"[\\/]", t, maxsplit=1)
    if parts[0].lower() in _SHELL_KEYS and len(parts) == 2:
        p = os.path.join(known_folder(parts[0]), parts[1])
        if os.path.exists(p):
            return p
    if t.lower() in _SHELL_KEYS:
        return known_folder(t)
    hits = find_files(os.path.basename(t), limit=5, budget=5)
    if hits:
        _remember(ctx, hits)
        return hits[0]
    return None


@tool("find_file", "Find files or folders on the PC by (part of) their name.",
      params={"filename": ("string", "File/folder name or keywords, e.g. 'college presentation'")},
      summary=lambda a: f"find '{a.get('filename')}'")
def find_file(args, ctx):
    q = args.get("filename", "")
    hits = find_files(q)
    _remember(ctx, hits)
    if not hits:
        return ToolResult(False, f"No file matching '{q}' found in your user folders or other drives.")
    lines = [f"Found {len(hits)} match(es) for '{q}':"]
    lines += [f"{i}. {p}" for i, p in enumerate(hits, 1)]
    lines.append("(User can say 'open 1', 'open 2' … or 'open it' for the first.)")
    return ToolResult(True, "\n".join(lines), {"files": hits})


EXEC_EXT = {".exe", ".bat", ".cmd", ".ps1", ".vbs", ".vbe", ".js", ".jse", ".wsf", ".msi", ".msc", ".scr",
            ".com", ".pif", ".reg", ".lnk", ".hta", ".cpl", ".jar", ".py", ".pyw"}


def _open_risk(a: dict) -> str:
    """Opening a document is safe; 'opening' a program/script RUNS it, so that needs a yes/no."""
    fp = str(a.get("filepath", ""))
    return CONFIRM if os.path.splitext(fp.strip().strip('"'))[1].lower() in EXEC_EXT else SAFE


@tool("open_file", "Open a file or folder with its default app. Accepts a full path, a file name, "
      "'desktop', 'downloads', or a result number from the last search like '2'.",
      params={"filepath": ("string", "Path, name, folder alias or result number")},
      summary=lambda a: f"open {a.get('filepath')}" + (" — this RUNS a program/script" if _open_risk(a) == CONFIRM else ""),
      risk_fn=_open_risk)
def open_file(args, ctx):
    raw = (args.get("filepath") or "").strip().strip('"').strip("'")
    path = resolve_path(raw, ctx)
    if not path and raw and not os.path.isabs(raw):
        folders = find_folders(raw)
        path = folders[0] if folders else None
    if not path:
        return ToolResult(False, f"Couldn't locate '{raw}' on your PC — check the name or give me the full path.")
    if os.path.splitext(path)[1].lower() in EXEC_EXT and _open_risk(args) != CONFIRM:
        # Name resolved to a program/script ("open 2" → setup.exe) after the policy already said SAFE.
        return ToolResult(False, f"{os.path.basename(path)} is a program/script — opening it would RUN it. "
                                 f"Say 'open {path}' if you really want to run it (I'll ask to confirm).")
    return open_path(path)


@tool("open_folder", "Open a folder by name (e.g. 'my games', 'downloads', 'AKASHA_Repo', 'screenshots').",
      params={"folder": ("string", "Folder name or path")}, required=["folder"],
      summary=lambda a: f"open the {a.get('folder')} folder")
def open_folder(args, ctx):
    raw = (args.get("folder") or "").strip().strip('"').strip("'")
    if os.path.isdir(os.path.expanduser(raw)):
        return open_path(os.path.abspath(os.path.expanduser(raw)))
    folders = find_folders(raw)
    if not folders:
        return ToolResult(False, f"I couldn't find a folder called '{raw}' in your user folders or other drives.")
    _remember(ctx, folders)
    res = open_path(folders[0])
    if len(folders) > 1:
        res.output += f" (Other matches: {', '.join(folders[1:3])})"
    return res


def extract_text(path: str, max_chars: int = 200_000) -> str:
    ext = os.path.splitext(path)[1].lower()
    if ext == ".pdf":
        from pypdf import PdfReader
        reader = PdfReader(path)
        parts = []
        for i, page in enumerate(reader.pages):
            parts.append(f"\n[Page {i + 1}]\n" + (page.extract_text() or ""))
            if sum(len(p) for p in parts) > max_chars:
                break
        text = "".join(parts)
        if not text.strip().replace("[Page", ""):
            raise ValueError("This PDF has no selectable text (it's probably scanned images).")
        return text[:max_chars]
    if ext == ".docx":
        import docx
        d = docx.Document(path)
        return "\n".join(p.text for p in d.paragraphs)[:max_chars]
    if ext == ".pptx":
        from pptx import Presentation
        out = []
        for i, slide in enumerate(Presentation(path).slides, 1):
            out.append(f"\n[Slide {i}]")
            for shp in slide.shapes:
                if getattr(shp, "has_text_frame", False):
                    out.append(shp.text_frame.text)
        return "\n".join(out)[:max_chars]
    if ext in IMAGE_EXT:
        raise ValueError("That's an image — use describe_image for photos.")
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        return f.read(max_chars)


def _num(s):
    s = re.sub(r"^(?:rs\.?|inr)|(?:rs\.?|inr|/-)$|[₹$€£,\s]", "", str(s or "").strip(), flags=re.I)
    try:
        return float(s)
    except ValueError:
        return None


def _fmt(x: float) -> str:
    return f"{x:,.0f}" if abs(x - round(x)) < 1e-9 else f"{x:,.2f}"


def table_facts(path: str) -> str:
    """Exact totals for a CSV/TSV (live 7 Dec: the 7B model added 8 numbers up to 4,564 instead of 2,784 and then
    invented a 'most expensive item'). Python does the arithmetic; the model only reads the results."""
    if os.path.splitext(path)[1].lower() not in (".csv", ".tsv"):
        return ""
    import csv
    try:
        with open(path, newline="", encoding="utf-8-sig", errors="replace") as f:
            sample = f.read(4096)
            f.seek(0)
            try:
                dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
            except csv.Error:
                dialect = csv.excel_tab if path.lower().endswith(".tsv") else csv.excel
            rows = [r for r in csv.reader(f, dialect) if any(c.strip() for c in r)]
    except Exception:
        return ""
    if len(rows) < 2:
        return ""
    head, body = [h.strip() or f"column {i + 1}" for i, h in enumerate(rows[0])], rows[1:]
    if len(body) > 20000:
        return ""
    width = len(head)
    body = [r + [""] * (width - len(r)) for r in body]
    numeric = [i for i in range(width) if sum(_num(r[i]) is not None for r in body) >= max(1, 0.8 * len(body))
               and _num(head[i]) is None]
    if not numeric:
        return ""
    dates = {i for i in range(width) if re.fullmatch(r"\d{4}-\d\d-\d\d.*|\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}.*",
                                                      body[0][i].strip())}
    text_cols = [i for i in range(width) if i not in numeric and i not in dates]
    label = next((i for i in text_cols if len({r[i] for r in body}) > len(body) * 0.6),
                 text_cols[0] if text_cols else None)
    groups = [i for i in text_cols if i != label and 1 < len({r[i].strip().lower() for r in body}) <= 12
              and len({r[i] for r in body}) < len(body)]
    out = [f"EXACT FIGURES computed by AKASHA from all {len(body)} data rows (use these numbers, do not add up yourself):"]
    for c in numeric:
        vals = [(_num(r[c]), r) for r in body if _num(r[c]) is not None]
        total = sum(v for v, _ in vals)
        name = lambda r: r[label].strip() if label is not None else f"row {body.index(r) + 1}"
        hi, lo = max(vals, key=lambda t: t[0]), min(vals, key=lambda t: t[0])
        out.append(f"- {head[c]}: total {_fmt(total)}, average {_fmt(total / len(vals))}, "
                   f"highest {_fmt(hi[0])} ({name(hi[1])}), lowest {_fmt(lo[0])} ({name(lo[1])})")
        for g in groups[:2]:
            sums = {}
            for v, r in vals:
                key = r[g].strip() or "(blank)"
                sums[key] = sums.get(key, 0) + v
            parts = ", ".join(f"{k} {_fmt(v)}" for k, v in sorted(sums.items(), key=lambda kv: -kv[1]))
            out.append(f"  {head[c]} by {head[g]}: {parts}")
    return "\n".join(out)


@tool("read_file", "Read the text content of a file (txt, code, csv, json, pdf, docx, pptx). For CSV files it "
      "also gives exact totals, averages and the highest/lowest rows.",
      params={"filepath": ("string", "Path, file name or result number")},
      summary=lambda a: f"read {a.get('filepath')}")
def read_file(args, ctx):
    path = resolve_path(args.get("filepath", ""), ctx)
    if not path or os.path.isdir(path):
        return ToolResult(False, f"Couldn't find a file called '{args.get('filepath')}'.")
    try:
        text = extract_text(path)
    except ValueError as e:
        return ToolResult(False, str(e))
    limit = 6000
    note = f"\n…[truncated — file has {len(text)} characters; use summarize_file for the whole thing]" \
        if len(text) > limit else ""
    facts = table_facts(path)
    return ToolResult(True, f"Content of {os.path.basename(path)}:\n{text[:limit]}{note}"
                            + (f"\n\n{facts}" if facts else ""), {"path": path})


def _save_target(fp: str) -> str:
    fp = os.path.expanduser((fp or "").strip().strip('"'))
    if not os.path.isabs(fp):
        parts = re.split(r"[\\/]", fp, maxsplit=1)
        if parts[0].lower() in _SHELL_KEYS and len(parts) == 2:
            return os.path.join(known_folder(parts[0]), parts[1])
        return os.path.join(known_folder("desktop"), fp)
    return fp


@tool("save_file", "Write text or code into a file on the PC (saved on the Desktop if only a name is given). "
      "Use this instead of printing long code in chat when the user asks to save/create a file.",
      params={"filepath": ("string", "File name or full path, e.g. 'notes.txt' or 'documents/plan.md'"),
              "content": ("string", "Full text content of the file")},
      summary=lambda a: f"save {_save_target(a.get('filepath', ''))}"
                        + (" (OVERWRITES the existing file)" if os.path.exists(_save_target(a.get('filepath', ''))) else ""),
      risk_fn=lambda a: CONFIRM if os.path.exists(_save_target(a.get("filepath", ""))) else SAFE)
def save_file(args, ctx):
    path = _save_target(args.get("filepath", ""))
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(args.get("content", ""))
    return ToolResult(True, f"Saved {os.path.basename(path)} in {short_dir(path)}.", {"path": path})


def _delete_summary(a: dict) -> str:
    """Confirmation text must name the REAL file that will be deleted, not just the words the user said."""
    raw = a.get("filepath", "")
    try:
        path = raw if os.path.isabs(str(raw)) and os.path.exists(raw) else resolve_path(raw)
    except Exception:
        path = None
    return f"move '{path or raw}' to the Recycle Bin" + ("" if path else " (I couldn't find it yet)")


@tool("delete_file", "Move a file or folder to the Recycle Bin (recoverable).",
      params={"filepath": ("string", "Path, file name or result number")},
      risk=CONFIRM, always_confirm=True, summary=_delete_summary)
def delete_file(args, ctx):
    path = resolve_path(args.get("filepath", ""), ctx)
    if not path:
        return ToolResult(False, f"Couldn't find '{args.get('filepath')}'.")
    low = os.path.abspath(path).lower().rstrip("\\/")
    protected = [os.path.abspath(config.HOME).lower(), "c:", "c:\\windows", os.path.abspath(config.ROOT_DIR).lower()]
    protected += [known_folder(n).lower() for n in _SHELL_KEYS]
    if low in protected or low.startswith("c:\\windows") or low.startswith("c:\\program files"):
        return ToolResult(False, f"I won't delete {path} — it's a system or core folder.")
    if not IS_WINDOWS:
        return ToolResult(False, "Deleting to the Recycle Bin only works on Windows.")
    kind = "DeleteDirectory" if os.path.isdir(path) else "DeleteFile"
    p = path.replace("'", "''")
    run_ps("Add-Type -AssemblyName Microsoft.VisualBasic;"
           f"[Microsoft.VisualBasic.FileIO.FileSystem]::{kind}('{p}','OnlyErrorDialogs','SendToRecycleBin')")
    if os.path.exists(path):
        return ToolResult(False, f"Tried to delete {os.path.basename(path)} but it's still there (in use?).")
    return ToolResult(True, f"Moved {os.path.basename(path)} to the Recycle Bin. You can restore it from there.")


@tool("list_folder", "List what's inside a folder (e.g. 'downloads', 'desktop', or a path).",
      params={"folder": ("string", "Folder path or alias")}, summary=lambda a: f"list {a.get('folder')}")
def list_folder(args, ctx):
    path = resolve_path(args.get("folder", ""), ctx)
    if not path or not os.path.isdir(path):
        return ToolResult(False, f"'{args.get('folder')}' isn't a folder I can find.")
    entries = sorted(os.scandir(path), key=lambda e: e.stat().st_mtime if not e.is_symlink() else 0, reverse=True)
    items = [os.path.join(path, e.name) for e in entries[:25]]
    _remember(ctx, items)
    lines = [f"{path} — {len(entries)} item(s), newest first:"]
    lines += [f"{i}. {'📁' if os.path.isdir(p) else '📄'} {os.path.basename(p)}" for i, p in enumerate(items, 1)]
    return ToolResult(True, "\n".join(lines), {"files": items})


@tool("create_folder", "Create a new folder (on the Desktop if only a name is given).",
      params={"folder": ("string", "Folder name or path")}, summary=lambda a: f"create folder {a.get('folder')}")
def create_folder(args, ctx):
    path = _save_target(args.get("folder", ""))
    os.makedirs(path, exist_ok=True)
    return ToolResult(True, f"Created the folder {os.path.basename(path.rstrip(chr(92) + '/'))} in {short_dir(path)}.",
                      {"path": path})
