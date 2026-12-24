"""Roxxe's language understanding: turn everyday English into a short plan of steps.

How it works (the same idea big assistants use, done locally and instantly):
1. Rewrite: drop polite wrappers ("can you…", "could you please…", "for me", "have Roxxe…").
2. Resolve references from the conversation so far: "it", "that", "there", "again", "the same song".
3. Split one request into single steps: "open Notes, make a new note and write X" -> 3 clauses.
4. Read each clause (open / close / write / type / play / pause / search / settings …) and merge them
   into a plan the Mac side can run. Writing that needs the AI ("a paragraph on why global warming is
   bad") becomes a "compose" step the chat part fills in before running.
Anything these rules don't understand can go to the AI planner (llm_plan_prompt), whose answer is
checked against the same list of allowed steps.
"""
from __future__ import annotations

import datetime as dt
import re
import sys
from dataclasses import dataclass, field

from click_protocol import winfix

from .intents import _clean_song, _expand, settings_pane, strip_clicky

ALLOWED = {"open_app", "quit_app", "open_settings", "play_music", "music_control", "new_note", "type_text",
           "open_url", "open_file", "append_note", "send_message", "email_draft", "reminder", "volume", "dark_mode",
           "wifi", "screenshot", "keys", "lock_screen", "empty_trash", "focus", "fill_form", "brightness",
           "night_shift", "undo", "routine", "sleep", "organize_files", "quit_apps", "move_window", "listen", "move_duplicates",
           "handwrite", "call_alerts", "make_file", "reminder_cancel", "app_search", "show_app"}


@dataclass
class DialogState:
    """What the conversation is about right now, so "it", "that" and "again" make sense."""
    last_app: str = ""
    last_song: str = ""
    last_text: str = ""
    last_plan: list = field(default_factory=list)
    last_summary: str = ""
    live: dict = field(default_factory=dict)  # what's going on right now (focus timer, recording, music...)
    nothing_running: bool = False             # they said "stop it" but nothing is running


# ---- 1. rewrite -----------------------------------------------------------------------------------------------
_POLITE_LEAD = re.compile(
    r"^(?:(?:hey|hi|ok|okay|yo|so|um+|uh+|alright|right|now|and|also|then|actually|wait|oh|oops|sorry|hmm+|"
    r"no|nah|instead)\b[,!\s]*|"
    r"(?:can|could|would|will|won't|wont|can't|cant)\s+(?:you|u|ya|yall|y'all)\s+(?:please\s+|pls\s+|plz\s+)?"
    r"(?:go ahead and\s+|just\s+|maybe\s+)?|"
    r"(?:please|pls|plz|kindly|just|quickly|go ahead and|let's|lets)\s+|"
    r"i(?:'d| would)? (?:like|love|want|need) (?:you )?to\s+|i want you to\s+|i need you to\s+|"
    r"(?:help me|try to|try and|be able to|i'd like to|i wanna|i want to|i need to)\s+|"
    r"(?:click|clicky|roxxe|roxy|roxie|roxi|rocksy)[,!:\s]+)+", re.I)
_POLITE_TAIL = re.compile(r"(?<!\bsaying)(?<!\bsays)(?<!\bwith)(?<!\bsay)(?:[,\s]+(?:for me|please|pls|plz|thanks|thank you|thx|ty|right now|now|real quick|quickly|"
                          r"a bit|a little(?: bit)?|a tad|asap|rn|"
                          r"if you can|if you could|on my (?:mac|computer|laptop|screen)|okay|ok))+[\s?.!]*$", re.I)


_DESIRES = [  # "I want to listen to X" is a request in disguise: say it plainly
    (r"^(?:i\s+(?:need|have|gotta|got)\s+to\s+remember\s+to|don'?t\s+let\s+me\s+forget\s+to|make\s+sure\s+i|"
     r"remember\s+to|gotta\s+remember\s+to|"
     r"remember\s+(?:that\s+)?i\s+(?:need|have)\s+to|i\s+can'?t\s+forget\s+to)\s+(.+)$", r"remind me to \1"),
    (r"^(?:i\s+(?:want|wanna|would like|'d like|need)\s+to\s+|let\s+me\s+|can\s+i\s+|could\s+i\s+|i'd\s+love\s+to\s+)"
     r"(?:listen\s+to|hear)\s+(.+)$", r"play \1"),
    (r"^(?:put|throw|chuck|slap|stick)\s+on\s+(?!a\s|the\s+kettle)(.+)$", r"play \1"),
    (r"^(?:blast|bump|queue up|crank up|spin)\s+(?!the\s+(?:volume|sound|ac|heat)\b)(.+)$", r"play \1"),
    (r"^(?:listen\s+to|hear)\s+(?!you\b|me\b)(.+)$", r"play \1"),
    (r"^(?:i\s+(?:want|wanna|'d like|would like)\s+to\s+|let\s+me\s+)(?:watch|see)\s+(.+?)\s+on\s+youtube$",
     r"search \1 on youtube"),
    (r"^(?:i\s+(?:need|want)|can\s+i\s+(?:get|have)|could\s+i\s+(?:get|have)|give\s+me|get\s+me|i'd\s+like)\s+"
     r"(a\s+(?:new\s+|quick\s+)?note\b.*)$", r"make \1"),
    (r"^(?:i\s+(?:need|want|have)\s+to|let\s+me)\s+(?:write|jot|note)\s+(?:down\s+)?(?!a\s+(?:note|paragraph|poem|"
     r"story|essay|list))(.+)$", r"make a note saying \1"),
    (r"^(?:i\s+(?:want|need)\s+to|let\s+me|i'd\s+like\s+to)\s+(?:check|see|look\s+at|read)\s+my\s+(\w+)$", r"open \1"),
    (r"^(?:i\s+(?:want|need)\s+to|let\s+me|i'd\s+like\s+to)\s+(?:go\s+on|use|get\s+on)\s+(.+)$", r"open \1"),
    (r"^(?:i\s+(?:want|need)\s+to|let\s+me)\s+(?:search|google|look\s+up)\s+(.+)$", r"search \1"),
]
_COMMAND_WORDS = ["open", "launch", "start", "close", "quit", "play", "pause", "write", "type", "make", "create",
                  "search", "google", "show", "skip", "next", "notes", "safari", "music", "settings", "text", "email",
                  "message", "remind", "reminder", "reminders", "mute", "unmute", "send", "turn", "take", "volume"]


# real words that look like a typo of a command word ("quiet" is not "quit", "lights" is not "list")
_REAL_WORDS = {"note", "notes", "quiet", "quite", "quietly", "lights", "light", "trash", "trust", "plane", "planet",
               "player", "playing", "played", "player", "place", "music", "noise", "notice", "opener", "close",
               "closer", "closed", "search", "speech", "search", "check", "start", "stars", "store", "story", "shut",
               "shout", "about", "above", "stop", "step", "steps", "mail", "mails", "main", "maps", "mark"}


_DICT: set | None = None


def _goes_off(now: dt.datetime, minutes: float) -> str:
    """When a timer ends. To the second on Windows and Linux; Apple's Reminders only knows whole minutes, so the nearest one
    (cutting the seconds off made a 1-minute timer go off right away)."""
    end = now + dt.timedelta(minutes=minutes)
    if sys.platform != "darwin":
        return end.strftime("%Y-%m-%dT%H:%M:%S")
    return max(end + dt.timedelta(seconds=30), now + dt.timedelta(minutes=1)).strftime("%Y-%m-%dT%H:%M")


def _english(w: str) -> bool:
    """A real English word ('oven', 'opera'): never 'fixed' into a command word. Uses the Mac's own word list."""
    global _DICT
    if _DICT is None:
        try:
            with open("/usr/share/dict/words", encoding="utf-8", errors="ignore") as f:
                _DICT = {x.strip().lower() for x in f if 3 <= len(x.strip()) <= 14}
        except OSError:  # Windows doesn't come with one: use our copy (the same public-domain list)
            import gzip

            from .config import CONFIG_DIR

            try:
                _DICT = set(gzip.decompress((CONFIG_DIR / "words.txt.gz").read_bytes()).decode().split("\n"))
            except OSError:
                _DICT = set()
    return w in _DICT or (w.endswith("s") and w[:-1] in _DICT) or (w.endswith("ing") and w[:-3] in _DICT)


def _fix_typos(t: str) -> str:
    """'opne notse and wirte hi' -> 'open notes and write hi'. Only command words get fixed, never your text."""
    import difflib

    words = t.split(" ")
    content_started = False
    for i, w in enumerate(words):
        lw = w.lower().strip(",.")
        if content_started or len(lw) < 4 or lw in _COMMAND_WORDS or lw in _REAL_WORDS or _english(lw):
            if lw in ("write", "type", "saying", "says", "titled", "called", "named", "about"):
                content_started = True
            continue
        if i > 0 and words[i - 1].lower().strip(",.") not in ("and", "then", "a", "new", "the", "my", "to", "in", "open"):
            continue
        close = difflib.get_close_matches(lw, _COMMAND_WORDS, n=1, cutoff=0.74)
        if close:
            words[i] = close[0] + w[len(w.rstrip(",.")):]
            if close[0] in ("write", "type"):
                content_started = True
    return " ".join(words)


_SHORT_TIMES = [(r"\b(?:tmrw|tmr|tmw|tmrrw|tomoz|2moro|2morrow|tommorow|tomorow|tommorrow)\b", "tomorrow"),
                (r"\b(?:tonite|2nite|tonigh)\b", "tonight"), (r"\bl8r\b", "later"), (r"\b2day\b", "today")]


_TEXTSPEAK = [  # texting shorthand in the request part ("remind me 2 call grandma", "can u open notes")
    (r"\b(me|want|need|have|going|got|time|how)\s+2\s+(?=[a-z])", r"\1 to "), (r"^(can|could|will|would)\s+u\b", r"\1 you"),
    (r"\b(pls|plz|plez)\b", "please"), (r"\b(?:2moro|2morrow|tmrw|tmr|tmro|tomoro|tommorow|tomorow)\b", "tomorrow"),
    (r"\b(?:2nite|tonite)\b", "tonight"), (r"^(remind|tell|show|text|help)\s+(?:me|mi)\s+2\b", r"\1 me to"),
]


def rewrite(text: str) -> str:
    t = strip_clicky(text.strip())
    for pat, rep in _TEXTSPEAK:
        t = re.sub(pat, rep, t, flags=re.I)
    for pat, rep in _SHORT_TIMES:
        t = re.sub(pat, rep, t, flags=re.I)
    t = re.sub(r"\s+", " ", t)
    t = re.sub(r"[’‘]", "'", t)
    for _ in range(3):
        t = _POLITE_LEAD.sub("", t).strip()
        t = _POLITE_TAIL.sub("", t).strip()
    t = _fix_typos(t.strip(" ,?.!"))
    for pat, repl in _DESIRES:
        t = re.sub(pat, repl, t, flags=re.I)
    return t.strip(" ,?.!")


# ---- 2. references ("it", "that", "again") ---------------------------------------------------------------------
_AGAIN = re.compile(r"^(?:do (?:it|that|this) again|again|repeat(?: that| it)?|one more time|same again|"
                    r"do the same(?: thing)?(?: again)?)$", re.I)


def resolve(t: str, st: DialogState) -> str:
    if st.last_app:
        t = re.sub(r"\b(open|close|quit|exit|launch|reopen|switch to|go (?:back )?to|bring up|show)\s+"
                   r"(?:it|that|that app|the app|this app|that one)\b", rf"\1 {st.last_app}", t, flags=re.I)
        if not re.search(r"\b(?:open|launch|start|make|create|new)\b", t, re.I):
            t = re.sub(r"\b(in|into|on)\s+(?:it|there|that|that app|the app)\b", rf"\1 {st.last_app}", t, flags=re.I)
    if st.last_song:
        t = re.sub(r"\bplay\s+(?:it|that|that song|the same song|the song)(?:\s+again)?\b", f"play {st.last_song}",
                   t, flags=re.I)
    return t


# ---- 3. split into clauses -------------------------------------------------------------------------------------------
VERBS = (r"open|launch|start|run|close|quit|exit|play|pause|resume|stop|skip|next|previous|write|type|put|add|"
         r"text|message|email|remind|mute|unmute|take|"
         r"enter|jot|make|create|new|search|google|look up|go to|take me to|show|bring up|turn|change|set|"
         r"switch to|visit|find")
_SPLIT = re.compile(rf"\s*(?:,\s*(?:and\s+)?(?:then\s+)?|;\s*|\.\s+|\s+and\s+then\s+|\s+then\s+|\s+and\s+(?:also\s+)?"
                    rf"|\s+after that\s+|\s+afterwards\s+)(?=(?:{VERBS})\b)", re.I)
_CONTENT_VERB = re.compile(r"^(?:write|type|put|add|enter|jot)\b", re.I)


def split(t: str) -> list[str]:
    """'open notes, make a new note and write a poem about cats and dogs' ->
    ['open notes', 'make a new note', 'write a poem about cats and dogs']. Once a clause is writing
    something, the rest belongs to it unless a clear 'then' starts a new step."""
    parts, rest = [], t
    while rest:
        if _CONTENT_VERB.match(rest):
            m = re.search(rf"\s*(?:,\s*then\s+|\s+and\s+then\s+|\s+then\s+|;\s*)(?=(?:{VERBS})\b)", rest, re.I)
        else:
            m = _SPLIT.search(rest)
        if not m:
            parts.append(rest)
            break
        parts.append(rest[:m.start()])
        rest = rest[m.end():]
    return [p.strip(" ,.") for p in parts if p.strip(" ,.")]


# ---- 4. read each clause --------------------------------------------------------------------------------------------
_KINDS = (r"paragraphs?|poem|haiku|story|short story|essay|summary|list|to-?do list|shopping list|email|letter|"
          r"note|joke|sentences?|outline|speech|message|tweet|post|description|explanation|reminder|plan|recipe|"
          r"bullet points?|few lines|couple (?:of )?(?:lines|sentences)|song|rap|limerick")
_COMPOSE = re.compile(rf"^(?:a|an|one|two|three|four|five|some|a few|a short|a long|a quick|short|long|\d+)?\s*"
                      rf"(?:[\w-]+\s+){{0,2}}(?:{_KINDS})\b.*", re.I)
_TOPIC_ONLY = re.compile(r"^(?:something|stuff|info|information|facts|a bit|some words)\s+(?:about|on)\s+.+", re.I)

SITES = {"youtube": "https://www.youtube.com", "google": "https://www.google.com", "gmail": "https://mail.google.com",
         "netflix": "https://www.netflix.com", "amazon": "https://www.amazon.com", "facebook": "https://www.facebook.com",
         "instagram": "https://www.instagram.com", "twitter": "https://x.com", "x": "https://x.com",
         "reddit": "https://www.reddit.com", "tiktok": "https://www.tiktok.com", "wikipedia": "https://www.wikipedia.org",
         "chatgpt": "https://chatgpt.com", "github": "https://github.com", "spotify web": "https://open.spotify.com",
         "linkedin": "https://www.linkedin.com", "espn": "https://www.espn.com", "weather": "https://weather.com",
         "google docs": "https://docs.google.com", "google sheets": "https://sheets.google.com",
         "google slides": "https://slides.google.com", "google drive": "https://drive.google.com",
         "google calendar": "https://calendar.google.com", "google maps": "https://maps.google.com",
         "google classroom": "https://classroom.google.com", "canvas": "https://canvas.instructure.com",
         "outlook web": "https://outlook.live.com", "discord web": "https://discord.com/app"}

_NOTE_WORDS = (r"(?:me\s+|us\s+)?(?:a\s+|an\s+|the\s+|my\s+|one\s+)?(?:new\s+|blank\s+|empty\s+|quick\s+|little\s+|"
               r"short\s+)*(?:apple\s+)?notes?(?:\s+app)?")
# words that START a value; they are never part of the value itself ("titled keyboard" -> title "keyboard")
_TITLE_CUE = r"(?:titled|entitled|called|named|with\s+(?:the\s+)?(?:title|name|heading)(?:\s+of)?|title(?:d)?(?:\s+it)?|heading)"
_BODY_CUE = (r"(?:that\s+says|which\s+says|saying|that\s+reads|reading|with\s+(?:the\s+)?(?:text|words?|content|body)|"
             r"containing|with|about|on|of|for|listing|:)")


def _value(x: str) -> str:
    """A clean value: no surrounding quotes, no trailing punctuation or filler."""
    x = x.strip().strip('"“”‘’\'').strip()
    x = re.sub(r"\s+(?:please|for me|thanks|thank you)$", "", x, flags=re.I)
    return x.strip(" .,!?:;\"'“”")


def _content(x: str, now) -> dict:
    """What to write: literal text ("hello", "today's date") or something the AI composes."""
    x = x.strip().strip('"“”').strip()
    for _ in range(2):
        x = re.sub(r"^(?:in|down|out|that says|which says|saying|that reads|reading|with|the words?|the text|"
                   r"this|the following|these words)\s*:?\s+", "", x, flags=re.I).strip().strip('"“”').strip()
    if re.match(r"^about\s+", x, re.I):
        return {"compose": "a short note " + x}
    if _COMPOSE.match(x) or _TOPIC_ONLY.match(x) or re.match(r"^(?:why|how|what|about)\b", x, re.I):
        return {"compose": x}
    return {"text": _expand(x, now)}


_STOP_VERB = (r"(?:stop|end|cancel|turn\s+off|switch\s+off|kill|quit|finish|exit|shut\s+off|get\s+rid\s+of|"
              r"disable|close|pause|halt)")
_FOCUS_WORDS = r"(?:(?:the\s+|my\s+|this\s+|that\s+)?(?:focus(?:\s+(?:timer|mode|time|session))?|timer|pomodoro|study\s+timer|"
_FOCUS_WORDS += r"work\s+timer|focus\s+thing))"


def _live_clause(low: str, st: "DialogState") -> list[dict] | None:
    """Stopping / changing whatever is going on right now, however it's said."""
    live = st.live or {}
    focus_on = bool((live.get("focus") or {}).get("active"))
    # explicit: "stop the focus timer", "cancel my timer", "turn focus off", "end focus mode"
    if not focus_on and re.match(rf"^{_STOP_VERB}\s+(?:the\s+|my\s+|this\s+|that\s+)?timer(?:\s+(?:now|off))?$", low):
        return None  # no focus session: "cancel my timer" is the countdown timer (a reminder), handled below
    if re.match(rf"^{_STOP_VERB}\s+{_FOCUS_WORDS}(?:\s+(?:now|early|off))?$", low) or \
            re.match(rf"^turn\s+{_FOCUS_WORDS}\s+off$", low) or \
            re.match(r"^(?:i'?m|i\s+am)\s+done\s+(?:focusing|studying|working)$", low) or \
            (focus_on and re.match(r"^(?:i'?m|i\s+am)\s+(?:done|finished)$", low)):
        return [{"skill": "focus", "action": "stop"}]
    # "add 10 more minutes", "give me 15 more minutes", "extend it by 10 minutes"
    m = re.match(r"^(?:add|give\s+me|extend\s+(?:it|the\s+timer|focus)\s+by|(?:i\s+)?need)\s+(\d+|ten|five|fifteen|twenty|"
                 r"thirty)\s+more\s+minutes?(?:\s+(?:to|on)\s+(?:it|the\s+timer|focus))?$|^extend\s+(?:it|the\s+timer|focus)"
                 r"\s+by\s+(\d+)\s+minutes?$", low)
    if m and focus_on:
        n = m.group(1) or m.group(2)
        n = {"five": 5, "ten": 10, "fifteen": 15, "twenty": 20, "thirty": 30}.get(n, None) or int(n)
        return [{"skill": "focus", "action": "extend", "minutes": int(n)}]
    # corrections: "make it 30 minutes", "change it to an hour", "set it to 45"
    m = re.match(r"^(?:make|change|set|switch)\s+(?:it|that|the\s+timer|focus)\s+(?:to\s+|for\s+)?(?P<n>\d+|an?|half an?)"
                 r"\s*(?P<u>hours?|hrs?|minutes?|mins?)?$", low)
    if m and focus_on:
        n = {"a": 1, "an": 1, "half a": 0.5, "half an": 0.5}.get(m.group("n"), None)
        n = float(m.group("n")) if n is None else n
        minutes = int(n * 60) if (m.group("u") or "").startswith("h") else int(n)
        return [{"skill": "focus", "minutes": max(5, minutes)}]
    # "stop it", "cancel that", "turn it off", "never mind", "stop": whatever is going on
    if re.match(rf"^(?:{_STOP_VERB}(?:\s+(?:it|that|this|everything|all\s+that))?|that'?s\s+enough|enough|"
                r"never\s*mind|nevermind)(?:\s+(?:now|please))?$", low):
        if live.get("recording"):
            return None  # the chat side stops the recording
        if focus_on and not re.match(r"^pause", low):
            return [{"skill": "focus", "action": "stop"}]
        if (live.get("music") or {}).get("playing"):
            return [{"skill": "music_control", "action": "pause"}]
        if live.get("at"):
            st.nothing_running = True
            return "nothing"  # we know nothing is running: let the chat say so (don't guess)
    return None


_WIN_THING = r"(?:(?:this|the|that|my|current)\s+)?(?P<app>[a-z][\w .'-]{0,25}?\s+)?(?:window|app)?"


def _window_move(low: str) -> list[dict] | None:
    """'move this window to the left half', 'make safari full screen', 'center this window',
    'put safari and notes side by side', 'snap it to the right'."""
    low = re.sub(r"\s*(?:please|pls|for\s+me)\s*$", "", low.strip(" .!?"))
    m = re.match(r"^(?:put|place|show|arrange|tile|line\s+up|set\s+up)\s+(?P<a>[a-z][\w .'-]{1,25}?)\s+(?:and|&|with)\s+"
                 r"(?P<b>[a-z][\w .'-]{1,25}?)\s+(?:side[-\s]by[-\s]side|next\s+to\s+each\s+other|split\s+screen)$|"
                 r"^(?:split\s+screen|side[-\s]by[-\s]side)\s+(?P<a2>[a-z][\w .'-]{1,25}?)\s+(?:and|&|with)\s+"
                 r"(?P<b2>[a-z][\w .'-]{1,25}?)$", low)
    if m:
        a, b = (m.group("a") or m.group("a2")).strip(), (m.group("b") or m.group("b2")).strip()
        thing = lambda x: None if x in ("this", "this window", "it", "this one", "that") else nice_app(  # noqa: E731
            re.sub(r"\s+(?:window|app)$", "", x))
        return [{"skill": "move_window", "where": "side_by_side", "app": thing(a), "with": thing(b)}]
    m = re.match(r"^(?:move|put|snap|send|push|drag|slide|place|throw)\s+" + _WIN_THING + r"\s*(?:it\s+)?(?:over\s+)?"
                 r"(?:to|on|onto|into)?\s*(?:the\s+)?(?P<side>left|right)(?:\s+(?:half|side|part))?(?:\s+of\s+(?:the\s+|my\s+)?"
                 r"(?:screen|display|monitor))?$", low)
    side = m.group("side") if m else None
    if not m:
        m = re.match(r"^(?:make|set|turn|put|blow\s+up|maximi[sz]e|expand|enlarge|stretch)\s+" + _WIN_THING +
                     r"\s*(?:to\s+|in\s+)?(?:fill\s+(?:the|my)\s+(?:whole\s+|entire\s+)?screen|full[-\s]?screen|bigger|"
                     r"as\s+big\s+as\s+(?:it\s+can|possible)|the\s+whole\s+screen|maximi[sz]ed)?$", low)
        if m and re.search(r"fill|full|bigger|big as|whole|maximi|expand|enlarge|stretch|blow", low):
            side = "full"
        elif m:
            m = None
    if not m:
        m = re.match(r"^(?:center|centre|put|move)\s+" + _WIN_THING + r"\s*(?:in\s+the\s+(?:middle|center|centre)(?:\s+of\s+the"
                     r"\s+screen)?)?$", low)
        if m and re.match(r"^(?:center|centre)\b", low) or (m and re.search(r"middle|center|centre", low)):
            side = "center"
        else:
            m = None
    if not m or not side:
        return None
    app = re.sub(r"\b(?:window|app)$", "", (m.group("app") or "").strip()).strip()
    if app in ("", "this", "it", "the", "that", "my", "current") or app.startswith(("this", "that")):
        app = ""
    return [{"skill": "move_window", "where": side, **({"app": nice_app(app)} if app else {})}]


def _extra_clause(c: str, low: str, now) -> list[dict] | None:
    """Notes you already have, messages, email, reminders, volume, dark mode, Wi-Fi, screenshots, files."""
    m = re.match(r"^(?:set|start|begin|make|put|run)\s+(?:a\s+|an\s+|my\s+|the\s+)?(?:(?P<n1>\d+)[\s-]*(?:minute|min)s?\s+)?"
                 r"(?:focus(?:\s+(?:timer|session|mode))?|pomodoro(?:\s+timer)?|study\s+timer|work\s+timer)"
                 r"(?:\s+(?:for|of)\s+(?P<n2>an?|half an?|\d+)\s*(?P<u>hours?|hrs?|minutes?|mins?))?$", low)
    if m:
        if m.group("n1"):
            minutes = int(m.group("n1"))
        else:
            n = {"a": 1, "an": 1, "half a": 0.5, "half an": 0.5}.get(m.group("n2") or "", None)
            n = float(m.group("n2")) if n is None and m.group("n2") else (n or 0)
            minutes = int(n * 60) if (m.group("u") or "").startswith("h") else int(n or 25)
        return [{"skill": "focus", "minutes": max(5, minutes)}]
    # focus guard: "help me focus for 45 minutes", "focus mode for an hour", "stop focus"
    if re.match(r"^(?:stop|end|cancel|turn off|exit|quit)\s+(?:the\s+)?focus(?:\s+(?:mode|time|session))?$|"
                r"^i(?:'m| am)\s+done\s+focusing$", low):
        return [{"skill": "focus", "action": "stop"}]
    m = re.match(r"^(?:help me\s+|i need to\s+|let me\s+|let's\s+|start\s+(?:a\s+)?|turn on\s+|begin\s+)?"
                 r"(?:focus(?:ing)?|concentrate|study(?:ing)?|get (?:some )?work done|lock(?:ing)? in|get to work|deep work)"
                 r"(?:\s+(?:mode|time|session))?"
                 r"(?:\s+(?:for|during)\s+(?P<n>an?|half an?|\d+)\s*(?P<u>hours?|hrs?|minutes?|mins?))?$", low)
    if m and (m.group("n") or re.match(r"^(?:help me|i need to|start|turn on|begin|let)", low) or "mode" in low
              or low in ("focus", "lock in", "get to work", "deep work")):
        n = {"a": 1, "an": 1, "half a": 0.5, "half an": 0.5}.get(m.group("n") or "", None)
        n = float(m.group("n")) if n is None and m.group("n") else (n or 0)
        minutes = int(n * 60) if (m.group("u") or "").startswith("h") else int(n or 25)
        return [{"skill": "focus", "minutes": max(5, minutes)}]
    # forms: "fill out this form", "fill in my details", "autofill this"
    if re.match(r"^(?:fill|autofill|auto-fill|complete)\s+(?:out\s+|in\s+)?(?:this|the|that|my)?\s*(?:form|page|"
                r"details|info|information|application|signup|sign-up|registration)?(?:\s+(?:out|in|for me|with my "
                r"(?:details|info|information)))*$", low) and re.search(r"form|detail|info|application|sign|regist|fill", low):
        return [{"skill": "fill_form"}]
    # everyday shortcuts in the front app
    for pat, keys, what in _SHORTCUTS:
        if re.match(pat, low):
            return [{"skill": "keys", "keys": keys, "what": what}]
    m = re.match(r"^(?:press|hit|do)\s+((?:(?:cmd|command|ctrl|control|option|alt|shift)\s*[+\- ]\s*)+[a-z0-9]|return|enter|escape|esc|tab|space)$", low)
    if m:
        k = re.sub(r"\s*[+\- ]\s*", "+", m.group(1)).replace("command", "cmd").replace("control", "ctrl").replace("option", "alt")
        return [{"skill": "keys", "keys": k, "what": f"Press {m.group(1)}"}]
    if re.match(r"^lock\s+(?:my\s+|the\s+)?(?:screen|computer|mac|laptop)$", low):
        return [{"skill": "lock_screen"}]
    if re.match(r"^(?:empty|clear)\s+(?:the\s+|my\s+)?(?:trash|bin|recycle bin)$", low):
        return [{"skill": "empty_trash"}]
    # the Trash is a folder, not an app: "open the trash", "take me to my bin" ("show me the trash" points at it)
    if re.match(r"^(?:open|open up|go to|take me to|pull up|look in|check)\s+(?:up\s+)?(?:the\s+|my\s+)?"
                r"(?:trash(?:\s+can)?|bin|recycle\s+bin|deleted\s+(?:files|stuff))(?:\s+folder)?$", low):
        return [{"skill": "open_file", "query": "~/.Trash"}]
    # folders: "open my downloads", "show me my documents folder"
    m = re.match(r"^(?:open|show me|show|go to|take me to|pull up)\s+(?:up\s+)?(?:my\s+|the\s+)?(downloads|documents|desktop|pictures|"
                 r"movies|music folder|applications|home)(?:\s+folder)?$", low)
    if m:
        name = {"music folder": "Music", "home": ""}.get(m.group(1), m.group(1).title())
        return [{"skill": "open_file", "query": f"~/{name}" if name != "Applications" else "/Applications"}]
    # how people describe a message: "shoot sarah a text saying...", "tell john I'm on my way", "let mom know...",
    # "ask mike if he wants pizza", "reply to sarah saying ok", "imessage jen see you soon"
    _not_me = r"(?!(?:me|us|you|yourself|clicky|click|roxxe|roxy|roxie|roxi|rocksy|a|an|the|some|another)\b)"
    m = re.match(r"^(?:hit up|hit|holler at|ping|message|text)\s+" + _not_me + r"(?P<to>(?:my\s+)?[A-Za-z][\w'-]*)\s+"
                 r"(?:and\s+)?(?:tell (?:him|her|them)|say|saying|let (?:him|her|them) know)\s+(?:that\s+)?(?P<x>.{2,})$", c, re.I)
    if m:
        said = re.search(r"\bsay(?:ing)?\s+$", c[:m.start("x")], re.I)
        return [{"skill": "send_message", "to": _who(m.group("to")),
                 "text": _value(m.group("x")) if said else _spoken(m.group("x"))}]
    m = re.match(r"^(?:shoot|drop|fire off|fire|send|flick|ping)\s+" + _not_me + r"(?P<to>(?:my\s+)?[A-Za-z][\w'-]*)\s+"
                 r"(?:a\s+)?(?:quick\s+)?(?:text|message|msg|imessage|line|note)\s+(?:saying|that says|that|to say|:)?\s*(?P<x>.+)$", c, re.I)
    if m:
        x = m.group("x")
        return [{"skill": "send_message", "to": _who(m.group("to")),
                 "text": _spoken(x) if re.match(r"^\s*that\b", c[m.start("x") - 6:m.start("x")], re.I) else _value(x)}]
    m = re.match(r"^(?:tell|let)\s+" + _not_me + r"(?P<to>(?:my\s+)?[A-Za-z][\w'-]*)\s+(?:know\s+)?(?:that\s+)?(?P<x>.{3,})$", c, re.I)
    if m and not re.match(r"^(?:a|an|the|about|me|us|how|what|why|when|where|who|which|story|joke)\b", m.group("x"), re.I) \
            and not re.match(r"^(?:tell|let)\s+(?:a|an|the|about|how|what|why)\b", c, re.I):
        return [{"skill": "send_message", "to": _who(m.group("to")), "text": _spoken(m.group("x"))}]
    m = re.match(r"^ask\s+" + _not_me + r"(?P<to>(?:my\s+)?[A-Za-z][\w'-]*)\s+(?:if|whether)\s+(?P<x>.{3,})$", c, re.I)
    if m:
        return [{"skill": "send_message", "to": _who(m.group("to")), "text": _asked(m.group("x"))}]
    m = re.match(r"^(?:reply|respond|answer|write back)\s+to\s+(?P<to>(?:my\s+)?[A-Za-z][\w'-]*)\s+(?:saying|with|that says|and say|:)\s*(?P<x>.+)$", c, re.I)
    if m:
        return [{"skill": "send_message", "to": _who(m.group("to")), "text": _value(m.group("x"))}]
    m = re.match(r"^(?:imessage|message|msg)\s+" + _not_me + r"(?P<to>(?:my\s+)?[A-Za-z][\w'-]*)\s+(?P<x>(?!saying\b|that\b).{2,})$", c, re.I)
    if m and not re.search(r"\b(?:saying|that says)\b|:", c, re.I):
        return [{"skill": "send_message", "to": _who(m.group("to")), "text": _value(m.group("x"))}]
    # more ways to say "text someone": "send mom a text saying hi", "text john I'll be late"
    m = re.match(r"^send\s+(?P<to>[\w.@+' -]+?)\s+an?\s+(?:text|message|imessage)\s+(?:saying|that says|:)?\s*(?P<x>.+)$", c, re.I)
    if m:
        return [{"skill": "send_message", "to": re.sub(r"^(?:my|the)\s+", "", _value(m.group("to")), flags=re.I),
                 **_content(m.group("x"), now)}]
    m = re.match(r"^text\s+(?P<to>(?:my\s+)?[A-Za-z][\w'-]*)\s+(?P<x>(?!saying\b|that\b).{2,})$", c, re.I)
    if m and not re.search(r"\b(?:saying|that says)\b|:", c, re.I):
        return [{"skill": "send_message", "to": re.sub(r"^(?:my|the)\s+", "", _value(m.group("to")), flags=re.I),
                 "text": _value(m.group("x"))}]
    # add to an existing note: "add eggs to my groceries note", "add X to the note called keyboard"
    m = re.match(r"^(?:add|append|put|write|type)\s+(?P<x>.+?)\s+(?:to|in|into|on)\s+(?:my|the)\s+(?:note\s+(?:called|titled|named)\s+"
                 r"(?P<t1>.+)|(?P<t2>.+?)\s+note)$", c, re.I)
    if m:
        return [{"skill": "append_note", "title": _value(m.group("t1") or m.group("t2")), **_content(m.group("x"), now)}]
    # messages: "text mom saying I'm on my way", "send a message to John that says hi", "message Sarah hi"
    m = re.match(r"^(?:text|message|imessage|send\s+(?:a\s+)?(?:text|message|imessage)\s+to|send|tell)\s+(?P<to>[\w.@+' -]+?)"
                 r"(?:\s*[,:]\s*|\s+(?:saying|that says|that|telling (?:them|him|her)|to say|and say|with)\s+)(?P<x>.+)$", c, re.I)
    if m and not re.match(r"^(?:an?\s+)?(?:email|e-mail)\b", m.group("to"), re.I):
        sep = c[m.end("to"):m.start("x")].strip().lower()
        if sep in ("that", "telling them", "telling him", "telling her"):  # described, not quoted: say it to them
            return [{"skill": "send_message", "to": _who(m.group("to")), "text": _spoken(m.group("x"))}]
        return [{"skill": "send_message", "to": re.sub(r"^(?:my|the)\s+", "", _value(m.group("to")), flags=re.I),
                 **_content(m.group("x"), now)}]
    # email (a draft you send yourself): "email bob about the meeting", "write an email to sara saying ..."
    from .steps import drop_send_it

    m = re.match(r"^(?:email|e-mail|send\s+(?:an\s+)?e-?mail\s+to|write\s+(?:an\s+)?e-?mail\s+to|draft\s+(?:an\s+)?e-?mail\s+to|"
                 r"compose\s+(?:an\s+)?e-?mail\s+to)\s+(?P<to>[\w.@+' -]+?)(?:\s+(?:about|regarding|re)\s+(?P<subj>.+?))?"
                 r"(?:\s*[,:]\s*|\s+(?:saying|that says|telling (?:them|him|her)|asking|and (?:tell|ask) (?:them|him|her)(?: that)?)\s+(?P<x>.+)|"
                 r"\s+(?:(?:(?:to|and)\s+)?(?:let|tell|letting)\s+(?:them|him|her)(?:\s+know)?(?:\s+that)?|(?:to|and)\s+say(?:\s+that)?|"
                 r"that)\s+(?P<said>.+))?$", drop_send_it(c), re.I)
    if m and not (m.group("subj") or m.group("x") or m.group("said")) and len(m.group("to").split()) > 3 and re.search(
            r"\b(?:i|i'm|im|we|you|that|will|is|are|if|because|send|tell|say|know|it)\b", m.group("to"), re.I):
        return None  # part of the message got into the name: let the AI work out who it's for
    if m:
        to = _value(m.group("to"))
        named = re.match(r"^[Mm]y\s+(?:[a-z]+\s+){1,2}((?:(?i:mr|mrs|ms|miss|dr|prof|professor|coach)\b|[A-Z]).*)$", to)
        step = {"skill": "email_draft", "to": named.group(1) if named else to}  # "my teacher Mr Lee" -> "Mr Lee"
        if m.group("said"):  # exactly what to tell them: your own words in a tidy email (the AI added made-up reasons)
            told = re.search(r"\b(?:let|letting|tell)\s+(?:them|him|her)\b", m.string[m.end("to"):m.start("said")], re.I)
            said = _spoken(m.group("said")) if told else _value(m.group("said"))  # "tell her she's hired" -> "You're hired"
            said = re.sub(r"\bi\b(?!\.)", "I", re.sub(r"(^|[.!?]\s+)([a-z])", lambda g: g.group(1) + g.group(2).upper(), said))
            end = "?" if re.search(r"(?:^|[.!?,]\s+)(?:can|could|will|would|do|did|are|is|may|what|when|where|who|how|why)\s+[^.!?]+$",
                                   said, re.I) else "."
            step["subject"] = said[:60]
            step["text"] = f"{_greeting(step['to'])}\n\n{said}{end}\n\nThank you,\n[Your name]"
        if m.group("subj"):
            step["subject"] = _value(m.group("subj"))
        if m.group("x"):
            step.update(_content(m.group("x"), now))
        elif m.group("subj"):
            step["compose"] = f"a short, friendly email about {m.group('subj')}"
        return [step]
    # reminders: "remind me to call mom at 5pm", "remind me tomorrow to pay rent"
    m = re.match(r"^(?:remind me|set a reminder|make a reminder|add a reminder)(?:\s+(?P<w1>.+?))?\s+(?:to|that i need to|"
                 r"that|about)\s+(?P<x>.+)$", c, re.I)
    if m:
        what, when_text = m.group("x"), (m.group("w1") or "")
        w2 = re.search(r"\s+((?:at|on|in|tomorrow|tonight|this|next|by)\b.*)$", what, re.I)
        if w2 and parse_when(w2.group(1), now):
            what, when_text = what[:w2.start()], (when_text + " " + w2.group(1)).strip()
        step = {"skill": "reminder", "text": _value(what)}
        when = parse_when(when_text, now) if when_text else None
        if when:
            step["when"], step["when_text"] = when.isoformat(timespec="minutes"), when_text
        return [step]
    # volume / mute
    if re.match(r"^(?:turn|crank|bring|pump)\s+(?:the\s+)?(?:volume|sound|music|it)\s+up$|^(?:volume up|louder|make it louder)$|"
                r"^(?:raise|increase|boost|up)\s+(?:the\s+)?(?:volume|sound)$", low):
        return [{"skill": "volume", "action": "up"}]
    if re.match(r"^(?:turn|bring|crank|pump|dial)\s+up\s+(?:the\s+|my\s+)?(?:volume|sound|music)$", low):
        return [{"skill": "volume", "action": "up"}]
    if re.match(r"^(?:turn|bring|dial|quiet|tone)\s+down\s+(?:the\s+|my\s+)?(?:volume|sound|music)$|"
                r"^(?:quiet|tone)\s+(?:the\s+|my\s+)?(?:volume|sound|music)\s+down$", low):
        return [{"skill": "volume", "action": "down"}]
    if re.match(r"^(?:turn|bring)\s+(?:the\s+)?(?:volume|sound|music|it)\s+down$|^(?:volume down|quieter|make it quieter)$|"
                r"^(?:lower|decrease|reduce|drop)\s+(?:the\s+)?(?:volume|sound)$", low):
        return [{"skill": "volume", "action": "down"}]
    m = re.match(r"^(?:set|turn|change)\s+(?:the\s+)?(?:volume|sound)\s+to\s+(\d{1,3})\s*(?:%|percent)?$", low)
    if m:
        return [{"skill": "volume", "action": "set", "level": int(m.group(1))}]
    if re.match(r"^(?:mute|silence)(?:\s+(?:the\s+|my\s+)?(?:sound|volume|mac|computer|laptop|it|everything))?$", low):
        return [{"skill": "volume", "action": "mute"}]
    if re.match(r"^unmute(?:\s+.*)?$", low):
        return [{"skill": "volume", "action": "unmute"}]
    # Bluetooth can't be switched by apps on macOS: open its settings page instead
    if re.match(r"^(?:turn|shut|switch|power)\s+(?:on|off)\s+(?:the\s+|my\s+)?bluetooth$|^(?:turn|switch)\s+(?:the\s+|my\s+)?"
                r"bluetooth\s+(?:on|off)$|^bluetooth\s+(?:on|off)$|^(?:disable|enable)\s+bluetooth$", low):
        return [{"skill": "open_settings", "pane": settings_pane("bluetooth") or "Bluetooth"}]
    # sleep: "put my mac to sleep", "sleep the computer"
    if re.match(r"^(?:put|send)\s+(?:my\s+|the\s+)?(?:mac|computer|laptop|macbook|it)\s+to\s+sleep$|^sleep(?:\s+(?:my|the)\s+"
                r"(?:mac|computer|laptop))?(?:\s+now)?$|^go\s+to\s+sleep$", low):
        return [{"skill": "sleep"}]
    # a file: "make a file called shopping list with eggs, milk and bread", "create a text file called notes"
    m = re.match(r"^(?:make|create|start|new)\s+(?:me\s+)?(?:a\s+|an\s+)?(?:new\s+)?(?:text\s+|txt\s+|plain\s+)?"
                 r"(?:file|document|doc|text\s+file)\s+(?:called|named|titled)\s+[\"\u201c']?(?P<n>[^\"\u201d']+?)[\"\u201d']?"
                 r"(?:\s+(?:with|that\s+says|saying|containing|that\s+has|and\s+(?:write|put))\s+(?P<t>.+))?$", c, re.I)
    if m:
        body = (m.group("t") or "").strip()
        items = [x.strip() for x in re.split(r",\s*|\s+and\s+", body) if x.strip()]
        if "," not in body and re.search(r"\s+and\s+", body) and len(body.split()) <= 9:
            items = [w for w in re.split(r"\s+and\s+|\s+", body) if w]  # "eggs milk and bread": a list of words
        if len(items) > 1 and all(len(x.split()) <= 4 for x in items):
            body = "\n".join(items)  # "eggs, milk and bread" -> a list, one per line
        return [{"skill": "make_file", "name": m.group("n").strip(), "text": body, "app": "TextEdit"}]
    # duplicates: "find duplicate files in my downloads", "get rid of the duplicates on my desktop"
    m = re.match(r"^(?:remove|clean\s+up|get\s+rid\s+of|move|sort\s+out|deal\s+with)\s+(?:all\s+)?(?:the\s+|my\s+)?"
                 r"(?:duplicat\w*|identical)\s*(?:files|copies|photos|pictures|downloads)?(?:\s+(?:in|on|from)\s+"
                 r"(?:my\s+|the\s+)?(?P<f>downloads|desktop|documents))?(?:\s+folder)?$", low)
    if m:
        return [{"skill": "move_duplicates", "folder": m.group("f") or "downloads"}]
    # tidy a folder: "clean up my downloads", "organize my desktop"
    m = re.match(r"^(?:tidy|clean|sort|organi[sz]e|declutter)(?:\s+up)?\s+(?:my\s+|the\s+)?(downloads|desktop|documents)"
                 r"(?:\s+folder)?(?:\s+(?:up|into folders|by type))?$", low)
    if m:
        return [{"skill": "organize_files", "folder": m.group(1)}]
    # "move the invoices into a folder (called Taxes)", "put all the receipts in my downloads into one folder"
    m = re.match(r"^(?:move|put|gather|collect|group)\s+(?:all\s+)?(?:the\s+|my\s+)?(?P<w>[a-z0-9][a-z0-9 ]{2,30}?)\s*"
                 r"(?:files?\s+)?(?:(?:in|from)\s+(?:my\s+|the\s+)?(?P<f>downloads|desktop|documents)(?:\s+folder)?\s+)?"
                 r"(?:in)?to\s+(?:a|one|their own|its own|the|a new)\s+folder(?:\s+(?:called|named)\s+(?P<n>[\w ]{2,30}))?$", low)
    if m and not re.search(r"\b(?:window|app|tab|it|this|that)\b", m.group("w")):
        step = {"skill": "organize_files", "folder": m.group("f") or "downloads", "match": m.group("w").strip()}
        if m.group("n"):
            step["into"] = m.group("n").strip().title()
        return [step]
    if re.match(r"^(?:quit|close|shut)\s+(?:all|every|each)\s+(?:of\s+)?(?:my\s+|the\s+)?(?:apps?|programs?|windows?)"
                r"(?:\s+(?:i\s+have\s+)?open)?$", low):
        return [{"skill": "quit_apps"}]  # (it only closes the apps you're not using, and asks first)
    # quit what isn't being used
    if re.match(r"^(?:quit|close|shut)\s+(?:all\s+)?(?:the\s+)?(?:apps?|programs?|stuff|everything)\s+(?:that\s+)?"
                r"(?:i'?m|i\s+am|i\s+haven'?t\s+been|i\s+have\s+not\s+been)?\s*(?:not\s+)?(?:using|used)"
                r"(?:\s+in\s+(?:an|the last)\s+hour|\s+lately|\s+right now)?$", low):
        return [{"skill": "quit_apps"}]
    w = _window_move(low)
    if w:
        return w
    # "move this window to the other screen"
    if re.match(r"^(?:move|put|send|throw)\s+(?:this|the|that|my)?\s*(?:window|app)?\s*(?:over\s+)?to\s+(?:the\s+)?"
                r"(?:other|second|next|left|right|external|big)\s+(?:screen|monitor|display)$", low):
        return [{"skill": "move_window"}]
    # undo the last thing Roxxe did
    if re.match(r"^(?:undo|undo (?:that|it|this|the last (?:thing|one|step))|take (?:that|it) back|put (?:it|that|things?) back|"
                r"change (?:it|that) back|revert (?:that|it)?|reverse (?:that|it)|go back to how it was|"
                r"(?:how (?:do|can) i |can (?:you|i) |please )?(?:get|bring) (?:it|that|that thing|this|them|those) back|"
                r"(?:oops|whoops|uh oh)[,!.\s]*(?:undo(?: that| it)?|put it back|take it back)?|"
                r"i didn'?t (?:mean|want) (?:to do )?(?:that|it)|that was a mistake)$", low):
        return [{"skill": "undo"}]
    # routines: "every morning at 8 open mail and calendar", "list my routines", "stop my morning routine"
    if re.match(r"^(?:what are|show me|list|show|see)\s+(?:my\s+|all\s+(?:my\s+)?)?(?:daily\s+)?routines?$|^my routines$|"
                r"^(?:what|which)\s+routines?\s+(?:do\s+i\s+have|have\s+i\s+(?:got|set\s+up)|are\s+(?:there|set\s+up))$|"
                r"^do\s+i\s+have\s+any\s+routines?$", low):
        return [{"skill": "routine", "op": "list"}]
    # "cancel my alarm", "delete the 7 am alarm", "remove my reminder to call mom", "cancel the timer"
    m = re.match(r"^(?:cancel|delete|remove|turn\s+off|switch\s+off|stop|clear|get\s+rid\s+of|dismiss|undo)\s+(?:my\s+|the\s+|"
                 r"that\s+|this\s+|all\s+(?:my\s+)?)?(?P<w>(?:\d{1,2}(?::\d\d)?\s*(?:a\.?m\.?|p\.?m\.?)?|morning|wake[-\s]?up|"
                 r"last|new)\s+)?(?P<k>alarm|reminder|timer)s?(?:\s+(?:for|at|to|about|called|that\s+says)\s+(?P<x>.+))?$", low)
    if m:
        return [{"skill": "reminder_cancel", "kind": m.group("k"),
                 "match": (m.group("x") or (m.group("w") or "").strip()).strip(), "all": low.split()[1:2] == ["all"]}]
    m = re.match(r"^(?:stop|delete|remove|cancel|turn off|get rid of)\s+(?:my\s+|the\s+)?(?P<x>.*?)\s*routines?(?:\s+(?P<n>\d+))?$", low)
    if m:
        return [{"skill": "routine", "op": "delete", "match": (m.group("n") or m.group("x") or "all").strip()}]
    r = _routine(c)
    if r:
        return [r]
    # said loosely: "ugh my screen is way too bright at night can u fix that", "it's too loud", "way too quiet"
    if re.search(r"\b(?:screen|display|it'?s|its|it is)\b.{0,20}\b(?:too|so|really|super|very|way too|kinda)\s+bright\b", low):
        return [{"skill": "night_shift", "on": True}] if re.search(r"\bnight\b|\bevening\b|\bdark out\b", low) \
            else [{"skill": "brightness", "action": "down"}]
    m = re.match(r"^(?:can (?:you|u) |could (?:you|u) |please )?(?:make|turn|put)\s+(?:the\s+|my\s+)?(?:sound|volume|music|audio|it)\s+"
                 r"(?:a (?:bit|little|tad)\s+)?(louder|higher|up|lower|quieter|softer|down)$", low)
    if m:
        return [{"skill": "volume", "action": "up" if m.group(1) in ("louder", "higher", "up") else "down"}]
    if re.search(r"^(?:ugh\s+|man\s+|dude\s+)?(?:it'?s|its|it is|this is|that'?s|the (?:music|sound|volume) is)\s+"
                 r"(?:way\s+|so\s+|too\s+|really\s+|kinda\s+)*(?:too\s+)?(loud|quiet|soft)\b", low):
        up = re.search(r"\b(?:quiet|soft)\b", low)
        return [{"skill": "volume", "action": "up" if up else "down"}]
    # "i can't focus, block distractions for half an hour", "set a timer for 10 min to focus"
    dur = _minutes(low)
    if re.search(r"\b(?:can'?t focus|cant focus|block (?:distractions|social media|youtube)|help me focus|keep me focused|"
                 r"no distractions|focus mode|focus session|study session|deep work|time to focus|"
                 r"(?:lemme|let me|i (?:need|want|wanna|gotta|have) to|gonna|i'?m going to) (?:focus|study|concentrate|lock in))\b",
                 low) or \
            (re.search(r"\btimer\b", low) and re.search(r"\b(?:focus|study|work)\b", low)):
        return [{"skill": "focus", "minutes": dur or 25}]
    m = re.match(r"^(?:set|start|make|put on|give me)\s+(?:a|an|me a)?\s*timer\s+(?:for\s+)?(?P<d>.+?)$", low) or \
        re.match(r"^(?:set|start|make|put on|give me)\s+(?:a|an|me a)?\s*(?P<d>.{1,25}?)\s+timer$", low)
    if m and dur:
        return [{"skill": "reminder", "text": "Timer done", "when": _goes_off(now or dt.datetime.now(), dur), "when_text": f"in {dur} minute{'' if dur == 1 else 's'}"}]
    # "i wanna write a paragraph in word about climate change": open the app, then write it there
    m = re.match(r"^(?:write|type|draft)\s+(?P<what>(?:a|an|some|my)\s+(?:paragraph|essay|story|poem|letter|summary|"
                 r"report|intro|introduction|list|few sentences|sentence|bio|speech)s?)\s+(?:in|into|on|using)\s+"
                 r"(?P<app>[a-z][\w .'-]{1,30}?)\s+(?P<rest>(?:about|on|for|explaining)\s+.+)$", low)
    if m and nice_app(m.group("app")) not in ("", "Notes"):
        return [{"skill": "open_app", "app": nice_app(m.group("app"))},
                {"skill": "type_text", "compose": f"{m.group('what')} {m.group('rest')}"}]
    # screen brightness and Night Shift
    if re.match(r"^(?:(?:turn|switch)\s+on|enable|start|use)\s+(?:the\s+)?(?:night\s*shift|night\s+mode|warm(?:er)?\s+(?:screen|colou?rs))$|"
                r"^night\s*shift(?:\s+on)?$|^make\s+(?:the|my)\s+screen\s+(?:warmer|easier on my eyes)$|"
                r"^(?:my\s+)?(?:screen|display)\s+is\s+(?:way\s+|too\s+|really\s+|so\s+)*bright\s+at\s+night$", low):
        return [{"skill": "night_shift", "on": True}]
    if re.match(r"^(?:(?:turn|switch)\s+off|disable|stop)\s+(?:the\s+)?(?:night\s*shift|night\s+mode)$|^night\s*shift\s+off$", low):
        return [{"skill": "night_shift", "on": False}]
    m = re.match(r"^(?:set|turn|change|put)\s+(?:the\s+|my\s+)?(?:screen\s+)?brightness\s+(?:to|at)\s+(\d{1,3})\s*(?:%|percent)?$", low)
    if m:
        return [{"skill": "brightness", "action": "set", "level": int(m.group(1))}]
    if re.match(r"^(?:(?:turn|crank|put)\s+(?:the\s+|my\s+)?(?:screen\s+)?brightness\s+(?:all the way\s+)?up\s+(?:all the way|to (?:the )?max)|"
                r"(?:max|full|maximum)\s+brightness|(?:screen\s+)?brightness\s+(?:to\s+)?(?:max|full|100))$", low):
        return [{"skill": "brightness", "action": "max"}]
    if re.match(r"^(?:(?:turn|bring)\s+(?:the\s+|my\s+)?(?:screen\s+)?brightness\s+up|brighten(?:\s+(?:the|my)\s+screen)?(?:\s+up)?|"
                r"(?:make|turn)\s+(?:the\s+|my\s+)?screen\s+brighter|(?:the\s+|my\s+)?screen\s+is\s+(?:too\s+|so\s+|really\s+)?(?:dark|dim)|"
                r"(?:raise|increase)\s+(?:the\s+)?brightness|brighter|more\s+brightness|brightness\s+up)$", low):
        return [{"skill": "brightness", "action": "up"}]
    if re.match(r"^(?:(?:turn|bring)\s+(?:the\s+|my\s+)?(?:screen\s+)?brightness\s+down|dim\s+(?:the\s+|my\s+)?(?:screen|display)|"
                r"(?:make|turn)\s+(?:the\s+|my\s+)?screen\s+(?:darker|dimmer|less bright)|"
                r"(?:the\s+|my\s+)?screen\s+is\s+(?:way\s+|too\s+|so\s+|really\s+)*bright|(?:lower|decrease|reduce)\s+(?:the\s+)?brightness|"
                r"dimmer|less\s+brightness|brightness\s+down|it'?s\s+too\s+bright)$", low):
        return [{"skill": "brightness", "action": "down"}]
    # dark / light mode
    m = re.match(r"^(?:turn on|switch to|enable|use|go to|set)\s+(?:the\s+)?(dark|light)\s+mode$|^(dark|light)\s+mode(?:\s+on)?$", low)
    if m:
        return [{"skill": "dark_mode", "on": (m.group(1) or m.group(2)) == "dark"}]
    if re.match(r"^turn off\s+(?:the\s+)?dark\s+mode$", low):
        return [{"skill": "dark_mode", "on": False}]
    # wifi on/off
    m = re.match(r"^(?:turn|switch|shut|power)\s+(on|off)\s+(?:the\s+|my\s+)?wi-?fi$|"
                 r"^(?:turn|switch|shut|power)\s+(?:the\s+|my\s+)?wi-?fi\s+(on|off)$", low)
    if m:
        return [{"skill": "wifi", "on": (m.group(1) or m.group(2)) == "on"}]
    # screenshot
    if re.match(r"^(?:take|grab|make|capture|get|do)\s+(?:a\s+)?(?:screenshot|screen ?shot|ss|screenie|screengrab|"
                r"pic(?:ture)? of (?:my|the) screen)$|^screenshot(?:\s+(?:this|it|that))?$", low):
        return [{"skill": "screenshot"}]
    # files: "open my resume", "open the budget spreadsheet", "open report.pdf"
    m = re.match(r"^(?:open|show me|pull up|find and open)\s+(?:my\s+|the\s+)?(?P<f>.+?\.(?:pdf|docx?|xlsx?|pptx?|pages|numbers|"
                 r"key|txt|csv|png|jpe?g|heic|mov|mp4|zip)|.+?\s+(?:file|document|doc|pdf|spreadsheet|presentation|"
                 r"slides|essay|resume|résumé|report))$", c, re.I)
    if m:
        f = re.sub(r"\s+(?:file|document|doc)$", "", m.group("f"), flags=re.I).strip()
        return [{"skill": "open_file", "query": re.sub(r"^(?:my|the)\s+", "", _value(f), flags=re.I)}]
    return None


def _clause(c: str, ctx: dict, st: DialogState, now) -> list[dict] | None:
    """One step (or None if this clause isn't something Roxxe can do)."""
    c = re.sub(r"^(?:and\s+)?(?:also|then|plus|after that)[,\s]+", "", c.strip(), flags=re.I)
    for pat, rep in _DESIRES:  # "...and also put on some lofi": the second part is a request of its own
        if re.match(pat, c, re.I):
            c = re.sub(pat, rep, c, flags=re.I)
    low = c.lower()
    live = _live_clause(low, st)
    if live == "nothing":
        return None
    if live is not None:
        return live
    extra = _extra_clause(c, low, now)
    if extra is not None:
        return extra
    # Focus / Do Not Disturb: macOS doesn't let apps switch it, so open the Focus settings (Roxxe says so)
    if re.match(r"^(?:turn\s+(?:on|off)|enable|disable|start|stop|switch\s+(?:on|off)|put\s+on)\s+(?:my\s+)?"
                r"(?:do\s+not\s+disturb|dnd|focus\s+mode\s+(?:on\s+)?(?:the\s+mac|macos)|sleep\s+focus|work\s+focus)$|"
                r"^(?:do\s+not\s+disturb|dnd)(?:\s+(?:on|off))?$", low):
        return [{"skill": "open_settings", "pane": "Focus"}]
    # window size: full screen, exit full screen
    if re.match(r"^(?:make|put|set|turn)\s+(?:this|the|my)?\s*(?:window|app|screen|it|this)?\s*(?:to\s+|into\s+)?"
                r"(?:full\s*screen|fullscreen)(?:\s+mode)?$|^(?:go|enter)\s+full\s*screen$|^full\s*screen(?:\s+this)?$|"
                r"^(?:exit|leave|get\s+out\s+of)\s+full\s*screen$", low):
        return [{"skill": "keys", "keys": "ctrl+cmd+f", "what": "Full screen on/off (⌃⌘F)"}]
    # music controls
    if re.match(r"^(?:pause|stop)(?:\s+(?:the\s+)?(?:music|song|playing|it))?$", low):
        return [{"skill": "music_control", "action": "pause"}]
    if re.match(r"^(?:resume|unpause|keep playing|continue(?: playing)?)(?:\s+(?:the\s+)?(?:music|song))?$", low):
        return [{"skill": "music_control", "action": "play"}]
    mm = re.match(r"^(?:(?:ok|okay|nah|naw|nope|ew+|ugh+|eh|yeah|yea|please|pls|just|and|now|can\s+you|could\s+you|"
                  r"go\s+ahead\s+and)\s+)*(?:skip|next|change|switch)(?:\s+(?:past|over))?(?:\s+(?P<n>\d|two|three|four|five))?"
                  r"(?:\s+(?:the|this|that|it|these))?(?:\s+(?:song|songs|track|tracks|one|ones|tune|music))?"
                  r"(?:\s+(?:too|also|as\s+well|again|please|pls|now|then|for\s+me|already))*$", low)
    if mm or re.match(r"^(?:(?:play\s+)?(?:the\s+)?next\s+(?:song|track|one)|another\s+(?:song|track)|not\s+this\s+"
                      r"(?:one|song)|(?:i\s+)?(?:don'?t|dont|do\s+not)\s+(?:like|want)\s+(?:this|that)(?:\s+(?:song|one))?|"
                      r"(?:play\s+)?(?:a\s+)?different\s+(?:song|track|one)|this\s+song\s+(?:sucks|is\s+(?:bad|boring|"
                      r"trash))|i'?m\s+(?:sick|tired)\s+of\s+this\s+(?:song|one))(?:\s+(?:please|pls|too|now))*$", low):
        n = {"two": 2, "three": 3, "four": 4, "five": 5}.get((mm.group("n") or "") if mm else "", 0) or \
            (int(mm.group("n")) if mm and mm.group("n") and mm.group("n").isdigit() else 1)
        return [{"skill": "music_control", "action": "next"}] * max(1, min(5, n))
    if re.match(r"^(?:previous|go back|last)(?:\s+(?:a\s+)?(?:song|track|one))$|^play the (?:previous|last) (?:song|track|one)"
                r"(?:\s+again)?$|^(?:go\s+)?back\s+(?:a|one)\s+(?:song|track)$|^(?:play\s+)?(?:the\s+)?(?:song|one)\s+"
                r"before(?:\s+this)?$|^wait\s+go\s+back$", low):
        return [{"skill": "music_control", "action": "previous"}]
    if re.match(r"^(?:replay|restart|start\s+over)(?:\s+(?:this|the|that))?(?:\s+(?:song|track|one))?(?:\s+(?:again|from\s+the\s+"
                r"(?:start|beginning)))?$|^play\s+(?:this|that|it)(?:\s+(?:song|one))?\s+(?:again|from\s+the\s+(?:start|"
                r"beginning))$|^(?:play\s+)?(?:this|that)\s+(?:song|one)\s+again$", low):
        return [{"skill": "music_control", "action": "restart"}]
    if re.match(r"^(?:a\s+(?:bit|little)\s+|even\s+|much\s+|way\s+|slightly\s+)?(?:louder|turn\s+(?:it|the\s+(?:music|volume))\s+"
                r"up(?:\s+(?:more|a\s+bit|a\s+little))?|volume\s+up|more\s+volume|crank\s+it(?:\s+up)?|"
                r"pump\s+it\s+up)(?:\s+(?:please|more|still|then))*$", low):
        return [{"skill": "volume", "action": "up"}]
    if re.match(r"^(?:a\s+(?:bit|little)\s+|even\s+|much\s+|slightly\s+)?(?:quieter|softer|lower|turn\s+(?:it|the\s+(?:music|"
                r"volume))\s+down(?:\s+(?:more|a\s+bit|a\s+little))?|volume\s+down|less\s+loud|too\s+loud)"
                r"(?:\s+(?:please|more|still|then))*$", low):
        return [{"skill": "volume", "action": "down"}]
    if False:
        return [{"skill": "music_control", "action": "previous"}]
    # play a song
    m = re.match(r"^(?:play|shuffle)\s+(?P<q>.+?(?:\s+(?:on|in|from|with|using)\s+(?:spotify|(?:apple\s+)?music)"
                 r"(?:\s+app)?)?)$", c, re.I)
    if m and not re.match(r"^(?:(?:some\s+)?music|a\s+song|some\s+songs?)$", m.group("q"), re.I):
        from . import music

        raw = m.group("q") if not low.startswith("shuffle") else "shuffle " + m.group("q")
        req = music.parse(raw)  # artist / song by artist / album / playlist, matched to the library on the Mac
        shown = (f"{req['song']} by {req['artist']}" if req.get("song") and req.get("artist") else
                 req.get("song") or req.get("artist") or req.get("album") or req.get("playlist") or req.get("name")
                 or {"favorites": "your favorite songs", "library": "your music"}.get(req.get("kind"), ""))
        if shown:
            step = {"skill": "play_music", "query": shown[:80]}
            step.update({k: v for k, v in req.items() if k != "query"})
            return [{"skill": "open_app", "app": "Spotify" if req.get("player") == "spotify" else "Music"}, step]
    if re.match(r"^play\s+(?:some\s+)?music$", low):
        return [{"skill": "open_app", "app": "Music"}, {"skill": "music_control", "action": "play"}]
    # new note (optionally with its contents)
    m = re.match(rf"^(?:(?:make|create|start|add|open|write|take|do|give|get|need|want)\s+)?{_NOTE_WORDS}"
                 rf"(?P<rest>(?:\s*[,:]?\s+.+)?)$", c, re.I)
    if m and not re.match(r"^(?:make|create|start|add|open|write|take|do|give|get|need|want)\b", low) and not (
            re.match(r"^(?:a\s+|an\s+)?(?:new|quick|blank)\s+notes?\b", low) or m.group("rest")):
        m = None  # "notes" on its own isn't "make a note"; "new note called groceries" / "a note saying hi" are
    if m and re.search(r"\bnotes?\b", low) and (m.group("rest") or not re.match(r"^open\s+notes?(?:\s+app)?$", low)):
        step = {"skill": "new_note"}
        rest = m.group("rest").strip(" ,:")
        # "a short note in Notes about my dog": where it goes isn't part of what it says
        rest = re.sub(r"^(?:in|into|on|using|with)\s+(?:the\s+|my\s+)?(?:apple\s+)?notes(?:\s+app)?\b[\s,:]*", "", rest, flags=re.I)
        t = re.match(rf"^{_TITLE_CUE}\s+(?P<title>.+?)(?:\s*(?:,|;|\.|\s+and\s+|\s+)(?:{_BODY_CUE})\s+(?P<x>.+))?$",
                     rest, re.I)
        if t:
            step["title"] = _value(t.group("title"))
            rest = t.group("x") or ""
        else:
            b = re.match(rf"^(?:{_BODY_CUE})\s+(?P<x>.+)$", rest, re.I)
            if b:
                cue = re.match(r"^\w+", rest).group(0).lower()
                rest = ("about " + b.group("x")) if cue in ("about", "on") and not _COMPOSE.match(b.group("x")) \
                    else b.group("x")
        if rest:
            step.update(_content(rest, now))
        ctx["note"] = step
        return [step]
    # write / type something
    m = re.match(r"^(?P<verb>write|type|put|add|enter|jot down|jot|note down)\s+(?:in\s+|down\s+|out\s+)?(?P<x>.+?)"
                 rf"(?:\s+(?:in|into)\s+(?P<where>{_NOTE_WORDS}|(?:the\s+)?[A-Za-z][\w.'-]*(?:\s+[A-Za-z][\w.'-]*)?"
                 r"(?:\s+app)?))?$", c, re.I)
    if m and m.group("where") and re.search(r"\b(?:style|way|form|voice|tone|words|english|spanish|french|"
                                            r"detail|order|sentences?|paragraphs?|points?|total)\b", m.group("where"), re.I):
        m = re.match(r"^(?P<verb>write|type|put|add|enter|jot down|jot|note down)\s+(?:in\s+|down\s+|out\s+)?"
                     r"(?P<x>.+)$(?P<where>)", c, re.I)
    if m:
        x, where = m.group("x"), re.sub(r"\s+app$", "", (m.group("where") or "").strip(), flags=re.I)
        if where.lower() in ("it", "there", "that", "this", "this note", "that note", "the note", "here"):
            where = "Notes" if ctx.get("note") is not None else (ctx.get("app") or "")
        body = _content(x, now)
        if where and re.search(r"\bnotes?\b", where, re.I):
            if ctx.get("note") is not None and not ({"text", "compose"} & set(ctx["note"])):
                ctx["note"].update(body)
                return []
            step = {"skill": "new_note", **body}
            ctx["note"] = step
            return [{"skill": "open_app", "app": "Notes"}, step]
        if ctx.get("note") is not None and not ({"text", "compose"} & set(ctx["note"])):
            ctx["note"].update(body)  # "make a new note and write X" -> X goes in that note
            return []
        app = where or ctx.get("app") or ""
        if app.lower() in ("notes", "apple notes"):
            step = {"skill": "new_note", **body}
            ctx["note"] = step
            return [step]
        if not app and (m.group("verb").lower() in ("jot", "jot down", "note down") or
                        re.match(r"^write\s+down\b", c, re.I)):
            step = {"skill": "new_note", **body}  # "write down eggs and milk": that's a note
            ctx["note"] = step
            return [step]
        if not app and (m.group("verb").lower() not in ("type", "enter") or "compose" in body):
            return None  # "write a poem about cats" with nowhere to put it: just answer in the chat
        steps = [{"skill": "open_app", "app": app}] if where else []
        return steps + [{"skill": "type_text", **body}]
    # close / quit
    m = re.match(r"^(?:close|quit|exit|shut down|kill)\s+(?:the\s+|my\s+)?(?P<app>[\w .'-]+?)(?:\s+app)?$", c, re.I)
    if m and m.group("app").lower() not in ("window", "this window", "tab", "this tab", "it", "that") \
            and not re.match(r"^(?:everything|all|every|other)\b", m.group("app"), re.I):
        return [{"skill": "quit_app", "app": nice_app(m.group("app"))}]
    if re.match(r"^(?:close|quit|kill)\s+(?:everything|all\b|every\b|other)", low):
        st.no_plan = True  # closing many apps at once: answered in the chat, and the AI mustn't try it either
        return None
    # search a site itself: "search wikipedia for volcano", "look up lofi on youtube"
    from .steps import site_search

    su = site_search(c)
    if su:
        return [{"skill": "open_url", "url": su}]
    # a folder or file by its place: "open ~/Desktop/Trip photos"
    m = re.match(r"^(?:open|show)\s+(?P<p>~/.+)$", c)
    if m:
        return [{"skill": "open_file", "query": m.group("p").strip()}]
    # search the web
    m = re.match(r"^(?:search(?:\s+(?:google|the web|online|the internet))?(?:\s+for)?|google|look up|look for)\s+"
                 r"(?P<q>.+?)(?:\s+(?:on|in)\s+(?:google|the web|safari|chrome|the internet))?$", c, re.I)
    if m and re.match(r"^(?:look up|google)\s+(?:how|what|who|when|where|why|which|whether|if)\b", low):
        return None  # a question to look up: answered in the chat (with a web search), not a Google page
    if m and not re.search(r"\b(?:file|folder|document|my (?:mac|computer))\b", low):
        return [{"skill": "open_url", "url": "https://www.google.com/search?q=" + _q(m.group("q"))}]
    m = re.match(r"^(?:search|look up)\s+(?P<q>.+?)\s+on\s+youtube$|^(?:find|watch)\s+(?P<q2>.+?)\s+on\s+youtube$", c, re.I)
    if m:
        return [{"skill": "open_url", "url": "https://www.youtube.com/results?search_query=" +
                 _q(m.group("q") or m.group("q2"))}]
    # settings
    m = (re.match(r"^(?:open|show|go to|take me to|bring up)\s+(?:the\s+|my\s+)?(?:system\s+)?(?:settings|preferences)\s+"
                  r"(?:for|to|on)\s+(?:the\s+|my\s+)?(?P<p>[\w &\-\u2011]+)$", c, re.I)
         or re.match(r"^(?:open|show|go to|take me to|bring up)\s+(?:the\s+|my\s+)?(?P<p>[\w &\-‑]+?)\s+"
                  r"(?:settings|preferences|prefs|options)$", c, re.I)
         or re.match(r"^(?:change|turn (?:on|off)|connect to|adjust|fix)\s+(?:the\s+|my\s+)?(?P<p>wi-?fi|bluetooth|"
                     r"brightness|wallpaper|volume|sound|display|dark mode|screen resolution)(?:\s+.*)?$", c, re.I))
    if m:
        pane = settings_pane(m.group("p"))
        if pane:
            return [{"skill": "open_settings", "pane": pane}]
    # websites
    m = re.match(r"^(?:open|go to|go on|take me to|visit|launch|bring up|pull up|watch|browse|check|scroll)\s+(?:the\s+)?(?P<s>[\w.\-]+\.(?:com|org|net|"
                 r"io|edu|gov|co|ai|app|dev|tv|us)(?:/\S*)?|youtube|gmail|netflix|amazon|facebook|instagram|twitter|"
                 r"reddit|tiktok|wikipedia|chatgpt|github|linkedin|espn)(?:\s+(?:website|site|page|\.com))?$", c, re.I)
    if m:
        s = m.group("s").lower()
        return [{"skill": "open_url", "url": SITES.get(s) or ("https://" + s if "://" not in s else s)}]
    # open an app
    m = re.match(r"^(?:open|launch|start|run|go to|switch to|bring up|pull up|show me|show|fire up|load)\s+(?:up\s+)?"
                 r"(?:the\s+|my\s+)?(?P<app>[\w .'&-]+?)(?:\s+app(?:lication)?)?$", c, re.I)
    if m:
        app = m.group("app").strip()
        if app.lower() in ("it", "that", "this") or len(app.split()) > 4 or \
                re.search(r"\b(folder|file|document|tab|page|link|window|where|how|what)\b", app, re.I):
            return None
        if UI_THING.search(app) or (re.match(r"(?i)show|bring up|pull up", c) and SCREEN_THING.fullmatch(app.lower())):
            return None  # "show me the square root key" / "show me the volume": point at it, don't open an app
        if app.lower() in SITES and app.lower() not in ("spotify web",):  # web apps open in the browser
            return [{"skill": "open_url", "url": SITES[app.lower()]}]
        app = nice_app(app)
        ctx["app"] = app
        return [{"skill": "open_app", "app": app}]
    return None


# parts of a screen, never the name of an app: "the submit button", "the square root key", "the search bar"
UI_THING = re.compile(r"\b(?:button|key|icon|bar|slider|switch|toggle|checkbox|check\s*box|box|field|arrow|menu|"
                      r"thing|thingy|symbol|logo|tab|scroll\s*bar|sidebar|toolbar|dropdown|drop[- ]down)s?$", re.I)
# things in the menu bar / Dock that "show me ..." means pointing at (they aren't apps you open)
SCREEN_THING = re.compile(r"(?:the\s+)?(?:volume|sound|battery|wi-?fi|wifi|bluetooth|clock|time|date|trash|trash\s+can|"
                          r"bin|dock|menu\s*bar|control\s+cent(?:er|re)|notification(?:s|\s+center)?|apple\s+menu|"
                          r"spotlight|search|cursor|mouse|pointer|airdrop|recycle\s+bin|start\s+(?:menu|button)|task\s?bar|system\s+tray|"
                          r"action\s+center|hidden\s+icons|address\s+bar)", re.I)


_APP_NAMES = {"settings": "System Settings", "system settings": "System Settings", "system preferences": "System Settings",
              "notes": "Notes", "apple notes": "Notes", "music": "Music", "apple music": "Music", "safari": "Safari",
              "chrome": "Google Chrome", "google chrome": "Google Chrome", "textedit": "TextEdit", "text edit": "TextEdit",
              "facetime": "FaceTime", "app store": "App Store", "iphone mirroring": "iPhone Mirroring",
              "vscode": "Visual Studio Code", "vs code": "Visual Studio Code", "word": "Microsoft Word",
              "excel": "Microsoft Excel", "powerpoint": "Microsoft PowerPoint", "teams": "Microsoft Teams",
              "email": "Mail", "emails": "Mail", "mail": "Mail", "inbox": "Mail", "texts": "Messages",
              "text messages": "Messages", "imessage": "Messages", "messages": "Messages", "calendar": "Calendar",
              "photos": "Photos", "pictures": "Photos", "camera": "Photo Booth", "maps": "Maps", "files": "Finder",
              "finder": "Finder", "reminders": "Reminders", "note": "Notes", "calculator": "Calculator", "terminal": "Terminal"}


def nice_app(name: str) -> str:
    n = name.strip().strip(".")
    return _APP_NAMES.get(n.lower(), " ".join(w[:1].upper() + w[1:] if w.islower() else w for w in n.split()))


_SHORTCUTS = [  # (what people say, the keys, what Roxxe says it's doing)
    (r"^(?:open\s+)?(?:a\s+)?new\s+tab$", "cmd+t", "New tab"),
    (r"^(?:open\s+)?(?:a\s+)?new\s+window$", "cmd+n", "New window"),
    (r"^close\s+(?:this|the|that)\s+tab$", "cmd+w", "Close this tab"),
    (r"^close\s+(?:this|the|that)\s+window$", "cmd+w", "Close this window"),

    (r"^redo(?:\s+that|\s+it)?$", "cmd+shift+z", "Redo"),
    (r"^copy(?:\s+(?:that|this|it))?$", "cmd+c", "Copy"),
    (r"^paste(?:\s+(?:that|this|it))?(?:\s+here)?$", "cmd+v", "Paste"),
    (r"^cut(?:\s+(?:that|this|it))?$", "cmd+x", "Cut"),
    (r"^select\s+(?:all|everything)$", "cmd+a", "Select all"),
    (r"^save(?:\s+(?:this|it|the file|my work|the document))?$", "cmd+s", "Save"),
    (r"^(?:print|print\s+(?:this|it))$", "cmd+p", "Print"),
    (r"^(?:refresh|reload)(?:\s+(?:the\s+)?page)?$", "cmd+r", "Reload"),
    (r"^(?:go\s+)?back$", "cmd+[", "Go back"),
    (r"^(?:find|search)\s+(?:on|in)\s+(?:this\s+|the\s+)?page$", "cmd+f", "Find on page"),
    (r"^(?:zoom\s+in|make\s+(?:it|the text)\s+bigger)$", "cmd+=", "Zoom in"),
    (r"^(?:zoom\s+out|make\s+(?:it|the text)\s+smaller)$", "cmd+-", "Zoom out"),
    (r"^(?:switch|change)\s+(?:apps?|windows?)$", "cmd+tab", "Switch apps"),
    (r"^(?:minimi[sz]e)(?:\s+(?:this|it|the window))?$", "cmd+m", "Minimize"),
    (r"^(?:full\s*screen|make\s+it\s+full\s*screen)$", "cmd+ctrl+f", "Full screen"),
]

_DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


def parse_when(text: str, now: dt.datetime | None = None) -> dt.datetime | None:
    """'at 5pm', 'tomorrow at 9', 'in 20 minutes', 'tonight', 'on friday at noon' -> a date and time."""
    now = now or dt.datetime.now()
    t = text.lower().strip().strip(",.")
    if not t:
        return None
    m = re.search(r"\bin\s+(\d+|an?|half an?)\s*(minutes?|mins?|hours?|hrs?)\b", t)
    if m:
        n = {"a": 1, "an": 1, "half a": 0.5, "half an": 0.5}.get(m.group(1), None)
        n = float(m.group(1)) if n is None else n
        return (now + (dt.timedelta(hours=n) if m.group(2).startswith("h") else dt.timedelta(minutes=n))).replace(
            second=0, microsecond=0)
    day = now.date()
    if "tomorrow" in t:
        day = day + dt.timedelta(days=1)
    for i, name in enumerate(_DAYS):
        if re.search(rf"\b(?:on\s+|next\s+|this\s+)?{name}\b", t):
            ahead = (i - now.weekday()) % 7 or 7
            day = now.date() + dt.timedelta(days=ahead)
    hour, minute = None, 0
    m = re.search(r"\b(\d{1,2})(?::(\d{2}))?\s*(am|pm|a\.m\.|p\.m\.)?\b", t)
    if m and (m.group(3) or ":" in m.group(0) or re.search(r"\bat\s+\d", t)):
        hour, minute = int(m.group(1)), int(m.group(2) or 0)
        ap = (m.group(3) or "").replace(".", "")
        if ap == "pm" and hour < 12:
            hour += 12
        elif ap == "am" and hour == 12:
            hour = 0
        elif not ap and hour < 8:
            hour += 12  # "at 5" usually means 5 pm
    elif "noon" in t or "lunch" in t:
        hour = 12
    elif "tonight" in t or "evening" in t:
        hour = 20
    elif "morning" in t:
        hour = 9
    elif "afternoon" in t:
        hour = 15
    elif "midnight" in t:
        hour = 0
    if hour is None:
        if day == now.date():
            return None
        hour = 9
    when = dt.datetime.combine(day, dt.time(hour % 24, minute))
    if when <= now and day == now.date() and "today" not in t:
        when += dt.timedelta(days=1)
    return when


def _q(s: str) -> str:
    import urllib.parse

    return urllib.parse.quote_plus(s.strip().strip('"“”'))


def describe(step: dict) -> str:
    k = step["skill"]
    if k == "organize_files":
        where = step.get("folder", "downloads")
        return (f"put the {step['match']} files from {where} into a folder" if step.get("match")
                else f"tidy your {where} into folders")
    if k == "quit_apps":
        return "quit the apps you haven't used in the last hour"
    if k == "move_window":
        w = step.get("where") or "other"
        if w == "side_by_side":
            return f"put {step.get('app') or 'this window'} and {step.get('with') or 'the next window'} side by side"
        what = f"the {step['app']} window" if step.get("app") else "this window"
        return {"left": f"move {what} to the left half", "right": f"move {what} to the right half",
                "full": f"make {what} fill the screen", "center": f"center {what}"}.get(w, f"move {what} to the other screen")
    if k == "listen":
        return "stop taking notes" if step.get("op") == "stop" else "listen and take notes"
    if k == "move_duplicates":
        return f"move the extra copies of identical files in {step.get('folder', 'downloads')} into a Duplicates folder"
    if k == "open_app":
        return f"open {step['app']}"
    if k == "quit_app":
        return f"close {step['app']}"
    if k == "open_settings":
        return f"open {step['pane']} settings"
    if k == "app_search":
        return f"search {winfix.say(step['app']) if step['app'] != 'App Store' else store_name()} for “{step['query']}”"
    if k == "show_app":
        return f"show you where {step['app']} is"
    if k == "play_music":
        return f"play “{step['query']}”"
    if k == "music_control":
        return {"pause": "pause the music", "play": "play music", "next": "skip to the next song", "restart": "start this song over",
                "previous": "go back a song"}.get(step.get("action"), "control the music")
    if k == "new_note":
        what = step.get("compose") or step.get("text")
        if step.get("title"):
            return f"make a note titled “{step['title']}”" + (" and write it" if step.get("compose") else "")
        return "make a note" + (f" with {what[:50]}" if step.get("compose") else f": “{what[:40]}”" if what else "")
    if k == "type_text":
        what = step.get("compose") or step.get("text") or ""
        return f"write {what[:50]}" if step.get("compose") else f"type “{what[:40]}”"
    if k == "open_file":
        return f"open “{step['query']}”"
    if k == "append_note":
        return f"add to your note “{step['title']}”"
    if k == "send_message":
        return f"message {step['to']}"
    if k == "email_draft":
        return f"write an email to {step['to']}" + (f" about {step['subject']}" if step.get("subject") else "")
    if k == "keys":
        nice = str(step.get("keys", "")).replace("cmd", "\u2318").replace("shift", "\u21e7").replace("+", "")
        return (f"{step['what'][:1].lower() + step['what'][1:]} ({nice.upper()})" if step.get("what")
                else f"press {nice.upper()}")
    if k == "make_file":
        return f"make a file called \u201c{step.get('name')}\u201d" + (" and open it" if step.get("app") else "")
    if k == "reminder_cancel":
        what = {"alarm": "alarm", "timer": "timer"}.get(step.get("kind"), "reminder")
        return f"cancel your {step['match'] + ' ' if step.get('match') else ''}{what}"
    if k == "reminder":
        if step.get("text") == "Timer done":  # "set a timer for 10 minutes"
            return "set a timer" + (f" that goes off {step['when_text']}" if step.get("when_text") else "")
        return f"remind you to {step['text']}" + (f" {step['when_text']}" if step.get("when_text") else "")
    if k == "volume":
        return {"up": "turn the volume up", "down": "turn the volume down", "mute": "mute",
                "unmute": "unmute"}.get(step.get("action"), f"set the volume to {step.get('level')}%")
    if k == "dark_mode":
        return "turn on dark mode" if step.get("on") else "turn on light mode"
    if k == "undo":
        return "undo the last thing I did"
    if k == "sleep":
        return "put your Mac to sleep"
    if k == "routine":
        if step.get("op") == "add":
            return f"every {step.get('when_text', 'day')} at {step.get('time')}: {step.get('text')}"
        return "show your routines" if step.get("op") == "list" else "stop that routine"
    if k == "brightness":
        return {"up": "make the screen brighter", "down": "dim the screen", "max": "set the brightness to full",
                "min": "dim the screen all the way"}.get(step.get("action"), f"set the brightness to {step.get('level')}%")
    if k == "night_shift":
        return "turn on Night Shift" if step.get("on") else "turn off Night Shift"
    if k == "wifi":
        return "turn Wi-Fi on" if step.get("on") else "turn Wi-Fi off"
    if k == "screenshot":
        return "take a screenshot"
    if k == "fill_form":
        return "fill in this form from your Contacts card"
    if k == "focus":
        if step.get("action") == "extend":
            return f"add {step.get('minutes')} minutes to focus time"
        return "stop focus time" if step.get("action") == "stop" else f"focus for {step.get('minutes', 25)} minutes"
    if k == "open_url":
        u = step["url"]
        if step.get("title"):
            return f"play “{step['title']}” on YouTube"
        if step.get("video"):
            return f"find “{step['video']['q']}” on YouTube"
        return "search Google" if "google.com/search" in u else f"open {u.split('//')[-1].split('/')[0]}"
    return k


def store_name() -> str:
    return "the Microsoft Store" if winfix.WINDOWS else "the Software app" if winfix.LINUX else "the App Store"


def summary_of(plan: list[dict]) -> str:
    parts = [describe(s) for s in plan]
    if len(parts) > 1 and parts[0].startswith("open ") and plan[1]["skill"] in ("new_note", "play_music"):
        parts = parts[1:] if plan[0].get("app") in ("Notes", "Music") else parts
    text = ", then ".join(parts)
    return text[:1].upper() + text[1:]


_DAYS = {"monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3, "friday": 4, "saturday": 5, "sunday": 6}
_PART = {"morning": "08:00", "afternoon": "13:00", "evening": "18:00", "night": "21:00", "day": "09:00",
         "weekday": "09:00", "weekend": "10:00"}


def _minutes(low: str) -> int | None:
    """"half an hour" -> 30, "an hour" -> 60, "for like 45 min" -> 45, "2 hours" -> 120."""
    if re.search(r"\bhalf (?:an |a )?hour\b", low):
        return 30
    if re.search(r"\b(?:an|one|1) hour\b", low):
        return 60
    m = re.search(r"\b(\d{1,3})\s*(?:min(?:ute)?s?|m)\b", low)
    if m:
        return int(m.group(1))
    m = re.search(r"\b(\d{1,2})\s*(?:hours?|hrs?|h)\b", low)
    if m:
        return int(m.group(1)) * 60
    m = re.search(r"\b(ten|fifteen|twenty|thirty|forty five|forty-five|forty|fifty|five)\s+min", low)
    if m:
        return {"five": 5, "ten": 10, "fifteen": 15, "twenty": 20, "thirty": 30, "forty": 40, "forty five": 45,
                "forty-five": 45, "fifty": 50}[m.group(1)]
    return None


def _clock(t: str) -> str | None:
    t = (t or "").strip().lower().replace(".", "")
    if t in ("noon", "midday"):
        return "12:00"
    if t == "midnight":
        return "00:00"
    m = re.fullmatch(r"(\d{1,2})(?::(\d{2}))?\s*(am|pm|a|p)?", t)
    if not m:
        return None
    h, mi, ap = int(m.group(1)), int(m.group(2) or 0), (m.group(3) or "")
    if h > 23 or mi > 59:
        return None
    if ap.startswith("p") and h < 12:
        h += 12
    if ap.startswith("a") and h == 12:
        h = 0
    return f"{h:02d}:{mi:02d}"


def _routine(c: str) -> dict | None:
    """"every morning at 8 open mail and calendar", "every weekday at 9am play my focus playlist",
    "open slack every day at 9", "on mondays at 10 remind me to plan the week"."""
    when = (r"(?:every|each|on)\s+(?P<w>day|morning|afternoon|evening|night|weekday|weekdays|weekend|weekends|"
            r"monday|tuesday|wednesday|thursday|friday|saturday|sunday)s?")
    at = r"(?:\s+(?:at|around|by)\s+(?P<t>noon|midnight|\d{1,2}(?::\d{2})?\s*(?:a\.?m\.?|p\.?m\.?|am|pm)?))?"
    m = re.match(rf"^{when}{at}[,:]?\s+(?:(?:please|can you|could you|i want you to)\s+)?(?P<x>.{{3,}})$", c, re.I) or \
        re.match(rf"^(?P<x>.{{3,}}?)\s+{when}{at}$", c, re.I)
    rem = re.match(rf"^remind me\s+{when}{at}\s+to\s+(?P<y>.{{2,}})$", c, re.I)  # "remind me every day at 5 to stretch"
    if rem:
        m = rem
    if not m:
        return None
    if "?" in c or re.search(r"['\"“”‘’]\s*\w+.*['\"“”‘’]", c) or \
            re.match(r"^\W*(?:what|when|how|why|who|which|where|is|are|does|do|did|read|tell|explain)\b", c, re.I):
        return None  # a question, or a quoted passage ("Read this: 'the store opens at 9 on weekdays'")
    if m.group("w").lower() in _DAYS and re.match(r"^(?:please\s+)?remind\b", c, re.I) \
            and re.search(rf"\bon\s+{m.group('w')}\b(?!s)", c, re.I) and not re.search(r"\b(?:every|each|weekly)\b", c, re.I):
        return None  # "remind me about the dentist on Monday": this Monday, not every Monday
    w = m.group("w").lower().rstrip("s") if m.group("w").lower() not in ("weekdays", "weekends") else m.group("w").lower()[:-1]
    x = (f"remind me to {m.group('y')}" if rem else m.group("x")).strip(" ,.")
    if not rem and not re.match(rf"^(?:(?:please|can you|could you)\s+)?(?:{VERBS}|remind|play|turn|set|start|check|"
                                r"take|send|text|lock|empty|run|put|show|do|mute|pause|focus|clean|back up|backup)\b",
                                x, re.I):
        return None  # "every day at 9" must go with something to DO
    if re.match(r"^(?:at|around)\b", x, re.I):
        return None
    days = list(range(7))
    if w == "weekday":
        days = [0, 1, 2, 3, 4]
    elif w == "weekend":
        days = [5, 6]
    elif w in _DAYS:
        days = [_DAYS[w]]
    t = _clock(m.group("t")) if m.group("t") else _PART.get(w, "09:00")
    if not t:
        return None
    if m.group("t") and not re.search(r"[ap]\.?m?\.?$", m.group("t").strip(), re.I) and w != "morning" \
            and 1 <= int(t[:2]) <= 7:
        t = f"{int(t[:2]) + 12:02d}{t[2:]}"  # "at 5" means 5 pm (unless it's a morning routine)
    label = {"day": "day", "weekday": "weekday", "weekend": "weekend"}.get(w, w if w in _PART else w.capitalize())
    return {"skill": "routine", "op": "add", "days": days, "time": t, "text": x, "when_text": label}


def _who(name: str) -> str:
    return re.sub(r"^(?:my|the)\s+", "", _value(name), flags=re.I)


_FLIP = [(r"\b(?:he|she|they)\s+(?:is|are)\b", "you are"), (r"\b(?:he|she|they)'s\b", "you're"),
         (r"\b(?:he|she|they)'re\b", "you're"), (r"\b(?:he|she|they)\s+(?:was|were)\b", "you were"),
         (r"\b(?:he|she|they)\s+(?:has|have)\b", "you have"), (r"\b(?:he|she|they)\s+(?:does|do)\b", "you do"),
         (r"\b(?:he|she|they)\s+(\w+?)s\b", r"you \1"), (r"\b(?:he|she|they)\b", "you"),
         (r"\b(?:him|them)\b", "you"), (r"\bher\b(?=\s*[.!?,]|\s*$)", "you"), (r"\b(?:his|her|their)\b", "your"),
         (r"\bhimself|herself|themselves\b", "yourself")]


def _greeting(to: str) -> str:
    """How an email starts: "Mr Lee" -> "Hi Mr Lee,"; "my coach" -> "Hi Coach,"; "my boss" or an address -> "Hi,"."""
    name = _who(to)
    if "@" in name or len(name.split()) > 3 or (name != to and not re.match(
            r"(?:mom|mum|dad|mother|father|grandma|grandpa|coach|teacher|professor|doctor)$", name, re.I)):
        return "Hi,"
    return f"Hi {name[:1].upper() + name[1:]},"


def _spoken(x: str) -> str:
    """A message described in the third person, as it should be sent: "he's late" -> "You're late"."""
    t = re.sub(r"\b(he|she)s\b", r"\1's", re.sub(r"\btheyre\b", "they're", _value(x), flags=re.I), flags=re.I)
    for pat, rep in _FLIP:
        t = re.sub(pat, rep, t, flags=re.I)
    return t[:1].upper() + t[1:] if t else t


def _asked(x: str) -> str:
    """"if he wants pizza" -> "Do you want pizza?"; "if she's coming" -> "Are you coming?"."""
    t = _value(x).rstrip("?. ")
    t = re.sub(r"\b(he|she)s\b", r"\1's", re.sub(r"\btheyre\b", "they're", t, flags=re.I), flags=re.I)
    m = re.match(r"^(?:he|she|they)\s+(?:is|are|'s|'re)\s+(.+)$|^(?:he|she|they)'(?:s|re)\s+(.+)$", t, re.I)
    if m:
        return f"Are you {m.group(1) or m.group(2)}?"
    m = re.match(r"^(?:he|she|they)\s+(can|could|will|would|should|has|have|did)\s+(.+)$", t, re.I)
    if m:
        aux = {"has": "Have", "have": "Have"}.get(m.group(1).lower(), m.group(1).capitalize())
        return f"{aux} you {_spoken(m.group(2))[0].lower() + _spoken(m.group(2))[1:]}?"
    m = re.match(r"^(?:he|she|they)\s+(\w+?)s?\s+(.+)$", t, re.I)
    if m:
        return f"Do you {m.group(1)} {_spoken(m.group(2))[0].lower() + _spoken(m.group(2))[1:]}?"
    return _spoken(t) + "?"


def _focus_goal(low: str) -> str:
    """'focus on my essay for 45 minutes' -> 'your essay'."""
    m = re.search(r"\b(?:focus|concentrate|work|lock\s+in)\s+on\s+(?:my\s+|the\s+)?(?P<g>.+?)(?:\s+for\s+.+)?$", low)
    if not m:
        return ""
    g = re.sub(r"\s+for\s+(?:a|an|\d+).*$", "", m.group("g")).strip(" .")
    return "" if re.fullmatch(r"(?:it|this|that|work|stuff|things)", g) else ("your " + g if not g.endswith("ing") else g)


_NUMW = {"one": 1, "a": 1, "an": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
         "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "fifteen": 15, "twenty": 20, "twenty five": 25,
         "thirty": 30, "forty": 40, "forty five": 45, "fifty": 50, "sixty": 60, "ninety": 90}
_UPW = r"(?:up|higher|brighter|raise|increase|more|louder|crank|boost|bump|lighter)"
_DOWNW = r"(?:down|lower|dim|dimmer|darker|decrease|reduce|less|quieter|softer|turn\s+down)"


def canonical(text: str) -> str | None:
    """Any everyday wording of a simple device command -> the one sentence the patterns know.
    'can you make it a little darker' -> 'turn brightness down'; 'disconnect from wifi' -> 'turn off wifi';
    'timer ten minutes' -> 'set a timer for 10 minutes'. None when it isn't one simple device command
    (questions, writing, several steps): those go the normal way."""
    w = strip_clicky((text or "").strip()).lower()
    w = re.sub(r"[’‘]", "'", w)
    w = re.sub(r"[?.!]+$", "", w).strip()
    for _ in range(3):
        w = re.sub(r"^(?:hey|ok|okay|um+|uh+|so|yo|alright|please|can you|could you|would you|will you|"
                   r"i want you to|i need you to|i'd like you to|go ahead and|just)\b[\s,]*", "", w).strip()
    w = re.sub(r"\b(?:please|for me|a (?:little|tiny|tad)(?: bit)?|a bit|slightly|some|real quick|right now|now|"
               r"thanks|thank you)\b", " ", w)
    w = re.sub(r"\s+", " ", w).strip(" ,")
    w = re.sub(r"\b(?:display|monitor)\b", "screen", w)  # the same thing
    if not w or len(w.split()) > 12 or re.search(r"\b(?:and|then|after|also)\b|,", w):
        return None
    if re.search(r"\b(?:was|were|had been|used to)\b", w):
        return None  # talking about the past ("the movie was too loud"), not asking for something
    if re.match(r"^(?:what|how|why|when|where|who|which|is|are|does|do i|should|explain|tell me)\b", w):
        return None  # a question about it, not a command
    if re.search(r"\b(?:write|type|email|text|message|note|story|essay|poem|search|google|look up|remind|"
                 r"youtube|song|music|play|video)\b", w):
        return None
    for k, v in sorted(_NUMW.items(), key=lambda kv: -len(kv[0])):
        w = re.sub(rf"\b{k}\b(?=\s+(?:minutes?|mins?|seconds?|secs?|hours?|percent|%))", str(v), w)
    w = re.sub(r"\bhalf an hour\b", "30 minutes", w)
    num = re.search(r"\b(\d{1,3})\s*(?:%|percent)?\b", w)
    # timer
    m = re.search(r"\b(\d{1,3})\s*(minutes?|mins?|seconds?|secs?|hours?)\b", w)
    if re.search(r"\btimer\b", w) and m and not re.search(r"\b(?:focus|study|pomodoro|cancel|stop)\b", w):
        unit = {"m": "minutes", "s": "seconds", "h": "hours"}[m.group(2)[0]]
        return f"set a timer for {m.group(1)} {unit}"
    # screenshot
    if re.search(r"\b(?:screen ?shot|screen ?grab|picture of (?:my|the) screen|capture (?:my|the) screen|"
                 r"snap (?:my|the) screen)\b", w):
        return "take a screenshot"
    # dark / light mode
    if re.search(r"\b(?:dark|light|night) ?mode\b", w) and "night shift" not in w:
        mode = "light" if re.search(r"\blight ?mode\b", w) else "dark"
        if re.search(r"\b(?:off|disable|stop|exit|leave|get out of|turn off)\b", w):
            mode = "light" if mode == "dark" else "dark"
        return f"turn on {mode} mode"
    if re.fullmatch(r"(?:make|turn|put|switch) (?:everything|my (?:mac|computer|laptop)|the (?:mac|computer)) "
                    r"(?:to |in |into )?(dark|light)(?: mode)?", w):
        return f"turn on {re.search(r'(dark|light)', w).group(1)} mode"
    # wi-fi
    if re.search(r"\b(?:wi-?fi|wireless|internet)\b", w):
        if re.search(r"\b(?:off|disconnect|disable|kill|stop)\b", w):
            return "turn off wifi"
        if re.search(r"\b(?:on|connect|enable|reconnect|back)\b", w):
            return "turn on wifi"
        return None
    # brightness (the screen)
    bright = re.search(r"\bbright(?:ness)?\b|\bscreen\b.*\b(?:dark|darker|dim|dimmer|bright|brighter|light|lighter)\b|"
                       r"\b(?:dim|brighten|darken)\b|^(?:make|turn) it (?:darker|dimmer|brighter|lighter)$|"
                       r"(?:can'?t|cannot|barely|hardly) see (?:anything on )?(?:my|the) screen", w)
    if bright and re.search(r"\bat night\b|\bnight ?shift\b|\bwarm", w):
        return None  # "too bright at night": Night Shift (warmer colours), the patterns handle it
    if bright and not re.search(r"\b(?:volume|sound|louder|quieter|mode)\b", w):
        if num and "brightness" in w:
            return f"set brightness to {min(100, int(num.group(1)))}"
        if re.search(r"\b(?:max|maximum|full|all the way up|as bright as)\b", w):
            return "max brightness"
        if re.search(r"\b(?:too|so|really|way) (?:bright|light)\b|" + _DOWNW + r"|\bdarken\b", w):
            return "turn brightness down"
        if re.search(r"\b(?:too|so|really|way) (?:dark|dim)\b|\bis (?:really |so |too |way )?(?:dark|dim)\b|"
                     r"(?:can'?t|cannot|barely|hardly) see|" + _UPW + r"|\bbrighten\b", w):
            return "turn brightness up"
        return None
    # volume
    if re.search(r"\b(?:volume|sound|louder|quieter|softer|mute|unmute|too loud|too quiet|can'?t hear)\b|"
                 r"^quiet (?:it|this|that) down$", w):
        if re.search(r"\bunmute\b|\bsound (?:back )?on\b", w):
            return "unmute"
        if re.search(r"\bmute\b|\bsound off\b", w):
            return "mute"
        if num and re.search(r"\b(?:volume|sound)\b", w):
            return f"set the volume to {min(100, int(num.group(1)))}"
        if re.search(r"\btoo loud\b|\bquiet\b|" + _DOWNW, w):
            return "turn the volume down"
        if re.search(r"\btoo quiet\b|can'?t hear|" + _UPW, w):
            return "turn the volume up"
        return None
    # "i need safari open", "get notes up", "bring up notes"
    m = re.fullmatch(r"(?:i (?:need|want)|get|have|put) ([a-z][\w .'-]{1,30}?) (?:open|opened|up|on screen)", w)
    if m:
        return f"open {m.group(1)}"
    return None


_FIGURE = re.compile(
    r"^\s*(?:(?:kill|save|buy)\s+time\b|open\s+to\s+(?:ideas|suggestions|anything|feedback)|my\s+\w+\s+(?:is|are)\s+(?:messy|slow|dirty|full|old|tired|sore)\s*[.!]*$|"
    r"(?:text|voice|email|phone)\s+(?:messages?|calls?)\s+(?:cost|are|is|do)\b|close\s+(?:to\b|friends?\b|enough\b|call\b|by\b|family\b|relationships?\b)|open[- ](?:minded|ended|hearted|house\b|enrollment|concept|source|mic\b)|"
    r"play(?:s)?\s+on\s+words|play\s+(?:a\s+(?:role|part)|by\s+ear|it\s+(?:safe|cool)|dates?\b|dough)|start\s+(?:fresh|over\s+(?:a|my|our)|ups?\b|date)|"
    r"note\s+the\s+(?:difference|irony)|(?:what|how|why|when|who)\s+(?:does|do|is|are|did|would)\b(?!.{0,60}\b(?:and|then)\s+(?:open|play|set|remind|write|make)\b).{0,60}\b(?:mode|mean|work|do)\s*\??\s*$|"
    r"\w+\s+(?:friends|minds|people)\s+(?:are|is|were)\b)", re.I)


def plan(text: str, st: DialogState | None = None, now: dt.datetime | None = None, _canon: bool = False) -> dict | None:
    """Everyday English -> {"plan": [...], "summary": "..."} or None (then it's a normal chat question)."""
    if not _canon:
        from . import inapp

        both = inapp.steps(text)  # "open the App Store and search YouTube": one job, inside that app
        if both:
            if st:
                st.nothing_running = st.no_plan = False
            return {"plan": both, "summary": summary_of(both)}
        c = canonical(text)
        if c:
            got = plan(c, st, now, _canon=True)
            if got:
                return got
    am = re.match(r"^\s*(?:please\s+)?(?:can\s+you\s+)?(?:(?:set|make|create|put)\s+(?:an?|my|the)\s+alarm\s+(?:for|at|to)|"
                  r"wake\s+me\s+(?:up\s+)?(?:at|by))\s+(?P<t>.+)$", text or "", re.I)
    if re.match(r"^\s*(?:please\s+)?(?:replay|restart|start\s+over)(?:\s+(?:this|the|that))?(?:\s+(?:song|track|one))?"
                r"(?:\s+(?:again|from\s+the\s+(?:start|beginning)))?\s*[.!]*$", text or "", re.I):
        text = "play this song again"  # (not "restart the Mac" or "open an app called replay")
    if am:  # an alarm is a reminder at that time ("6:30" means the morning)
        when = am.group("t").strip(" .!")
        tm = re.match(r"^(\d{1,2}(?::\d{2})?)(?!\s*(?:am|pm|a\.m|p\.m))(.*)$", when, re.I)
        if tm and int(tm.group(1).split(":")[0]) < 12 and "tonight" not in when.lower():
            when = f"{tm.group(1)} am{tm.group(2)}"
        text = f"remind me to get up at {when}"
    st = st or DialogState()
    st.nothing_running = False
    if _FIGURE.match(text or ""):
        return None  # "close friends are important", "open minded people": words that only look like a command
    if re.match(r"^\s*(?:i\s+(?:need|have|gotta|got|ought)\s+to|i\s+(?:should|must)|i'?ve\s+got\s+to|i\s+still\s+need\s+to)\b",
                text or "", re.I) and re.search(r"\b(?:tomorrow|tmrw|tonight|later|next\s+week|this\s+week(?:end)?|on\s+"
                                               r"(?:mon|tues|wednes|thurs|fri|satur|sun)day|by\s+\w+|soon|before)\b",
                                               text or "", re.I) and not re.search(r"\b(?:remember|remind)", text or "", re.I):
        return None  # "I need to email my teacher tomorrow": a to-do to offer a reminder for, not something to do now
    st.no_plan = False
    t = rewrite(text)
    if not t:
        return None
    # a routine keeps your own words (the clean-up below fixes typos and splits "and", which a routine mustn't)
    plain = re.sub(r"^(?:(?:hey|ok|okay|yo)[,\s]+)?(?:(?:clicky?|roxxe|roxy|roxie|roxi|rocksy)[,:!\s]+)?(?:(?:can|could|would) you\s+|please\s+)?", "",
                   text.strip().rstrip("?.! "), flags=re.I)
    r = _routine(plain)
    if r:
        return {"plan": [r], "summary": summary_of([r])}
    if _AGAIN.match(t) and st.last_plan:
        return {"plan": [dict(s) for s in st.last_plan], "summary": st.last_summary or "Do that again"}
    fix = _correction(plain, st, now)
    if fix:
        return fix
    low0 = plain.lower()
    if re.match(r"^(?:(?:help\s+me|let\s+me|i\s+(?:need|want)\s+to)\s+)?(?:focus|concentrate|lock\s+in)\s+on\s+", low0):
        goal, mins = _focus_goal(low0), _minutes(low0)
        if goal:  # "focus on my essay for 45 minutes": a focus session with a goal
            step = {"skill": "focus", "minutes": mins or 25, "goal": goal}
            return {"plan": [step], "summary": summary_of([step])}
    whole = _whole_request(plain.lower())
    if whole:
        return {"plan": whole, "summary": summary_of(whole)}
    t = resolve(t, st)
    t = _app_list(t)
    clauses = split(t)
    ctx: dict = {}
    steps: list[dict] = []
    for c in clauses:
        got = _clause(c, ctx, st, now)
        if got is None:
            return None  # one part isn't understood: let the AI planner or the chat handle it
        steps += got
    # tidy: drop "open Notes" right before a new note (the note step opens Notes itself)
    out: list[dict] = []
    for s in steps:
        if s["skill"] == "open_app":
            s["app"] = nice_app(s["app"])
            if re.fullmatch(r"(?:clicky|click|roxxe|roxy|roxie|roxi|rocksy)(?:\s+app)?", s["app"], re.I):
                continue  # Roxxe is already here: "open Roxxe and play Drake" just plays Drake
        if out and out[-1] == s:
            continue
        out.append(s)
    for s in out:
        if s["skill"] == "new_note" and not ({"text", "compose"} & set(s)):
            s["text"] = ""
    if not out or len(out) > 8:
        return None
    result = {"plan": out, "summary": summary_of(out)}
    if len(out) == 1 and out[0]["skill"] == "open_app":
        result["open_only"] = True
    return result


def _whole_request(low: str) -> list[dict] | None:
    """Requests that must be read as a whole sentence (before 'close X' takes the rest as an app's name)."""
    low = re.sub(r"^(?:please\s+|can you\s+|could you\s+)", "", low.strip())
    # listen & take notes: "listen and take notes", "take notes on this lecture", "turn on the mic and take notes"
    if re.match(r"^(?:stop|end|finish|done)\s+(?:taking\s+notes|listening|the\s+notes|note\s*taking|recording\s+notes)\b|"
                r"^(?:i'?m|we'?re)\s+done\s+(?:taking\s+notes|with\s+(?:the\s+)?notes)\b", low):
        return [{"skill": "listen", "op": "stop"}]
    m = re.match(r"^(?:(?:turn\s+on|activate|start|open)\s+(?:the\s+)?(?:mic(?:rophone)?)\s+and\s+)?(?:start\s+)?"
                 r"(?:listen(?:ing)?\s+and\s+(?:take|taking|write|make)\s+notes|tak(?:e|ing)\s+notes|"
                 r"record\s+(?:this|the)\s+(?:lecture|class|meeting|talk|lesson|conversation|presentation)|"
                 r"(?:make|write)\s+notes\s+(?:of|from|on)\s+what\s+(?:you\s+hear|i\s+say|they\s+say))"
                 r"(?:\s+(?:on|of|for|about|during|in)\s+(?:this\s+|the\s+|my\s+)?(?P<topic>[\w ]{2,40}))?$", low)
    if m and not re.search(r"\b(?:note|notes)\s+(?:app|that)\b", low):
        return [{"skill": "listen", "op": "start", **({"topic": m.group("topic").strip()} if m.group("topic") else {})}]
    if re.match(r"^(?:quit|close|shut(?:\s+down)?)\s+(?:all\s+)?(?:the\s+|my\s+)?(?:apps?|programs?|stuff|windows?)\s+"
                r"(?:that\s+)?(?:i'?m\s+not|i\s+am\s+not|i\s+haven'?t|i\s+have\s+not|i\s+don'?t|nobody'?s|not\s+being)"
                r"(?:\s+been)?\s+(?:using|used|use)\b", low):
        return [{"skill": "quit_apps"}]
    m = re.match(r"^(?:move|put|send|throw|drag)\s+(?P<what>.*?)\s*(?:over\s+)?(?:on|onto|to|over\s+to)\s+(?:the\s+|my\s+)?"
                 r"(?:other|second|next|left|right|external|big)\s+(?:screen|monitor|display)$", low)
    if m:
        what = re.sub(r"^(?:this|the|that|it|my)\s*|\s*(?:window|app)$", "", m.group("what").strip()).strip()
        if not what or what in ("window", "app", "it", "this", "that"):
            return [{"skill": "move_window"}]
        return [{"skill": "open_app", "app": nice_app(what)}, {"skill": "move_window"}]
    return None


def _app_list(t: str) -> str:
    """'open slack, mail and calendar' -> 'open slack and open mail and open calendar' (one step per app)."""
    m = re.match(r"^(open|launch|start up|fire up|pull up|bring up|close|quit|kill)\s+(.+)$", t, re.I)
    if not m:
        return t
    names = [re.sub(r"^(?:then|also|plus|after\s+that)\s+", "", n.strip(), flags=re.I)
             for n in re.split(r"\s*(?:,\s*(?:and\s+)?|\s+and\s+|\s*&\s*)", m.group(2)) if n.strip()]
    if len(names) < 2 or len(names) > 6:
        return t
    action = rf"^(?:{VERBS}|play|turn|set|text|send|remind|make|write|search|go)\b"
    cut = next((i for i, n in enumerate(names) if re.match(action, n, re.I)), len(names))
    apps, rest = names[:cut], names[cut:]  # "open slack and mail and play my focus playlist"
    if len(apps) < 2 or any(len(n.split()) > 3 for n in apps):
        return t  # "open notes and write ...": already separate actions
    return " and ".join([f"{m.group(1)} {n}" for n in apps] + rest)


# "no, I meant Safari" / "wait, not that one, Spotify" / "actually make it 20 minutes": fix the last thing done
_CORRECTION = re.compile(r"^(?:(?:no+|nope|nah|wait|actually|sorry|oops|whoops|not\s+that(?:\s+one)?|wrong\s+one)"
                         r"[,.!\s]+)+(?:no[,\s]+)?(?:i\s+(?:meant|mean|said|wanted)\s+|make\s+it\s+|not\s+that(?:\s+one)?[,\s]+|"
                         r"it'?s\s+|use\s+|try\s+)?(?P<x>.*)$", re.I)
_MAIN_FIELD = {"open_app": "app", "quit_app": "app", "play_music": "query", "send_message": "to", "email_draft": "to",
               "open_settings": "pane", "open_url": "url", "open_file": "query", "focus": "minutes", "reminder": "text"}
_CANT_UNDO = {"send_message", "email_draft", "empty_trash", "screenshot", "routine", "reminder", "new_note",
              "append_note", "type_text", "lock_screen", "sleep", "undo"}


def _correction(text: str, st: DialogState, now=None) -> dict | None:
    """A correction of the last thing Roxxe did: undo it (when that's possible) and do what was meant."""
    if not st.last_plan:
        return None
    m = _CORRECTION.match((text or "").strip().rstrip(".!"))
    if not m or not re.match(r"^\W*(?:no|nope|nah|wait|actually|sorry|oops|whoops|not\s+that|wrong\s+one)\b", text, re.I):
        return None
    x = m.group("x").strip(" ,.")
    if not x or re.fullmatch(r"(?:the\s+)?other(?:\s+one)?|that's\s+wrong|wrong", x, re.I):
        return None  # "no, the other one": which one isn't clear; the chat asks
    if re.fullmatch(r"(?:thanks?|thank\s+you|thx|ty|worries|problem|biggie|need|way|it'?s\s+fine|that'?s\s+(?:fine|it|ok|okay|all)|"
                    r"ok(?:ay)?|fine|good|great|cool|never\s*mind|nevermind|nothing|cancel|stop|forget\s+it|all\s+good|"
                    r"i'?m\s+good|leave\s+it|it'?s\s+ok(?:ay)?|that'?s\s+right|perfect|yes|yeah|yep)\b.*", x, re.I) \
            or len(x.split()) > 8:
        return None  # "no thanks", "wait, never mind": not a correction
    last = [dict(s) for s in st.last_plan]
    main = last[-1]
    # the correction is a whole new request ("no, play kendrick"): do that instead
    own = plan(x, DialogState(last_app=st.last_app), now) if re.match(rf"^(?:{VERBS}|play|text|send|open|set|turn|start)\b",
                                                                       x, re.I) else None
    if own:
        steps = own["plan"]
    else:
        field = _MAIN_FIELD.get(main["skill"])
        if not field:
            return None
        if field == "minutes":
            bare = re.fullmatch(r"(\d{1,3})(?:\s*(?:min|mins|minutes))?", x, re.I)  # "make it 45" after a timer
            mins = int(bare.group(1)) if bare else _minutes(x)
            if not mins:
                return None
            main["minutes"] = mins
        elif field == "app":
            main["app"] = nice_app(x)
        else:
            main[field] = x
        steps = [main]
    undo = [] if main["skill"] in _CANT_UNDO or last[-1]["skill"] in _CANT_UNDO else [{"skill": "undo"}]
    out = undo + steps
    return {"plan": out, "summary": ("Undo that, then " if undo else "") + summary_of(steps)}


def remember(st: DialogState, plan_steps: list[dict], summary: str) -> None:
    """After a task runs: remember what it was about, for "it", "that" and "again" next time."""
    st.last_plan, st.last_summary = [dict(s) for s in plan_steps], summary
    for s in plan_steps:
        if s["skill"] == "open_app":
            st.last_app = s["app"]
        elif s["skill"] == "new_note":
            st.last_app = "Notes"
        elif s["skill"] == "play_music":
            st.last_song, st.last_app = s["query"], "Music"
        elif s["skill"] == "open_settings":
            st.last_app = "System Settings"
        if s.get("text"):
            st.last_text = s["text"]


# ---- the AI planner, for requests the rules above don't cover -------------------------------------------------------
PLAN_SCHEMA = {
    "type": "object",
    "properties": {"steps": {"type": "array", "items": {"type": "object", "properties": {
        "skill": {"type": "string", "enum": sorted(ALLOWED) + ["none"]},
        "app": {"type": "string"}, "text": {"type": "string"}, "compose": {"type": "string"},
        "query": {"type": "string"}, "pane": {"type": "string"}, "url": {"type": "string"}, "title": {"type": "string"},
        "to": {"type": "string"}, "subject": {"type": "string"}, "on": {"type": "boolean"}, "keys": {"type": "string"},
        "minutes": {"type": "integer"},
        "action": {"type": "string"}}, "required": ["skill"]}}},
    "required": ["steps"]}

PLANNER_PROMPT = """You turn a request for a Mac into steps. Skills:
open_app(app) quit_app(app) open_settings(pane) play_music(query) music_control(action: play|pause|next|previous)
new_note(title, text OR compose) type_text(text OR compose) open_url(url) open_file(query)
append_note(title, text) send_message(to, text) email_draft(to, subject, text OR compose) reminder(text)
volume(action: up|down|mute|unmute) dark_mode(on: true|false) wifi(on: true|false) screenshot()
brightness(action: up|down|max|min) night_shift(on: true|false) sleep()
keys(keys e.g. "cmd+t") lock_screen() empty_trash() fill_form()
Use "compose" when the AI must write it (e.g. "a paragraph on why recycling matters"), "text" for exact words.
Values are ONLY the thing itself: never include command words like titled, called, named, saying, that says, about.
If the request is a question or chat, not something to do on the Mac, return {"steps":[{"skill":"none"}]}.
Examples:
"fire up safari and search for pizza near me" -> {"steps":[{"skill":"open_app","app":"Safari"},{"skill":"open_url","url":"https://www.google.com/search?q=pizza+near+me"}]}
"jot down eggs milk bread in a note" -> {"steps":[{"skill":"new_note","text":"eggs, milk, bread"}]}
"get notes going and do a short poem about the ocean" -> {"steps":[{"skill":"new_note","compose":"a short poem about the ocean"}]}
"start a note called groceries with apples and bread" -> {"steps":[{"skill":"new_note","title":"groceries","text":"apples and bread"}]}
"shut spotify" -> {"steps":[{"skill":"quit_app","app":"Spotify"}]}
"what is the capital of france" -> {"steps":[{"skill":"none"}]}
If they're stopping or changing something that's running (see "Right now"), act on THAT (e.g. "kill it" while a focus
timer runs -> {"steps":[{"skill":"focus","action":"stop"}]}). focus(minutes) starts focus time; focus(action: stop)
ends it; focus(action: extend, minutes) adds time.
Right now: {live}
Context: the last app used was "{last_app}". Recent conversation is included. Answer with JSON only."""


_MAC_THING = re.compile(r"\b(?:volume|sound|loud|quiet|trash|screenshot|wi-?fi|brightness|dark mode|song|music|playlist|reminder|alarm|timer|desktop|downloads|safari|"
                        r"chrome|slack|spotify|excel|word|notes|calendar|finder|zoom)\b", re.I)
_TALKING = re.compile(r"\b(?:was|were|is|are|had|did|didn't|don't|never|not|yesterday|my friend|because|about|idea|ideas|meaning|theory|good|best|better|love|hate|like|likes|write|draft|caption|post)\b", re.I)


def looks_like_command(text: str) -> bool:
    """Worth asking the AI planner? (Only for things that sound like doing, not asking.)"""
    t = rewrite(text).lower()
    if not t or t.endswith("?") or re.match(r"^(?:what|why|how|who|when|which|is|are|do|does|did|tell me|explain|"
                                            r"should|would|could i|can i)\b", t):
        return False
    if re.match(r"^(?:(?:can|could|would|will) (?:you|u) |please )?(?:help me|teach me|show me how|explain|describe|"
                r"give me (?:ideas|advice|tips)|i need (?:help|advice|ideas))\b", t) or \
            re.match(r"^(?:(?:hey|ok|okay)[,\s]+)?(?:(?:clicky?|roxxe|roxy|roxie|roxi|rocksy)[,\s]+)?(?:(?:can|could|would|will) (?:you|u) |please )?help me\s+"
                     r"(?:with|on|understand|learn|figure out|think|study|write|plan|decide)\b", (text or "").strip().lower()):
        return False  # asking for help or an explanation: answered in the chat
    if re.match(r"^(?:(?:can|could|would|will)\s+(?:you|u)\s+|please\s+|(?:hey|ok|okay)\s+)*(?:recommend|suggest|"
                r"think\s+of|come\s+up\s+with|brainstorm|name|list|tell\s+me|give\s+me\s+(?:a|an|some|\d+|one|two|three|"
                r"five|ten|your)\s+(?:(?:quick|good|easy|fun|simple|new|few|short|healthy|cheap|cool)\s+)*"
                r"(?:\d+-step\s+)?(?:ideas?|plans?|lists?|tips?|recipes?|names?|facts?|jokes?|examples?|summary|"
                r"quotes?|words?|reasons?|suggestions?|recommendations?|options?|advice|dinner|lunch|breakfast|"
                r"snack|gift|book|movie|show|song|places?|things?|questions?|riddle|story|poem|"
                r"(?:\w+\s+)?(?:idea|ideas|plan|list)))\b", t):
        return False  # asking for words (ideas, a plan, a list...), not for something to be done on the Mac
    from .intents import point_target

    if re.search(r"\bwhere\b|\bpoint\b", t) or point_target(text):
        return False  # "show me where X is": Roxxe points; no planning needed
    if re.match(r"^(?:open|show|find|go to)\s", t) and not re.search(r"\b(?:and|then)\b|,", t):
        return False  # a single "open X" that isn't an app: Roxxe looks for it on screen instead
    if len(t.split()) <= 9 and _MAC_THING.search(t) and not _TALKING.search(t):
        return True
    asked = bool(re.search(r"\b(?:can|could|would|will)\s+you\b|\bplease\b|\bi\s+(?:want|need|'d like)\b|\blet'?s\b",
                           text, re.I))
    doing = rf"^(?:{VERBS}|get|fire up|pull up|load|shut|bring|do|cancel|end|kill|set|change|turn|remove|delete|" \
            r"extend|finish|schedule|call|lower|raise|increase|decrease|enable|disable|switch|toggle|clear|close|hide|" \
            r"make|put|give|keep|restart|resume|continue|undo|redo|go)\b"
    return bool(re.match(doing, t)) or (asked and not re.match(r"^(?:tell|explain|describe|say)\b", t))


# What the request has to SAY for the AI planner's step to be believed. A small model sometimes invents actions
# ("recommend a good book" -> open Books and play music; "a plan to clean my desk" -> empty the trash).
_EVIDENCE = {
    "empty_trash": r"(?:empt|clear|clean|dump|delet|take\s+out|get\s+rid|full).*(?:trash|\bbin\b|recycl)|(?:trash|\bbin\b|recycl).*(?:empt|clear|clean|dump|delet|full)",
    "screenshot": r"screen\s*shot|screen\s*grab|capture|snap|pic(?:ture)?\s+of\s+(?:my|the|this)\s+screen|print\s*screen",
    "lock_screen": r"\block",
    "sleep": r"(?:mac|computer|laptop|macbook|screen|display|it).*(?:sleep|hibernat|nap\b)|(?:go\s+to\s+)?(?:sleep|hibernat).*(?:mac|computer|laptop|macbook)|^\W*(?:please\s+)?(?:go\s+to\s+)?sleep\W*$",
    "wifi": r"wi-?fi|internet|network|online|offline",
    "dark_mode": r"dark|light\s+mode|night\s+mode|theme",
    "brightness": r"bright|dim|screen|blind|eyes|dark",
    "night_shift": r"night|blue\s+light|warm|eyes|bright",
    "volume": r"volume|loud|quiet|sound|mute|louder|softer|hear|turn\s+(?:it\s+)?(?:up|down)|crank|noise",
    "play_music": r"play|music|song|listen|put\s+on|throw\s+on|blast|queue|album|playlist|track|tunes|jam|bump|"
                  r"spotify|radio|podcast",
    "music_control": r"pause|skip|next|previous|resume|stop|back\s+a\s+song|shuffle|repeat|unpause|music|song",
    "new_note": r"note|jot|write\s+(?:it\s+|that\s+)?down|list",
    "append_note": r"note|list|add",
    "type_text": r"\btype|write|in\s+(?:word|pages|textedit|notes|docs)",
    "send_message": r"text|message|tell|let\b.*\bknow|\bask\b|ping|hit\s+up|imessage|reply|shoot|drop|send",
    "email_draft": r"e-?mail|\bmail\b",
    "reminder": r"remind|reminder|timer|alarm|remember|forget",
    "focus": r"focus|distract|study|concentrat|timer|pomodoro|work\s+for|block|lock\s+in",
    "keys": r"shortcut|press|keys?|copy|paste|select\s+all|undo|redo|save|zoom|tab",
    "fill_form": r"form|fill",
    "undo": r"undo|put\s+it\s+back|revert|change\s+it\s+back",
    "organize_files": r"tidy|clean|sort|organi[sz]|declutter|folder|move|put",
    "quit_apps": r"quit|close|shut|not\s+using|unused",
    "move_window": r"screen|monitor|display",
    "listen": r"listen|notes|record|mic",
    "move_duplicates": r"duplicat|identical|copies",
    "routine": r"every|each|daily|routine|weekday|weekend|morning|night",
    "open_file": r"file|folder|document|\bdoc|pdf|download|desktop|open|find|photo|picture|spreadsheet",
    "open_url": r"\.|site|website|page|youtube|gmail|google|netflix|amazon|reddit|facebook|instagram|twitter|tiktok|"
                r"wikipedia|maps|docs|drive|sheets|search|look\s+up|go\s+to|open",
}


def _grounded(step: dict, request: str) -> bool:
    """Does the request actually ask for this step?"""
    r = request.lower()
    k = step.get("skill")
    if k in ("open_app", "quit_app"):
        app = str(step.get("app") or "").lower()
        words = [w for w in re.findall(r"[a-z0-9]+", app) if w not in ("microsoft", "google", "app", "the") and len(w) >= 3]
        alias = {"safari": r"browser|internet|web", "mail": r"e-?mail|inbox", "messages": r"texts?|imessage|messages",
                 "music": r"music|songs?|itunes", "calendar": r"calendar|schedule", "system settings": r"settings|preferences",
                 "facetime": r"face\s*time|video\s+call", "finder": r"finder|files|folders", "app store": r"app\s*store",
                 "notes": r"notes?", "photos": r"photos?|pictures"}.get(app)
        return any(re.search(rf"\b{re.escape(w)}", r) for w in words) or bool(alias and re.search(alias, r))
    ev = _EVIDENCE.get(k)
    return True if ev is None else bool(re.search(ev, r))


def validate_llm_plan(data: dict, request: str = "") -> list[dict] | None:
    raw = (data or {}).get("steps") or []
    settings = {"volume", "dark_mode", "wifi", "brightness", "night_shift", "lock_screen", "keys"}
    if request and len(request.split()) <= 6 and sum(1 for s in raw if s.get("skill") in settings) >= 3:
        return None  # "put my mac to sleep" -> volume, dark mode, wifi...: it didn't understand; ask in the chat
    steps = []
    for s in (data or {}).get("steps") or []:
        k = s.get("skill")
        if k == "none":
            return None
        if k not in ALLOWED:
            continue
        need = {"open_app": "app", "quit_app": "app", "open_settings": "pane", "play_music": "query",
                "music_control": "action", "open_url": "url", "open_file": "query", "append_note": "title",
                "send_message": "to", "volume": "action", "reminder": "text", "keys": "keys"}.get(k)
        if k == "focus" and not (s.get("action") in ("stop", "extend") or s.get("minutes")):
            continue
        if need and not str(s.get(need) or "").strip():
            continue
        if k == "open_url" and not str(s["url"]).startswith(("http://", "https://")):
            continue
        if k == "open_settings":
            pane = settings_pane(s["pane"])
            if not pane:
                continue
            s["pane"] = pane
        clean = {"skill": k, **{f: str(s[f])[:2000] for f in ("app", "text", "compose", "query", "pane", "url", "action",
                                                              "title", "to", "subject", "keys") if s.get(f)}}
        if k == "play_music":  # "Blinding Lights by The Weeknd": know the song AND the artist
            from . import music

            clean.update({f: v for f, v in music.parse(clean["query"]).items() if f != "query"})
        if k in ("dark_mode", "wifi"):
            clean["on"] = bool(s.get("on"))
        if k == "focus":
            if s.get("action") in ("stop", "extend"):
                clean["action"] = s["action"]
            if s.get("minutes"):
                clean["minutes"] = max(1, min(240, int(s["minutes"])))
        if k == "send_message" and not ({"text", "compose"} & set(clean)):
            continue  # never send an empty message
        for f in ("title", "text"):  # a small model sometimes copies the cue word into the value
            if clean.get(f):
                clean[f] = re.sub(rf"^(?:{_TITLE_CUE}|{_BODY_CUE})\s+", "", clean[f], flags=re.I).strip()
        if k in ("new_note", "type_text") and not ({"text", "compose"} & set(clean)):
            clean["text"] = ""
        steps.append(clean)
    if request and any(not _grounded(st, request + " " + rewrite(request)) for st in steps):
        return None  # it added something nobody asked for: don't do any of it; the chat answers instead
    return steps[:8] or None
