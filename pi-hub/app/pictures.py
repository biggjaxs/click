"""Pictures in answers: when a picture would really help ("show me the periodic table", "what does a
platypus look like", "explain the parts of a cell", "where is Peru"), the answer gets one, with a caption and where
it came from.

How it works (after the answer is written, so it never slows the words down):
1. Rules first: asking for a picture/map/diagram always gets one; jobs a picture can't help (code, emails, stories,
   jokes, math, small talk, doing things on the Mac) never do.
2. Otherwise the smallest local AI answers one question: would a picture make this clearly better, and what is it of?
3. The picture is the main image of the matching Wikipedia article (diagrams, maps, tables, animals, places, people,
   artworks...). It's saved on this Mac and shown from there. Only the short search words go to Wikipedia, and only
   when web search is allowed.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import httpx

_I = re.I

# asking for a picture outright
ASK = re.compile(r"\b(?:show\s+(?:me\s+)?(?:a\s+|an\s+|the\s+|some\s+)?(?:picture|photo|image|pic|diagram|map|chart|drawing)s?|"
                 r"(?:picture|photo|image|pic|diagram|map|chart)s?\s+of|what\s+(?:does|do|did)\s+.{2,60}?\s+look\s+like|"
                 r"how\s+does\s+.{2,40}?\s+look\b|show\s+me\s+(?:the|a|an|what)\b|"
                 r"label(?:led|ed)?\s+(?:diagram|picture)|where\s+(?:is|are)\s+.{2,40}?\s+on\s+(?:a|the)\s+map)", _I)

# jobs a picture never helps
NEVER = re.compile(r"^\s*(?:(?:can|could|would)\s+you\s+|please\s+)?(?:write|draft|code|program|make\s+me\s+a\s+(?:program|app|game|"
                   r"calculator|timer)|fix|debug|translate|summari[sz]e|rewrite|reword|proofread|email|text|message|remind|"
                   r"set\s+a|open|close|quit|play|pause|turn|mute|send|delete|move|rename|tidy|organi[sz]e|empty|"
                   r"calculate|solve|convert|what'?s\s+\d+|how\s+much\s+is\s+\d+)\b|\d\s*(?:times|plus|minus|divided|[x*/+-])\s*\d|"
                   r"\b(?:story|stories|poem|joke|riddle|song|lyrics|rap|haiku|essay|letter|speech|caption|bio|"
                   r"recipe\s+for\s+my|advice|feel(?:ing)?|sad|lonely|bored|homework\s+help|my\s+(?:code|essay)|"
                   r"password|budget|schedule|plan\s+my)\b|^\s*(?:hi|hey|hello|thanks?|thank\s+you|ok(?:ay)?|cool|lol|yes|no|"
                   r"good\s+(?:morning|night))\b", _I)

JUDGE_SCHEMA = {"type": "object", "properties": {"picture": {"type": "boolean"}, "of": {"type": "string"}},
                "required": ["picture", "of"]}
JUDGE = """Someone asked: "{q}"
The answer was about: "{a}"

Would ONE real picture make this answer clearly better? Say yes only for things people look at to understand:
a diagram or chart (the periodic table, parts of a cell, the water cycle, the human heart, a food web), a map or a
place (a country, a city, a landmark), a living thing (an animal, a plant), an object or machine, a famous artwork,
building, flag, planet or person, or how something looks.
Say no for: advice, opinions, feelings, stories, jokes, math, writing, code, steps on a computer, definitions of
words, and anything a picture wouldn't explain.
"of" is the exact name of the thing to look up on Wikipedia (e.g. "Periodic table", "Platypus", "Eiffel Tower",
"Water cycle"), or "" if no.
Answer with JSON only: {{"picture": true or false, "of": "..."}}"""

UA = {"User-Agent": "Roxxe/1.0 (local personal assistant)"}
API = "https://en.wikipedia.org/w/api.php"


# about their computer or screen, steps to do something, or about them: a picture from the web never helps
ON_MAC = re.compile(r"\b(?:screen|window|tab|click|clicky|roxxe|mac|macbook|computer|laptop|desktop|dock|finder|app|apps|"
                    r"safari|chrome|settings|folder|file|files|button|menu|keyboard|shortcut|wi-?fi|battery|email|"
                    r"cursor|mouse|download|install|website|password|account)\b", _I)
STEPS = re.compile(r"\b(?:how\s+(?:do|can|should|would)\s+(?:i|we|you)|how\s+to|show\s+me\s+how|teach\s+me|walk\s+me|"
                   r"steps?\s+(?:to|for)|help\s+me)\b", _I)
ABOUT_THEM = re.compile(r"\b(?:i|i'm|im|i've|my|mine|me|myself)\b", _I)


def quick(question: str) -> bool | None:
    """True: they asked for a picture. False: a picture can't help this. None: ask the AI."""
    q = question or ""
    if ON_MAC.search(q) or STEPS.search(q) or ABOUT_THEM.search(re.sub(r"\b(?:tell|show|give|teach)\s+me\b", "", q, flags=_I)):
        return False  # their computer, steps to do something, or them: a web picture can't show that
    if ASK.search(q):
        return True
    if NEVER.search(q) or len(q.split()) < 3:
        return False
    return None


def subject_from_ask(question: str) -> str:
    """'show me a picture of the eiffel tower' -> 'eiffel tower' (the thing itself, for the search)."""
    q = re.sub(r"[?.!]+$", "", (question or "").strip())
    for pat in (r"(?:picture|photo|image|pic|diagram|map|chart|drawing)s?\s+of\s+(?:a\s+|an\s+|the\s+)?(.+)",
                r"what\s+(?:does|do|did)\s+(?:a\s+|an\s+|the\s+)?(.+?)\s+look\s+like",
                r"show\s+me\s+(?:a\s+|an\s+|the\s+|what\s+)?(.+)",
                r"where\s+(?:is|are)\s+(.+?)\s+on\s+(?:a|the)\s+map"):
        m = re.search(pat, q, _I)
        if m:
            return re.sub(r"\s+(?:looks?\s+like|please|for\s+me)$", "", m.group(1).strip(), flags=_I)[:80]
    return q[:80]


def parse_judge(raw: str) -> str:
    """The thing to look up, or '' when the AI said no picture."""
    try:
        d = json.loads(raw)
    except (ValueError, TypeError):
        m = re.search(r"\{.*\}", raw or "", re.S)
        try:
            d = json.loads(m.group(0)) if m else {}
        except ValueError:
            d = {}
    if not isinstance(d, dict) or not d.get("picture"):
        return ""
    of = str(d.get("of") or "").strip().strip('"')
    return of[:80] if 2 <= len(of) <= 80 else ""


async def wikipedia_picture(subject: str, folder: Path, client: httpx.AsyncClient | None = None) -> dict | None:
    """The main picture of the best-matching Wikipedia article, saved in `folder`:
    {"file", "caption", "source", "page"} or None."""
    params = {"action": "query", "format": "json", "generator": "search", "gsrsearch": subject, "gsrlimit": 3,
              "prop": "pageimages|info", "piprop": "thumbnail", "pithumbsize": 960, "inprop": "url", "redirects": 1}
    own = client is None
    client = client or httpx.AsyncClient(timeout=8, headers=UA, follow_redirects=True)
    try:
        r = await client.get(API, params=params)
        if r.status_code != 200:  # busy or limited: no picture this time (the answer is already there)
            return None
        pages = sorted((r.json().get("query") or {}).get("pages", {}).values(), key=lambda p: p.get("index", 99))
        for p in pages:
            th = p.get("thumbnail") or {}
            url, w, h = th.get("source", ""), th.get("width", 0), th.get("height", 0)
            if not re.match(r"https://(?:upload|thumb)\.wikimedia\.org/", url) or min(w, h) < 180:
                continue  # no picture, or a tiny icon
            if re.search(r"(?:logo|icon|symbol|signature|flag_of_none|disambig|question_book)", url, _I) and \
                    not re.search(r"\b(?:logo|flag|symbol|signature)\b", subject, _I):
                continue
            img = await client.get(url)
            kind = img.headers.get("content-type", "")
            if img.status_code != 200 or not kind.startswith("image/") or len(img.content) > 6_000_000:
                continue
            ext = {"image/png": "png", "image/jpeg": "jpg", "image/gif": "gif", "image/webp": "webp"}.get(kind.split(";")[0])
            if not ext:
                continue
            folder.mkdir(parents=True, exist_ok=True)
            name = hashlib.sha256(url.encode()).hexdigest()[:24] + "." + ext
            (folder / name).write_bytes(img.content)
            return {"file": name, "caption": p.get("title", subject), "source": "Wikipedia",
                    "page": p.get("fullurl", "")}
    except (httpx.HTTPError, ValueError, KeyError):
        return None
    finally:
        if own:
            await client.aclose()
    return None


SAFE_NAME = re.compile(r"^[0-9a-f]{24}\.(?:png|jpg|gif|webp)$")
