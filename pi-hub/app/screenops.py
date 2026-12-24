"""Screen tasks: "search wikipedia for plate tectonics", "in Safari open a new tab", "click the Images tab".

Small models are bad at "where on the screen do I click?" but good at "which of these numbered things?". So:

1. Recipes: common jobs done with fixed steps (keyboard shortcuts, web addresses, menus). No AI guessing.
2. Numbered-list mode: Roxxe reads the buttons, links and text boxes in the front window (Accessibility), shows
   the model a SHORT numbered list ("3. link “Images”") and the model answers with ONE action
   ({"do": "click", "item": 3}). Roxxe does it, looks again, checks the screen really changed, and repeats.
3. A bigger model takes over when the quick one gets stuck (picked a number that isn't there, or nothing changed).

Safety: risky buttons (send, submit, delete, post...) always ask, even with "Always allow". Buying/paying buttons
and password boxes are never touched: Roxxe stops and tells you to do that part yourself.
"""
from __future__ import annotations

import json
import re
from urllib.parse import quote_plus

# ---- which messages are screen tasks --------------------------------------------------------------------------------
_ACT = re.compile(
    r"^(?:(?:hey\s+)?roxxe[,\s]+)?(?:(?:please|can\s+you|could\s+you|would\s+you|go\s+ahead\s+and|now)\s+)*"
    r"(?:click|double[-\s]?click|press|tap|hit|select|choose|pick|check|uncheck|tick|untick|toggle|switch\s+to|"
    r"turn\s+(?:on|off)|enable|disable|expand|collapse|sort|filter|scroll|go\s+(?:to|back|forward)|navigate|"
    r"fill\s+(?:in|out)|type|enter|search|find|look\s+up|open|close|reopen|reload|refresh|zoom|bookmark|"
    r"make|create|start|add|in\s+(?:safari|chrome|edge|firefox|brave|file\s+explorer|files|notepad|outlook|finder|notes|mail|calendar|settings|system\s+settings|"
    r"textedit|pages|word|calculator|music|messages|preview|maps|photos|reminders))\b", re.I)
_QUESTION = re.compile(r"^\s*(?:how|what|why|where|when|who|which|is|are|do|does|can\s+i|should|teach|show\s+me|"
                       r"tell\s+me|explain)\b", re.I)
_UI_WORDS = re.compile(r"\b(?:button|link|tab|menu|box|field|checkbox|toggle|page|site|website|window|search\s+bar|"
                       r"address\s+bar|sidebar|dropdown|option|setting|settings|safari|chrome|edge|firefox|brave|file\s+explorer|notepad|finder|notes|calculator|"
                       r"textedit|wikipedia|youtube|google|amazon|on\s+(?:the|this)\s+(?:page|screen|site))\b", re.I)


def wants(text: str) -> bool:
    """A screen job (not a question, not chit-chat). Runs after Roxxe's fixed commands, so simple ones
    ("open Safari", "turn on dark mode") are already done before this is asked."""
    t = (text or "").strip()
    if not t or _QUESTION.search(t) or len(t.split()) > 40:
        return False
    if recipe(t):
        return True
    return bool(_ACT.search(t) and (_UI_WORDS.search(t) or re.search(r"\b(?:click|press|tap|select|choose|type|"
                                                                     r"check|uncheck|toggle|scroll)\b", t, re.I)))


_INTO_BOX = re.compile(r"^(?:(?:please|can\s+you|could\s+you)\s+)*(?:type|enter|put|write|fill\s+in)\s+.{1,120}?\s+(?:in|into|in\s+to)"
                       r"\s+(?:the\s+)?[\w\s'-]{0,30}?(?:box|field|bar|search|text\s*box)\b", re.I)


def prefer(text: str) -> bool:
    """Recipes that know better than Roxxe's older command list: searching a particular site ("search youtube for X"
    used to search Google), "in Safari, ...", folders with names, Calculator, find on this page."""
    t = goal_from(text)
    m = _SEARCH_ON.match(t) or _SEARCH_FOR_ON.match(t)
    if m and m.group("site").lower() != "google":
        return True
    return bool(_IN_APP.match(t) or _NEW_FOLDER_NAMED.search(t) or _CALC.search(t) or _FIND_ON_PAGE.search(t))


_BOX_GOAL = re.compile(r"^(?:type|enter|put|write|fill\s+in)\s+[\"“']?(?P<text>.{1,120}?)[\"”']?\s+(?:in|into|in\s+to)\s+"
                       r"(?:the\s+)?(?P<box>[\w\s'-]{0,30}?(?:box|field|bar|search|text\s*box))\s*[.!]*$", re.I)


def box_goal(goal: str) -> tuple[str, str] | None:
    """'type plate tectonics in the search box' -> ('plate tectonics', 'search box')."""
    m = _BOX_GOAL.match((goal or "").strip())
    if m:
        return m.group("text").strip(), m.group("box").strip()
    m = re.match(r"^(?:search|look)\s+(?:for\s+)?[\"\u201c']?(?P<text>.{1,100}?)[\"\u201d']?\s*(?:in\s+(?:here|this\s+app))?\s*[.!]*$",
                 (goal or "").strip(), re.I)
    return (m.group("text").strip(), "search box") if m else None


_ADDRESS = re.compile(r"smart\s+search\s+field|address(?:\s+and\s+search)?|\burl\b|location\s+bar|search\s+or\s+enter\s+"
                      r"(?:website|address)", re.I)
_WANTS_ADDRESS = re.compile(r"\b(?:address|url|website|web\s+address|link\s+bar|top\s+bar)\b", re.I)


def is_address_bar(e: dict) -> bool:
    """The browser's own address bar (not a search box on the web page)."""
    return bool(_ADDRESS.search(str(e.get("label") or e.get("name") or "")))


def find_box(items: dict[int, dict], box: str) -> tuple[int, int]:
    """(text box number, or 0; a button that opens it, like Wikipedia's 'Search' button, or 0)."""
    words = _words(box) - {"box", "field", "bar", "text"}
    boxes = [n for n, e in items.items() if e["kind"] in ("text box", "search box")]
    if not _WANTS_ADDRESS.search(box or ""):  # "the search box" on a web page means the page's own box
        boxes = [n for n in boxes if not is_address_bar(items[n])] + [n for n in boxes if is_address_bar(items[n])]
    else:
        for n in boxes:
            if is_address_bar(items[n]):
                return n, 0
    if "search" in words:  # a search goes in a real search box, never a note or document body
        for n in boxes:
            if items[n]["kind"] == "search box":
                return n, 0
        boxes = [n for n in boxes if items[n].get("role") != "TextArea"]
    if not words:  # just "the text box": the main writing area if there is one, else the first box
        areas = [n for n in boxes if items[n].get("role") == "TextArea"]
        if areas or boxes:
            return (areas or boxes)[0], 0
    for n in boxes:
        if words & _words(items[n].get("label", "")):
            return n, 0
    if len(boxes) == 1 and not words:
        return boxes[0], 0
    for n, e in items.items():
        if e["kind"] == "button" and words and words & _words(e.get("label", "")):
            return 0, n
    return 0, 0


_WRITE_GOAL = re.compile(r"\b(?:write|type|draft|note|document|doc|essay|paragraph|text\s+(?:box|area))\b", re.I)


def may_write_in_area(goal: str) -> bool:
    """Typing into a note or document body is only OK when the goal is about writing (not searching)."""
    g = goal or ""
    return bool(_WRITE_GOAL.search(g)) and not re.match(r"^\s*(?:search|look|find)\b", g, re.I)


def names_a_box(text: str) -> bool:
    """'type hello in the search box': a particular box on screen (not just where the cursor is)."""
    return bool(_INTO_BOX.search((text or "").strip()))


# ---- recipes: fixed, reliable steps -----------------------------------------------------------------------------------
SEARCH_SITES = {
    "google": "https://www.google.com/search?q={q}",
    "google images": "https://www.google.com/search?tbm=isch&q={q}",
    "images": "https://www.google.com/search?tbm=isch&q={q}",
    "youtube": "https://www.youtube.com/results?search_query={q}",
    "wikipedia": "https://en.wikipedia.org/w/index.php?search={q}",
    "amazon": "https://www.amazon.com/s?k={q}",
    "ebay": "https://www.ebay.com/sch/i.html?_nkw={q}",
    "reddit": "https://www.reddit.com/search/?q={q}",
    "maps": "https://maps.apple.com/?q={q}",
    "apple maps": "https://maps.apple.com/?q={q}",
    "google maps": "https://www.google.com/maps/search/{q}",
    "github": "https://github.com/search?q={q}",
    "spotify": "https://open.spotify.com/search/{q}",
    "pinterest": "https://www.pinterest.com/search/pins/?q={q}",
    "twitter": "https://x.com/search?q={q}",
    "x": "https://x.com/search?q={q}",
    "tiktok": "https://www.tiktok.com/search?q={q}",
    "instagram": "https://www.instagram.com/explore/search/keyword/?q={q}",
    "etsy": "https://www.etsy.com/search?q={q}",
    "quizlet": "https://quizlet.com/search?query={q}",
    "khan academy": "https://www.khanacademy.org/search?page_search_query={q}",
    "dictionary": "https://www.merriam-webster.com/dictionary/{q}",
    "news": "https://news.google.com/search?q={q}",
}
_SITE_ALT = "|".join(sorted((re.escape(k) for k in SEARCH_SITES), key=len, reverse=True))
_SEARCH_ON = re.compile(rf"^(?:.*?\b)?(?:search|look\s+up|find|look\s+for)\s+(?:on\s+|in\s+)?(?P<site>{_SITE_ALT})\s+"
                        rf"(?:for\s+)?(?P<q>.+?)\s*[.!]*$", re.I)
_SEARCH_FOR_ON = re.compile(rf"^(?:.*?\b)?(?:search(?:\s+for)?|look\s+up|find|look\s+for)\s+(?P<q>.+?)\s+(?:on|in|using)\s+"
                            rf"(?P<site>{_SITE_ALT})\s*[.!]*$", re.I)
_GO_URL = re.compile(r"^(?:.*?\b)?(?:go\s+to|open|visit|navigate\s+to|take\s+me\s+to|pull\s+up)\s+(?:the\s+)?(?:website\s+)?"
                     r"(?P<url>(?:https?://)?[\w-]+(?:\.[\w-]+)*\.(?:com|org|net|edu|gov|io|co|us|ai|app|dev|me|tv|ly|online)"
                     r"(?:/\S*)?)\s*(?:in\s+(?:safari|chrome|the\s+browser))?\s*[.!]*$", re.I)

# browser / app shortcuts: (pattern, keys, what it does)
KEY_RECIPES = [
    (r"\b(?:open|make|start)\s+(?:a\s+)?new\s+(?:browser\s+|safari\s+|chrome\s+|edge\s+|firefox\s+|brave\s+)?tab\b", "cmd+t", "Opened a new tab"),
    (r"\bclose\s+(?:this|the|my)\s+(?:current\s+)?tab\b", "cmd+w", "Closed the tab"),
    (r"\b(?:reopen|bring\s+back|undo\s+close)\s+(?:the\s+)?(?:last\s+)?(?:closed\s+)?tab\b", "cmd+shift+t", "Reopened the last tab"),
    (r"\b(?:open|make|start)\s+(?:a\s+)?new\s+(?:safari\s+|chrome\s+|edge\s+|firefox\s+|brave\s+|browser\s+)?window\b", "cmd+n", "Opened a new window"),
    (r"\b(?:open|start)\s+(?:a\s+)?(?:new\s+)?(?:private|incognito|inprivate)\s+(?:browsing\s+)?(?:window|tab)\b", "cmd+shift+n", "Opened a private window"),
    (r"\b(?:go\s+back|back\s+a\s+page|previous\s+page)\b", "cmd+[", "Went back a page"),
    (r"\b(?:go\s+forward|forward\s+a\s+page|next\s+page)\b", "cmd+]", "Went forward a page"),
    (r"\b(?:reload|refresh)\s+(?:the\s+|this\s+)?(?:page|tab|site)?\b", "cmd+r", "Reloaded the page"),
    (r"\bzoom\s+in\b", "cmd+=", "Zoomed in"),
    (r"\bzoom\s+out\b", "cmd+-", "Zoomed out"),
    (r"\b(?:reset\s+(?:the\s+)?zoom|actual\s+size)\b", "cmd+0", "Reset the zoom"),
    (r"\bbookmark\s+(?:this|the)\s+(?:page|site|website|tab)\b", "cmd+d", "Opened the bookmark box"),
    (r"\b(?:show|open)\s+(?:my\s+)?(?:browser\s+)?history\b", "cmd+y", "Opened your history"),
    (r"\b(?:show|open)\s+(?:my\s+)?downloads\s+list\b", "cmd+alt+l", "Opened your downloads list"),
    (r"\b(?:open|make|start|create)\s+(?:a\s+)?new\s+(?:blank\s+)?(?:document|doc|file|note|page)\b", "cmd+n", "Made a new document"),
    (r"\bselect\s+(?:all|everything)\b", "cmd+a", "Selected everything"),
    (r"\bcopy\s+(?:that|this|it|the\s+selection)\b", "cmd+c", "Copied it"),
    (r"\bpaste\s+(?:it|that|this)?\b", "cmd+v", "Pasted it"),
    (r"\bsave\s+(?:this|the|my)\s+(?:file|document|doc|work)\b", "cmd+s", "Saved it"),
    (r"\b(?:make|start|create)\s+(?:a\s+)?new\s+(?:finder\s+)?folder\b", "cmd+shift+n", "Made a new folder"),
    (r"\bminimi[sz]e\s+(?:this|the)\s+window\b", "cmd+m", "Minimized the window"),
    (r"\bclose\s+(?:this|the)\s+window\b", "cmd+w", "Closed the window"),
    (r"\b(?:show|open)\s+(?:the\s+)?(?:reader|reading)\s+(?:view|mode)\b", "cmd+shift+r", "Opened Reader view"),
]
_FIND_ON_PAGE = re.compile(r"\b(?:find|search\s+for|look\s+for)\s+[\"“']?(?P<q>.+?)[\"”']?\s+on\s+(?:this|the)\s+"
                           r"(?:page|site|website|tab|document)\b", re.I)
_IN_APP = re.compile(r"^(?:(?:please|can\s+you|could\s+you)\s+)*(?:in|on|inside|using)\s+(?P<app>system\s+settings|"
                     r"settings|safari|chrome|google\s+chrome|(?:microsoft\s+)?edge|firefox|brave|file\s+explorer|files|notepad|outlook|finder|notes|mail|calendar|textedit|pages|numbers|keynote|"
                     r"calculator|music|messages|preview|maps|photos|reminders|word|excel|powerpoint)\s*,?\s+(?P<rest>.+)$",
                     re.I)
_NEW_FOLDER_NAMED = re.compile(r"\b(?:make|create|add)\s+(?:a\s+)?new\s+folder\s+(?:on\s+(?:the|my)\s+desktop\s+)?"
                               r"(?:called|named)\s+[\"“']?(?P<name>[^\"”']{1,60})[\"”']?", re.I)
_CALC = re.compile(r"\b(?:in|on|use|using|with)\s+(?:the\s+)?calculator\b.*?(?P<expr>[\d(][\d\s.+\-*/x×÷()^%]*\d\)?)"
                   r"|(?P<expr2>[\d(][\d\s.+\-*/x×÷()^%]*\d\)?)\s+(?:in|on|using)\s+(?:the\s+)?calculator\b", re.I)
_OPEN_FOLDER = re.compile(r"\b(?:go\s+to|open|show(?:\s+me)?|take\s+me\s+to)\s+(?:the\s+|my\s+)?(?P<f>downloads|documents|desktop|"
                          r"pictures|music|movies|applications|home)\s+folder\b", re.I)
_APP_NAMES = {"settings": "System Settings", "system settings": "System Settings", "chrome": "Google Chrome",
              "google chrome": "Google Chrome", "edge": "Microsoft Edge", "microsoft edge": "Microsoft Edge", "word": "Microsoft Word", "excel": "Microsoft Excel",
              "powerpoint": "Microsoft PowerPoint"}


def _url(u: str) -> str:
    return u if u.lower().startswith("http") else "https://" + u


def recipe(text: str) -> dict | None:
    """Fixed steps for a common job: {"steps": [...], "say": "...", "then": "rest of the goal for the list mode"}.
    Steps: {"op": "url"|"keys"|"type"|"app"|"wait", ...}."""
    t = (text or "").strip()
    m = _SEARCH_ON.match(t) or _SEARCH_FOR_ON.match(t)
    if m:
        site = m.group("site").lower()
        q = re.sub(r"^(?:for\s+)", "", m.group("q").strip().strip("\"“”'"), flags=re.I)
        if q:
            return {"steps": [{"op": "url", "url": SEARCH_SITES[site].format(q=quote_plus(q))}],
                    "say": f"Searched {m.group('site')} for “{q}”."}
    m = _GO_URL.match(t)
    if m:
        return {"steps": [{"op": "url", "url": _url(m.group("url"))}], "say": f"Opened {m.group('url')}."}
    m = _FIND_ON_PAGE.search(t)
    if m:
        return {"steps": [{"op": "keys", "keys": "cmd+f"}, {"op": "wait", "s": 0.5}, {"op": "type", "text": m.group("q")}],
                "say": f"Looked for “{m.group('q')}” on the page."}
    m = _NEW_FOLDER_NAMED.search(t)
    if m:
        where = (re.search(r"\b(desktop|documents|downloads)\b", t, re.I) or [None, "Desktop"])[1]
        name = m.group("name").strip()
        return {"steps": [{"op": "skill", "step": {"skill": "make_folder", "name": name, "where": where.title()}}],
                "say": f"Made a folder called \u201c{name}\u201d in {where.title()}."}
    m = _CALC.search(t)
    if m:
        expr = (m.group("expr") or m.group("expr2") or "").replace("×", "*").replace("x", "*").replace("÷", "/")
        expr = re.sub(r"\s+", "", expr)
        if expr:
            keymap = {"*": "kpmultiply", "+": "kpplus", "-": "kpminus", "/": "kpdivide", ".": "kpdecimal",
                      "(": "shift+9", ")": "shift+0", "^": "shift+6", "%": "shift+5"}
            presses = [{"op": "keys", "keys": keymap.get(ch, ch)} for ch in expr if ch in "0123456789.+-*/()^%"]
            return {"steps": [{"op": "app", "app": "Calculator"}, {"op": "wait", "s": 0.8}, {"op": "keys", "keys": "escape"},
                              {"op": "keys", "keys": "escape"}] + presses + [{"op": "keys", "keys": "kpequals"}],  # "=", not Enter (Enter asks first)
                    "say": f"Typed {expr} into Calculator."}
    m = _OPEN_FOLDER.search(t)
    if m:
        f = m.group("f").lower()
        return {"steps": [{"op": "skill", "step": {"skill": "open_folder", "folder": f}}],
                "say": f"Opened your {f.title()} folder."}
    m = _IN_APP.match(t)
    if m and m.group("app").lower() == "notes":
        q = re.match(r"^(?:search|look)\s+(?:for\s+)?[\"\u201c']?(?P<q>.{1,100}?)[\"\u201d']?\s*[.!]*$", m.group("rest").strip(), re.I)
        if q:  # Notes' own search box: Option-Command-F
            return {"steps": [{"op": "app", "app": "Notes"}, {"op": "wait", "s": 1.0}, {"op": "keys", "keys": "cmd+alt+f"},
                              {"op": "wait", "s": 0.4}, {"op": "type", "text": q.group("q")}],
                    "say": f"Searched Notes for \u201c{q.group('q')}\u201d."}
    if m:  # "in Safari, open a new tab": the app first, then the rest (a recipe if there is one, else the list mode)
        app = _APP_NAMES.get(m.group("app").lower(), m.group("app").title() if m.group("app").islower() else m.group("app"))
        rest = m.group("rest").strip()
        inner = recipe(rest)
        if inner:
            return {"steps": [{"op": "app", "app": app}, {"op": "wait", "s": 0.8}] + inner["steps"], "say": inner["say"],
                    "then": inner.get("then", "")}
        return {"steps": [{"op": "app", "app": app}, {"op": "wait", "s": 1.0}], "say": f"Opened {app}.", "then": rest}
    for rx, keys, say in KEY_RECIPES:
        if re.search(rx, t, re.I) and len(t.split()) <= 12:
            return {"steps": [{"op": "keys", "keys": keys}], "say": say + "."}
    return None


# ---- numbered-list mode -----------------------------------------------------------------------------------------------
_KIND = {"Button": "button", "Link": "link", "TextField": "text box", "TextArea": "text box", "SearchField": "search box",
         "ComboBox": "text box", "CheckBox": "checkbox", "RadioButton": "option", "PopUpButton": "dropdown",
         "MenuButton": "menu", "MenuItem": "menu item", "MenuBarItem": "menu", "Tab": "tab", "Cell": "row",
         "DisclosureTriangle": "arrow", "Slider": "slider", "Incrementor": "stepper", "Row": "row",
         "StaticText": "text", "Image": "picture", "Heading": "heading"}
_USEFUL = {"button", "link", "text box", "search box", "checkbox", "option", "dropdown", "menu", "menu item", "tab",
           "row", "arrow", "slider", "stepper"}
_NEVER = re.compile(r"\b(?:buy|purchase|pay|checkout|check\s+out|place\s+(?:your\s+)?order|add\s+to\s+cart|subscribe\s+now|"
                    r"donate|confirm\s+(?:payment|purchase)|apple\s+pay|transfer\s+money|send\s+money)\b", re.I)
_RISKY = re.compile(r"\b(?:send|submit|post|publish|delete|remove|erase|empty\s+trash|sign\s+out|log\s+out|unsubscribe|"
                    r"reply\s+all|share|tweet|upload|apply|accept|agree|allow|install|uninstall|format|reset)\b", re.I)
_STOP = {"the", "a", "an", "to", "and", "on", "in", "for", "of", "my", "me", "it", "this", "that", "please", "click",
         "press", "tap", "open", "go", "then", "with", "at", "is", "into", "onto", "page", "button", "link", "tab"}


def _words(s: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", (s or "").lower()) if w not in _STOP and len(w) > 1}


def _visible(el: dict, window: dict | None) -> bool:
    """On screen inside the window (web pages list things scrolled far away too: those can't be clicked)."""
    r = el.get("rect") or []
    w = (window or {}).get("rect") or []
    if len(r) < 4:
        return True
    if len(w) >= 4:  # any part of it inside the window (a long text area's middle can be below the window)
        return r[0] < w[0] + w[2] and r[0] + r[2] > w[0] and r[1] < w[1] + w[3] and r[1] + r[3] > w[1]
    return r[0] + r[2] > 0 and r[1] + r[3] > 0


_FIRST_RESULT = re.compile(r"\b(?:click|open|go\s+to|press|tap)\s+(?:on\s+)?the\s+(?:first|top|1st)\s+(?:search\s+)?"
                           r"(?:result|link|hit|video|article)\b", re.I)
_RESULT_TITLE = [re.compile(r"search\s+results?\s+for\s+[\"\u201c']?(?P<q>[^\"\u201d']+)", re.I),
                 re.compile(r"^(?P<q>.+?)\s+[-\u2013\u2014]\s+(?:google\s+search|bing|duckduckgo|youtube|search)", re.I)]


def first_result(goal: str, elements: list[dict], window: dict | None) -> dict | None:
    """'click the first result' on a search page: the top link that matches what was searched (no guessing)."""
    if not _FIRST_RESULT.search(goal or ""):
        return None
    title = str((window or {}).get("title") or "")
    q = ""
    for rx in _RESULT_TITLE:
        m = rx.search(title)
        if m:
            q = m.group("q")
            break
    boxes = [str(e.get("value") or "") for e in elements if e.get("role") in ("SearchField", "TextField", "ComboBox")]
    qw = _words(q or next((b for b in boxes if b.strip()), "")) - {"search", "results", "wikipedia"}
    if not qw:
        return None
    links = []
    for e in elements:
        name = re.sub(r"\s+", " ", str(e.get("name") or "")).strip()
        r = e.get("rect") or [0, 0, 0, 0]
        if e.get("role") != "Link" or len(name) < 4 or not _visible(e, window) or len(r) < 4:
            continue
        lw = _words(name)
        if not (lw & qw) or name.lower() == " ".join(sorted(qw)) or re.search(
                r"\b(?:create|draft|submit|sign\s+in|log\s+in|help|edit)\b", name, re.I) or (
                len(name.split()) <= 3 and re.search(r"\b(?:search|images|videos|news|maps|shopping|shorts)\b", name, re.I)):
            continue  # a page's own tabs and buttons ("Videos", "Search"), not a result (a result may say "videos")
        links.append((r[1], r[0], e))
    links.sort(key=lambda t: (t[0], t[1]))
    return links[0][2] if links else None


def build_list(elements: list[dict], goal: str, limit: int = 32, window: dict | None = None) -> tuple[str, dict[int, dict]]:
    """The front window's things, most useful first, as a short numbered list for the model.
    Password boxes and things scrolled off screen are left out."""
    gw = _words(goal)
    seen, scored = set(), []
    for i, el in enumerate(elements):
        if el.get("password_field") or el.get("disabled") or not _visible(el, window):
            continue
        kind = _KIND.get(el.get("role", ""), "")
        name = re.sub(r"\s+", " ", str(el.get("name") or "")).strip()
        if kind not in _USEFUL or (not name and kind not in ("text box", "search box")):
            continue
        key = (kind, name.lower())
        if key in seen:
            continue
        seen.add(key)
        hit = len(gw & _words(name))
        score = hit * 10 + (4 if kind in ("text box", "search box") else 0) + (2 if kind in ("button", "tab") else 0) \
            - i * 0.01  # earlier in the window (top/left) breaks ties
        if re.search(r"\b(?:close|minimi[sz]e|zoom|full\s*screen)\b", name, re.I) and kind == "button" and not hit:
            score -= 5  # window buttons: almost never what a task needs
        if kind in ("text box", "search box") and _ADDRESS.search(name) and not _WANTS_ADDRESS.search(goal or ""):
            score -= 12  # the browser's address bar: only when they mean it (a page's own search box comes first)
        scored.append((score, kind, name, el))
    scored.sort(key=lambda x: -x[0])
    lines, items = [], {}
    for n, (_, kind, name, el) in enumerate(scored[:limit], start=1):
        val = str(el.get("value") or "").strip()
        extra = ""
        if kind in ("text box", "search box"):
            extra = f" (has: “{val[:40]}”)" if val else " (empty)"
        elif kind in ("checkbox", "option") and val in ("0", "1"):
            extra = " (on)" if val == "1" else " (off)"
        blank = "main writing area" if el.get("role") == "TextArea" else "no label"
        lines.append(f"{n}. {kind} “{name or blank}”{extra}")
        items[n] = {**el, "kind": kind, "label": name}
    return "\n".join(lines), items


_CLICK_NAMED = re.compile(r"^(?:double[-\s]?)?(?:click|press|tap|hit|select|choose|open|go\s+to|switch\s+to|show)\s+(?:on\s+)?(?:the\s+)?"
                          r"[\"“']?(?P<name>.+?)[\"”']?(?:\s+(?:link|button|tab|menu|item|icon|option|checkbox|box|"
                          r"toggle|row|folder|settings?|section|page|pane))?\s*[.!]*$", re.I)


def target_name(goal: str) -> str:
    """'click the Random article link' -> 'Random article' (what to look for by name)."""
    m = _CLICK_NAMED.match((goal or "").strip())
    if not m:
        return ""
    name = m.group("name").strip()
    if re.match(r"^(?:first|second|third|last|next|top|\d+(?:st|nd|rd|th))\b", name, re.I):
        return ""  # "the first result": a position, not a name
    return name if 0 < len(name) <= 60 else ""


def match_item(items: dict[int, dict], name: str) -> int:
    """The list number whose label is (almost) exactly that name, else 0."""
    want = re.sub(r"[^a-z0-9 ]", "", (name or "").lower()).strip()
    if not want:
        return 0
    best, best_score = 0, 0.0
    for n, el in items.items():
        lab = re.sub(r"[^a-z0-9 ]", "", str(el.get("label", "")).lower()).strip()
        if not lab:
            continue
        if lab == want:
            score = 1.0
        elif lab.startswith(want) or want.startswith(lab) and len(lab) >= 4:
            score = 0.85 - abs(len(lab) - len(want)) / 200
        elif re.search(rf"\b{re.escape(want)}\b", lab) and len(lab) <= len(want) + 25:
            score = 0.8
        else:
            continue
        if score > best_score:
            best, best_score = n, score
    return best if best_score >= 0.8 else 0


_OPENER = re.compile(r"^(?:main\s+menu|menu|more|more\s+options|tools|options|navigation|open\s+menu|show\s+menu|"
                     r"\u2630|\u22ef|\u2026|hamburger|site\s+menu|toggle\s+(?:menu|navigation|sidebar))$", re.I)


def menu_openers(items: dict[int, dict], tried: set[str]) -> list[int]:
    """Buttons that open a hidden menu ('Main menu', 'More', 'Tools'...), not tried yet."""
    found = [n for n, e in items.items() if e.get("kind") in ("button", "menu", "checkbox", "link")
             and _OPENER.match(str(e.get("label", "")).strip()) and e.get("label") not in tried]
    rank = ("main menu", "menu", "\u2630", "hamburger", "site menu", "open menu", "show menu", "toggle menu")
    return sorted(found, key=lambda n: (0 if str(items[n].get("label", "")).strip().lower() in rank else 1,
                                        rank.index(str(items[n].get("label", "")).strip().lower())
                                        if str(items[n].get("label", "")).strip().lower() in rank else 99))


MENU_HINT = ("(“{name}” is NOT on the list. It is probably inside a menu: click a menu button (like “Main "
             "menu”, “Menu”, “More” or ☰) to show it, or scroll.)")


def signature(window: dict | None, elements: list[dict]) -> str:
    """What the screen looks like, to check a step really changed something."""
    w = window or {}
    bits = [str(w.get("app", "")), str(w.get("title", ""))]
    bits += [f"{e.get('role')}:{e.get('name')}:{e.get('value', '')}" for e in elements[:60]]
    return "|".join(bits)


STEP_PROMPT = """You are using a Mac for the user, ONE small step at a time.
GOAL: {goal}
In front: {app} — window “{title}”
Done so far:
{history}
{note}
Things you can use on the screen right now:
{items}

Pick the ONE next step and answer with JSON:
{{"do": "click" | "type" | "key" | "scroll" | "done" | "stuck", "item": <number from the list, or 0>, "text": "<text>", "why": "<a few words>"}}
- click: click item number N.
- type: type "text" into text box N (Roxxe clicks the box first). To search, type then use key "return".
- key: press keys in "text", for example "return", "tab", "escape", "cmd+f", "down".
- scroll: "text" is "down" or "up", when what you need isn't in the list.
- done: the goal is finished (what the goal asked for is showing now).
- stuck: nothing on this screen can do it.
Example: GOAL "search the site for frogs", list has "4. search box “Search” (empty)" -> {{"do": "type", "item": 4, "text": "frogs", "why": "type the search"}}"""

STEP_SCHEMA = {"type": "object", "properties": {
    "do": {"type": "string", "enum": ["click", "type", "key", "scroll", "done", "stuck"]},
    "item": {"type": "integer"}, "text": {"type": "string"}, "why": {"type": "string"}},
    "required": ["do", "item", "text", "why"]}


def parse_step(raw: str, items: dict[int, dict], allow_area: bool = True) -> dict | None:
    """The model's JSON -> a checked step, or None if it makes no sense (escalate to the bigger model)."""
    try:
        d = json.loads(raw)
    except Exception:  # noqa: BLE001
        m = re.search(r"\{.*\}", raw or "", re.S)
        if not m:
            return None
        try:
            d = json.loads(m.group(0))
        except Exception:  # noqa: BLE001
            return None
    do = str(d.get("do") or "").lower().strip()
    try:
        item = int(d.get("item") or 0)
    except (TypeError, ValueError):
        item = 0
    text = str(d.get("text") or "").strip()
    step = {"do": do, "item": item, "text": text, "why": str(d.get("why") or "").strip()[:80]}
    if do in ("click",) and item not in items:
        return None
    if do == "type":
        if not text:
            return None
        if item and item not in items:
            return None
        if item and items[item]["kind"] not in ("text box", "search box"):
            return None  # typing into a button: wrong
        if item and not allow_area and items[item].get("role") == "TextArea":
            return None  # a note/document body: only when you said to write there
    if do == "key" and not re.fullmatch(r"(?:(?:cmd|command|ctrl|control|alt|option|shift|fn)\+)*[a-z0-9=\-\[\]/.,;']+|"
                                        r"(?:(?:cmd|ctrl|alt|shift)\+)*(?:return|enter|tab|escape|esc|space|delete|"
                                        r"backspace|up|down|left|right|home|end|pageup|pagedown|f\d{1,2})", text.lower()):
        return None
    if do == "scroll" and text.lower() not in ("up", "down"):
        step["text"] = "down"
    if do not in ("click", "type", "key", "scroll", "done", "stuck"):
        return None
    return step


_SETTING_KINDS = {"checkbox", "option", "slider", "stepper", "dropdown", "menu item", "row"}


def off_goal(step: dict, items: dict[int, dict], goal: str, app: str) -> bool:
    """A click that would change something you didn't ask about: a switch/checkbox/slider/dropdown (or anything in
    System Settings) whose name has nothing to do with the goal. 'open Displays' must never pick a resolution."""
    if step.get("do") != "click":
        return False
    el = items.get(step.get("item"), {})
    kind, label = el.get("kind", ""), el.get("label", "")
    related = bool(_words(goal) & _words(label))
    if related:
        return False
    if re.search(r"system\s+settings|system\s+preferences", app or "", re.I):
        return not re.fullmatch(r"(?:back|search|show\s+all)", label.strip(), re.I)
    return kind in _SETTING_KINDS and kind != "row"


def reached(goal: str, window: dict | None) -> bool:
    """'open Displays' / 'go to Bluetooth': the window is now titled that, so it's done."""
    name = target_name(goal)
    title = str((window or {}).get("title") or "")
    return bool(name and title and re.sub(r"\W+", " ", name).strip().lower() == re.sub(r"\W+", " ", title).strip().lower())


def danger(step: dict, items: dict[int, dict]) -> str:
    """'never' (buying/paying: the user does it), 'ask' (send/delete...: always asks) or ''."""
    label = items.get(step.get("item"), {}).get("label", "") if step.get("item") else ""
    words = f"{label} {step.get('text', '') if step.get('do') == 'click' else ''}"
    if _NEVER.search(words):
        return "never"
    kind = items.get(step.get("item"), {}).get("kind", "") if step.get("item") else ""
    if step.get("do") == "click" and _RISKY.search(label) and kind in ("button", "menu item", "menu", ""):
        return "ask"  # (a link that only opens a page isn't risky, even if its title says "share")
    if step.get("do") == "key" and re.fullmatch(r"(?:cmd\+)?(?:return|enter)", step.get("text", "").lower()) \
            and re.search(r"\b(?:send|submit|post|reply|email|message|tweet)\b", step.get("goal", ""), re.I):
        return "ask"
    return ""


def describe(step: dict, items: dict[int, dict]) -> str:
    """'Clicked “Images”' for the progress list."""
    el = items.get(step.get("item"), {})
    label = el.get("label") or el.get("kind") or ""
    do = step.get("do")
    if do == "click":
        return f"Clicked “{label}”"
    if do == "type":
        return (f"Typed “{step['text'][:60]}”" + (f" in “{label}”" if label else "")
                + (" and pressed Return" if step.get("entered") else ""))
    if do == "key":
        return f"Pressed {step['text']}"
    if do == "scroll":
        return f"Scrolled {step['text']}"
    return do


def goal_from(text: str) -> str:
    """The job without the please/can you."""
    t = re.sub(r"^(?:(?:hey\s+)?roxxe[,\s]+)?(?:(?:please|can\s+you|could\s+you|would\s+you|go\s+ahead\s+and|now)\s+)*",
               "", (text or "").strip(), flags=re.I)
    return re.sub(r"\s*(?:for\s+me|please)\s*[.!?]*$", "", t, flags=re.I).strip() or text
