"""The Company Brain: Roxxe's own memory of how one company runs, built up all the time.

Every company starts with an empty brain (Roxxe ships plain). It fills up from:
- **Talking with the owner**: "interview me about my company" (or press the mic and say "let's talk about my
  company"; it keeps listening like a phone call). Roxxe asks one question at a time and saves the answers at once.
- **Research**: "research our website" reads the company's own public site (a few pages) and what the web says about it.
- **The team**: anyone can say "remember for the company: ...", "teach Roxxe about refunds", or "save this as a team
  example". The owner can ask someone to teach Roxxe what they know (before they go on leave or quit).
- **The handbook** pages the owner writes.
- **Questions nobody could answer**: every question Roxxe couldn't answer becomes a gap the owner is asked about.

It's careful like a good researcher: every fact keeps its source, who said it, when, and how sure Roxxe is; facts that
disagree are flagged for the owner; facts from the team are marked until the owner confirms them; old facts are flagged
for a check; and answers cite where they came from. The owner's Roxxe holds the brain; employees' Roxxes keep a copy
(never the owner-only parts, like margins) and send new facts and unanswered questions back.

Quick paths (saving, finding, listing) need no AI model. The AI model only tidies answers into clean facts in the
background, writes answers from the facts, reads websites and comes up with ideas.
"""
from __future__ import annotations

import asyncio
import json
import logging
import math
import re
import time
from functools import lru_cache

log = logging.getLogger("click.brain")
_I = re.I
KEY = "company_brain"
CACHE = "company_brain_cache"
MAX_FACTS = 2500
OLD_DAYS = 180

# key, label, owner only, how many facts make it "well known"
SECTIONS = [
    ("overview", "The basics", False, 6), ("offer", "What we sell", False, 8), ("customers", "Customers", False, 6),
    ("team", "Team & who does what", False, 5), ("process", "How things are done", False, 8),
    ("policies", "Policies & rules", False, 8), ("tools", "Tools & where things live", False, 4),
    ("suppliers", "Suppliers & partners", False, 3), ("voice", "How we talk", False, 3),
    ("market", "Market & competitors", False, 0), ("goals", "Goals & plans", False, 3), ("history", "Decisions & lessons", False, 3),
    ("money", "Money & margins (only you)", True, 3), ("examples", "Great examples", False, 0),
]
SEC = {k: {"label": lab, "owner_only": oo, "target": tg} for k, lab, oo, tg in SECTIONS}
SEC_WORDS = {  # a few words that point at a section (for sorting quick notes and for search)
    "overview": r"\b(?:we\s+are|founded|started|located|address|hours?|open|close[sd]?|since|years?)\b",
    "offer": r"\b(?:sell|menu|products?|services?|price[sd]?|costs?|\$\d|cakes?|packages?|orders?\s+(?:of|for))\b",
    "customers": r"\b(?:customers?|clients?|buyers?|guests?|complain\w*|reviews?)\b",
    "team": r"\b(?:manager|employees?|staff|team|in\s+charge|ask\s+\w+\s+about|works?\s+(?:the|on|at))\b",
    "process": r"\b(?:steps?|first|then|process|procedure|every\s+(?:morning|day|night|week)|opening|closing)\b",
    "policies": r"\b(?:refunds?|returns?|polic\w+|deposits?|cancel\w*|rules?|not\s+allowed|must|never)\b",
    "tools": r"\b(?:software|app|system|square|quickbooks|shopify|google\s+(?:drive|sheets)|folder|spreadsheet|pos)\b",
    "suppliers": r"\b(?:suppliers?|vendors?|wholesale|distributor|deliver(?:s|ies)\s+(?:us|our))\b",
    "voice": r"\b(?:tone|sign\s+(?:off|emails?)|always\s+say|never\s+say|brand|sound)\b",
    "goals": r"\b(?:goals?|plan(?:s|ning)?\s+to|this\s+year|next\s+year|grow|expand)\b",
    "money": r"\b(?:margins?|profit|revenue|costs?\s+us|markup|wages?|salary|rent)\b",
}
SEC_RE = {k: re.compile(v, _I) for k, v in SEC_WORDS.items()}
SRC_WORDS = {"interview": "Owner interview", "owner": "The owner", "handbook": "Handbook", "website": "Company website",
             "web": "The web", "document": "Document", "announcement": "Team announcement", "employee": "Team member", "example": "Team example"}

# The talk with the owner: (id, section, short label, question). The label is what the saved fact starts with, so a
# short answer ("7 to 6, Tuesday to Saturday") still makes sense on its own.
QUESTIONS = [
    ("what", "overview", "What the business does", "In a sentence or two, what does {company} do, and for whom?"),
    ("hours", "overview", "Opening hours", "What are your opening hours?"),
    ("where", "overview", "Where we are", "Where are you located, and do you have more than one location?"),
    ("sell", "offer", "What we sell", "What are your main products or services?"),
    ("prices", "offer", "Prices", "Roughly what do your main products or services cost?"),
    ("refunds", "policies", "Refunds and returns", "What's your refund and return policy?"),
    ("who", "customers", "Our customers", "Who are your typical customers?"),
    ("people", "team", "Who does what", "Who's on your team, and what does each person do?"),
    ("orders", "process", "How an order works", "Walk me through what happens from an order coming in to the customer getting it."),
    ("faq", "customers", "What customers ask most", "What do customers ask about most?"),
    ("best", "offer", "Best sellers", "What are your best sellers, and why do people love them?"),
    ("payment", "policies", "Payment and deposits", "How can customers pay, and do you take deposits?"),
    ("cancel", "policies", "Cancellations and changes", "What's your policy on cancellations or late changes?"),
    ("tone", "voice", "How we sound", "How should {company} sound when it talks to customers? Any words you always or never use?"),
    ("signoff", "voice", "How we sign emails", "How should emails to customers be signed?"),
    ("complaints", "customers", "Common complaints", "What do customers complain about most, and how should staff handle it?"),
    ("whoask", "team", "Who to ask", "When an employee is stuck, who should they ask about what?"),
    ("open", "process", "Opening and closing", "What has to happen when you open and close each day?"),
    ("problems", "process", "When things go wrong", "What usually goes wrong, and what's the fix?"),
    ("custom", "offer", "Special orders", "Do you take special or custom orders? How does that work?"),
    ("find", "customers", "How customers find us", "How do most customers find you?"),
    ("staffrules", "policies", "Staff rules", "What rules should every employee follow? Breaks, phones, dress code..."),
    ("software", "tools", "Tools we use", "What software and tools do you use to run the business?"),
    ("files", "tools", "Where files live", "Where do important files and documents live?"),
    ("suppliers", "suppliers", "Suppliers", "Who are your main suppliers, and what do you get from each?"),
    ("newhire", "team", "What new hires get wrong", "What's the one thing every new hire gets wrong at first?"),
    ("story", "overview", "How it started", "How did {company} start, and how long have you been open?"),
    ("goals", "goals", "This year's goals", "What are your big goals for this year?"),
    ("worry", "goals", "Biggest headache", "What's the biggest headache in the business right now?"),
    ("lessons", "history", "A lesson learned", "What's a mistake the business made that you never want repeated?"),
    ("margins", "money", "How prices are set", "How do you work out your prices and margins? Only you will see this part."),
]
Q = {q[0]: q for q in QUESTIONS}
TOPIC_QUESTIONS = [
    "Walk me through {topic}, step by step.",
    "What goes wrong most often with {topic}, and how do you fix it?",
    "Which tools, files or people are needed for {topic}?",
    "What tip would you give someone new about {topic}?",
]


# ------------------------------------------------------------------------------------------------- the store
def _store(db) -> dict:
    s = db.get_setting(KEY, None) or {}
    s.setdefault("seq", 0)
    for k in ("facts", "gaps", "ideas", "asked_q", "deep_q"):
        s.setdefault(k, [])
    s.setdefault("research", {})
    return s


def _save(db, s: dict) -> None:
    if len(s["facts"]) > MAX_FACTS:  # keep the most trusted and newest
        s["facts"].sort(key=lambda f: (f.get("conf", 1), f.get("at", 0)))
        s["facts"] = s["facts"][-MAX_FACTS:]
    s["gaps"] = s["gaps"][-200:]
    s["ideas"] = s["ideas"][-80:]
    db.set_setting(KEY, s)


def _role(db) -> str:
    from . import team

    return team.info(db).get("role") or ""


def _company(db) -> str:
    from . import team

    return team.info(db).get("company_name") or "your company"


def facts(db, viewer: str = "owner") -> list[dict]:
    """Every fact this Roxxe can use. An employee's Roxxe uses its copy (never the owner-only parts)."""
    if _role(db) == "employee":
        return (db.get_setting(CACHE, None) or {}).get("facts") or []
    fs = [f for f in _store(db)["facts"] if f.get("status") != "removed"]
    if viewer != "owner":
        fs = [f for f in fs if not SEC.get(f["sec"], {}).get("owner_only") and not f.get("hold")]
    return fs


# ------------------------------------------------------------------------------------------------- words
_WORD = re.compile(r"[a-z0-9$%][a-z0-9'$%.-]*")
_STOP = set("""a an the and or but if of to in on at by for with from as is are was were be been being it its this that
these those i me my we our us you your he she they them their what when where who whom which why how do does did done
can could should would will shall may might must have has had not no yes so than then there here about into over
under up down out off just only also very really any some all each every more most much many tell know please roxxe
company business shop store place get got let make""".split())


@lru_cache(maxsize=12000)
def stems(text: str) -> frozenset[str]:
    out = set()
    for w in _WORD.findall((text or "").lower()):
        w = w.strip(".'-")
        if len(w) < 2 or w in _STOP:
            continue
        if len(w) > 4 and w.endswith("ies"):
            w = w[:-3] + "y"
        elif len(w) > 4 and re.search(r"(?:ss|x|z|ch|sh)es$", w):
            w = w[:-2]
        elif len(w) > 5 and w.endswith("ing"):
            w = w[:-3]
        elif len(w) > 4 and w.endswith("ed"):
            w = w[:-2]
        elif len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
            w = w[:-1]
        out.add(w)
    return frozenset(out)


def _numbers(text: str) -> set[str]:
    return set(re.findall(r"\d+(?:[.:]\d+)?", text or ""))


def guess_section(text: str, default: str = "overview") -> str:
    best, score = default, 0
    for k, rx in SEC_RE.items():
        n = len(rx.findall(text or ""))
        if n > score:
            best, score = k, n
    return best


# ------------------------------------------------------------------------------------------------- adding facts
def add_fact(db, sec: str, text: str, src: str = "owner", by: str = "", conf: int = 3, note: str = "",
             now: float | None = None, hold: bool = False) -> dict | None:
    """Save one fact. The same fact again is a confirmation; one that disagrees (same topic, different numbers) is
    flagged for the owner. Returns the fact (None if empty or not allowed)."""
    text = re.sub(r"\s+", " ", (text or "").strip())[:1200]
    if len(text) < 3 or _secret(text):
        return None
    sec = sec if sec in SEC else guess_section(text)
    now = now or time.time()
    s = _store(db)
    st = stems(text)
    for f in s["facts"]:
        if f.get("sec") != sec or f.get("status") == "removed":
            continue
        fs = stems(f["text"])
        if not st or not fs:
            continue
        overlap = len(st & fs) / max(1, min(len(st), len(fs)))
        if overlap >= 0.85 and len(st - fs) <= 1 and _numbers(text) == _numbers(f["text"]):
            f["seen"] = f.get("seen", 1) + 1  # said again: more sure of it
            f["conf"] = max(f.get("conf", 1), conf)
            f["at"] = now
            if not hold:
                f.pop("hold", None)  # said somewhere the team may see it
            _save(db, s)
            return f
    s["seq"] += 1
    fact = {"id": s["seq"], "sec": sec, "text": text, "src": src, "by": by, "at": now, "conf": max(1, min(3, conf)),
            "status": "ok", "seen": 1}
    if note:
        fact["note"] = note[:200]
    if hold:
        fact["hold"] = True  # only the owner sees it (a private document, or a web lead nobody confirmed)
    base = src.split(":", 1)[0]
    for f in s["facts"]:  # disagrees with something we already know?
        if f.get("sec") != sec or f.get("status") == "removed" or base == "web":
            continue
        if base in ("website", "document") and (f.get("src") or "").split(":", 1)[0] == base:
            continue  # a price list has many prices: that isn't a disagreement
        fs = stems(f["text"])
        overlap = len(st & fs) / max(1, min(len(st), len(fs))) if st and fs else 0
        a, b = _numbers(text), _numbers(f["text"])
        if overlap >= 0.5 and a and b and a != b:
            fact["status"] = "conflict"
            fact["conflict_with"] = f["id"]
            break
    s["facts"].append(fact)
    _save(db, s)
    return fact


_SECRET = re.compile(r"\b(?:password|passcode|pin|login)\s*(?:is|:|=)\s*\S+|\b(?:\d[ -]?){13,19}\b|\b\d{3}-\d{2}-\d{4}\b", _I)


def _secret(text: str) -> bool:
    """Passwords, card and ID numbers never go into the company brain."""
    return bool(_SECRET.search(text or ""))


def busy(db) -> bool:
    """True while Roxxe is reading the website or a document (a reset then would be undone by the reading)."""
    from . import companystudy
    return _store(db)["research"].get("state") == "running" or companystudy._running


def reset(db) -> None:
    """Forget everything about the company: facts, interview answers, questions, ideas, website study and documents.
    The company itself (its name, the team, AI Licenses) stays."""
    from . import companystudy
    for key in (KEY, CACHE, companystudy.KEY):
        db.set_setting(key, {})
    db.set_setting("taught_n", 0)
    _sessions.clear()


def remove_fact(db, fid: int) -> bool:
    s = _store(db)
    for f in s["facts"]:
        if f["id"] == fid:
            f["status"] = "removed"
            _save(db, s)
            return True
    return False


def confirm_fact(db, fid: int) -> bool:
    s = _store(db)
    for f in s["facts"]:
        if f["id"] == fid:
            f["conf"], f["confirmed"], f["at"] = 3, True, time.time()
            f.pop("hold", None)
            if f.get("status") == "conflict":
                f["status"] = "ok"
            _save(db, s)
            return True
    return False


def resolve(db, keep: int) -> bool:
    """A disagreement: keep this fact, retire the other."""
    s = _store(db)
    f = next((x for x in s["facts"] if x["id"] == keep), None)
    if not f:
        return False
    other = f.get("conflict_with") or next((x["id"] for x in s["facts"] if x.get("conflict_with") == keep), None)
    for x in s["facts"]:
        if x["id"] == other:
            x["status"] = "removed"
        if x.get("conflict_with") in (keep, other):
            x.pop("conflict_with", None)
            if x["status"] == "conflict":
                x["status"] = "ok"
    f["status"], f["conf"] = "ok", 3
    f.pop("conflict_with", None)
    _save(db, s)
    return True


def edit_fact(db, fid: int, text: str) -> bool:
    s = _store(db)
    for f in s["facts"]:
        if f["id"] == fid and text.strip() and not _secret(text):
            f["text"], f["at"], f["conf"], f["src"] = text.strip()[:1200], time.time(), 3, f.get("src") or "owner"
            _save(db, s)
            return True
    return False


def add_answer(db, qid: str, answer: str, by: str = "", src: str = "interview") -> list[dict]:
    """An answer from the talk with the owner, saved at once ("Opening hours: Tue-Sat 7 to 6")."""
    if qid.startswith("gap"):
        f = answer_gap(db, int(qid[3:]), answer)
        return [f] if f else []
    _, sec, label, _q = _q_by_id(db, qid)
    out = []
    for part in _split(answer):
        f = add_fact(db, sec, f"{label}: {part}" if label and len(part) < 220 else part, src=src, by=by, conf=3)
        if f:
            out.append(f)
    return out


def _split(text: str) -> list[str]:
    """A long answer into a few fact-sized parts (sentences grouped up to ~300 characters)."""
    t = re.sub(r"\s+", " ", (text or "").strip())
    if len(t) <= 320:
        return [t] if t else []
    parts, cur = [], ""
    for sent in re.split(r"(?<=[.!?])\s+", t):
        if len(cur) + len(sent) > 300 and cur:
            parts.append(cur.strip())
            cur = ""
        cur += " " + sent
    if cur.strip():
        parts.append(cur.strip())
    return parts[:12]


def log_gap(db, question: str, by: str = "") -> None:
    """Someone asked something Roxxe didn't know: the owner gets asked to fill it in."""
    s = _store(db)
    st = stems(question)
    for g in s["gaps"]:
        if not g.get("done") and st and len(st & stems(g["q"])) / max(1, len(st)) >= 0.7:
            g["n"] = g.get("n", 1) + 1
            g["at"] = time.time()
            if by and by not in g.get("who", []):
                g.setdefault("who", []).append(by)
            _save(db, s)
            return
    s["seq"] += 1
    s["gaps"].append({"id": s["seq"], "q": question.strip()[:300], "at": time.time(), "n": 1, "who": [by] if by else []})
    _save(db, s)


def answer_gap(db, gid: int, text: str) -> dict | None:
    s = _store(db)
    g = next((x for x in s["gaps"] if x["id"] == gid), None)
    if not g:
        return None
    g["done"] = True
    _save(db, s)
    return add_fact(db, guess_section(g["q"] + " " + text), f"{g['q'].rstrip('?')}? {text.strip()}", src="owner", conf=3)


# ------------------------------------------------------------------------------------------------- finding facts
SAME = [set(g.split()) for g in (  # (as stems() writes them)
    "price cost charge fee rate pric", "refund return moneyback", "hour open close schedule", "employee staff worker team",
    "phone number call contact", "address locat location find", "customer client guest buyer", "deliver delivery ship shipp shipping",
    "supplier vendor wholesaler", "boss owner manager", "rule policy polic", "sick absent absence", "vacation holiday leave",
    "pay payment paid", "order booking book appointment", "founder start started founded", "product service item offer")]


def search(db, question: str, k: int = 8, viewer: str = "owner") -> list[tuple[float, dict]]:
    """The facts that best match a question (idf-weighted word overlap, plus the section the question points at)."""
    fs = [f for f in facts(db, viewer) if f.get("status") != "removed"]
    q = stems(question)
    if not fs or not q:
        return []
    df: dict[str, int] = {}
    fstems = []
    for f in fs:
        st = stems(f["text"])
        fstems.append(st)
        for w in st:
            df[w] = df.get(w, 0) + 1
    n = len(fs)
    also = set().union(*(g for g in SAME if g & q)) - q if any(g & q for g in SAME) else set()
    hint = {k_ for k_, rx in SEC_RE.items() if rx.search(question)}
    scored = []
    for f, st in zip(fs, fstems):
        common, near = q & st, also & st
        if not common and not near:
            continue
        score = sum(math.log(1 + n / df[w]) for w in common) + 0.6 * sum(math.log(1 + n / df[w]) for w in list(near)[:2])
        score *= 1 + 0.3 * (f["sec"] in hint) + 0.1 * (f.get("conf", 1) - 2)
        if f.get("status") == "conflict":
            score *= 0.6
        scored.append((round(score, 3), f))
    scored.sort(key=lambda x: -x[0])
    return scored[:k]


def context_note(db, text: str) -> str:
    """Company facts that may help with any work request: said right next to the question."""
    if not _role(db):
        return ""
    hits = [f for sc, f in search(db, text, 5, "owner" if _role(db) == "owner" else "employee")
            if sc >= 2.0 and not (f.get("hold") and f.get("src", "").startswith("web"))]  # (unchecked web finds never steer work)
    if not hits:
        return ""
    return ("Facts about " + _company(db) + " (use them when they help, never contradict them):\n" +
            "\n".join(f"- {f['text'][:300]}" for f in hits))


def source_words(f: dict) -> str:
    src = f.get("src") or "owner"
    base = src.split(":", 1)
    words = SRC_WORDS.get(base[0], base[0].title())
    if len(base) > 1 and base[1].strip():
        words += f": {base[1].strip()}"
    if f.get("by") and base[0] in ("employee", "example"):
        words += f" ({f['by']}{'' if f.get('confirmed') else ', not yet confirmed by the owner'})"
    return words + " \u00b7 " + time.strftime("%b %-d, %Y", time.localtime(f.get("at") or time.time()))


# ------------------------------------------------------------------------------------------------- how much it knows
def coverage(db, viewer: str = "owner") -> dict:
    fs = facts(db, viewer)
    by: dict[str, int] = {}
    for f in fs:
        by[f["sec"]] = by.get(f["sec"], 0) + 1
    secs = []
    total_w, got_w = 0, 0.0
    for k, lab, oo, tg in SECTIONS:
        if oo and viewer != "owner":
            continue
        n = by.get(k, 0)
        pct = 100 if not tg else min(100, round(100 * n / tg))
        if tg:
            total_w += tg
            got_w += min(n, tg)
        secs.append({"key": k, "label": lab, "facts": n, "pct": pct, "owner_only": oo})
    now = time.time()
    return {"facts": len(fs), "score": round(100 * got_w / total_w) if total_w else 0, "sections": secs,
            "old": sum(1 for f in fs if now - (f.get("at") or now) > OLD_DAYS * 86400),
            "weakest": sorted([x for x in secs if SEC[x["key"]]["target"]], key=lambda x: x["pct"])[:3]}


def view(db) -> dict:
    """The Company Brain screen."""
    owner = _role(db) != "employee"
    s = _store(db) if owner else {}
    fs = facts(db, "owner" if owner else "employee")
    by_id = {f["id"]: f for f in fs}
    out_facts = [{**f, "source": source_words(f)} for f in sorted(fs, key=lambda f: -f.get("at", 0))]
    out = {"owner": owner, "company": _company(db), "coverage": coverage(db, "owner" if owner else "employee"),
           "facts": out_facts, "sections": [{"key": k, "label": lab, "owner_only": oo} for k, lab, oo, _ in SECTIONS
                                            if owner or not oo]}
    if owner:
        now = time.time()
        out["conflicts"] = [{"new": {**f, "source": source_words(f)},
                             "old": {**by_id[f["conflict_with"]], "source": source_words(by_id[f["conflict_with"]])}}
                            for f in fs if f.get("status") == "conflict" and f.get("conflict_with") in by_id]
        out["gaps"] = sorted([g for g in s["gaps"] if not g.get("done")], key=lambda g: (-g.get("n", 1), -g["at"]))[:30]
        out["review"] = [{**f, "source": source_words(f)} for f in fs
                         if f.get("src", "").startswith(("employee", "example")) and not f.get("confirmed")][:40]
        out["stale"] = [{**f, "source": source_words(f)} for f in fs if now - (f.get("at") or now) > OLD_DAYS * 86400][:20]
        out["ideas"] = list(reversed(s["ideas"]))[:30]
        from . import companystudy

        out["leads"] = [{**f, "source": source_words(f)} for f in fs if f.get("src", "").startswith("web") and f.get("hold")][-24:]
        out["research"] = s["research"]
        out["study"] = companystudy.status(db)
        asked = set(s["asked_q"])
        out["interview"] = {"asked": len(asked & set(Q)), "total": len(QUESTIONS),
                            "deeper": sum(1 for q in s["deep_q"] if q["id"] not in asked)}
    from . import companystudy as study

    out["profile"] = study.profile(db)
    return out


# ------------------------------------------------------------------------------------------------- tidying with AI
_REFINE = ("List every fact about how the business {company} works that is in the text below. One thing per fact: never join "
           "two things. Copy names, numbers, days and prices exactly, and keep who does what (staff, customers, a person). A "
           "section can have many facts. Skip slogans and small talk. Never add anything that isn't in the text. Reply with JSON "
           "only: {{\"facts\": [{{\"section\": one of {secs}, \"fact\": \"one short sentence\"}}]}}\n\nText:\n{label}{text}")


def grounded(fact: str, source: str, company: str = "") -> bool:
    """Every number and name in the fact, and most of its words, are really in the text it came from."""
    src = source + " " + company
    for d in ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"):
        if re.search(rf"\b{d[:3]}(?:s|rs|nes|urs)?\b", src, _I):  # "tue-sat" is Tuesday to Saturday
            src += " " + d
    if not _numbers(fact) <= _numbers(src):
        return False
    low = src.lower()
    names = re.findall(r"(?<![.!?] )(?<!^)\b[A-Z][a-z]{2,}\b", fact)
    if any(n.lower() not in low for n in names):
        return False
    st, have = stems(fact), stems(src)
    return bool(st) and sum(1 for w in st if w in have or w[0].isdigit()) / len(st) >= 0.6  # (numbers: checked above)


async def refine(orch, text: str, label: str = "", src: str = "interview", by: str = "", replace: list[int] | None = None,
                 conf: int = 3, hold: bool = False) -> list[dict]:
    """In the background: the AI turns an answer or a web page into clean facts, sorted into sections."""
    db = orch.deps.db
    secs = "[" + ", ".join(k for k, *_ in SECTIONS if k not in ("examples", "market")) + "]"
    try:
        raw = await orch._wait_model(orch._small_model(_REFINE.format(company=_company(db), secs=secs, text=text[:5000],
                                                                      label=(f"Question: {label}\nAnswer: " if label else "")),
                                                       700, "medium", fmt="json"), 120)
        data = json.loads(raw or "{}")
        items = data.get("facts") if isinstance(data, dict) else data
    except Exception:  # noqa: BLE001 - no AI right now: the answer is already saved as it was said
        return []
    # an answer the owner gave for their eyes only (margins) stays in that section, whatever the AI thinks
    private = next((f["sec"] for f in facts(db) if replace and f["id"] in replace and SEC[f["sec"]]["owner_only"]), "")
    added, rejected = [], False
    for it in (items or [])[:25]:
        if not isinstance(it, dict):
            continue
        t = str(it.get("fact") or "").strip()
        if len(t) < 8 or not grounded(t, f"{label} {text}", _company(db)):
            rejected = True
            continue  # too short, or the AI added something that isn't in the text
        sec = str(it.get("section") or "").strip().lower()
        f = add_fact(db, private or guess_section(t, sec if sec in SEC else "overview"), t, src=src, by=by, conf=conf, hold=hold)
        if f:
            added.append(f)
    if added and replace and not rejected:  # (something was off: the answer stays as it was said, too)
        keep = {f["id"] for f in added}
        for fid in replace:
            if fid not in keep:
                remove_fact(db, fid)
    return added


# ------------------------------------------------------------------------------------------------- research
_LINK = re.compile(r"""href\s*=\s*["']([^"'#]+)["']""", _I)
_GOOD_PAGE = re.compile(r"about|service|menu|pric|faq|contact|team|product|shop|polic|shipping|return|hours|location|"
                        r"catering|order|story|who-we|our-", _I)


async def research(orch, url: str = "", deep: bool = True) -> dict:
    """Study the company's own website (all of it, companystudy.py) and what the web says about it. The obvious facts
    are saved at once; the AI then reads every page carefully, the first pieces now, the rest little by little."""
    import httpx
    from urllib.parse import urlparse

    from . import companystudy as study, websearch

    db = orch.deps.db
    s = _store(db)
    old = s["research"]
    url = (url or old.get("url") or "").strip()
    if url and not re.match(r"https?://", url, _I):
        url = "https://" + url
    s["research"] = {"state": "running", "url": url, "at": time.time(), "pages": 0, "facts": 0, "step": "Starting"}
    _save(db, s)

    def progress(**kw):
        st = _store(db)
        st["research"].update(kw)
        _save(db, st)

    async def public(host: str) -> bool:
        return await asyncio.to_thread(websearch._is_public_host, host)

    async def guard(request):  # every address, also after a redirect: public websites only
        if not await public(request.url.host):
            raise ValueError("That isn't a public website.")

    pages = added = 0
    changed: list[str] = []
    study.retire_web(db)  # earlier versions filed other same-name companies from web searches
    try:
        if url:
            if not await public(urlparse(url).hostname or ""):
                raise ValueError("That isn't a public website.")
            async with httpx.AsyncClient(timeout=15, follow_redirects=True, event_hooks={"request": [guard]},
                                         headers={"User-Agent": websearch.USER_AGENT}) as client:
                pages, added, changed = await study.website(orch, client, url, progress, public)
        if deep:
            for i in range(study.FIRST_NOW):
                progress(step=f"Reading closely ({i + 1})", facts=added)
                before = len(facts(db))
                if await study.read_next(orch) is not True:
                    break
                added += max(0, len(facts(db)) - before)
        progress(state="done", facts=added, step="Done", done_at=time.time(),
                 changed=changed[:12] if old.get("done_at") else [], rechecked=bool(old.get("done_at")))
    except Exception as exc:  # noqa: BLE001
        log.warning("research", exc_info=True)
        # a failed weekly re-check keeps the earlier result and tries again next week
        progress(state="done" if old.get("done_at") else "failed", step="", done_at=time.time() if old.get("done_at") else 0,
                 error=str(exc)[:200] or "Couldn't read that website.")
    return _store(db)["research"]


def _fact_sentences(text: str) -> list[str]:
    out = []
    for sent in re.split(r"(?<=[.!?])\s+|\n+", text or ""):
        sent = sent.strip()
        if 25 <= len(sent) <= 260 and any(rx.search(sent) for rx in SEC_RE.values()):
            out.append(sent)
    return out[:25]


# ------------------------------------------------------------------------------------------------- ideas
async def ideas(orch) -> list[dict]:
    """Ideas for this business, from everything Roxxe knows about it."""
    db = orch.deps.db
    fs = facts(db, "owner")
    if len(fs) < 3:
        return []
    picked = []
    for k, *_ in SECTIONS:
        picked += [f["text"] for f in fs if f["sec"] == k][:6]
    prompt = (f"You advise the small business {_company(db)}. Using only these facts, give 10 specific, practical ideas "
              "that fit THIS business: 4 to win or keep customers, 3 to save the team time, 3 to make more money. Each "
              "idea one line: the idea, then ' - why it fits'. Number them 1-10. No invented facts or prices.\n\nFacts:\n"
              + "\n".join(f"- {t[:220]}" for t in picked[:60]))
    try:
        raw = await orch._wait_model(orch._small_model(prompt, 700, "medium"), 150)
    except Exception:  # noqa: BLE001
        return []
    lines = [re.sub(r"^\s*\d+[.)]\s*", "", ln).strip() for ln in (raw or "").splitlines() if re.match(r"^\s*\d+[.)]", ln)]
    s = _store(db)
    now = time.time()
    new = []
    for i, ln in enumerate(lines[:10]):
        s["seq"] += 1
        kind = "customers" if i < 4 else "time" if i < 7 else "money"
        new.append({"id": s["seq"], "text": ln[:300], "kind": kind, "at": now})
    s["ideas"] += new
    _save(db, s)
    return new


# ------------------------------------------------------------------------------------------------- answering
async def answer(orch, question: str, viewer: str = "owner") -> tuple[str | None, list[dict]]:
    """Answer from the brain, citing sources: (text, facts used); text None when the company never told Roxxe.

    The answer is the company's own words, never the AI's: the small models made up prices and opening days when they
    wrote it (see companyfind.py)."""
    from . import companyfind

    sure, fs = companyfind.find(facts(orch.deps.db, viewer), question)
    if not fs:
        return None, []
    lines = [f["text"].strip() + ("" if f["text"].strip()[-1:] in ".!?" else ".") for f in fs]
    if sure == "close":
        return ("I'm not certain about that one. The closest thing I know:\n\n"
                + "\n".join(f"- {x} [{i}]" for i, x in enumerate(lines, 1))), fs
    if len(fs) == 1:
        return f"{lines[0]} [1]", fs
    out = "\n".join(f"- {x} [{i}]" for i, x in enumerate(lines, 1))
    add = companyfind.total(question, fs)
    return (f"**{add}** altogether.\n\n{out}" if add else out), fs


def sources_block(fs: list[dict], numbered: bool = True) -> str:
    if not fs:
        return ""
    return "\n\n*Sources: " + " \u00b7 ".join((f"[{i + 1}] " if numbered else "") + source_words(f)
                                              for i, f in enumerate(fs)) + "*"


# ------------------------------------------------------------------------------------------------- employees' side
async def sync(db) -> bool:
    """An employee's Roxxe: fetch the company brain (not the owner-only parts) from the owner's Roxxe."""
    from . import team

    c = team.info(db)
    if c.get("role") != "employee" or not c.get("joined"):
        return False
    try:
        status, data = await team.owner_post(db, "/team/brain", {"action": "view", "device_id": c["device_id"]}, timeout=10)
        if status != 200:
            return False
        db.set_setting(CACHE, {**data, "synced": time.time()})
        return True
    except Exception:  # noqa: BLE001
        return False


async def send_to_owner(db, body: dict) -> bool:
    """An employee's Roxxe: new facts or an unanswered question go to the owner's Roxxe."""
    from . import team

    c = team.info(db)
    if c.get("role") != "employee" or not c.get("joined"):
        return False
    try:
        status, _ = await team.owner_post(db, "/team/brain", {**body, "device_id": c["device_id"]}, timeout=10)
        return status == 200
    except Exception:  # noqa: BLE001
        return False


def door(db, auth: str, body: dict) -> tuple[int, dict]:
    """The owner's Roxxe answering an employee's: the brain to copy, new facts, unanswered questions."""
    from . import hub, team

    me = hub.member_of(db, auth, body.get("device_id"))
    if not me:
        return 403, {"detail": "Not on this team."}
    name = (team.info(db).get("members") or {}).get(me, {}).get("name", "A team member")
    a = body.get("action")
    if a == "view":
        fs = [{k: f.get(k) for k in ("id", "sec", "text", "src", "by", "at", "conf", "status", "confirmed")}
              for f in facts(db, "employee") if f.get("status") != "removed"]
        return 200, {"facts": fs, "company": _company(db)}
    if a == "teach":
        n = 0
        for it in (body.get("facts") or [])[:30]:
            if isinstance(it, dict) and add_fact(db, str(it.get("sec") or ""), str(it.get("text") or ""),
                                                 src=str(it.get("src") or "employee"), by=name, conf=2):
                n += 1
        return 200, {"ok": True, "added": n}
    if a == "asked":
        log_gap(db, str(body.get("q") or "")[:300], name)
        return 200, {"ok": True}
    return 400, {"detail": "Unknown action."}


async def teach(orch, items: list[dict], src: str = "owner", by: str = "") -> int:
    """New facts from this Roxxe's person: straight in on the owner's Roxxe; sent over on an employee's."""
    db = orch.deps.db
    if _role(db) == "employee":
        ok = await send_to_owner(db, {"action": "teach", "facts": [{**i, "src": src} for i in items]})
        if not ok:
            return 0
        await sync(db)
        db.set_setting("taught_n", int(db.get_setting("taught_n", 0) or 0) + len(items))
        return len(items)
    n = sum(1 for i in items if add_fact(db, i.get("sec", ""), i.get("text", ""), src=src, by=by, conf=3 if src == "owner" else 2))
    return n


# ------------------------------------------------------------------------------------------------- the chat side
_sessions: dict[int, dict] = {}  # conversation -> a talk in progress (the owner's interview, or teaching a topic)
INTERVIEW_RE = re.compile(
    r"\b(?:interview\s+me|(?:let'?s\s+)?(?:talk|chat)\s+about\s+(?:my|our|the)\s+(?:company|business)|"
    r"teach\s+(?:you|roxxe)\s+(?:about\s+)?(?:my|our|the)\s+(?:company|business)|learn\s+(?:about\s+)?(?:my|our)\s+"
    r"(?:company|business)|(?:start|begin|continue)\s+(?:the|my|our)\s+(?:company\s+)?(?:interview|brain\s+(?:talk|call)))\b", _I)
TOPIC_RE = re.compile(r"^(?:(?:ok(?:ay)?|hey)[, ]+)?(?:let\s+me\s+)?teach\s+(?:you|roxxe)\s+(?:about|how\s+to|how\s+we)\s+"
                      r"(?P<t>.{3,80}?)[.!?]*$", _I)
REMEMBER_CO = re.compile(r"^(?:please\s+)?(?:remember|note|save)\s+(?:this\s+)?(?:for|about)\s+(?:the|our|my)\s+"
                         r"(?:company|business|team)\s*[:,-]?\s*(?P<t>.{4,})$|^(?:company\s+(?:fact|note)|for\s+the\s+"
                         r"(?:company|team))\s*[:,-]\s*(?P<t2>.{4,})$", _I | re.S)
RESEARCH_RE = re.compile(r"^(?:please\s+)?(?:research|study|look\s+up|read)\s+(?:my|our|the)\s+(?:company|business|"
                         r"website|site)(?:'s\s+website)?(?:\s+(?:at|on))?\s*(?P<u>\S+\.\S+)?[.!]*$|^our\s+website\s+is\s+"
                         r"(?P<u2>\S+\.\S+?)[.!]*$", _I)
IDEAS_RE = re.compile(r"^(?:give\s+me\s+|any\s+|got\s+any\s+|i\s+need\s+)?(?:some\s+)?(?:new\s+)?ideas\s+(?:for|to\s+grow)\s+"
                      r"(?:my|our|the)\s+(?:company|business|shop)\??$|^(?:how\s+can\s+(?:i|we)\s+grow\s+(?:my|our|the)\s+"
                      r"(?:company|business))\??$", _I)
KNOWS_RE = re.compile(r"^(?:what\s+do\s+you\s+know\s+about\s+(?:my|our|the)\s+(?:company|business)|(?:show\s+(?:me\s+)?)?"
                      r"(?:the\s+)?company\s+brain|how\s+much\s+do\s+you\s+know\s+about\s+(?:us|my\s+company|our\s+company))\??$", _I)
TOUR_RE = re.compile(r"^(?:show\s+me\s+around|give\s+me\s+(?:a|the)\s+tour|tell\s+me\s+about\s+(?:the|this|our)\s+"
                     r"(?:company|business|place)|what\s+should\s+i\s+know(?:\s+about\s+(?:the|this|our)\s+(?:company|job|"
                     r"place))?|i'?m\s+new(?:\s+here)?|(?:start\s+)?(?:my\s+)?onboarding)[.!?]*$", _I)
EXAMPLE_RE = re.compile(r"^(?:save|keep|add)\s+(?:this|that|it)\s+(?:as\s+(?:a\s+)?)?(?:(?:great|good|team|company)\s+)?"
                        r"example(?:\s+for\s+the\s+team)?[.!]*$", _I)
CAPTURE_RE = re.compile(r"^(?:ask|get)\s+(?P<who>[a-z][a-z'-]+)\s+to\s+teach\s+(?:you|roxxe)\s+(?:about\s+|how\s+to\s+)?"
                        r"(?P<t>.{3,80}?)[.!]*$|^capture\s+(?:what|everything)\s+(?P<who2>[a-z][a-z'-]+)\s+knows"
                        r"(?:\s+about\s+(?P<t2>.{3,80}?))?[.!]*$|^(?P<who3>[a-z][a-z'-]+)\s+is\s+(?:leaving|quitting|going\s+on\s+leave)"
                        r"[.!]*$", _I)
STOP_TALK = re.compile(r"^(?:ok(?:ay)?[, ]+)?(?:stop|pause|end|finish|that'?s\s+(?:all|enough)(?:\s+for\s+now)?|done|"
                       r"bye|goodbye|end\s+(?:the\s+)?(?:call|talk|interview)|stop\s+(?:the\s+)?(?:interview|call|talk)|"
                       r"let'?s\s+stop|talk\s+later)[.!]*$", _I)
SKIP_RE = re.compile(r"^(?:skip(?:\s+(?:it|that|this(?:\s+one)?))?|next(?:\s+question)?|pass|i\s+don'?t\s+know|not\s+sure|"
                     r"no\s+idea|doesn'?t\s+apply|n/?a)[.!]*$", _I)
_COMPANY_Q = re.compile(r"\b(?:our|we|us|here|this\s+(?:company|place|shop|store)|the\s+(?:company|shop|store|office|team)|"
                        r"policy|procedure|customers?|manager|boss)\b", _I)
_QUESTION = re.compile(r"\?\s*$|^\s*(?:what|when|where|who|whom|which|why|how|do|does|did|can|could|should|is|are|was|were|"
                       r"will|would|may)\b", _I)


PROBES = {  # a very short answer to these gets one follow-up, like a good interviewer
    "refunds": "How many days do they have, do they need the receipt, and is it money back or store credit?",
    "prices": "Can you give me two or three real examples with the price?",
    "people": "Who are they by name, and what should staff go to each of them for?",
    "orders": "What's the very first step, who does it, and how does the customer know it's ready?",
    "complaints": "What should an employee say or do when that happens?",
    "problems": "Can you give me one real example, and how it got fixed?",
    "open": "What's the one step people forget?", "custom": "How much notice do you need, and who approves it?",
    "cancel": "Is there a deadline or a fee?", "payment": "How much is the deposit, and when is the rest due?",
    "staffrules": "What happens if someone breaks one?", "goals": "What number would tell you that you made it?",
    "worry": "How often does it happen, and what does it cost you?"}


def _q_by_id(db, qid: str) -> tuple:
    """(id, section, label, question) for a standard question, a deeper one, or one the team asked."""
    if qid in Q:
        return Q[qid]
    s = _store(db)
    if qid.startswith("gap"):
        g = next((g for g in s["gaps"] if f"gap{g['id']}" == qid), None)
        if g:
            return qid, guess_section(g["q"]), "", "Someone on your team asked me: \u201c" + g["q"] + "\u201d What should I tell them?"
    d = next((d for d in s["deep_q"] if d["id"] == qid), None)
    return (qid, d["sec"], d["q"].rstrip("? "), d["q"]) if d else (qid, "overview", "", "")


def _next_q(db) -> tuple | None:
    """The next interview question: the weakest section first, owner-only last."""
    s = _store(db)
    asked = set(s["asked_q"])
    cov = {x["key"]: x["pct"] for x in coverage(db)["sections"]}
    for g in sorted(s["gaps"], key=lambda g: -g.get("n", 1)):  # what the team already needed to know comes first
        if not g.get("done") and f"gap{g['id']}" not in asked:
            return _q_by_id(db, f"gap{g['id']}")
    left = [q for q in QUESTIONS if q[0] not in asked]
    if not left:
        deep = next((q for q in s["deep_q"] if q["id"] not in asked), None)
        return _q_by_id(db, deep["id"]) if deep else None
    order = {q[0]: i for i, q in enumerate(QUESTIONS)}
    left.sort(key=lambda q: (cov.get(q[1], 0) >= 100, order[q[0]]))
    return left[0]


def _mark_asked(db, qid: str) -> None:
    s = _store(db)
    if qid not in s["asked_q"]:
        s["asked_q"].append(qid)
        _save(db, s)


def _ask(db, q: tuple, first: bool = False) -> str:
    return q[3].replace("{company}", _company(db))


def _me(db) -> str:
    from . import team

    return team.info(db).get("your_name") or ""


def _tidy(orch, text: str, label: str, replace: list[int]) -> None:
    """Tidy an answer into clean facts after the talk's next question is on screen: one at a time, never in the way
    of somebody's question (the answer itself is already saved as it was said)."""
    async def run():
        from . import companystudy, quiet

        if quiet.resting():
            return
        lock = orch.__dict__.setdefault("_tidy_lock", asyncio.Lock())
        async with lock:
            for _ in range(3):
                await asyncio.sleep(6)
                if await companystudy._yielding(orch, refine(orch, text, label=label, src="interview", by=_me(orch.deps.db),
                                                             replace=replace)) is not None:
                    return
    orch._spawn(run())


async def handle(orch, text: str, conv, send) -> "object | None":
    """Company Brain commands and questions. Returns a Reply, or None (not about the company brain)."""
    from . import business, team
    from .orchestrator import Reply

    db = orch.deps.db
    c = team.info(db)
    role = c.get("role")
    if not role or not business.is_on(db):
        return None
    conv = conv or 0
    t = (text or "").strip()
    owner = role == "owner"
    company = c.get("company_name") or "your company"

    # a talk in progress: every message is an answer, until "stop"
    sess = _sessions.get(conv)
    if sess and time.time() - sess["at"] > 3600:
        _sessions.pop(conv, None)
        sess = None
    if sess:
        sess["at"] = time.time()
        if STOP_TALK.match(t):
            _sessions.pop(conv, None)
            cov = coverage(db, "owner" if owner else "employee")
            return Reply(f"Great talk. I saved {sess['saved']} thing{'s' if sess['saved'] != 1 else ''} about {company}. "
                         f"The Company Brain is **{cov['score']}% complete** ({cov['facts']} facts). Say \u201cinterview me\u201d "
                         "any time to keep going, or see it all in **Company Brain**.")
        if sess["kind"] == "interview":
            qid = sess["q"]
            if not SKIP_RE.match(t):
                saved = add_answer(db, qid, t, by=_me(db))
                sess["saved"] += len(saved)
                if saved and len(t.split()) >= 8:  # (a short answer is already a clean fact)
                    _tidy(orch, t, _ask(db, _q_by_id(db, qid)), [f["id"] for f in saved])
                if qid in PROBES and len(t.split()) <= 6 and sess.get("probed") != qid:
                    sess["probed"] = qid
                    return Reply(f"Got it. {PROBES[qid]}")
            _mark_asked(db, qid)
            nq = _next_q(db)
            if not nq:
                _sessions.pop(conv, None)
                return Reply(f"That's every question I had. Thank you! I know {company} much better now. I'll keep "
                             "learning from your team, and I'll ask you when someone asks me something I don't know.")
            sess["q"] = nq[0]
            sess["n"] += 1
            ack = "Skipped." if SKIP_RE.match(t) else "Got it."
            return Reply(f"{ack} {_ask(db, nq)}")
        if sess["kind"] == "topic":
            i = sess["i"]
            if not SKIP_RE.match(t):
                q = TOPIC_QUESTIONS[i].format(topic=sess["topic"])
                items = [{"sec": guess_section(t, "process"), "text": f"{sess['topic'].capitalize()} \u2013 {p}"}
                         for p in _split(t)]
                n = await teach(orch, items, src="owner" if owner else "employee", by=_me(db))
                sess["saved"] += n
            sess["i"] = i + 1
            if sess["i"] >= len(TOPIC_QUESTIONS):
                _sessions.pop(conv, None)
                who = "" if owner else " Your manager can see what you taught me."
                return Reply(f"Thank you! I saved what you know about {sess['topic']}, so anyone on the team can ask me "
                             f"now.{who}")
            return Reply(f"{'Skipped.' if SKIP_RE.match(t) else 'Got it.'} {TOPIC_QUESTIONS[sess['i']].format(topic=sess['topic'])}")

    if INTERVIEW_RE.search(t) and not TOPIC_RE.match(t):
        if not owner:
            return Reply("The company interview is for the owner. You can teach me what you know: say \u201cteach "
                         "Roxxe about\u201d and a topic (like \u201cteach Roxxe about closing the shop\u201d).")
        nq = _next_q(db)
        if not nq:
            from . import companystudy

            orch._spawn(companystudy.deep_questions(orch))  # new, deeper ones for next time
            s = _store(db)
            s["asked_q"] = []  # every question asked: go round again for anything new
            _save(db, s)
            nq = _next_q(db)
        _sessions[conv] = {"kind": "interview", "q": nq[0], "at": time.time(), "saved": 0, "n": 1}
        cov = coverage(db)
        intro = ("Let's build " + company + "'s Company Brain. I'll ask one question at a time and remember every "
                 "answer, so your whole team can ask me anything. Say \u201cskip\u201d to skip one, \u201cstop\u201d to finish. "
                 "(Press the mic and talk if you like: I'll keep listening until you say \u201cend the call\u201d.)"
                 if cov["facts"] < 5 else
                 f"Let's keep going. I know {cov['facts']} things about {company} ({cov['score']}% complete).")
        return Reply(f"{intro}\n\n**{_ask(db, nq)}**")

    m = TOPIC_RE.match(t)
    if m:
        topic = m.group("t").strip().rstrip("?")
        topic = re.sub(r"^(?:the|our|my)\s+", "", topic, flags=_I)
        _sessions[conv] = {"kind": "topic", "topic": topic, "i": 0, "at": time.time(), "saved": 0}
        return Reply(f"Teach me about **{topic}**. Four quick questions; say \u201cskip\u201d to skip one.\n\n"
                     f"{TOPIC_QUESTIONS[0].format(topic=topic)}")

    m = REMEMBER_CO.match(t)
    if m:
        fact = (m.group("t") or m.group("t2") or "").strip()
        if _secret(fact):
            return Reply("I don't save passwords, card numbers or ID numbers in the Company Brain. Keep those in a "
                         "password manager.")
        n = await teach(orch, [{"sec": guess_section(fact), "text": fact}], src="owner" if owner else "employee", by=_me(db))
        if not n:
            return Reply("I couldn't reach your company's Roxxe to save that. Try again on the office Wi-Fi.")
        return Reply("Saved to the Company Brain. Everyone on the team can ask me about it now." if owner else
                     "Saved to the Company Brain for the whole team. Your manager will see it and can confirm it.")

    m = CAPTURE_RE.match(t)
    if m and owner:
        who = (m.group("who") or m.group("who2") or m.group("who3") or "").lower()
        topic = (m.group("t") or m.group("t2") or "").strip()
        member = next(((did, x) for did, x in (c.get("members") or {}).items() if x["name"].lower().split()[0] == who), None)
        if not member:
            return Reply(f"I couldn't find {who.title()} on your team. Check the name in **Control Center**.")
        did, x = member
        topics = [topic] if topic else _role_topics(x.get("job_role", ""))
        from . import hub

        for tp in topics:
            await hub.local(db, {"action": "task", "to": did, "kind": "task", "text": f"Teach Roxxe: {tp}",
                                 "ask": f"teach Roxxe about {tp}"})
        first = x["name"].split()[0]
        return Reply(f"Done. {first} has {len(topics)} task{'s' if len(topics) != 1 else ''} to teach me: "
                     + ", ".join(f"**{tp}**" for tp in topics) + f". Each is a short chat. What {first} knows stays in the "
                     "Company Brain, even if they leave.")

    m = RESEARCH_RE.match(t)
    if m and owner:
        url = (m.group("u") or m.group("u2") or "").strip().rstrip(".")
        s = _store(db)
        if not url and not s["research"].get("url"):
            return Reply("What's your website address? Say \u201cour website is sweetcrumbs.com\u201d.")
        orch._spawn(research(orch, url))
        return Reply("I'm reading your website now, only your website. It takes a few minutes. "
                     "Watch it happen in **Company Brain**; I'll file every fact with where it came from.")

    if IDEAS_RE.match(t) and owner:
        if len(facts(db)) < 3:
            return Reply("I need to know your business a bit first. Say \u201cinterview me\u201d and we'll talk for a few "
                         "minutes, then I'll have ideas.")
        new = await ideas(orch)
        if not new:
            return Reply("I couldn't come up with ideas right now. Try again in a minute.")
        groups = {"customers": "To win and keep customers", "time": "To save your team time", "money": "To make more money"}
        out = [f"Ideas for {company}, from what I know about it:"]
        for k, label in groups.items():
            out += ["", f"**{label}**"] + [f"- {i['text']}" for i in new if i["kind"] == k]
        return Reply("\n".join(out) + "\n\nThey're saved in **Company Brain \u2192 Ideas**.")

    if KNOWS_RE.match(t):
        cov = coverage(db, "owner" if owner else "employee")
        if not cov["facts"]:
            return Reply(f"I don't know anything about {company} yet. " + ("Say \u201cinterview me\u201d: a few minutes of "
                         "talking and I'll know the basics." if owner else "Your manager can teach me, and so can you: "
                         "\u201cremember for the company: ...\u201d."))
        lines = [f"I know **{cov['facts']} things** about {company} ({cov['score']}% complete):", ""]
        lines += [f"- {x['label']}: {x['facts']}" for x in cov["sections"] if x["facts"]]
        if cov["weakest"]:
            lines += ["", "I know least about: " + ", ".join(x["label"].lower() for x in cov["weakest"]) + "."]
        return Reply("\n".join(lines))

    if TOUR_RE.match(t):
        return Reply(tour(db))

    if EXAMPLE_RE.match(t):
        row = db.one("SELECT content FROM messages WHERE conversation_id = ? AND role = 'assistant' ORDER BY id DESC LIMIT 1",
                     (conv,)) if conv else None
        if not row or len((row.get("content") or "").strip()) < 20:
            return Reply("Ask me to write something first, then say \u201csave this as a team example\u201d.")
        prev = db.one("SELECT content FROM messages WHERE conversation_id = ? AND role = 'user' ORDER BY id DESC LIMIT 1",
                      (conv,))
        what = re.sub(r"\s+", " ", (prev or {}).get("content", "") or "")[:120]
        n = await teach(orch, [{"sec": "examples", "text": f"Example of a great answer to \u201c{what}\u201d: "
                                + row["content"].strip()[:1500]}], src="example", by=_me(db))
        return Reply("Saved as a team example. When anyone asks for something like it, I'll write it this way."
                     if n else "I couldn't reach your company's Roxxe to save that. Try again on the office Wi-Fi.")

    return None


_HANDLE = re.compile(r"\bhow (?:do|should|can|would|to) ?(?:i|we|you)? ?(?:handle|deal with|calm|talk to|respond to|help|approach|motivate|train|hire|fire|manage|improve|get more|say no)\b|"
                     r"\b(?:what'?s|what is|what are|whats|is there) (?:a |an |some |the )?(?:\w+ )?(?:good|nice|polite|better|best|professional|friendly|kind)\w* (?:\w+ )?(?:reply|replies|response|answer|way|email|message|thing)\b", _I)


def companyfind_sure(db, t: str, viewer: str) -> str:
    from . import companyfind

    return companyfind.find(facts(db, viewer), t)[0]


async def ask(orch, text: str, conv) -> "object | None":
    """A question about the company: answered from the Company Brain, with sources. None when it isn't one."""
    from . import business, team
    from .orchestrator import Reply

    db = orch.deps.db
    c = team.info(db)
    if not c.get("role") or not business.is_on(db):
        return None
    t = _WRAPPED.sub("what is ", (text or "").strip(), count=1)  # "help me understand our refund policy": the same question
    owner = c.get("role") == "owner"
    company = c.get("company_name") or "your company"
    if _HANDLE.search(t) and not re.search(r"\bpolicy|procedure|rule|steps\b", t, _I) and companyfind_sure(db, t, "owner" if owner else "employee") != "sure":
        return None  # "how do I handle a customer yelling at me?": advice, unless the company wrote down how it does it
    if (_QUESTION.search(t) or _ASKS.search(t)) and (3 if not _ITEM_PRICE.search(t) else 2) <= len(t.split()) <= 40 \
            and not _UPSET.search(t) and (not _ADVICE.search(t) or _WHAT_TO_DO.search(t)):
        if not owner and time.time() - float((db.get_setting(CACHE, None) or {}).get("synced") or 0) > 300:
            await sync(db)  # a fresh copy of the company's knowledge first (quick, on the office Wi-Fi)
        viewer = "owner" if owner else "employee"
        from . import companyfind

        known = facts(db, viewer)
        sure, _ = companyfind.find(known, t)
        # it's about the company: "we", "our", "a customer"..., or it uses the business's own words ("how much is carpet
        # cleaning?" at a cleaning company)
        at_work = sure != "none" and bool(_AT_WORK.search(t))  # an allergy, damage, who to call: show what the company said
        about_us = at_work or bool(_COMPANY_Q.search(t)) or bool(stems(company) & stems(t))
        ours = about_us or ((sure == "sure" or (sure != "none" and _ITEM_PRICE.search(t))) and not (companyfind.foreign(known, t) - {"cheapest", "price", "prices"}))  # not "how do I cancel Netflix?"
        if not _general(t) and ours and sure != "none":
            text_out, used = await answer(orch, t, viewer)
            if text_out:
                from . import workkit

                if sure == "sure":
                    workkit.count(db, "question")  # a question answered without asking a manager
                elif owner:
                    log_gap(db, t, _me(db))  # not certain: on the owner's list, so next time it's a real answer
                else:
                    await send_to_owner(db, {"action": "asked", "q": t})
                    text_out += "\n\nI've asked your manager to teach me the exact answer."
                if not owner:
                    team.mark_step(db, "ask")  # the "ask a question about work" step of an employee's first day
                return Reply(text_out + sources_block(used))
        if not about_us and _ITEM_PRICE.search(t) and not _general(t):
            # never let the AI invent a price someone could give to a customer
            log_gap(db, t, _me(db)) if owner else await send_to_owner(db, {"action": "asked", "q": t})
            return Reply("I don't have a price for that at " + company + ". " + ("Tell me and I'll remember it for the whole "
                         "team: \u201cremember for the company: ...\u201d." if owner else "Check with your manager before you "
                         "give anyone a number.") + " (If you didn't mean " + company + ", ask again with \u201cin general\u201d.)")
        if about_us and not _general(t) and not _WHAT_TO_DO.search(t):
            from . import rulebook, rulesense

            near = rulesense.related(rulebook.all_rules(db), t)
            if near and rulesense.PERMISSION.search(t):  # (never "I know of no rule" with one right there)
                return Reply(f"The closest company rule I know is: \u201c{near[0]['text'].rstrip('.')}.\u201d It doesn't say anything else about that."
                             + ("" if owner else " If you're not sure, ask your manager first."))
            if rulesense.PERMISSION.search(t) and re.search(r"\b(?:can|may|could|allowed|ok(?:ay)?)\b", t, _I) and not re.match(r"^\W*(?:what|who|where|when|how|which)\b", t, _I):
                return Reply("I don't know of any company rule about that, for or against. " + (  # (never a made-up yes)
                    "If you want one, say \u201cnew rule: ...\u201d and every Roxxe on your team will follow it." if owner else "If you're not sure, ask your manager first."))
            if owner:
                log_gap(db, t, _me(db))
                return Reply("I don't know that about " + company + " yet. Tell me and I'll remember it for the "
                             "whole team: \u201cremember for the company: ...\u201d. (It's on your list in **Company Brain** too.)")
            ok = await send_to_owner(db, {"action": "asked", "q": t})
            return Reply("I don't know that about " + company + " yet." + (" I've asked your manager to teach me, "
                         "so I'll know next time." if ok else "") + " If you find out, say \u201cremember for the "
                         "company: ...\u201d and I'll know it for everyone.")
    return None


# "how should we price catering?" wants advice (the AI answers it, with the company facts beside the question), not a
# lookup in the brain
_WHAT_TO_DO = re.compile(r"\bwhat (?:should|do) (?:i|we|they) (?:do|say|tell|check|bring|wear|charge)\b", _I)  # the company knows
_WRAPPED = re.compile(r"^(?!.*\bremind\b.*\b(?:at \d|tomorrow|tonight|in \d|on (?:mon|tues|wednes|thurs|fri|satur|sun)day|later)\b)\W*(?:(?:hey|ok|hi|roxxe|please)[,\s]+)*(?:(?:can|could|would|will) (?:you|u) )?(?:please )?(?:help me (?:to )?(?:understand|with understanding|remember)|explain(?: to me)?|"
                      r"tell me(?: about| again)?|remind me (?:about|of|what)|walk me through|refresh me on|break down|go over|i (?:do ?n'?t|dont) (?:get|understand)|i'?m (?:confused|not sure) about|"
                      r"clarify|what'?s the deal with|what about|i need to know(?: about)?)\s+(?=(?:what |how )?(?:our|the (?:company|shop|store)(?:'s)?|the \w+ (?:policy|rules?|hours|prices?)|we)\b)(?:what |how )?", _I)
_ADVICE = re.compile(r"\b(?:should|ideas?|tips?|suggest\w*|recommend\w*|best\s+way|improve|grow|increase|"
                     r"get\s+more|help\s+me|write|draft|make\s+me|plan\s+(?:a|an|my|our|the|for|out)|strategy|advice|better)\b", _I)
_AT_WORK = re.compile(r"\ballerg\w+|\b(?:guarantee|warranty|emergency)\b|\bwho (?:do|should|can) (?:i|we) (?:call|tell|contact|ask|text|email)\b|"
                      r"\bi(?:'ve| have)? (?:damaged|broke|broken|scratched|spilled)\b|\bis locked\b|\bhow much notice\b|"
                      r"\bdo i get\b|\bdo i do first\b|\bmy shift\b", _I)
_ASKS = re.compile(r"\b(?:what|who|where|when|how|which|whats|whos|wheres|hows)\b|\bprice (?:of|for)\b|\bany (?:discount|deal)|"
                   r"\bcustomers? (?:says?|said|wants?|asked|is asking|told)\b", _I)
_UPSET = re.compile(r"\b(?:angry|mad|upset|furious|unhappy|yelling|complain\w*|rude)\b.{0,80}\bwhat (?:should|do|can|would) (?:i|we) (?:say|write|tell|reply|respond)\b", _I)
_ITEM_PRICE = re.compile(r"\bprices?\s*\??\s*$|\bcheapest\b|\bhow much (?:is|are|for|would|do we charge)\b|\bhow much (?:does|do) .+ cost\b|\b(?:price|cost) (?:of|for)\b", _I)
_GENERAL = re.compile(r"\b\d+\s+(?:\w+\s+){1,3}(?:at|for|x)\s+\$?\d+(?:\.\d+)?\s*(?:dollars\s+|bucks\s+)?(?:each|a|an|per|apiece)\b|\d\s*%\s+of\s+\$?\d|\d\s*[-+*/x\u00d7]\s*\d|\bin general\b|\bon average\b|\b(?:my|this) (?:desktop|mac|computer|laptop|screen|"
                      r"files?|downloads|calendar|email|inbox)\b|\b(?:weather|news|capital\s+of|recipe|translate|spell|define|meaning\s+of|calculate|convert|"
                      r"how\s+(?:do|can)\s+i\s+(?:use|open|turn|make|change)\s+(?:my\s+)?(?:mac|computer|excel|word|gmail|email\s+app))\b", _I)


def _general(t: str) -> bool:
    return bool(_GENERAL.search(t))


def _role_topics(role: str) -> list[str]:
    return {
        "Sales": ["finding and closing new customers", "handling the hardest objections", "our best repeat customers"],
        "Customer service": ["handling upset customers", "the questions customers ask most", "refunds and fixes"],
        "Marketing": ["what works on our social media", "our promotions and their results", "our brand and tone"],
        "Admin and office": ["invoices and payments", "scheduling and bookings", "where important files live"],
        "Operations": ["opening and closing", "ordering from suppliers", "what goes wrong and the fixes"],
        "Tech and IT": ["our computers and accounts", "our website and software", "fixing common tech problems"],
        "Finance and bookkeeping": ["the monthly books", "paying bills and suppliers", "getting customers to pay"],
        "HR and hiring": ["hiring new people", "onboarding new hires", "staff rules and time off"],
    }.get(role, ["your job, step by step", "what goes wrong and how you fix it", "tips for someone new"])


def tour(db) -> str:
    """A new team member's quick tour of the company, from the Company Brain (instant)."""
    company = _company(db)
    fs = facts(db, "owner" if _role(db) == "owner" else "employee")
    if not fs:
        return (f"Welcome to {company}! I don't know much about how things work here yet. Ask your manager, and when you "
                "learn something useful, say \u201cremember for the company: ...\u201d so the next person knows it too.")

    def top(sec, n):
        return sorted([f for f in fs if f["sec"] == sec], key=lambda f: (-f.get("conf", 1), -f.get("uses", 0)))[:n]
    parts = [f"Welcome to **{company}**! Here's the quick tour."]
    for sec, title, n in [("overview", "The basics", 3), ("offer", "What we sell", 3), ("team", "Who's who", 3),
                          ("policies", "Rules to know", 4), ("process", "How things are done", 3), ("voice", "How we talk", 2)]:
        got = top(sec, n)
        if got:
            parts += ["", f"**{title}**"] + [f"- {f['text'][:220]}" for f in got]
    parts += ["", "Ask me anything about the company any time (\u201cwhat's our refund policy?\u201d). Want to practice? "
              "Say \u201cpractice with a customer\u201d."]
    return "\n".join(parts)


def handbook_sync(db) -> int:
    """The owner's handbook pages become Company Brain facts (updated when a page changes, retired when it's deleted)."""
    from . import hub

    if _role(db) != "owner":
        return 0
    pages = hub._store(db)["handbook"]
    s = _store(db)
    current = {f"handbook: {p['title'][:60]}": p for p in pages}
    seen = set(s.get("handbook_seen", []))
    n = 0
    for f in s["facts"]:  # a page deleted or changed: its old facts go
        src = f.get("src") or ""
        if src.startswith("handbook: ") and f.get("status") != "removed":
            p = current.get(src)
            if not p or f.get("hb_ts") != p.get("ts"):
                f["status"] = "removed"
                seen.discard(f"{src}@{f.get('hb_ts')}")
    _save(db, s)
    for src, p in current.items():
        stamp = f"{src}@{p.get('ts')}"
        if stamp in seen:
            continue
        for part in _split(p["text"])[:20]:
            f = add_fact(db, guess_section(p["title"] + " " + part), f"{p['title']}: {part}", src=src, conf=3)
            if f:
                st = _store(db)
                for x in st["facts"]:
                    if x["id"] == f["id"]:
                        x["hb_ts"] = p.get("ts")
                _save(db, st)
                n += 1
        st = _store(db)
        st["handbook_seen"] = ([x for x in st.get("handbook_seen", []) if x in seen] + [stamp])[-300:]
        _save(db, st)
    return n
