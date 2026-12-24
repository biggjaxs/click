"""'Where's the recycle bin?', 'how do I clear my history?', 'where do I change my wallpaper?': answered at once for the
computer and browser they're really using, from click_protocol/places.py. No AI, so it's never a Mac answer on a PC."""
from __future__ import annotations

import re

from click_protocol import computer, places

from .intents import settings_pane

_I = re.I
_LEAD = r"^\W*(?:(?:hey|hi|ok|okay|yo|so|um+|roxxe|please|pls|and|now|wait)[,\s]+)*"
_WHERE = re.compile(_LEAD + r"(?:(?:can|could|would|will)\s+(?:you|u)\s+)?(?:please\s+)?(?:help\s+me\s+|do\s+you\s+know\s+)?(?:"
                    r"(?:(?:show|tell)\s+me\s+|point\s+(?:me\s+)?to\s+)?where(?:'?s|\s+is|\s+are|\s+(?:the\s+(?:heck|hell)\s+)(?:is|are)|\s+(?:can|do|would|did|could)\s+(?:i|you|we)\s+"
                    r"(?:find|see|look\s+at|get\s+to|go\s+(?:to|for)|open|check|change|set|manage|turn\s+(?:on|off)|clear|delete|put))?|"
                    r"how\s+(?:do|can|would|to)\s*(?:i|you|we)?\s*(?:find|see|look\s+at|get\s+(?:to|into)|open|go\s+to|check|change|set|manage|view|clear|delete|erase|turn\s+(?:on|off)|adjust|connect\s+to|install)|"
                    r"i\s+(?:can'?t|cannot|can\s+not|don'?t)\s+(?:find|see)|i(?:'m|\s+am)\s+looking\s+for|find|locate|point\s+(?:at|to)|show\s+me|what\s+happened\s+to|i\s+(?:lost|need\s+to\s+find))"
                    r"\s+(?P<x>.{2,70}?)\s*[?.!]*$", _I)
_CHANGE = re.compile(r"\b(?:change|set|manage|turn\s+(?:on|off)|adjust|connect\s+to|check|install)\b", _I)
_CLEAR = re.compile(r"\b(?:clear|delete|erase|wipe)\b", _I)
_IN_BROWSER = re.compile(r"\s+(?:in|on|from|with|for|using)\s+(?:the\s+|my\s+)?(?P<b>safari|(?:google\s+)?chrome|(?:microsoft\s+)?edge|(?:mozilla\s+)?firefox|brave|(?:web\s+)?browser|internet)\b", _I)
_ON_PC = re.compile(r"\s+(?:(?:is|are|at|located|please|pls|again|thing|icon)|(?:on|in|for)\s+(?:my|this|the|a)\s+(?:computer|pc|laptop|mac|macbook|screen|machine|desktop|taskbar|dock|start\s+menu)|"
                    r"(?:on|in)\s+(?:windows(?:\s+1[01])?|linux|ubuntu|kde|mint|here))$", _I)
_OTHER_OS = re.compile(r"\b(?:iphone|ipad|android|phone|chromebook)\b", _I)
# settings asked for in everyday words
_EVERYDAY = {
    "Wallpaper": r"(?:desktop\s+)?(?:wallpaper|background)(?:\s+(?:picture|image))?", "Displays": r"(?:screen|display)\s+(?:resolution|size|settings?)|text\s+size|second\s+(?:monitor|screen)|(?:external\s+)?monitors?",
    "Sound": r"(?:microphone|mic|speakers?|audio|sound)(?:\s+(?:settings?|input|output))", "Touch ID & Password": r"(?:my\s+)?(?:computer|login|log-?in|pc|windows|sign-?in|laptop)\s+(?:password|pin)|fingerprint(?:\s+settings)?",
    "Default Apps": r"default\s+(?:web\s+)?(?:browser|apps?|programs?|email(?:\s+app)?)", "Startup Apps": r"(?:start-?\s?up|login)\s+(?:apps?|items|programs?)|what\s+(?:apps?\s+)?(?:opens?|starts?)\s+(?:when\s+.*|by\s+itself|at\s+startup)",
    "Installed Apps": r"(?:the\s+)?(?:installed\s+(?:apps|programs)|uninstall(?:er)?(?:\s+.*)?|add\s+or\s+remove\s+programs|apps?\s+to\s+(?:uninstall|remove))",
    "Software Update": r"(?:(?:software|system|windows|mac(?:os)?|computer|ubuntu|linux)\s+)?updates?(?:\s+(?:for\s+(?:my|this)\s+computer))?", "Printers & Scanners": r"(?:a\s+)?printers?(?:\s+settings)?|scanner",
    "Storage": r"(?:storage|disk)(?:\s+space)?|how\s+much\s+(?:storage|space)\s+(?:i\s+have|is\s+left)", "Date & Time": r"time\s*zone|(?:date|time|clock)\s+settings",
    "Appearance": r"dark\s+mode|light\s+mode|(?:the\s+)?theme", "Keyboard": r"keyboard\s+(?:language|settings|layout)", "Mouse": r"mouse\s+(?:speed|settings)", "Trackpad": r"(?:trackpad|touchpad)(?:\s+(?:speed|settings))?",
    "Lock Screen": r"lock\s+screen(?:\s+settings)?|screen\s*saver", "Notifications": r"notification\s+settings", "Users & Groups": r"(?:user\s+)?accounts?\s+settings|(?:another|new)\s+user",
    "Accessibility": r"accessibility(?:\s+settings)?", "Privacy & Security": r"privacy(?:\s+settings)?|app\s+permissions", "General": r"(?:my\s+)?(?:computer|system|pc)\s+(?:info(?:rmation)?|specs|name)|(?:which|what)\s+version\s+of\s+(?:windows|linux|macos|ubuntu)\s+(?:i\s+have|this\s+is)",
}


def _pane(x: str) -> str | None:
    x = re.sub(r"^(?:the|my|your|a|an)\s+", "", x.strip(), flags=_I)
    for pane, pat in _EVERYDAY.items():
        if re.fullmatch(pat, x, _I):
            return pane
    m = re.fullmatch(r"(?P<p>.+?)\s+(?:settings?|preferences|options|page\s+in\s+settings)", x, _I) or re.fullmatch(r"settings?\s+for\s+(?:the\s+|my\s+)?(?P<p>.+)", x, _I)
    if m:
        return settings_pane(m.group("p"))
    return None


# whole questions that don't name a place
_HOW = _LEAD + r"(?:(?:can|could)\s+you\s+)?(?:tell\s+me\s+|show\s+me\s+)?(?:how\s+(?:do|can|would|to)\s*(?:i|you|we)?\s*|where\s+(?:do|can)\s+i\s+)"
_PC_NAME = r"(?:(?:my|the|this)\s+)?(?:computer|pc|laptop|mac|macbook|machine)(?:\s+off)?"
_WHOLE = [("shut down", re.compile(_HOW + rf"(?:(?:shut\s*down|turn\s+off|power\s+off|restart|reboot|log\s+out\s+of|sign\s+out\s+of|turn)\s+{_PC_NAME}|(?:shut\s*down|restart|reboot))\s*[?.!]*$", _I)),
          ("Software Update", re.compile(_HOW + rf"(?:(?:check|look)\s+for\s+(?:\w+\s+)?updates?|update\s+(?:windows|ubuntu|linux|macos|{_PC_NAME}))(?:\s+on\s+{_PC_NAME})?\s*[?.!]*$", _I)),
          ("Installed Apps", re.compile(_HOW + r"(?:uninstall|remove|delete|get\s+rid\s+of)\s+(?:an?|my|some|old|the)?\s*(?:apps?|programs?|software)(?:\s+(?:i\s+don'?t\s+(?:use|want|need).*|from\s+.*|on\s+.*))?\s*[?.!]*$", _I)),
          ("force", re.compile(_HOW + r"(?:force\s+(?:quit|close)|close|quit|stop|kill)\s+(?:an?|the|my|this)\s+(?:frozen|stuck|crashed|unresponsive)\s+(?:app|program|window)\s*[?.!]*$", _I))]
_CHANGES = {"Wi-Fi", "Bluetooth", "Displays", "Sound", "Wallpaper", "Keyboard", "Mouse", "Trackpad", "Appearance", "Night Light", "Default Apps", "Startup Apps"}
_SAID = {"Touch ID & Password": "password", "Displays": "display", "Printers & Scanners": "printer", "Privacy & Security": "privacy", "Date & Time": "date and time",
         "Users & Groups": "accounts", "General": "about"}


def _setting(pane: str, look: str) -> dict | None:
    say, name = places.settings_way(pane, look), _SAID.get(pane, pane.lower() if pane != "Wi-Fi" else pane)
    if not say:
        return None
    more = f" Or say \u201copen {name} settings\u201d and I'll take you there." if settings_pane(name) and say.startswith("Open **") else ""
    return {"say": say + more, "point": "", "kind": "settings"}


def _spot(key: str, look: str) -> dict | None:
    hit = places.spot(key, look) if look != "mac" else None  # (on a Mac, Roxxe's Mac map points at these)
    return {"say": hit["say"], "point": hit["key"], "kind": "spot"} if hit else None


def answer(text: str, front_app: str = "") -> dict | None:
    """{"say", "point": what to look for on the screen or "", "kind"} or None when it's about something else."""
    t = " ".join((text or "").replace("\u2019", "'").split())
    if _OTHER_OS.search(t):
        return None
    for what, rx in _WHOLE:
        if rx.match(t):
            return _spot({"force": "task manager"}.get(what, what), computer.look()) or _setting(what, computer.look())
    m = _WHERE.match(t)
    if not m or len(t.split()) > 20:
        return None
    x, verb = m.group("x"), t[:m.start("x")]
    system, look = computer.system(), computer.look()
    if system == "mac" and re.search(r"\b(?:windows(?:\s+1[01])?|pc|linux|ubuntu)\b", t, _I) or system != "mac" and re.search(r"\b(?:mac|macbook|macos)\b", t, _I):
        return None  # about another kind of computer than this one
    b = _IN_BROWSER.search(x)
    browser = computer.browser_key(b.group("b")) if b else ""
    if b:
        x = (x[:b.start()] + x[b.end():]).strip()
    named = re.match(r"^(?:the\s+|my\s+)?(safari|(?:google\s+)?chrome|(?:microsoft\s+)?edge|firefox|brave)(?:'?s)?\s+", x, _I)
    browser = browser or (computer.browser_key(named.group(1)) if named else "")
    for _ in range(3):
        x = _ON_PC.sub("", x).strip()
    x = re.sub(r"^(?:the|my|your|our|a|an|that|this|all\s+my|all\s+the)\s+", "", x, flags=_I).strip()
    if not x:
        return None
    browser = browser or computer.browser_key(front_app) or computer.default_browser()
    if system != "mac" and browser == "safari":
        return {"say": f"Safari only runs on Apple devices. On this computer you have {computer.BROWSERS.get(computer.default_browser(), 'another browser')}.", "point": "", "kind": "browser"}
    if _CLEAR.search(verb):
        if re.fullmatch(places.WEB_WORDS["clear"], x, _I):
            say = places.web("clear", browser, system)
            return {"say": say, "point": "", "kind": "browser"} if say else None
        return None
    for what, pat in places.WEB_WORDS.items():
        if what == "clear" or not re.fullmatch(pat, x, _I) and not (b and what == "downloads" and re.fullmatch(r"downloads", x, _I)):
            continue
        say = places.web(what, browser, system)
        return {"say": say, "point": x if what in places.WEB_BUTTONS and what != "websettings" else "", "kind": "browser"} if say else None
    changing = bool(_CHANGE.search(verb))
    if changing and re.fullmatch(r"(?:the\s+)?(?:screen\s+|display\s+)?brightness|(?:the\s+)?volume", x, _I):
        return _spot(x, look)
    pane = _pane(x) or (settings_pane(x) if changing else None)
    if pane and (_pane(x) or pane in _CHANGES):
        return _setting(pane, look) or _spot(x, look)
    return _spot(x, look)
