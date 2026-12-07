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
    city = (args.get("city") or "Ahmedabad").strip()
    # Live 7 Dec: wttr.in sends its HTML page to browser User-Agents, so the reply was raw HTML. Ask as a plain
    # client, never pass HTML on, and fall back to Open-Meteo (free, no key).
    try:
        req = urllib.request.Request(f"https://wttr.in/{urllib.parse.quote(city)}?format=%l:+%C,+%t+(feels+%f),"
                                     "+humidity+%h,+wind+%w", headers={"User-Agent": "curl/8.4.0"})
        with urllib.request.urlopen(req, timeout=8) as r:
            txt = r.read().decode("utf-8", errors="ignore").strip()
        if txt and "<" not in txt and "unknown location" not in txt.lower() and len(txt) < 300:
            return ToolResult(True, txt)
    except Exception:
        pass
    try:
        return ToolResult(True, _open_meteo(city))
    except LookupError:
        return ToolResult(False, f"I couldn't find a place called '{city}'.")
    except Exception as e:
        return ToolResult(False, f"Couldn't fetch the weather right now ({e.__class__.__name__}) — check the internet.")


WMO = {0: "Clear sky", 1: "Mainly clear", 2: "Partly cloudy", 3: "Overcast", 45: "Fog", 48: "Fog", 51: "Light drizzle",
       53: "Drizzle", 55: "Heavy drizzle", 61: "Light rain", 63: "Rain", 65: "Heavy rain", 71: "Light snow", 73: "Snow",
       75: "Heavy snow", 80: "Rain showers", 81: "Rain showers", 82: "Violent rain showers", 95: "Thunderstorm",
       96: "Thunderstorm with hail", 99: "Thunderstorm with hail"}


def _open_meteo(city: str) -> str:
    geo = json.loads(_get("https://geocoding-api.open-meteo.com/v1/search?count=1&name=" + urllib.parse.quote(city)))
    if not geo.get("results"):
        raise LookupError(city)
    g = geo["results"][0]
    cur = json.loads(_get(f"https://api.open-meteo.com/v1/forecast?latitude={g['latitude']}&longitude={g['longitude']}"
                          "&current=temperature_2m,apparent_temperature,relative_humidity_2m,weather_code,"
                          "wind_speed_10m&timezone=auto"))["current"]
    return (f"{g['name']}: {WMO.get(cur.get('weather_code'), 'Weather code ' + str(cur.get('weather_code')))}, "
            f"{cur['temperature_2m']:+.0f}°C (feels {cur['apparent_temperature']:+.0f}°C), humidity "
            f"{cur['relative_humidity_2m']:.0f}%, wind {cur['wind_speed_10m']:.0f} km/h")
