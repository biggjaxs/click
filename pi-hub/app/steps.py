"""Requests with several steps ("go to wikipedia.org, search for Mount Everest, then click the Talk tab").

split():         where one step ends and the next begins: "then", "and then", and also plain "and" or a comma when
                 an action word follows ("...and click the first video"). Things like "cats and dogs" stay together.
contextualize(): a later step often leans on an earlier one: "open it" (the folder just made), "search for X" (on the
                 site just opened), "go to Sound" (in the System Settings just opened), "work out 25 times 4" (in the
                 Calculator just opened). Each step is rewritten so it says that, because each runs on its own.
"""
from __future__ import annotations

import re

VERBS = (r"open|close|quit|exit|go\s+to|go\s+back|go\s+forward|go\s+on|head\s+to|visit|navigate\s+to|click(?:\s+on)?|"
         r"double[\s-]?click|right[\s-]?click|tap|press|hit|type|write|enter|fill\s+(?:in|out)|search|look\s+up|look\s+for|"
         r"find|make|create|add|delete|remove|move|copy|paste|save|play|pause|scroll|select|choose|pick|work\s+out|"
         r"calculate|compute|figure\s+out|show|take|send|draft|email|text|turn|set|switch|rename|download|upload|"
         r"sign\s+(?:in|up|out)|log\s+(?:in|out)|start|stop|check|read|summari[sz]e|zoom|refresh|reload|watch|listen\s+to|"
         r"put|drag|empty|lock|mute|unmute|bookmark|print|share|remind|schedule|book|then\s+\w+")
_VERB_AT = re.compile(rf"^(?:please\s+)?(?:can\s+you\s+)?(?:{VERBS})\b", re.I)
_SEP = re.compile(
    r"(?:,?\s*\b(?:and\s+then|then|after\s+that|afterwards|next|finally|and\s+finally|lastly)\b,?\s+)"
    rf"|(?:\s*,\s*(?:and\s+)?(?=(?:please\s+)?(?:{VERBS})\b))"
    rf"|(?:\s+and\s+(?=(?:please\s+)?(?:{VERBS})\b))"
    r"|(?:(?<=[.!?])\s+(?=[A-Z]))", re.I)


_EMAIL = re.compile(r"^(?:(?:can|could)\s+you\s+|please\s+)?(?:(?:send|write|draft|compose|shoot)\s+(?:me\s+)?(?:an?\s+)?)?e-?mail\b", re.I)
_SEND_IT = re.compile(r"(?:\s*,)?\s+(?:and\s+then|and|then)\s+send\s+(?:it|that|the\s+e-?mail)(?:\s+(?:off|now|right\s+away|"
                      r"for\s+me|please))*\s*[.!]*$", re.I)


def drop_send_it(text: str) -> str:
    """"email Mr Lee that I'm late and send it" -> without "and send it". That's not a separate job (it used to ask "send
    what?"), and an email is always shown first: the person presses Send, or says "Send it" once they've seen it."""
    return _SEND_IT.sub("", text) if _EMAIL.match(text or "") else text


def split(text: str) -> list[str] | None:
    """The separate steps (2 to 8), or None if it's one thing."""
    t = (text or "").strip().rstrip(".!")
    if len(t.split()) < 4 or not _VERB_AT.match(t):
        return None
    parts = [re.sub(r"[,\s]+(?:and|also|plus)$", "", p.strip(" ,.;"), flags=re.I) for p in _SEP.split(t) if p and p.strip(" ,.;")]
    if len(parts) < 2 or len(parts) > 8:
        return None
    if not all(_VERB_AT.match(p) and (len(p.split()) >= 2 or re.match(r"^(?:go\s+back|refresh|reload|pause|scroll)", p, re.I))
               for p in parts):
        return None  # "explain why the sky is blue and the sea is too": not separate things to do
    return parts


# web addresses for searching a site itself ("search wikipedia for volcano")
SEARCH_URLS = {
    "wikipedia": "https://en.wikipedia.org/w/index.php?search={q}",
    "youtube": "https://www.youtube.com/results?search_query={q}",
    "amazon": "https://www.amazon.com/s?k={q}",
    "google": "https://www.google.com/search?q={q}",
    "reddit": "https://www.reddit.com/search/?q={q}",
    "github": "https://github.com/search?q={q}",
    "ebay": "https://www.ebay.com/sch/i.html?_nkw={q}",
    "bing": "https://www.bing.com/search?q={q}",
    "duckduckgo": "https://duckduckgo.com/?q={q}",
    "imdb": "https://www.imdb.com/find/?q={q}",
    "pinterest": "https://www.pinterest.com/search/pins/?q={q}",
    "etsy": "https://www.etsy.com/search?q={q}",
    "walmart": "https://www.walmart.com/search?q={q}",
    "target": "https://www.target.com/s?searchTerm={q}",
    "spotify": "https://open.spotify.com/search/{q}",
    "maps": "https://maps.apple.com/?q={q}",
    "google maps": "https://www.google.com/maps/search/{q}",
}
SITE_RE = r"(?:the\s+)?(?P<site>google\s+maps|" + "|".join(k for k in SEARCH_URLS if k != "google maps") + \
          r")(?:\.(?:com|org|net))?"


def site_key(s: str) -> str | None:
    s = re.sub(r"^(?:https?://)?(?:www\.|en\.|m\.)?", "", (s or "").lower()).split("/")[0]
    s = re.sub(r"\.(?:com|org|net|co\.uk)$", "", s)
    return s if s in SEARCH_URLS else None


def site_search(text: str) -> str | None:
    """'search wikipedia for volcano' / 'search for volcano on youtube' -> that site's own search page."""
    from urllib.parse import quote_plus

    t = (text or "").strip().rstrip("?.!")
    m = (re.match(rf"^(?:search|look\s+up|find|look\s+for)\s+(?:on\s+)?{SITE_RE}\s+for\s+(?P<q>.+)$", t, re.I)
         or re.match(rf"^(?:search|look\s+up|find|look\s+for)\s+(?:for\s+)?(?P<q>.+?)\s+(?:on|in)\s+{SITE_RE}$", t, re.I))
    if not m:
        return None
    key = site_key(m.group("site"))
    if not key:
        return None
    return SEARCH_URLS[key].format(q=quote_plus(m.group("q").strip()))


_WORDNUM = [(r"\btimes\b|\bmultiplied\s+by\b|\bx\b", "*"), (r"\bplus\b|\badded\s+to\b", "+"), (r"\bminus\b", "-"),
            (r"\bdivided\s+by\b|\bover\b", "/")]


def contextualize(steps: list[str]) -> list[str]:
    """Each step said in full, using what the steps before it opened or made."""
    return contextualize_info(steps)[0]


def contextualize_info(steps: list[str]) -> tuple[list[str], bool]:
    """(the steps said in full, whether any step needed an earlier one to make sense: "it", a site, a settings page,
    Calculator). Saying which app to type in doesn't count: the whole request already says that."""
    from . import language

    out: list[str] = []
    needed = False
    app = site = made = None
    for s in steps:
        t = s.strip()
        low = t.lower()
        # "open it" / "show it" right after making a folder or file: that thing
        if made and re.match(r"^(?:open|show(?:\s+me)?)\s+(?:it|that|this|that\s+folder|the\s+folder|the\s+new\s+folder)$", low):
            t, needed = f"open {made}", True
        # "search for X" right after going to a site: search that site
        m = re.match(r"^(?:search|look\s+up|find|look\s+for)\s+(?:for\s+)?(?P<q>.+)$", t, re.I)
        if m and site and not site_search(t) and not re.search(r"\b(?:on|in)\s+(?:google|the\s+web|my\s+\w+)\b", low):
            t, needed = f"search {site} for {m.group('q')}", True
        # "go to Sound" right after opening System Settings: that settings page
        m = re.match(r"^(?:go\s+to|open|click(?:\s+on)?|show(?:\s+me)?|select)\s+(?:the\s+)?(?P<p>.+?)"
                     r"(?:\s+(?:page|section|pane|tab|settings))?$", t, re.I)
        if m and app == "System Settings" and language.settings_pane(m.group("p")):
            t, needed = f"open {m.group('p')} settings", True
        # "work out 25 times 4" right after opening Calculator: do it in Calculator
        m = re.match(r"^(?:work\s+out|calculate|compute|figure\s+out|do|add\s+up|solve)\s+(?P<e>.+)$", t, re.I)
        if m and app == "Calculator" and re.search(r"\d", m.group("e")):
            e = m.group("e")
            for pat, op in _WORDNUM:
                e = re.sub(pat, op, e, flags=re.I)
            e = re.sub(r"\s+", "", e)
            t, needed = f"calculate {e} in calculator", True
        # "type hello" / "make a new document" right after opening an app: in that app
        # ("type hello" stays as it is: it types into the app in front, which is the one just opened)
        if app and app not in ("System Settings", "Safari", "Finder") and \
                re.match(r"^(?:make|create|start|open)\s+(?:a\s+)?new\s+(?:document|doc|file|note|window)$", t, re.I):
            t = f"in {app}, {t}"
        out.append(t)
        # what this step opens or makes, for the steps after it
        p = language.plan(t, language.DialogState())
        for st in (p or {}).get("plan", []):
            if st.get("skill") == "open_app":
                app, site = st.get("app"), None if st.get("app") != "Safari" else site
            elif st.get("skill") == "open_settings":
                app = "System Settings"
            elif st.get("skill") == "open_url":
                app, site = "Safari", site_key(st.get("url", "")) or site
        m = re.match(r"^(?:in\s+(?P<app>[\w ]+?),\s+)?(?:open|launch|start)\s+(?P<a>[\w ]+?)$", t, re.I)
        if m and not p:
            app = language.nice_app(m.group("a")) if hasattr(language, "nice_app") else m.group("a")
        m = re.search(r"\b(?:new\s+)?folder\s+(?:on\s+(?:the\s+|my\s+)?(?P<w>desktop|documents|downloads)\s+)?"
                      r"(?:called|named)\s+[\"']?(?P<n>[^\"',]+?)[\"']?(?:\s+on\s+(?:the\s+|my\s+)?(?P<w2>desktop|documents|"
                      r"downloads))?$", t, re.I)
        if m and re.match(r"^(?:make|create|add)\b", t, re.I):
            where = (m.group("w") or m.group("w2") or "desktop").title()
            made = f"~/{where}/{m.group('n').strip()}"
        m = re.match(r"^(?:go\s+to|open|visit)\s+(?:the\s+)?(?P<s>[\w.-]+\.(?:com|org|net)|youtube|wikipedia|amazon|reddit)\b",
                     t, re.I)
        if m and site_key(m.group("s")):
            site = site_key(m.group("s"))
    return out, needed


def swallowed(plan: list[dict]) -> bool:
    """A planned step whose words hold another step ("search for Mount Everest, then click the Talk tab")."""
    from urllib.parse import unquote_plus

    for st in plan or []:
        for k in ("query", "text", "url", "compose"):
            v = unquote_plus(str(st.get(k) or ""))
            if v and _SEP.search(v) and len(v.split()) > 2:
                return True
    return False
