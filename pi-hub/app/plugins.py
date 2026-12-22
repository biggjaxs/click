"""Plugins: small add-ons that teach Roxxe new tricks.

Roxxe comes with a few (coin flip, dice, decision maker, motivation, study break, explain like I'm 5, word counter,
random number). Anyone can add their own: a small text file in Documents/Roxxe/Plugins, like

    {"name": "School Portal", "triggers": ["open my school portal", "school portal"],
     "action": {"type": "open", "url": "https://myschool.edu"}}

Action types for your own plugins (no code, so a plugin can't do anything Roxxe couldn't do anyway):
- "reply": say this text ({date}, {time} and {input} are filled in)
- "pick": say one of "options" at random
- "ask": ask Roxxe's AI the "prompt" ({input} is what you said after the trigger)
- "run": do these Roxxe commands, like "open Mail then open Calendar" (asks first, like any command)
- "open": open the "url" in your browser

"turn off the coin flip plugin" / "turn on ..." / "what plugins do I have" / "open my plugins folder".
"""
from __future__ import annotations

import datetime as dt
import json
import asyncio
import threading
import time
import logging
import random
import re
from pathlib import Path

log = logging.getLogger("click.plugins")

FOLDER = Path.home() / "Documents" / "Roxxe" / "Plugins"
TYPES = {"reply", "pick", "ask", "run", "open"}

_MOTIVATION = [
    "Small steps still move you forward. Do the next tiny thing.",
    "You don't have to feel ready. Start, and the ready shows up.",
    "Ten focused minutes beats an hour of worrying about it.",
    "Future you is going to be really glad you did this.",
    "Done is better than perfect. Get a first version out.",
    "You've handled hard days before. This is one more.",
    "Progress, not perfection. One thing at a time.",
    "Hard now, easier later. Easy now, harder later. Pick hard now.",
]
_BREAK_TIPS = ["stand up and stretch", "drink some water", "look at something far away for 20 seconds",
               "take five slow breaths", "walk around for a minute", "roll your shoulders back a few times"]

BUILT_IN = [
    {"name": "Coin Flip", "icon": "🪙", "about": "Flips a coin.",
     "triggers": ["flip a coin", "coin flip", "heads or tails", "toss a coin"],
     "action": {"type": "pick", "options": ["🪙 Heads!", "🪙 Tails!"]}},
    {"name": "Dice Roller", "icon": "🎲", "about": "Rolls dice: “roll a die”, “roll 2 dice”, “roll a d20”.",
     "triggers": ["roll a die", "roll a dice", "roll the dice", "roll dice", "roll a d\\d+", "roll an? d\\d+", "roll \\d+ dice", "roll \\d+d\\d+"],
     "action": {"type": "dice"}},
    {"name": "Decision Maker", "icon": "🤔", "about": "Picks for you: “pick for me: pizza or tacos”.",
     "triggers": ["pick for me", "choose for me", "decide for me", "help me decide", "pick one", "choose between",
                  "which should i pick", "should i pick"],
     "action": {"type": "choose"}},
    {"name": "Motivation", "icon": "💪", "about": "A quick boost when you need one.",
     "triggers": ["motivate me", "i need motivation", "give me motivation", "pep talk", "i need a pep talk",
                  "encourage me"],
     "action": {"type": "pick", "options": ["💪 " + m for m in _MOTIVATION]}},
    {"name": "Study Break", "icon": "☕", "about": "Starts a 5-minute break timer with a break idea.",
     "triggers": ["study break", "i need a break", "take a break", "break time"],
     "action": {"type": "break"}},
    {"name": "Explain Like I'm 5", "icon": "🧸", "about": "Explains anything super simply: “eli5 black holes”.",
     "triggers": ["explain like i'?m 5", "explain like i'?m five", "eli5", "explain it like i'?m 5"],
     "action": {"type": "ask", "prompt": "Explain {input} to a 5-year-old in 3 short, friendly sentences."}},
    {"name": "Word Counter", "icon": "🔢", "about": "Counts words: “count the words in: ...”.",
     "triggers": ["count the words in", "count words in", "word count of", "how many words in", "how many words are in"],
     "action": {"type": "count"}},
    {"name": "Random Number", "icon": "🔀", "about": "“pick a number between 1 and 100”.",
     "triggers": ["pick a number", "random number", "give me a number", "choose a number"],
     "action": {"type": "number"}},
]

README = """Roxxe plugins
=============
Put a .json file here to teach Roxxe a new trick. Example (save as school-portal.json):

{"name": "School Portal",
 "triggers": ["open my school portal", "school portal"],
 "action": {"type": "open", "url": "https://myschool.edu"}}

Action types:
  reply  - {"type": "reply", "text": "Today is {date}."}
  pick   - {"type": "pick", "options": ["Yes", "No", "Maybe"]}
  ask    - {"type": "ask", "prompt": "Give me 3 dinner ideas with {input}"}
  run    - {"type": "run", "commands": "open Mail then open Calendar"}
  open   - {"type": "open", "url": "https://example.com"}

Then say "what plugins do I have" to check it loaded. Plugins can't run code: they only do things Roxxe can already do.
"""


def _check(p: dict, source: str) -> dict | None:
    """A plugin file, checked: a name, at least one trigger, and a known action."""
    if not isinstance(p, dict):
        return None
    name = str(p.get("name") or "").strip()[:40]
    trig = [str(t).strip().lower() for t in (p.get("triggers") or []) if str(t).strip()][:12]
    act = p.get("action") if isinstance(p.get("action"), dict) else {}
    kind = act.get("type")
    if not name or not trig or (kind not in TYPES and source != "built-in"):
        return None
    if kind == "open" and not str(act.get("url", "")).startswith(("http://", "https://")):
        return None
    if kind == "pick" and not [o for o in act.get("options") or [] if str(o).strip()]:
        return None
    if source == "file":  # your own triggers are matched as plain words
        trig = [re.escape(t) for t in trig]
    return {"name": name, "icon": str(p.get("icon") or "🧩")[:4], "about": str(p.get("about") or "")[:120],
            "triggers": trig, "action": act, "source": source}


def ensure_folder() -> Path:
    try:
        FOLDER.mkdir(parents=True, exist_ok=True)
        readme = FOLDER / "README.txt"
        if not readme.exists():
            readme.write_text(README, encoding="utf-8")
            (FOLDER / "example-today.json").write_text(json.dumps(  # one to copy (only made the first time)
                {"name": "What Day Is It", "icon": "📅", "about": "An example plugin: “what day is it today”.",
                 "triggers": ["what day is it today", "today's date please"],
                 "action": {"type": "reply", "text": "📅 Today is {date}, and it's {time}."}}, indent=2), encoding="utf-8")
    except OSError as exc:
        log.info("couldn't make the plugins folder: %s", exc)
    return FOLDER


def load(folder: Path | None = None) -> list[dict]:
    """The built-in plugins, then yours from the Plugins folder."""
    out = [p for p in (_check(dict(b), "built-in") for b in BUILT_IN) if p]
    folder = folder or FOLDER
    try:
        files = sorted(folder.glob("*.json"))[:50]
    except OSError:
        files = []
    for f in files:
        try:
            p = _check(json.loads(f.read_text(encoding="utf-8")), "file")
        except Exception as exc:  # noqa: BLE001 - a broken file is skipped, never breaks Roxxe
            log.info("plugin %s skipped: %s", f.name, exc)
            continue
        if p:
            p["file"] = f.name
            out.append(p)
    return out


_known: list[dict] | None = None   # the plugins as last read
_reader: threading.Thread | None = None


async def current(wait: float = 0.4) -> list[dict]:
    """The plugins, never making a message wait. After an update macOS holds every look into Documents until the person
    answers its "Roxxe would like to access..." box (Dec 21: every question hung until then), so the folder is read on
    its own thread, one read at a time; until it answers, the last known list (or the built-in ones) is used."""
    global _reader

    def read():
        global _known
        _known = load()
    if _reader is None or not _reader.is_alive():
        _reader = threading.Thread(target=read, name="plugins", daemon=True)
        _reader.start()
    end = time.monotonic() + wait
    while _reader.is_alive() and time.monotonic() < end:
        await asyncio.sleep(0.005)
    return _known if _known is not None else [p for p in (_check(dict(b), "built-in") for b in BUILT_IN) if p]


def match(text: str, plugins: list[dict], off: set[str]) -> tuple[dict, str] | None:
    """(plugin, what was said after the trigger) when the message starts with one of a plugin's triggers."""
    t = re.sub(r"^\s*(?:hey\s+)?(?:roxxe[,\s]+)?(?:please\s+|can\s+you\s+|could\s+you\s+)?", "", (text or "").strip(),
               flags=re.I).rstrip("?!. ")
    for p in plugins:
        if p["name"].lower() in off:
            continue
        for trig in p["triggers"]:
            m = re.match(rf"(?:{trig})\b[\s:,-]*(?P<rest>.*)$", t, re.I | re.S)
            if m:
                return p, m.group("rest").strip()
    return None


def roll(spec: str) -> str:
    """'2 dice' -> two six-sided dice; 'd20' -> one 20-sided; '3d8' -> three 8-sided."""
    s = spec.lower()
    n, sides = 1, 6
    m = re.search(r"(\d+)\s*d\s*(\d+)", s) or None
    if m:
        n, sides = int(m.group(1)), int(m.group(2))
    else:
        m = re.search(r"\bd\s*(\d+)", s)
        if m:
            sides = int(m.group(1))
        m = re.search(r"(\d+)\s+(?:dice|die)", s)
        if m:
            n = int(m.group(1))
        elif re.search(r"\b(?:two|pair)\b", s):
            n = 2
    n, sides = max(1, min(n, 20)), max(2, min(sides, 1000))
    rolls = [random.randint(1, sides) for _ in range(n)]
    die = "die" if n == 1 else "dice"
    if n == 1:
        return f"🎲 You rolled a **{rolls[0]}** (on a {sides}-sided {die})."
    return f"🎲 You rolled {', '.join(str(r) for r in rolls)}: **{sum(rolls)}** in total ({n} {sides}-sided {die})."


def choose(rest: str) -> str:
    opts = [o.strip(" ?.!\"'") for o in re.split(r"\s*(?:,|\bor\b|/|\bvs\.?\b)\s*", re.sub(r"^(?:between|from)\s+", "", rest,
                                                                                          flags=re.I))
            if o.strip(" ?.!\"'")]
    opts = [re.sub(r"^(?:and\s+)", "", o, flags=re.I) for o in opts]
    if len(opts) < 2:
        return "Give me the options and I'll pick, like “pick for me: pizza, tacos or sushi”."
    return f"🤔 I pick **{random.choice(opts)}**!"


def number(rest: str) -> str:
    nums = [int(x) for x in re.findall(r"-?\d+", rest)][:2]
    lo, hi = (min(nums), max(nums)) if len(nums) == 2 else (1, nums[0]) if nums else (1, 100)
    if hi - lo > 10**9:
        hi = lo + 10**9
    return f"🔀 **{random.randint(lo, hi)}** (between {lo} and {hi})."


def count(rest: str) -> str:
    words = re.findall(r"\S+", rest)
    if not words:
        return "Paste the text after “count the words in:” and I'll count them."
    return f"🔢 **{len(words)}** words, {len(rest)} characters."


def fill(text: str, rest: str) -> str:
    now = dt.datetime.now()
    return (str(text).replace("{date}", now.strftime("%A, %B %-d")).replace("{time}", now.strftime("%-I:%M %p"))
            .replace("{input}", rest))


def describe(plugins: list[dict], off: set[str]) -> str:
    lines = ["**Your plugins**", ""]
    for p in plugins:
        state = " _(off)_" if p["name"].lower() in off else ""
        example = re.sub(r"\\[dsw+*?]|[\\^$()|\[\]]", "", p["triggers"][0]).replace("'?", "'")
        mine = " · yours" if p["source"] == "file" else ""
        lines.append(f"- {p['icon']} **{p['name']}**{state}: {p['about'] or 'say “' + example + '”'}{mine}")
    lines += ["", "Say “turn off the coin flip plugin” to switch one off, or “open my plugins folder” to add your own."]
    return "\n".join(lines)
