"""
AKASHA — Web search (no API key). DuckDuckGo HTML → DuckDuckGo Lite → Wikipedia.
Returns titles, snippets AND source URLs so AKASHA can cite where facts came from.
"""

import html as htmllib
import json
import os
import re
import sys
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tools.base import tool, ToolResult

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"}


def _get(url: str, timeout: int = 8) -> str:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", errors="ignore")


def _clean(s: str) -> str:
    return htmllib.unescape(re.sub(r"<[^>]+>", "", s or "")).strip()


def _ddg_url(href: str) -> str:
    m = re.search(r"uddg=([^&]+)", href)
    return urllib.parse.unquote(m.group(1)) if m else href


def search(query: str, n: int = 5) -> list:
    results = []
    try:
        page = _get("https://html.duckduckgo.com/html/?q=" + urllib.parse.quote_plus(query))
        blocks = re.findall(r'<a[^>]+class="result__a"[^>]+href="([^"]+)"[^>]*>(.*?)</a>.*?'
                            r'class="result__snippet"[^>]*>(.*?)</a>', page, re.DOTALL)
        for href, title, snip in blocks[:n]:
            results.append({"title": _clean(title), "snippet": _clean(snip), "url": _ddg_url(href)})
    except Exception:
        pass
    if not results:
        try:
            page = _get("https://lite.duckduckgo.com/lite/?q=" + urllib.parse.quote_plus(query))
            links = re.findall(r"<a[^>]+href=\"([^\"]+)\"[^>]*class='result-link'[^>]*>(.*?)</a>", page, re.DOTALL)
            snips = re.findall(r"class='result-snippet'[^>]*>(.*?)</td>", page, re.DOTALL)
            for (href, title), snip in zip(links[:n], snips[:n]):
                results.append({"title": _clean(title), "snippet": _clean(snip), "url": _ddg_url(href)})
        except Exception:
            pass
    if not results:
        try:
            api = ("https://en.wikipedia.org/w/api.php?action=query&list=search&format=json&srlimit=3&srsearch="
                   + urllib.parse.quote_plus(query))
            for item in json.loads(_get(api)).get("query", {}).get("search", []):
                results.append({"title": item["title"], "snippet": _clean(item["snippet"]),
                                "url": "https://en.wikipedia.org/wiki/" + item["title"].replace(" ", "_")})
        except Exception:
            pass
    return results


@tool("search_web", "Search the live internet and read the results. MUST be used for facts, news, prices, "
      "people, recent events, weather or anything you are not sure about. Never guess facts.",
      params={"query": ("string", "Search query")}, summary=lambda a: f"search the web for {a.get('query')}")
def search_web(args, ctx):
    q = args.get("query", "").strip()
    if not q:
        return ToolResult(False, "Empty search query.")
    res = search(q)
    if not res:
        return ToolResult(False, "Web search returned nothing (no internet, or the search site blocked us). "
                                 "Tell the user honestly you couldn't verify this online.")
    lines = [f"Search results for '{q}' (cite the source domain when you use a fact):"]
    for i, r in enumerate(res, 1):
        domain = urllib.parse.urlparse(r["url"]).netloc.replace("www.", "")
        lines.append(f"{i}. {r['title']} [{domain}] — {r['snippet']}")
    return ToolResult(True, "\n".join(lines), {"results": res})


@tool("get_weather", "Current weather for a city.", params={"city": ("string", "City name, e.g. Ahmedabad")},
      summary=lambda a: f"weather in {a.get('city')}")
def get_weather(args, ctx):
    city = args.get("city") or "Ahmedabad"
    try:
        txt = _get(f"https://wttr.in/{urllib.parse.quote(city)}?format=%l:+%C,+%t+(feels+%f),+humidity+%h,+wind+%w")
        return ToolResult(True, txt.strip())
    except Exception as e:
        return ToolResult(False, f"Couldn't fetch weather right now ({e.__class__.__name__}).")
