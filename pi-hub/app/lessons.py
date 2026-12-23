"""Training lessons and quizzes made straight from the company's own words.

The quizzes used to be written by the small AI, and some were wrong: a "right" answer of $10,000 for a lesson that said
$1,000, the same choice listed twice. Here the right answer is right by construction: a real fact with one piece taken
out, or one word flipped for a true-or-false.
"""
from __future__ import annotations

import random
import re

_I = re.IGNORECASE
_DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
_MONEY = re.compile(r"\$\s?(\d[\d,]*(?:\.\d{1,2})?)")
_TIME = re.compile(r"\b(\d{1,2})(?::(\d\d))?\s?([ap]\.?m\.?)(?=\W|$)", _I)
_PCT = re.compile(r"\b(\d{1,3})(\s?%| percent)")
_COUNT = re.compile(r"(?<![\w$.,:-])(\d{1,3})(?=[\s-]+(?:hours?|minutes?|days?|weeks?|months?|years?|seconds?|feet|miles?|people|steps?)\b)", _I)
_WORDN = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "ten": 10}
_WORD = re.compile(r"\b(" + "|".join(_WORDN) + r")(?=[\s-]+(?:hours?|minutes?|days?|weeks?|months?|years?)\b)", _I)
_DAYRX = re.compile(r"\b(" + "|".join(_DAYS) + r")(?=s?\b)")
# text that came from a website's buttons and menus, or a half sentence: not something to teach
JUNK = re.compile(r"^(?:check the|make an account|by creating|send (?:me|us) a|here is|click|log ?in|sign ?up|return to|read more|"
                  r"learn more|get started|open to|being|then|your (?:plan|account|dashboard))\b|^[\"\u201c\u2018']|\bprivacy policy\b|\bcoming soon\b|\bcheckout\b", _I)
_SKIP_LABEL = re.compile(r"^(?:biggest headache|this year'?s goals|a lesson learned|tools we use|where files live|how we sound|"
                         r"suppliers?|what new hires get wrong)\s*:", _I)


def _rng(text: str) -> random.Random:
    return random.Random(text)  # the same lesson always gets the same quiz


def _mix(right: str, wrong: list[str], seed: str) -> tuple[list[str], int]:
    seen, others = {right.strip().lower()}, []
    for w in wrong:
        if w.strip().lower() not in seen:
            seen.add(w.strip().lower())
            others.append(w)
    r = _rng(seed)
    ch = [right] + others[:2]
    r.shuffle(ch)
    return ch, ch.index(right)


def _near_numbers(n: float) -> list[float]:
    step = 5 if n >= 30 else 1
    if n >= 1000:
        step = 50
    elif n >= 200:
        step = 10
    out = []
    for f in (0.75, 1.25, 1.5, 0.5):
        v = round(n * f / step) * step
        if v > 0 and v != n and v not in out:
            out.append(v)
    for v in (n + 1, n + 2, n - 1):
        if v > 0 and v not in out:
            out.append(v)
    return out


def _blank(point: str) -> dict | None:
    """The fact with one number, time or day taken out."""
    r = _rng(point)

    def q(m, right: str, wrong: list[str], start=None, end=None):
        a, b = m.start() if start is None else start, m.end() if end is None else end
        ch, ans = _mix(right, wrong, point)
        if len(ch) < 3:
            return None
        return {"q": f"Fill in the blank: {point[:a]}____{point[b:]}"[:240], "choices": ch, "answer": ans}

    m = _MONEY.search(point)
    if m:
        n = float(m.group(1).replace(",", ""))
        fmt = (lambda v: f"${v:,.2f}") if n != int(n) else (lambda v: f"${v:,.0f}")
        near = [n * 0.8, n * 1.2] if n != int(n) else _near_numbers(n)
        near = near[:2] if r.random() < 0.6 else near[1:3] or near
        return q(m, fmt(n), [fmt(v) for v in near])
    m = _PCT.search(point)
    if m:
        n = int(m.group(1))
        return q(m, f"{n}%", [f"{v:.0f}%" for v in ([n * 2, n + 5, max(1, n - 5)] if n < 50 else [n - 25, n - 10, 100])])
    m = _TIME.search(point)
    if m:
        h, mm, ap = int(m.group(1)), m.group(2), m.group(0)[len(m.group(1)) + (len(m.group(2)) + 1 if m.group(2) else 0):]
        w = lambda x: f"{(x - 1) % 12 + 1}{':' + mm if mm else ''}{ap}"  # noqa: E731
        return q(m, w(h), [w(h + 1), w(h - 1), w(h + 2)] if r.random() < 0.5 else [w(h - 2), w(h + 1), w(h - 1)])
    m = _COUNT.search(point)
    if m:
        n = int(m.group(1))
        near = [v for v in (n * 2, n // 2, n + 1) if v > 0]
        return q(m, str(n), [str(v) for v in near])
    m = _WORD.search(point)
    if m:
        n = _WORDN[m.group(1).lower()]
        names = {v: k for k, v in _WORDN.items()}
        near = [names[v] for v in (n + 1, n - 1, n + 2, n - 2, n + 3) if v in names]
        return q(m, m.group(1).lower(), near)
    m = _DAYRX.search(point)
    if m:
        i = _DAYS.index(m.group(1))
        return q(m, m.group(1), [_DAYS[(i + 1) % 7], _DAYS[(i + 3) % 7]])
    return None


_FLIPS = [  # (how the fact says it, the opposite): the first that fits
    (re.compile(r"^Never (?=\w)", _I), "It's fine to "), (re.compile(r"^(?:Do not|Don'?t) (?=\w)", _I), "It's fine to "),
    (re.compile(r"^Always (?=\w)", _I), "You only sometimes need to "),
    (re.compile(r"\bwe (?:do not|don'?t) (?=\w)", _I), "we "), (re.compile(r"\bwe can(?:not|'?t) (?=\w)", _I), "we can "),
    (re.compile(r"\b(must|should|can|may|will|is|are) not\b", _I), r"\1"), (re.compile(r"\b(can|must|should)n'?t\b|\bcan't\b", _I), "can"),
    (re.compile(r"\b(must|should) (?=\w)", _I), r"\1 not "),
    (re.compile(r"\b(?:is|are) (?=(?:open|required|allowed|free|safe|due|included|licensed)\b)", _I), lambda m: m.group(0) + "not "),
    (re.compile(r"^(?=(?:lock|unlock|turn|wash|greet|offer|call|text|ask|check|count|clean|wear|label|reply|write|sign|give|tell|keep|"
                r"take|bring|log|send|confirm|report|remake|get|put|close|open|start|make sure)\b)", _I), "You don't need to "),
    (re.compile(r"^We (?=(?:offer|accept|take|serve|deliver|bring|clean|work|sell|bill|provide|give|refund)\b)"), "We don't "),
]


def _true_false(point: str) -> dict | None:
    p = point.strip().rstrip(".")
    if len(p) > 170:
        return None
    if _rng(point + "?").random() < 0.35:
        return {"q": f"True or false: {p}.", "choices": ["True", "False"], "answer": 0}
    for rx, rep in _FLIPS:
        new, n = rx.subn(rep, p, count=1)
        if n:
            if new.startswith("You don't need to "):
                new = new[:18] + new[18:19].lower() + new[19:]
            new = new[:1].upper() + new[1:]
            return {"q": f"True or false: {new}.", "choices": ["True", "False"], "answer": 1}
    return {"q": f"True or false: {p}.", "choices": ["True", "False"], "answer": 0}


def quiz(points: list[str], n: int = 2) -> list[dict]:
    """n questions about these points. Fill-in-the-blank first (they test more), then true or false."""
    out, used = [], set()
    for make in (_blank, _true_false):
        for i, p in enumerate(points):
            if len(out) >= n:
                break
            if i in used:
                continue
            q = make(p)
            if q:
                used.add(i)
                out.append(q)
    return out


_QUIZ_ASK = re.compile(r"^\W*(?:(?:can|could|would) you |please |i (?:need|want) |help me )*(?:make|create|write|build|give me|do|generate|come up with|put together|quiz)?\s*(?:me |us |my team |the team |new hires )?(?:a |an |some |\d+ )?"
                       r"(?:(?:short|quick|training|practice|little|new[- ]hire|employee|staff|team|company)\s+)*(?:quiz|test|quiz questions|test questions|questions)\s+(?:for (?:my |the |our |new )*(?:team|staff|hires?|employees?|crew|cashiers?|bakers?|people)\s+)?"
                       r"(?:about|on|from|covering)\s+(?P<x>.{3,80}?)\s*[?.!]*$", re.I)


def chat_quiz(db, text: str, viewer: str = "owner") -> str | None:
    """"Make a quiz about our refund policy": questions made only from the company's own sentences, so an answer can't be
    wrong (the small AI taught the refund rule backwards). None when it isn't about the company."""
    m = _QUIZ_ASK.match(text or "") or re.match(r"^\W*(?:(?:can|could|would) you |please )*(?:quiz|test) (?:me|us|my team|the team|them) (?:on|about) (?P<x>.{3,80}?)\s*[?.!]*$", text or "", re.I)
    if not m or re.search(r"\b(?:app|website|program|homework|chapter|textbook|this page|my notes|screen)\b", text, re.I):
        return None
    from . import companybrain, companyfind, rulebook

    x = m.group("x")
    ours = re.search(r"\b(?:our|we|us|company|shop|store|the rules?)\b", x, re.I)
    known = companybrain.facts(db, viewer)
    if re.search(r"\brules?\b", x, re.I):
        points = [r["text"] for r in rulebook.rules(db)]
    else:
        sure, used = companyfind.find(known, "what is " + x, 5)
        points = [f["text"] for f in used] if sure == "sure" or (ours and sure != "none") else []
    points = [_sentence(p) for p in points]
    qs = [q for q in [_blank(p) for p in points] + [_true_false(p) for p in points] if q][:6]
    if not qs:
        if not ours and not re.search(r"\b(?:training|hires?|staff|employees?|team)\b", text, re.I):
            return None
        return (f"I don't have anything from your company about {x} yet, and I won't guess: a wrong answer in training is worse than none. "
                f"Tell me the facts first (\u201cremember for the company: ...\u201d), then ask me for the quiz again.")
    out = [f"**Quiz: {x[:1].upper() + x[1:]}**\n"]
    for i, q in enumerate(qs, 1):
        out.append(f"{i}. {q['q']}\n" + "\n".join(f"   - {chr(65 + j)}. {o}" for j, o in enumerate(q["choices"])))
    out.append("\n**Answers:** " + ", ".join(f"{i}. {chr(65 + q['answer'])}" for i, q in enumerate(qs, 1)))
    out.append("\n*Made only from what your company told me.*")
    return "\n".join(out)


def _sentence(t: str) -> str:
    t = re.sub(r"\s+", " ", t).strip()
    t = t[:1].upper() + t[1:]
    return t if t[-1:] in ".!?" else t + "."


GROUPS = [  # (title, sections of the Company Brain)
    ("What we do", ("overview", "customers")), ("Our prices", ("$",)), ("Our services", ("offer",)),
    ("Our policies", ("policies",)), ("How we work", ("process", "tools")), ("Who to go to", ("team",)),
]


def from_brain(facts: list[dict]) -> list[dict]:
    """Lessons from what the company told Roxxe: at most 6 points each, only complete, teachable facts."""
    from .companybrain import stems

    out, seen = [], []
    left = [f for f in facts if f.get("status") == "ok" and not f.get("hold")]
    left.sort(key=lambda f: (-(f.get("conf") or 1), f.get("src", "").startswith("website")))
    for title, secs in GROUPS:
        pts = []
        for f in left:
            t = (f.get("text") or "").strip()
            price = bool(_MONEY.search(t))
            if not ((secs == ("$",) and price) or (f.get("sec") in secs and not price)):
                continue
            if JUNK.search(t) or _SKIP_LABEL.match(t) or not 4 <= len(t.split()) <= 40:
                continue
            st = stems(t)
            if any(len(st & o) / max(1, min(len(st), len(o))) >= 0.7 for o in seen):
                continue  # the same thing said another way
            seen.append(st)
            pts.append(_sentence(t))
            if len(pts) == 6:
                break
        if len(pts) >= 2:
            out.append({"title": title, "points": pts})
        elif pts and out:
            out[-1]["points"] = (out[-1]["points"] + pts)[:6]
        elif pts:
            out.append({"title": title, "points": pts})
    return out
