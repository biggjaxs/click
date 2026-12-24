"""Understand common "do this on my computer" requests without relying on a small AI model.

parse_task("open notes and type today's date and time") ->
    {"plan": [{"skill": "open_app", "app": "notes"}, {"skill": "new_note", "text": "Tuesday, November 25, ..."}],
     "summary": "Open Notes and write today's date and time"}

point_target("where is the budget folder on my desktop?") -> "budget"
"""
from __future__ import annotations

import datetime as dt
import re

from click_protocol import computer

_LEAD = r"^(?:hey click,?\s+|ok(?:ay)?,?\s+|can you\s+|could you\s+|would you\s+|will you\s+|please\s+|i want you to\s+|i need you to\s+)*"
_APP = r"(?:the\s+)?(?P<app>[\w .'-]+?)(?:\s+app(?:lication)?)?"


def _expand(text: str, now: dt.datetime | None = None) -> str:
    """Replace "today's date", "the time", etc. with the real values."""
    now = now or dt.datetime.now()
    date = now.strftime("%A, %B ") + str(now.day) + now.strftime(", %Y")
    time = now.strftime("%I:%M %p").lstrip("0")
    rules = [
        (r"\b(?:today'?s|the(?: current)?|current)\s+date\s+and\s+(?:the\s+)?time\b", f"{date}, {time}"),
        (r"\b(?:today'?s|the(?: current)?|current)\s+time\s+and\s+(?:the\s+)?date\b", f"{date}, {time}"),
        (r"\bdate\s+and\s+time\b", f"{date}, {time}"),
        (r"\b(?:today'?s|the(?: current)?|current)\s+date\b", date),
        (r"\b(?:the(?: current)?|current)\s+time\b", time),
        (r"\btoday'?s\s+day\b", now.strftime("%A")),
    ]
    out = text
    for pat, rep in rules:
        out = re.sub(pat, rep, out, flags=re.I)
    return out.strip().strip('"“”').strip()


def _clean_song(q: str) -> str:
    q = re.sub(r"^(?:the\s+)?(?:song|track)\s+", "", q.strip(), flags=re.I)
    q = re.sub(r"\s+(?:song|track)$", "", q, flags=re.I)
    q = re.split(r"\s+by\s+", q, maxsplit=1, flags=re.I)[0]  # Music's search matches song names
    return q.strip().strip('"“”.!?').strip()


# ---- "Roxxe" (Roxxe's own cursor) --------------------------------------------------------------------
_CLICKY_WORDS = [
    r"\b(?:using|with|via|through|by)\s+(?:my\s+|the\s+|your\s+)?(?:clicky|roxxe|roxy|roxie|roxi|rocksy|(?:the\s+)?(?:ai\s+|purple\s+)?cursor)\b",
    r"^(?:hey|hi|ok|okay|yo)?,?\s*(?:clicky|roxxe|roxy|roxie|roxi|rocksy)[,:!]?\s+",
    r"\b(?:use|have|let|get)\s+(?:clicky|roxxe|roxy|roxie|roxi|rocksy|your cursor|the cursor)\s+(?:to\s+)?",
    r"\b(?:clicky|roxxe|roxy|roxie|roxi|rocksy),?\s+(?:please\s+|can you\s+|could you\s+)?(?=open|show|where|point|find|play|type|make|write|click)",
]
SUMMON = re.compile(r"^(?:hey|hi|hello|yo|ok|okay)?[,!\s]*(?:show me |show |open |summon |call |where(?:'s| is| are) |find |"
                    r"bring (?:out|up) |"
                    r"come (?:here|out|back)[,!\s]*)?(?:the\s+|my\s+|your\s+)?(?:clicky|roxxe|roxy|roxie|roxi|rocksy)(?:\s+(?:come (?:here|out|back)|"
                    r"appear|show yourself|are you there|wake up))?[\s?!.]*$", re.I)


def mentions_clicky(text: str) -> bool:
    return bool(re.search(r"\b(?:clicky|roxxe|roxy|roxie|roxi|rocksy)\b", text, re.I))


def strip_clicky(text: str) -> str:
    """'Open System Settings with Roxxe' -> 'Open System Settings'."""
    t = text
    for pat in _CLICKY_WORDS:
        t = re.sub(pat, " ", t, flags=re.I)
    return re.sub(r"\s{2,}", " ", t).strip(" ,")


def is_summon(text: str) -> bool:
    return bool(SUMMON.match(text.strip()))


# System Settings sections people ask for, by the words they use (key = the section's real name)
SETTINGS_PANES = {
    "Wi-Fi": ["wifi", "wi-fi", "wi fi", "wireless", "internet"], "Bluetooth": ["bluetooth", "airpods"],
    "Network": ["network", "vpn", "ethernet"], "Displays": ["display", "displays", "screen resolution", "monitor",
                                                             "resolution", "night shift"],
    "Sound": ["sound", "volume", "audio", "speaker", "speakers", "microphone", "mic"],
    "Battery": ["battery", "power", "energy", "low power"], "Wallpaper": ["wallpaper", "background", "desktop picture"],
    "Privacy & Security": ["privacy", "security", "privacy & security", "privacy and security", "permissions"],
    "Screen Recording": ["screen recording", "screen capture"], "Accessibility": ["accessibility"],
    "Notifications": ["notifications", "notification", "alerts"], "Software Update": ["software update", "update",
                                                                                     "updates", "macos update"],
    "Keyboard": ["keyboard", "shortcuts", "keyboard shortcuts"], "Trackpad": ["trackpad", "touchpad"],
    "Mouse": ["mouse"], "Appearance": ["appearance", "dark mode", "light mode", "theme"],
    "Desktop & Dock": ["dock", "desktop & dock", "desktop and dock", "mission control", "hot corners"],
    "Users & Groups": ["users", "accounts", "users & groups"], "Lock Screen": ["lock screen", "screen saver"],
    "Touch ID & Password": ["touch id", "password", "login password"], "Storage": ["storage", "disk space"],
    "Date & Time": ["date", "time", "date & time", "date and time", "clock"], "Focus": ["focus", "do not disturb"],
    "Screen Time": ["screen time", "parental controls"], "Printers & Scanners": ["printer", "printers", "scanner"],
    "General": ["general", "about", "about this mac"], "Control Center": ["control center", "menu bar"],
    "Siri": ["siri", "apple intelligence"], "Apple Account": ["apple id", "apple account", "icloud"],
    "Brightness": ["brightness"],
}


if computer.system() != "mac":  # pages Windows and Linux have by other names
    SETTINGS_PANES.update({
        "Default Apps": ["default apps", "default app", "default browser", "default programs"], "Installed Apps": ["installed apps", "apps", "programs", "apps & features", "apps and features", "uninstall"],
        "Startup Apps": ["startup apps", "startup", "startup programs", "login items", "autostart"], "Night Light": ["night light", "blue light"],
        "Personalization": ["personalization", "personalisation"], "Taskbar": ["taskbar", "task bar", "panel"], "Start": ["start menu", "start"], "Themes": ["themes"],
        "Language & Region": ["language", "region", "language & region", "language and region"], "Clipboard": ["clipboard"], "Multitasking": ["multitasking", "snap"], "Recovery": ["recovery"]})
    SETTINGS_PANES["Software Update"] += ["windows update", "windows updates", "system update"]
    SETTINGS_PANES["Touch ID & Password"] += ["sign-in options", "sign in options", "pin", "fingerprint", "windows hello"]
    SETTINGS_PANES["Displays"].remove("night shift")
    SETTINGS_PANES["Night Light"].append("night shift")


def settings_pane(words: str) -> str | None:
    w = words.lower().replace("\u2011", "-").strip(" .")
    w = re.sub(r"^(?:system|mac|macbook|computer)\s+", "", w)
    for pane, keys in SETTINGS_PANES.items():
        if w in keys or w == pane.lower():
            return "Displays" if pane == "Brightness" else pane
    return None


def parse_task(text: str, now: dt.datetime | None = None) -> dict | None:
    t = re.sub(_LEAD, "", strip_clicky(text.strip()), flags=re.I).rstrip(" .!?")
    if not t:
        return None
    # --- Notes ---------------------------------------------------------------------------------
    m = (re.match(r"^(?:open|launch|go to|start)\s+(?:the\s+)?notes?(?:\s+app)?(?:,|\s+and)?\s*(?:then\s+)?"
                  r"(?:type|write|put|add|enter|jot down|note down|make a note(?:\s+(?:saying|that says|with|of))?)"
                  r"(?:\s+(?:in|down))?\s+(?P<x>.+)$", t, re.I)
         or re.match(r"^(?:make|create|write|start|add|take)\s+(?:a\s+)?(?:new\s+)?note(?:\s+(?:saying|that says|with|of|about|:))?\s+(?P<x>.+)$", t, re.I)
         or re.match(r"^(?:write|type|put|jot)\s+(?P<x>.+?)\s+(?:in|into|on)\s+(?:a\s+)?(?:new\s+)?notes?(?:\s+app)?$", t, re.I))
    if m:
        body = _expand(m.group("x"), now)
        return {"plan": [{"skill": "open_app", "app": "Notes"}, {"skill": "new_note", "text": body}],
                "summary": f"Open Notes and write “{body[:50]}”"}
    # --- Music -----------------------------------------------------------------------------------------
    m = (re.match(r"^(?:open|launch|go to|start)\s+(?:the\s+)?(?:apple\s+)?music(?:\s+app)?(?:,|\s+and)?\s*(?:then\s+)?"
                  r"play\s+(?P<q>.+)$", t, re.I)
         or re.match(r"^play\s+(?P<q>.+?)\s+(?:on|in|from|with)\s+(?:apple\s+)?music(?:\s+app)?$", t, re.I)
         or re.match(r"^play\s+(?:the\s+)?(?:song|track)\s+(?P<q>.+)$", t, re.I)
         or re.match(r"^play\s+(?P<q>(?!some\b|music\b|a\b)\S.+)$", t, re.I))
    if m:
        q = _clean_song(m.group("q"))
        if q:
            return {"plan": [{"skill": "open_app", "app": "Music"}, {"skill": "play_music", "query": q}],
                    "summary": f"Open Music and play “{q}”"}
    # --- A part of System Settings: "open Wi-Fi settings", "take me to bluetooth settings" ---------------
    m = re.match(r"^(?:open|show|go to|take me to|bring up|open up|show me)\s+(?:the\s+|my\s+)?(?P<p>[\w &\-\u2011]+?)\s+"
                 r"(?:settings|preferences|prefs|options)$", t, re.I) \
        or re.match(r"^(?:open|show|go to|take me to)\s+(?:system\s+)?settings\s+(?:for|to|on)\s+(?:the\s+|my\s+)?"
                    r"(?P<p>[\w &\-\u2011]+)$", t, re.I) \
        or re.match(r"^(?:change|turn on|turn off|connect to|adjust|fix)\s+(?:the\s+|my\s+)?(?P<p>wi-?fi|bluetooth|"
                    r"brightness|wallpaper|volume|sound|display|screen resolution)(?:\s+.*)?$", t, re.I)
    if m:
        pane = settings_pane(m.group("p"))
        if pane:
            return {"plan": [{"skill": "open_settings", "pane": pane}], "summary": f"Open {pane} in System Settings"}
    # --- Open an app, then type into it -----------------------------------------------------------------
    m = re.match(rf"^(?:open|launch|start)\s+{_APP}(?:,|\s+and)\s*(?:then\s+)?(?:type|write|enter)\s+(?P<x>.+)$", t, re.I)
    if m:
        body = _expand(m.group("x"), now)
        return {"plan": [{"skill": "open_app", "app": m.group("app")}, {"skill": "type_text", "text": body}],
                "summary": f"Open {m.group('app').strip().title()} and type “{body[:50]}”"}
    # --- Just open an app ----------------------------------------------------------------------------------------
    m = re.match(rf"^(?:open|launch|start|run)\s+{_APP}(?:\s+for me)?$", t, re.I)
    if m and len(m.group("app").split()) <= 4 and not re.search(r"\b(folder|file|document|tab|page|website|link)\b",
                                                                  m.group("app"), re.I):
        app = m.group("app").strip()
        return {"plan": [{"skill": "open_app", "app": app}], "summary": f"Open {app.title()}", "open_only": True}
    # --- Type into whatever app is in front --------------------------------------------------------------------------
    m = re.match(r"^(?:type|write|enter)\s+(?P<x>.+?)(?:\s+(?:here|for me|in this|in there))?$", t, re.I)
    if m and not re.match(r"^(?:a|an|me)\s", m.group("x"), re.I):
        body = _expand(m.group("x"), now)
        return {"plan": [{"skill": "type_text", "text": body}], "summary": f"Type “{body[:50]}”"}
    return None


# ---- "where is X?" -------------------------------------------------------------------------------------------
_POINT = re.compile(
    _LEAD + r"(?:(?:can|could|will|would)\s+(?:you|u|ya)\s+|pls\s+|plz\s+|yo\s+|hey\s+|um+\s+|so\s+)*"
    r"(?:show me\s+|tell me\s+|point out\s+|help me find\s+|i\s+(?:can'?t|cannot|dont|don'?t)\s+(?:find|see)\s+)?"
    r"(?:where(?:'s|s|\s+is|\s+are|\s+r|\s+can i find|\s+do i find|\s+would i find|\s+the\s+heck\s+is|\s+tf\s+is)?|"
    r"point(?:\s+(?:at|to|out))?|find|locate|show me|help me find|which(?:\s+one)?\s+is|what\s+one\s+is|"
    r"i\s+(?:can'?t|cannot|cant|dont|don'?t)\s+(?:find|see)|is\s+there\s+(?:a|an|any)|do\s+(?:you|u)\s+see\s+(?:a|an|any)|"
    r"how do i (?:find|get to))\s+(?:the\s+|my\s+|a\s+|an\s+|that\s+)?(?P<t>.+?)\s*[?.!]*$", re.I)
_TRAIL = [r"\s+(?:is|are|located|at|for me|pls|plz|please|again|rn|real quick|somewhere|anywhere|on here|"
          r"on this page|on the page|on (?:my|the) screen)$",
          r"\s+(?:on|in)\s+(?:my\s+|the\s+)?(?:home\s*screen|desktop|screen|computer|mac|macbook|laptop|dock|menu\s*bar|"
          r"top bar|toolbar|taskbar)$",
          # where it is, said like a person: "on the side", "at the top", "in this window", "down at the bottom"
          r"\s+(?:(?:up|down|over)\s+)?(?:on|in|at|along|near|by)\s+(?:the\s+|this\s+|that\s+|my\s+)?(?:very\s+)?"
          r"(?:top|bottom|side|left|right|corner|middle|center|edge|sidebar|side\s*bar|window|page|app|screen|thing|"
          r"top\s+(?:left|right)|bottom\s+(?:left|right)|left\s+side|right\s+side|top\s+bar|bottom\s+bar)"
          r"(?:\s+(?:of|on)\s+(?:the\s+|this\s+|my\s+)?(?:screen|window|page|app))?$",
          r"\s+(?:up\s+top|down\s+(?:there|here|below)|over\s+there|right\s+there|here|there|on\s+here|on\s+there)$"]
# "the wifi thing", "the battery symbol", "that trash can thingy": words people add that aren't part of the name
_FILLER = r"\s+(?:thing|thingy|thingie|symbol|logo|sign|one|guy)$"
_KIND = r"\s+(?:button|icon|option|tab|link|shortcut|key)$"  # "the new tab button": drop ONE kind word ("new tab", not "new")
SCREENISH = re.compile(r"\b(screen|desktop|dock|menu ?bar|button|icon|folder|file|app|window|settings|on my "
                       r"(?:computer|mac|laptop|pc)|wi-?fi|battery|trash|bluetooth|volume|sound|recycle\s+bin|start\s+(?:menu|button)|task\s?bar|"
                       r"system\s+tray|action\s+center|panel|clock)\b", re.I)


# Things in the world (a web search), never a control on the screen: a count, "cheap/best ...", "near me",
# "in <city>", or kinds of places, people, products and jobs.
_WORLDLY = re.compile(r"^(?:\d+|a\s+few|some|several|cheap(?:est)?|best|good|top|local)\s|\b(?:near\s+me|nearby|near\s+\w+|"
                      r"around\s+(?:here|me)|in\s+(?!(?:the\s+|this\s+|my\s+)?(?:menu|toolbar|sidebar|settings|finder|safari|"
                      r"chrome|window|dock|app|page|list|top|bottom|corner|left|right|middle)\b)[a-z]+(?:\s+[a-z]+)?$)|"
                      r"\b(?:jobs|internships|restaurants|shops|stores|businesses|companies|plumbers|places|hotels|"
                      r"apartments|houses|deals|flights|recipes|youtubers|people|teams|schools|colleges)\b", re.I)


def point_target(text: str) -> str | None:
    if is_summon(text):
        return None
    m = _POINT.match(strip_clicky(text.strip()))
    if not m:
        return None
    if re.match(r"(?i)^\W*(?:(?:can|could)\s+(?:you|u)\s+)?(?:is\s+there|do\s+(?:you|u)\s+see)\b", text) and not re.search(
            r"(?i)\b(?:button|icon|link|box|tab|menu|option|field|key|bar|toggle|switch|arrow|logo)s?\b", text):
        return None  # "is there a way to fix this": a question, not something on the screen
    t = m.group("t").strip(" ?.!'\"")
    changed = True
    while changed and t:
        changed = False
        for pat in _TRAIL:
            new = re.sub(pat, "", t, flags=re.I).strip()
            if new != t and new:
                t, changed = new, True
    if _WORLDLY.search(t) and not SCREENISH.search(t):
        return None  # "find part time jobs for teens in st paul": things out in the world, not on the screen
    t = re.sub(_FILLER, "", t, flags=re.I).strip() or t
    t = re.sub(r"\s+(?:app|application)$", "", t, flags=re.I).strip() or t  # "the notes app" -> Notes
    t = re.sub(r"^(?:little|tiny|small|big)\s+", "", t, flags=re.I).strip() or t
    t = re.sub(r"\s+can$", "", t, flags=re.I) if re.match(r"(?i)trash\s+can$", t) else t  # "trash can" -> Trash
    if re.match(r"(?i)^(?:do|did|does|should|can|could|would)\s+i\b", t):
        return None  # "where do i type my answer": a question about what to do, not the name of something to point at
    t = re.sub(_KIND, "", t, count=1, flags=re.I).strip() or t
    t = re.sub(r"\s+(?:folder|file)$", "", t, flags=re.I).strip() or t
    return t if 0 < len(t) <= 60 else None
