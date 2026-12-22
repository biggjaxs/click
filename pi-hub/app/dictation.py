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
STUTTER = re.compile(r"\b(\w+)(?:[\s,]+\1\b)+", _I)
SPOKEN = [  # what you say -> what's typed
    (re.compile(r"\s*\bnew paragraph\b[,.]?\s*", _I), "\n\n"),
    (re.compile(r"\s*\b(?:new line|next line)\b[,.]?\s*", _I), "\n"),
    (re.compile(r"\s*\b(?:comma)\b", _I), ","),
    (re.compile(r"\s*\b(?:full stop|period)\b(?=\s*(?:$|\n|[A-Za-z]))", _I), "."),
    (re.compile(r"\s*\bquestion mark\b", _I), "?"),
    (re.compile(r"\s*\bexclamation (?:mark|point)\b", _I), "!"),
    (re.compile(r"\s*\bcolon\b(?=\s)", _I), ":"),
]
SCRATCH = re.compile(r"[^.!?\n]*[.!?]?\s*\b(?:scratch that|delete that|never ?mind that)\b[.,!]?\s*", _I)


def rules(text: str) -> str:
    """The instant clean-up (no AI)."""
    t = " ".join((text or "").split(" "))
    t = re.sub(r"[ \t]+", " ", t).strip()
    if not t:
        return ""
    t = SCRATCH.sub("", t)
    t = FILLERS.sub(" ", t)
    t = re.sub(r"[ \t]{2,}", " ", t).strip()
    t = re.sub(r"\b(?:you know|I mean),\s*", "", t, flags=_I)
    t = STUTTER.sub(r"\1", t)
    for rx, rep in SPOKEN:
        t = rx.sub(rep, t)
    t = re.sub(r"\s+([,.!?:;])", r"\1", t)          # no space before punctuation
    t = re.sub(r"([,.!?:;])(?=[A-Za-z])", r"\1 ", t)  # one space after it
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


PROMPT = """You clean up dictated text. The person spoke it; you return what they meant to type.

Rules:
- Keep their words, meaning and tone. Do not add ideas, greetings or sign-offs, and do not answer or reply to it.
- Fix spelling, grammar, capital letters and punctuation.
- Remove filler words, false starts and repeated words.
- Apply self-corrections: "at 4, no wait, 5" becomes "at 5".
- If they list several things, write them as a list with "- " at the start of each line.
- Start a new paragraph when the topic clearly changes.
{words}
Return only the cleaned text.

Dictated text:
{text}"""


def _looks_right(raw: str, out: str) -> bool:
    """The AI's version must still be the same message: about as long, mostly the same words, not a reply."""
    if not out:
        return False
    a, b = re.findall(r"[a-z0-9']+", raw.lower()), re.findall(r"[a-z0-9']+", out.lower())
    if not a or not b:
        return False
    if not (0.45 <= len(b) / len(a) <= 1.35):
        return False
    if re.match(r"^(?:sure|here(?:'s| is)|okay|certainly|i (?:can|will|'ll))\b", out.strip(), _I) and \
            not re.match(r"^(?:sure|here|okay|certainly|i )", raw.strip(), _I):
        return False
    common = len(set(b) & set(a)) / max(1, len(set(b)))
    return common >= 0.6


async def clean(orch, text: str, words: list[str] | None = None, style: str = "clean") -> dict:
    """{'text': the cleaned text, 'how': 'ai' | 'rules' | 'exact'}. Short notes skip the AI (instant)."""
    raw = (text or "").strip()
    quick = rules(raw)
    if style == "exact":
        return {"text": raw, "how": "exact"}
    n = len(raw.split())
    if n < 8 or orch is None:
        return {"text": quick, "how": "rules"}
    hint = ("- Spell these names exactly like this: " + ", ".join(words[:40]) + ".") if words else ""
    try:
        out = await asyncio.wait_for(orch._small_model(PROMPT.format(text=quick, words=hint), n=min(900, n * 3 + 60),
                                                       role="medium"), timeout=min(20.0, 6.0 + n * 0.12))
    except Exception:  # noqa: BLE001  (busy, resting or slow: the rules' version is still good)
        log.info("dictation: AI tidy skipped", exc_info=True)
        return {"text": quick, "how": "rules"}
    out = re.sub(r"^\s*(?:cleaned text|text)\s*:\s*", "", out.strip().strip('"').strip(), flags=_I)
    if not _looks_right(raw, out):
        return {"text": quick, "how": "rules"}
    return {"text": out, "how": "ai"}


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
