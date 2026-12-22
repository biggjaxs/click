"""Dictation: you talk, Roxxe types clean text into whatever app you're in (the Mac app records and types; this
module tidies the words). All on this Mac.

Two passes:
1. Rules, instantly: filler words ("um", "uh"), stutters ("the the"), spoken punctuation ("comma", "new line",
   "question mark"), "scratch that", capital letters and a full stop at the end.
2. The AI, when there's time: spelling and grammar, false starts and self-corrections ("4 pm, no wait, 5 pm"), lists
   when you list things, paragraphs when the topic changes. It must keep your words and meaning; if its answer looks
   like it added or dropped things (or answered you instead), the rules' version is used.
"""
from __future__ import annotations

import asyncio
import logging
import re

log = logging.getLogger("click.dictation")
_I = re.IGNORECASE

FILLERS = re.compile(r"(?:,\s*)?(?<![\w'])(?:u+m+|u+h+m*|e+r+m+|a+h+|hmm+|mm+)(?![\w'])[,.]?", _I)
# only little joining words are stutters ("the the", "I I"). Repeats people mean are kept: "very, very good", "that
# that", "had had", "no, no", "bye bye", and every digit of a phone number.
STUTTER = re.compile(r"\b(the|an?|i|to|and|of|in|is|it|we|you|he|she|they|so|but|for|on|at|my|our|your|if|this|with|was|"
                     r"are|can|or|it's|i'm|we're)(?:[\s,]+\1\b)+(?!')", _I)
_DET = {"a", "an", "the", "this", "that", "another", "each", "every", "any", "no", "one", "his", "her", "my", "our",
        "your", "their", "its"}
# "period", "colon" and "new line" are also ordinary words: these before or after them mean it isn't punctuation
_NOT_PERIOD_BEFORE = _DET | {"trial", "grace", "pay", "time", "notice", "waiting", "billing", "rest", "long", "short",
                             "same", "warranty", "cooling", "probation", "probationary", "free", "busy", "slow", "holiday",
                             "per", "which", "what", "reporting", "payment", "return", "refund", "contract", "lease",
                             "training", "hour", "day", "week", "month", "year", "first", "second", "third", "last",
                             "next", "off", "extended", "limited", "class", "school", "lunch", "off-peak"}
_AFTER_NOUN = re.compile(r"\s+(?:of|is|was|will|for|ends?|ended|starts?|started|between|during|has|had|that|where|when)\b",
                         _I)
_NOT_LINE_BEFORE = _DET - {"no", "one"} | {"whole", "brand", "entire"}
_NOT_LINE_AFTER = re.compile(r"\s+(?:of|cooks?|items?|managers?|workers?|is|was|will|has|in|up)\b", _I)
_NOT_COLON_AFTER = re.compile(r"\s+(?:cancer|screenings?|exams?|surgery|health|cleanse|polyps?)\b", _I)


def _spoken(rx: str, rep: str, not_before: set = frozenset(), not_after=None):
    pat = re.compile(rf"(?P<prev>[\w'-]+)?(?P<gap>[\s,.]*)(?<![\w'-]){rx}(?![\w'-])(?P<tail>[,.]?)", _I)

    def fix(m):
        prev = m.group("prev") or ""
        if (prev.lower() in not_before and not re.search(r"[,.]", m.group("gap"))) or \
                (not_after is not None and not m.group("tail") and not_after.match(m.string, m.end())):
            return m.group(0)
        return prev + rep
    return lambda t: pat.sub(fix, t)


SPOKEN = [  # what you say -> what's typed
    _spoken(r"new paragraph", "\n\n", _NOT_LINE_BEFORE, _NOT_LINE_AFTER),
    _spoken(r"(?:new line|next line)", "\n", _NOT_LINE_BEFORE, _NOT_LINE_AFTER),
    _spoken(r"comma", ",", _DET),
    _spoken(r"(?:full stop|period)", ".", _NOT_PERIOD_BEFORE, _AFTER_NOUN),
    _spoken(r"question mark", "?", _DET),
    _spoken(r"exclamation (?:mark|point)", "!", _DET),
    _spoken(r"colon", ":", _DET, _NOT_COLON_AFTER),
]
# "scratch that" takes back the sentence before it. "Delete that" does too, but only said on its own ("...at five.
# Delete that."), never "please delete that file". "Never mind that" is something people really say, so it's kept.
SCRATCH = re.compile(r"[^.!?\n]*[.!?]?\s*(?:\bscratch that\b(?!\s+(?:itch|surface|off))|(?<=[.!?,]\s)delete that(?=\s*(?:[.,!]|$)))"
                     r"[.,!]?\s*", _I)
_YOU_KNOW = re.compile(r"(^|[.!?]\s+|,\s*)(?:you know|I mean),\s*", _I)


def rules(text: str) -> str:
    """The instant clean-up (no AI)."""
    t = " ".join((text or "").split(" "))
    t = re.sub(r"[ \t]+", " ", t).strip()
    if not t:
        return ""
    t = SCRATCH.sub("", t)
    t = FILLERS.sub(" ", t)
    t = re.sub(r"[ \t]{2,}", " ", t).strip()
    t = _YOU_KNOW.sub(lambda m: " " if m.group(1).startswith(",") else m.group(1), t)  # "if you know, ..." is kept
    t = STUTTER.sub(r"\1", t)
    for say in SPOKEN:
        t = say(t)
    t = re.sub(r"\s+([,.!?:;])", r"\1", t)          # no space before punctuation
    t = re.sub(r"([,!?:;])(?=[A-Za-z])", r"\1 ", t)  # one space after it
    t = re.sub(r"(?<=[a-z]{2})\.(?=[A-Z][a-z])", ". ", t)  # but roxxe.online and sam@example.com stay whole
    t = re.sub(r",{2,}", ",", t)
    t = re.sub(r"[ \t]*\n[ \t]*", "\n", t)
    t = re.sub(r"\bi\b", "I", t)
    t = re.sub(r"\bi'(m|ve|ll|d)\b", lambda m: "I'" + m.group(1), t, flags=_I)
    # capital letter at the start of each sentence and line
    t = re.sub(r"(^|[.!?]\s+|\n\s*)([a-z])", lambda m: m.group(1) + m.group(2).upper(), t)
    t = t.strip(" ,")
    if t and t[-1] not in ".!?:\n" and len(t.split()) > 2:
        t += "."
    return t


# ---- names: "Jackson" -> Jaxon, "tide well" -> Tidewell (your company's and team's names, and your own words) ----
def _sound(w: str) -> str:
    """A rough 'how it sounds' key: x->ks, ck->k, ph->f, no vowels after the first letter, no doubled letters."""
    w = re.sub(r"[^a-z]", "", w.lower())
    w = w.replace("ph", "f").replace("ck", "k").replace("x", "ks").replace("qu", "kw")
    w = re.sub(r"c(?=[aou])", "k", w)
    if not w:
        return ""
    w = w[0] + re.sub(r"[aeiouyhw]", "", w[1:])
    return re.sub(r"(.)\1+", r"\1", w)


def fix_names(text: str, words: list[str] | None) -> str:
    """Spell known names right: the same letters split into words ("tide well"), or a capitalised word that sounds
    the same ("Jackson" for Jaxon). Short or common-looking words are left alone."""
    if not text or not words:
        return text
    for name in sorted({w.strip() for w in words if w and len(w.strip()) >= 3}, key=len, reverse=True):
        squashed = re.sub(r"[^a-z0-9]", "", name.lower())
        if len(squashed) < 4:
            continue
        # "tide well" / "Tide Well" / "tidewell" -> "Tidewell"
        parts = r"[\s-]*".join(re.escape(ch) for ch in squashed)
        keep = name if name != name.lower() else None  # a lowercase name: just join the pieces, keeping your capitals
        text = re.sub(rf"(?<![\w]){parts}(?![\w])", lambda m: keep or re.sub(r"[\s-]+", "", m.group(0)), text, flags=_I)
        # a capitalised word that sounds like it (not at the start of a sentence, so "Jackson" there is left too)
        key = _sound(name)
        if " " in name or len(key) < 3:
            continue
        def swap(m, name=name, key=key):
            w = m.group(0)
            if w == name or _sound(w) != key or abs(len(w) - len(name)) > 3:
                return w
            return name
        text = re.sub(r"(?<=[a-z,;:] )[A-Z][a-z]{2,}\b", swap, text)
    return text


# "$400, no wait, $450" / "Tuesday, sorry, Wednesday" / "at 4 pm, I mean 5": numbers, times and days fixed instantly
_NUMW = (r"(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|"
         r"seventeen|eighteen|nineteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|thousand|half)")
_NUM = rf"(?:\$?\d[\d,.:]*|{_NUMW}(?:[\s-]+(?:and[\s-]+)?{_NUMW})*)"
_UNIT = (r"(?:\s*(?:dollars?|bucks|percent|%|p\.?m\.?|a\.?m\.?|o'clock|minutes?|hours?|days?|weeks?|months?|"
         r"people|copies|pieces|boxes|items))?")
_DAY = (r"(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday|today|tomorrow|tonight|this morning|"
        r"this afternoon|this evening|next week)")
_SELF_FIX = re.compile(rf"\b(?P<a>(?:{_NUM}{_UNIT})|{_DAY})[,.]?\s+(?:no,? wait|wait,? no|no,? sorry|sorry|I mean|actually|"
                       rf"or rather|make (?:that|it))[,.]?\s+(?P<b>(?:{_NUM}{_UNIT})|{_DAY})\b", _I)


def self_fixes(text: str) -> str:
    def fix(m):
        a, b = m.group("a"), m.group("b")
        ua = re.search(_UNIT + r"$", a, _I).group(0) if re.search(_UNIT + r"$", a, _I) else ""
        ub = re.search(_UNIT + r"$", b, _I).group(0) if re.search(_UNIT + r"$", b, _I) else ""
        return b + (ua if ua.strip() and not ub.strip() else "")
    return _SELF_FIX.sub(fix, text)


# self-corrections and lists: the only things the instant rules can't do (then the AI fixes just those sentences)
CUE = re.compile(r"(?:\bno,? wait\b|\bwait,? no\b|(?:^|[.!?]\s+|,\s*)actually,|\bactually,? (?:make|let's|let us|change|no)\b|"
                 r"\bI mean\b|\bmake that\b|\bsorry,|\bcorrection\b|\bor rather\b|\blet me rephrase\b)", _I)
LIST_CUE = re.compile(r"\b(?:first(?:ly)?,?\s.+\bsecond(?:ly)?\b|number one\b|bullet points?|make (?:a|it a) list)", _I | re.S)


PROMPT = """Fix this dictated text. Apply self-corrections ("at 4, no wait, 5" becomes "at 5"), fix obvious
mishearings, spelling and punctuation. Keep their words; don't add, answer or explain anything.{words}
Return only the fixed text.

{text}"""

LIST_PROMPT = """Fix this dictated text and write the things they list as lines starting with "- ". Apply
self-corrections, fix spelling and punctuation, keep their words, and don't add, answer or explain anything.{words}
Return only the fixed text.

{text}"""


def _looks_right(raw: str, out: str) -> bool:
    """The AI's version must still be the same message: about as long, mostly the same words, not a reply."""
    if not out:
        return False
    a, b = re.findall(r"[a-z0-9']+", raw.lower()), re.findall(r"[a-z0-9']+", out.lower())
    if not a or not b:
        return False
    if not ((0.3 if len(a) < 40 else 0.45) <= len(b) / len(a) <= 1.35):
        return False
    if re.match(r"^(?:sure|here(?:'s| is)|okay|certainly|i (?:can|will|'ll))\b", out.strip(), _I) and \
            not re.match(r"^(?:sure|here|okay|certainly|i )", raw.strip(), _I):
        return False
    common = len(set(b) & set(a)) / max(1, len(set(b)))
    return common >= 0.6


_SENT = re.compile(r"[^.!?\n]+(?:[.!?]+|$)\s*")


async def _ai(orch, prompt: str, n: int, timeout: float) -> str:
    out = await asyncio.wait_for(orch._small_model(prompt, n=n, role="small"), timeout=timeout)
    return re.sub(r"^\s*(?:fixed text|cleaned text|text)\s*:\s*", "", (out or "").strip().strip('"').strip(), flags=_I)


async def clean(orch, text: str, words: list[str] | None = None, style: str = "clean") -> dict:
    """{'text': the cleaned text, 'how': 'rules' | 'ai' | 'exact'}.

    Fast by design: the instant rules do most of it (fillers, stutters, spoken punctuation, names). The AI only sees
    the one or two sentences where you corrected yourself ("...before noon? Actually make that 11."), or the whole
    text if you dictated a list, so it rewrites a few words instead of everything."""
    raw = (text or "").strip()
    if style == "exact":
        return {"text": raw, "how": "exact"}
    quick = fix_names(self_fixes(rules(self_fixes(raw))), words)
    if orch is None or len(raw.split()) < 4:
        return {"text": quick, "how": "rules"}
    hint = (" Spell these names like this: " + ", ".join((words or [])[:30]) + ".") if words else ""
    try:
        if LIST_CUE.search(quick):
            n = len(quick.split())
            out = await _ai(orch, LIST_PROMPT.format(text=quick, words=hint), n * 2 + 40, min(10.0, 3 + n * 0.08))
            return {"text": out, "how": "ai"} if _looks_right(quick, out) else {"text": quick, "how": "rules"}
        sents = _SENT.findall(quick)
        hits = [i for i, x in enumerate(sents) if CUE.search(x)]
        if not hits:
            return {"text": quick, "how": "rules"}
        lo, hi = max(0, hits[0] - 1), hits[-1]          # the sentence being corrected, and the correction
        window = "".join(sents[lo:hi + 1]).strip()
        n = len(window.split())
        out = await _ai(orch, PROMPT.format(text=window, words=hint), n * 2 + 30, min(7.0, 2.5 + n * 0.08))
        if not _looks_right(window, out):
            return {"text": quick, "how": "rules"}
        tail = "".join(sents[hi + 1:])
        joined = ("".join(sents[:lo]) + out + (" " if tail and not out.endswith((" ", "\n")) else "") + tail).strip()
        return {"text": fix_names(joined, words), "how": "ai"}
    except Exception:  # noqa: BLE001  (busy, resting or slow: the rules' version is still good)
        log.info("dictation: AI tidy skipped", exc_info=True)
        return {"text": quick, "how": "rules"}


def known_words(db) -> list[str]:
    """Names the speech engine and the clean-up should spell right: the company, the team, your own words."""
    out: list[str] = []
    try:
        from . import team

        c = team.info(db)
        out += [c.get("company_name") or "", c.get("your_name") or ""]
        out += [p.get("name") or "" for p in (team.team_view(db).get("people") or []) if not p.get("you")]
    except Exception:  # noqa: BLE001
        pass
    out += [str(w) for w in (db.get_setting("dictation_words", None) or [])]
    seen, res = set(), []
    for w in out:
        w = w.strip()
        if 2 <= len(w) <= 40 and w.lower() not in seen:
            seen.add(w.lower())
            res.append(w)
    return res[:60]


# ---- your own dictation key (Settings > Dictation > Choose a key) ---------------------------------------------------
# Mac key numbers the Settings page sends. A key is either one modifier on its own ("mod": e.g. right_option) or a
# key with Control/Option/Command (Shift alone isn't enough: it would get in the way of typing).
MOD_KEYS = {"right_option": 61, "left_option": 58, "right_command": 54, "right_control": 62, "left_control": 59,
            "fn": 63}
FKEYS = {122, 120, 99, 118, 96, 97, 98, 100, 101, 109, 103, 111, 105, 107, 113, 106, 64, 79, 80, 90}


def clean_key(v) -> dict | None:
    """Check a custom key from the Settings page. Returns the safe version, or None if it would get in the way."""
    if not isinstance(v, dict):
        return None
    label = str(v.get("label") or "")[:30]
    if v.get("mod") in MOD_KEYS:
        return {"mod": v["mod"], "label": label}
    mods = sorted({m for m in (v.get("mods") or []) if m in ("ctrl", "opt", "cmd", "shift")})
    try:
        code = int(v.get("code"))
    except (TypeError, ValueError):
        return None
    if not 0 <= code <= 127 or code in (53, 36, 48, 51):  # not Esc, Return, Tab or Delete
        return None
    if not (set(mods) & {"ctrl", "opt", "cmd"}) and code not in FKEYS:
        return None  # a plain letter would type nothing but dictation
    if mods == ["cmd"] or mods == ["cmd", "shift"]:
        return None  # Command+letter belongs to every app (copy, paste, save...)
    return {"mods": mods, "code": code, "label": label}
