"""One job said in two halves: "open the App Store and search YouTube", "open YouTube and play the first MrBeast video".

Split into separate steps these went wrong (it opened the App Store, then searched Google; it opened YouTube, then looked for a
song called "first MrBeast video"). Here the second half happens inside the app or site named in the first.

  steps(text)        the plan for such a request, or None
  first_video(q)     the actual video to play (YouTube's own search page; no account or key)
  app_named(text, installed)   "where is Photo Booth" -> "Photo Booth"
"""
from __future__ import annotations

import json
import re
from urllib.parse import quote_plus

from click_protocol import winfix

_I = re.I
_LEAD = r"^\W*(?:(?:hey|ok|okay|yo|please|pls|roxxe|now)[,\s]+)*(?:(?:can|could|would|will)\s+(?:you|u)\s+(?:please\s+)?)?(?:i\s+(?:want|need)\s+you\s+to\s+)?(?:please\s+)?"
_END = r"(?:\s+(?:please|pls|for\s+me|real\s+quick|thanks))*\s*[.!?]*$"
_OPEN = r"(?:open(?:\s+up)?|go\s+(?:to|on|into|in)|launch|pull\s+up|bring\s+up|start|get\s+on|hop\s+on)\s+(?:the\s+|my\s+)?"
_AND = r"\s*(?:,\s*(?:and\s+)?(?:then\s+)?|\s+and\s+then\s+|\s+and\s+|\s+then\s+|\s+to\s+)"
_FIND = r"(?:search(?:\s+up)?(?:\s+for)?|look\s+(?:up|for)|find(?:\s+me)?|type(?:\s+in)?|get(?:\s+me)?|download|install)\s+"
_STORE = r"(?:mac\s+)?(?:app\s*store|microsoft\s+store|windows\s+store|software\s+(?:center|centre|store))"

# apps with a search of their own (opened with an address, or with the app's own Find shortcut)
APPS = {"maps": "Maps", "apple maps": "Maps", "apple music": "Music", "music": "Music", "notes": "Notes", "finder": "Finder", "messages": "Messages",
        "photos": "Photos", "contacts": "Contacts", "reminders": "Reminders", "calendar": "Calendar", "mail": "Mail", "podcasts": "Podcasts"}
_APP = r"(?P<app>" + "|".join(sorted(APPS, key=len, reverse=True)) + r")(?:\s+app)?"

_VIDEO = re.compile(_LEAD + r"(?:" + _OPEN + r"(?:you\s?tube|yt)(?:\.com)?(?:\s+app)?" + _AND + r")?(?P<verb>play|watch|put\s+on|start|show\s+me|click(?:\s+on)?|open)\s+(?:me\s+)?(?P<q>.+?)" + _END, _I)
_YT = re.compile(r"\b(?:on|from|in)\s+(?:you\s?tube|yt)\b|^\W*(?:\w+\s+){0,6}(?:open|go\s+to|go\s+on|launch|pull\s+up|bring\s+up|get\s+on|hop\s+on)(?:\s+up)?\s+(?:you\s?tube|yt)\b", _I)
_PICK = re.compile(r"^(?:the\s+|a\s+|an\s+|his\s+|her\s+|their\s+|some\s+)?(?:(?P<new>latest|newest|most\s+recent|new|last)|(?P<nth>first|1st|top|second|2nd|third|3rd)|(?:any|random))\b\s*", _I)
_NTH = {"second": 1, "2nd": 1, "third": 2, "3rd": 2}


def _clean(q: str) -> str:
    q = re.sub(r"\s+(?:on|from|in)\s+(?:you\s?tube|yt)\b", "", q.strip(), flags=_I)
    return q.strip(" \"'\u201c\u201d.,")


def video(text: str) -> dict | None:
    """{"q": what to search for, "new": the newest one, "n": which one} for "play the first MrBeast video"."""
    t = (text or "").strip()
    m = _VIDEO.match(t)
    if not m or len(t.split()) > 25:
        return None
    q = _clean(m.group("q"))
    on_yt = bool(_YT.search(t))
    if re.match(r"^(?:the\s+)?(?:you\s?tube|yt)\b", q, _I) or re.search(r"\.(?:com|org|net|io|tv)\b", q, _I):
        return None  # "open youtube.com", "open YouTube in Chrome": the site itself, never a video
    if not re.match(r"play|watch|put", m.group("verb"), _I) and not re.search(r"\bvid(?:eo)?s?\b", q, _I):
        return None  # "open settings on YouTube"
    if not on_yt and not re.search(r"\bvid(?:eo)?s?\b", q, _I):
        return None  # "play Drake": music
    if re.search(r"\b(?:this|that|the|my)\s+video\b|\bvideo\s+(?:i|we|from\s+my|in\s+my|file)\b|\b(?:it|this|that)$|\bmy\b|\bhow\s+to\b|\b(?:the|our)\s+(?:\w+\s+)?(?:training|safety|onboarding|welcome|company)\b", q, _I) and not on_yt \
            or re.fullmatch(r"(?:it|this|that|something|(?:a|the|some)?\s*videos?|you\s?tube|yt)", q, _I):
        return None
    p = _PICK.match(q)
    new, n = bool(p and p.group("new")), _NTH.get((p.group("nth") or "").lower(), 0) if p else 0
    q = q[p.end():] if p else re.sub(r"^(?:a|an|the|some)\s+", "", q, flags=_I)
    q = re.sub(r"\s+(?:you\s?tube\s+)?vid(?:eo)?s?(?:\s+(?:that|which)\s+(?:shows|comes|pops)\s+up)?$", "", q, flags=_I).strip()
    q = re.sub(r"^(?:you\s?tube\s+)?vid(?:eo)?s?\s+(?:by|from|of|about|on|with)\s+", "", q, flags=_I).strip()
    q = re.sub(r"(?<=\w)'s$", "", q)
    return {"q": q[:100], "new": new, "n": n} if len(q) >= 2 else None


def steps(text: str) -> list[dict] | None:
    t = (text or "").strip()
    if not t or len(t.split()) > 25:
        return None
    # the App Store (Microsoft Store, Software)
    m = (re.match(_LEAD + _OPEN + _STORE + _AND + _FIND + r"(?P<q>.+?)(?:\s+(?:in|on|from)\s+(?:it|there))?" + _END, t, _I)
         or re.match(_LEAD + r"(?:search|look)\s+(?:in\s+|on\s+)?(?:the\s+)?" + _STORE + r"\s+for\s+(?P<q>.+?)" + _END, t, _I)
         or re.match(_LEAD + _FIND + r"(?P<q>.+?)\s+(?:in|on|from)\s+(?:the\s+)?" + _STORE + _END, t, _I))
    if m and len(m.group("q").split()) <= 8 and not re.search(r"\band\s+(?:then\s+)?\w+", m.group("q"), _I):
        return [{"skill": "app_search", "app": "App Store", "query": re.sub(r"^(?:the|a|an)\s+|\s+app$", "", m.group("q").strip(), flags=_I)[:80]}]
    v = video(t)
    if v:
        return [{"skill": "open_url", "url": "https://www.youtube.com/results?search_query=" + quote_plus(v["q"]), "video": v}]
    # another app's own search ("open Notes and search for groceries"): Macs only
    if not (winfix.WINDOWS or winfix.LINUX):
        find = r"(?:search(?:\s+up)?(?:\s+for)?|look\s+(?:up|for)|find)\s+"
        m = re.match(_LEAD + _OPEN + _APP + _AND + find + r"(?P<q>.+?)" + _END, t, _I)
        if m and len(m.group("q").split()) <= 10 and not re.search(r"\band\s+(?:then\s+)?(?:open|play|write|type|send|make|click|add|delete|call|text)\b|\b(?:on|in)\s+(?:google|the\s+web|youtube|safari|chrome)\b",
                                                                   m.group("q"), _I):
            return [{"skill": "app_search", "app": APPS[m.group("app").lower()], "query": m.group("q").strip()[:80]}]
    return None


# ---- the video itself -------------------------------------------------------------------------------------------------
_UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Safari/605.1.15"


def parse_videos(page: str) -> list[dict]:
    out = []
    for part in (page or "").split('"videoRenderer":{"videoId":"')[1:25]:
        vid, body = part[:11], part[11:9000]
        if not re.fullmatch(r"[\w-]{11}", vid):
            continue
        ti = re.search(r'"title":\{"runs":\[\{"text":"((?:[^"\\]|\\.)*)"', body)
        by = re.search(r'"(?:ownerText|longBylineText)":\{"runs":\[\{"text":"((?:[^"\\]|\\.)*)"', body)
        if ti:
            say = [json.loads(f'"{x.group(1)}"') if x else "" for x in (ti, by)]
            out.append({"id": vid, "title": say[0], "by": say[1]})
    return out


def pick(videos: list[dict], v: dict) -> dict | None:
    """The one they asked for. For the newest, only videos by that channel count (anyone can upload "MrBeast" videos)."""
    if v.get("new"):
        key = re.sub(r"[^a-z0-9]", "", v["q"].lower())
        videos = [x for x in videos if key and key in re.sub(r"[^a-z0-9]", "", x["by"].lower())] or []
    n = int(v.get("n") or 0)
    return videos[n] if n < len(videos) else (videos[0] if videos else None)


async def first_video(v: dict) -> dict | None:
    import httpx

    base = "https://www.youtube.com/results?search_query=" + quote_plus(v["q"])
    try:
        async with httpx.AsyncClient(timeout=6, follow_redirects=True, headers={"User-Agent": _UA, "Accept-Language": "en-US,en;q=0.9"}) as c:
            got = pick(parse_videos((await c.get(base + ("&sp=CAI%3D" if v.get("new") else ""))).text), v)  # (CAI= is newest first)
            return got or (pick(parse_videos((await c.get(base)).text), {**v, "new": False}) if v.get("new") else None)
    except Exception:  # noqa: BLE001 - no internet, or YouTube changed: the search page opens instead
        return None


# ---- which app ---------------------------------------------------------------------------------------------------------
_WHERE = re.compile(r"^\W*(?:(?:hey|ok|okay|roxxe|please)[,\s]+)*(?:where(?:'?s|\s+is|\s+are|\s+can\s+i\s+find|\s+do\s+i\s+find|\s+did)|(?:show|tell)\s+me\s+where|(?:can|could)\s+you\s+(?:find|locate|show\s+me\s+where)|"
                    r"find|locate|how\s+do\s+i\s+(?:find|get\s+to)|i\s+can'?t\s+find|do\s+i\s+have)\s+(?:the\s+|my\s+|a\s+|an\s+)?(?P<x>[\w .&+'-]{2,40}?)"
                    r"(?:\s+(?:is|at|located|go))?(?:\s+(?:on|in)\s+(?:my|this|the)\s+(?:mac|computer|pc|laptop|dock|screen))?(?:\s+(?P<app>app|application|program))?(?:\s+(?:is|at|located))?\s*[?.!]*$", _I)


# apps that come with the computer but aren't always in its list (Notepad is a "Store app" on Windows 11)
_BUILT_IN = {"win": ["Notepad", "Calculator", "Paint", "Photos", "Camera", "Settings", "File Explorer", "Snipping Tool", "Microsoft Store", "Microsoft Edge", "Clock", "Task Manager"],
             "linux": ["Text Editor", "Files", "Calculator", "Terminal", "Settings", "Software"]}


def app_named(text: str, installed: list[str]) -> str | None:
    """The installed app a "where is ..." question means, or None."""
    m = _WHERE.match(text or "")
    if not m:
        return None
    key = lambda s: re.sub(r"[^a-z0-9]", "", (s or "").lower())  # noqa: E731
    want = key(re.sub(r"\s+(?:app|application|program)$", "", m.group("x").strip(), flags=_I))
    if len(want) < 3:
        return None
    more = _BUILT_IN["win"] if winfix.WINDOWS else _BUILT_IN["linux"] if winfix.LINUX else []
    for a in [*(installed or []), *more]:
        if key(a) == want:
            return a
    return None
