"""Roxxe for Business: the company's rules, its training program and the team's workflows.

- **Rules**: the owner writes the company's rules ("Never offer more than 10% off without a manager"). Every Roxxe on
  the team follows them when it writes or answers (hub.company_rules), and **reminds** the person when what they ask
  for, or what Roxxe wrote for them, would break one (watch(), after the answer, so the first words stay fast). They
  can also say "check my screen against our rules".
- **Training program**: the owner pastes or uploads their training material (or just uses the rules and what the
  Company Brain knows). Roxxe turns it into short modules, each a few points and two quiz questions, using only that
  material. New employees take it in the chat ("start my training"), one module at a time; the owner sees who
  finished what (counts and scores only).
- **Team workflows**: a manager shows Roxxe a task once ("watch me send a quote", recorder.py on the Mac) and shares
  it. Every employee's Roxxe gets it: "show me how to send a quote" points at each step, "do send a quote" does it.

Everything lives on the owner's Roxxe (the Team Hub store) and reaches employees' Roxxes over the office Wi-Fi with
the rest of the Hub. Nothing goes to the internet.
"""
from __future__ import annotations

import json
import logging
import re
import time

from . import hub, team
from . import rulesense

log = logging.getLogger("click.rulebook")
_I = re.I
PROGRESS = "training_progress"     # this person's own results: {module id: {"at", "score", "of"}}
SESSION_S = 3600
MAX_RULES = 60
MAX_MODULES = 8
REMINDED = "rule_reminders"        # how many reminders this Roxxe gave (counts only, for the owner's report)

_sessions: dict[int, dict] = {}    # conversation -> the training module in progress
_building: dict[str, bool] = {}


# --------------------------------------------------------------------------------------------------------- storage
def _owner(db) -> bool:
    return team.info(db).get("role") == "owner"


def _data(db) -> dict:
    """The rulebook, training and workflows: the owner's own store, or an employee's last copy from the owner."""
    if _owner(db):
        s = hub._store(db)
    else:
        s = db.get_setting(hub.CACHE, None) or {}
    rules = s.get("rulebook")
    if rules is None and str(s.get("rules") or "").strip():  # the earlier free-text rules become a list
        rules = [{"id": i + 1, "text": t, "at": 0} for i, t in enumerate(split_rules(s["rules"]))]
    return {"rules": list(rules or []), "training": dict(s.get("training") or {}),
            "workflows": list(s.get("workflows") or [])}


def _save(db, **parts) -> None:
    s = hub._store(db)
    if "rules" in parts:
        s["rulebook"] = parts["rules"][:MAX_RULES]
        s["rules"] = "\n".join(f"- {r['text']}" for r in s["rulebook"])  # what every Roxxe follows (hub.company_rules)
    if "training" in parts:
        s["training"] = parts["training"]
    if "workflows" in parts:
        s["workflows"] = parts["workflows"]
    hub._save(db, s)


def split_rules(text: str) -> list[str]:
    out = []
    for ln in re.split(r"\n+|(?<=[.!])\s+(?=[A-Z])", str(text or "")):
        ln = re.sub(r"^\s*(?:[-*\u2022]|\d+[.)])\s*", "", ln).strip()
        if len(ln) >= 4:
            out.append(ln[:300])
    return out[:MAX_RULES]


def rules(db) -> list[dict]:
    return _data(db)["rules"]


def add_rules(db, text: str) -> list[dict]:
    rs = rules(db)
    have = {r["text"].lower() for r in rs}
    nid = max([r["id"] for r in rs] or [0])
    for t in split_rules(text):
        t = rulesense.tidy(t)
        if t.lower() not in have:
            nid += 1
            rs.append({"id": nid, "text": t, "at": time.time()})
            have.add(t.lower())
    _save(db, rules=rs)
    return rs


def edit_rule(db, rid: int, text: str) -> bool:
    rs = rules(db)
    for r in rs:
        if r["id"] == rid and len(text.strip()) >= 4:
            r["text"] = text.strip()[:300]
            _save(db, rules=rs)
            return True
    return False


def remove_rule(db, rid: int) -> bool:
    rs = rules(db)
    keep = [r for r in rs if r["id"] != rid]
    if len(keep) == len(rs):
        return False
    _save(db, rules=keep)
    return True


# ------------------------------------------------------------------------------------------------ rule reminders
_STOP = {"the", "a", "an", "and", "or", "to", "of", "for", "in", "on", "at", "with", "our", "we", "you", "your", "is",
         "are", "be", "it", "that", "this", "any", "all", "never", "always", "not", "no", "do", "dont", "don't", "must",
         "should", "without", "from", "by", "as", "than", "more", "less", "every", "each", "only", "can", "will", "us"}


def _words(text: str) -> set[str]:
    out = set()
    for w in re.findall(r"[a-z0-9%$]+", (text or "").lower()):
        if w in _STOP or len(w) < 3 and not re.match(r"\d", w):
            continue
        out.add(w[:-1] if w.endswith("s") and len(w) > 4 else w)
    return out


def candidates(rs: list[dict], text: str) -> list[dict]:
    """Rules that share a real word with the text (the only ones worth asking the AI about)."""
    have = _words(text)
    nums = bool(re.search(r"\d", text or ""))
    out = []
    for r in rs:
        rw = _words(r["text"])
        if rw & have or (nums and re.search(r"\d|%|percent|discount|price|refund", r["text"], _I)
                         and re.search(r"%|percent|off\b|discount|price|refund|\$", text or "", _I)):
            out.append((len(rw & have), r))
    return [r for _, r in sorted(out, key=lambda x: -x[0])][:8]  # the closest rule first


_not_about: dict = {}  # rule -> the last question it turned out not to be about
_new_rule: dict = {}  # a rule someone stated in the chat, waiting for their yes


JUDGE = """You check work messages against a company's rules.

Company rules:
{rules}

What the employee asked for:
{asked}

What was written for them:
{wrote}

Would sending or doing this break one of the rules above? Only say yes when it clearly does (for example a rule says
"never more than 10% off" and the message offers 20% off). Asking a question about a rule is not breaking it.
Reply with JSON only: {{"broken": [rule numbers], "why": "one short sentence"}}"""


def _broken_by_rules(rs: list[dict], text: str) -> list[dict]:
    """Plain checks that need no AI: a number over a limit the rule sets ("no more than 10%")."""
    out = []
    text = re.sub(r"\bhalf[- ](?:off|price)\b", "50% off", text or "", flags=_I)
    for r in rs:
        if re.search(r"\bexact\b.*\btimes?\b", r["text"], _I) and re.search(
                r"\bexactly (?:at )?\d|\b(?:arrive|be there|come|see you|show up)\b[^.!?\n]{0,25}\bat (?:exactly )?\d{1,2}(?::\d\d)?\b"
                r"(?!\s*(?:-|to|and|\u2013))", text, _I):
            out.append(r)
            continue
        m = re.search(r"(?:no\s+more\s+than|no\s+(?:[a-z]+\s+){1,3}(?:over|above|(?:of\s+)?more\s+than|bigger\s+than|higher\s+than)|not?\s+(?:over|above|more\s+than)|max(?:imum)?(?:\s+of)?|up\s+to|"
                      r"never\s+(?:give|offer)\s+(?:more\s+than|over))\s*\$?(\d+(?:\.\d+)?)\s*(%|percent|dollars?)?",
                      r["text"], _I)
        if not m:
            continue
        limit, pct = float(m.group(1)), bool(m.group(2) and m.group(2).lower() in ("%", "percent"))
        pat = r"(\d+(?:\.\d+)?)\s*(?:%|percent)" if pct else r"\$\s*(\d+(?:\.\d+)?)"
        if any(float(x) > limit for x in re.findall(pat, text or "", _I)):
            out.append(r)
    return out


_MAY = re.compile(r"\b(?:can|could|may|should|do|am)\s+(?:i|we|they|you)\b|\b(?:is|would)\s+(?:it|that|this|a|an|\d+)\b|\ballowed\b|\bok(?:ay)?\s+(?:to|if)\b|\?\s*$|"
                  r"\b(?:wants?|asking|asks|asked)\b", _I)
_OFF = re.compile(r"\bdiscounts?\b|\b(?:%|percent)\s*(?:off)?|\bhalf[- ](?:off|price)\b|\boff\b", _I)


def all_rules(db) -> list[dict]:
    """The rulebook, plus anything in the Company Brain written as a rule ("no cold calls" in the key notes)."""
    from . import companybrain

    rs = list(rules(db))
    have = {r["text"].strip(" .").lower() for r in rs}
    try:
        for f in companybrain.facts(db, "owner" if _owner(db) else "employee"):
            t = str(f.get("text") or "").strip()
            if 4 <= len(t) <= 200 and not f.get("hold") and not str(f.get("src") or "").startswith("web") and t.strip(" .").lower() not in have \
                    and rulesense.read(t)["kind"] in ("no", "must"):
                rs.append({"id": 0, "text": t, "at": f.get("at") or 0})
    except Exception:  # noqa: BLE001
        log.info("rules from the company brain", exc_info=True)
    return rs


def _no(db, rule: dict, ask: bool = False) -> str:
    said = f"\u201c{rule['text'].rstrip('.')}.\u201d"
    if ask:
        return f"**Not without an OK.** The company rule is: {said}" + (" You're a manager, so you can give that OK." if _owner(db) else " Ask your manager first.")
    if _owner(db):
        return f"**No.** Your company rule is: {said} It counts for everyone. If you want to change it, that's in **Rules & Training**."
    return f"**No.** The company rule is: {said} If you think this needs an exception, ask your manager before you do it."


def _plain_verdict(db, info: dict, text: str) -> str | None:
    """"Can I cold call people?" against "no cold calls": answered from the rule itself, at once."""
    if not info.get("role"):
        return None
    got = rulesense.verdict(all_rules(db), text)
    if not got:
        return None
    v, rule = got
    if v == "must":
        return f"**Yes.** The company rule is: \u201c{rule['text'].rstrip('.')}.\u201d"
    return _no(db, rule, v == "ask")


async def judge(orch, text: str) -> str | None:
    """A rule that's partly about it ("can I grab lunch at Chipotle on my break?" and "no going out to eat"): the AI is asked one
    short thing, whether that rule forbids it, and the answer is always the company's own words."""
    db = orch.deps.db
    if not team.info(db).get("role") or not rulesense.PERMISSION.search(text or "") or len((text or "").split()) > 40:
        return None
    for r in rulesense.related([x for x in all_rules(db) if not rulesense.read(x["text"])["limit"] and rulesense.read(x["text"])["kind"] != "must"], text)[:1]:
        try:
            said = (await orch._wait_model(orch._side_check(rulesense.JUDGE.format(rule=r["text"], asked=text[:300]), 3), 12) or "").strip().upper()
        except Exception:  # noqa: BLE001 - the normal answer, with the rule beside the question
            return None
        if said.startswith("NO"):
            return _no(db, r, bool(rulesense.read(r["text"])["unless"]))
        if said.startswith("YES") or re.match(r"^\W*(?:(?:hey|ok|roxxe)[,\s]+)*(?:(?:can|could|may)\s+(?:i|we)|am\s+i\s+allowed|are\s+we\s+allowed|is\s+it\s+(?:ok|okay|fine|allowed))\b", text, _I):
            return f"Nothing against it that I know of. The closest company rule is: \u201c{r['text'].rstrip('.')}.\u201d" + (
                "" if _owner(db) else " If you're not sure, ask your manager.")
        _not_about[r["text"]] = text  # another subject: the answer that follows isn't told this rule (it said no because of it)
    return None


def note(db, text: str) -> str:
    """Rules that touch the question, said right beside it (a small model forgets the ones far above)."""
    if not team.info(db).get("role"):
        return ""
    rs = [r for r in rulesense.related(all_rules(db), text) if _not_about.get(r["text"]) != text]
    if not rs:
        return ""
    return ("Company rules about this (they come first; if the answer is in one, say it, and never say something is fine when a rule forbids it):\n"
            + "\n".join(f"- {r['text']}" for r in rs))


def may_i(db, text: str) -> str | None:
    """"Can I give 20% off?" against a rule with a limit: worked out here, never by the AI (a small model once said yes
    to 25% when the rule was 10%). None when no rule has a limit about it."""
    info = team.info(db)
    plain = _plain_verdict(db, info, text)
    if plain:
        return plain
    if not info.get("role") or not _MAY.search(text or "") or not _OFF.search(text or "") or len((text or "").split()) > 40 \
            or re.search(r"\b(?:write|draft|reply|email|post|caption)\b|\d\s*(?:%|percent)\s+of\b", text, _I):
        return None
    rs = [r for r in rules(db) if _OFF.search(r["text"]) and re.search(r"\d+(?:\.\d+)?\s*(?:%|percent)", r["text"], _I)]
    said = re.sub(r"\bhalf[- ](?:off|price)\b", "50% off", text, flags=_I)
    if not rs or not re.search(r"\d\s*(?:%|percent)", said, _I):
        return None
    broken = _broken_by_rules(rs, said)
    if broken:
        rule = broken[0]["text"].rstrip(".")
        if info.get("role") == "owner":
            return f"That goes past your own rule: \u201c{rule}.\u201d You're a manager, so it's your call, but staff would need your OK."
        return f"**Not on your own.** The company rule is: \u201c{rule}.\u201d Ask your manager before you offer it."
    limits = [r for r in rs if re.search(r"(?:no\s+more\s+than|no\s+(?:[a-z]+\s+){1,3}(?:over|above|more\s+than)|not?\s+(?:over|above|more\s+than)|max|up\s+to|never\s+(?:give|offer)\s+(?:more\s+than|over))", r["text"], _I)]
    return f"Yes, that fits the company rule: \u201c{limits[0]['text'].rstrip('.')}.\u201d" if limits else None


def quick_check(db, asked: str, wrote: str) -> list[dict]:
    """The rules that can be checked without the AI (limits, exact times): instant."""
    if not team.info(db).get("role"):
        return []
    found = _broken_by_rules(rules(db), f"{asked}\n{wrote}")[:2]
    if found:
        db.set_setting(REMINDED, int(db.get_setting(REMINDED, 0) or 0) + 1)
    return found


async def watch(orch, asked: str, wrote: str) -> list[dict]:
    """After an answer: the rules the request or Roxxe's answer would break ([] almost always, and fast)."""
    db = orch.deps.db
    if not team.info(db).get("role"):
        return []
    rs = rules(db)
    if not rs:
        return []
    text = f"{asked}\n{wrote}"
    found = _broken_by_rules(rs, text)
    cands = [r for r in candidates(rs, text) if r not in found]
    if cands and not found:
        listing = "\n".join(f"{i}. {r['text']}" for i, r in enumerate(cands, 1))
        try:
            raw = await orch._wait_model(orch._side_check(JUDGE.format(rules=listing, asked=asked[:1200],
                                                                       wrote=wrote[:1800]), 90, fmt="json"), 25)
            d = json.loads(raw or "{}")
            for n in d.get("broken") or []:
                if isinstance(n, int) and 1 <= n <= len(cands):
                    found.append({**cands[n - 1], "why": str(d.get("why") or "")[:200]})
        except Exception:  # noqa: BLE001 - no reminder rather than a wrong one
            log.info("rule check skipped", exc_info=True)
    if found:
        db.set_setting(REMINDED, int(db.get_setting(REMINDED, 0) or 0) + 1)
    return found[:2]


def reminder_text(found: list[dict]) -> str:
    """The company's own rule, word for word (the AI's reason isn't shown: it was sometimes odd or wrong)."""
    if len(found) == 1:
        return f"Company rule: \u201c{found[0]['text']}\u201d Check this before you send it."
    return "Company rules to check before you send this: " + "; ".join(f"\u201c{r['text']}\u201d" for r in found) + "."


# ---------------------------------------------------------------------------------------------- training program
def training(db) -> dict:
    t = _data(db)["training"]
    if t.get("built_at") and not t.get("starter") and t.get("quiz_v") != 2 and t.get("modules"):
        # quizzes the AI wrote before Dec 23 could have a wrong "right" answer: make them again from the lesson itself
        from . import lessons

        for m in t["modules"]:
            m["quiz"] = lessons.quiz([p for p in m.get("points") or [] if p.strip()])
        t["quiz_v"] = 2
        _save(db, training=t)
    return t


def _material(db, text: str, use_brain: bool) -> str:
    parts = [text.strip()] if text.strip() else []
    rs = rules(db)
    if rs:
        parts.append("Company rules:\n" + "\n".join(f"- {r['text']}" for r in rs))
    if use_brain:
        try:
            from . import companybrain

            fs = [f for f in companybrain.facts(db, "employee") if f.get("status") != "removed" and not f.get("hold")]
            if fs:
                parts.append("What the company told Roxxe:\n" + "\n".join(f"- {f['text']}" for f in fs[:80]))
        except Exception:  # noqa: BLE001
            pass
    return "\n\n".join(parts)[:9000]


def _sections(material: str) -> list[tuple[str, list[str]]]:
    """The material split by its own headings (or paragraphs): the plan without the AI."""
    out: list[tuple[str, list[str]]] = []
    title, lines = "", []
    for ln in material.splitlines():
        s = ln.strip()
        if not s:
            continue
        head = re.match(r"^(?:#+\s*(.+)|(.{3,60}):$|([A-Z][^.!?]{2,50}))$", s) if len(s) < 70 and not s.startswith(("-", "*", "\u2022")) else None
        if head and not re.match(r"^\d", s):
            if lines:
                out.append((title or "The basics", lines))
            title, lines = (head.group(1) or head.group(2) or head.group(3)).strip(), []
        else:
            lines += [x for x in split_rules(s)] or [s]
    if lines:
        out.append((title or "The basics", lines))
    return out


def program(text: str, rs: list[dict], brain: list[dict]) -> list[dict]:
    """The whole training program: the owner's own material first, then the Company Brain, then the rules. Every point is
    the company's own words, and every quiz answer is right by construction (lessons.py)."""
    from . import lessons

    mods = [{"title": t[:60], "points": ls[i:i + 6]} for t, ls in _sections(text) if ls
            for i in range(0, min(len(ls), 12), 6)]
    mods += lessons.from_brain(brain)
    mods = mods[:MAX_MODULES - (1 if rs else 0)]
    if rs:
        mods.append({"title": "Company rules", "points": [lessons._sentence(r["text"]) for r in rs[:10]]})
    return [{"id": i, "title": m["title"], "points": m["points"], "quiz": lessons.quiz(m["points"])} for i, m in enumerate(mods, 1)]


def _ok_quiz(q) -> dict | None:
    if not isinstance(q, dict):
        return None
    ch = [str(c).strip()[:160] for c in (q.get("choices") or []) if str(c).strip()]
    a = q.get("answer")
    if len({c.lower() for c in ch}) < len(ch):
        return None  # the same choice twice
    if not str(q.get("q") or "").strip() or len(ch) < 2 or not isinstance(a, int) or not 0 <= a < len(ch):
        return None
    return {"q": str(q["q"]).strip()[:240], "choices": ch[:4], "answer": a}


async def build(orch, text: str = "", title: str = "", use_brain: bool = True) -> dict:
    """Make the training program from the owner's material. Runs in the background; the UI shows its progress."""
    from . import companybrain

    db = orch.deps.db
    company = team.info(db).get("company_name") or "the company"
    material = _material(db, text, use_brain)
    old = training(db)
    t = {"title": (title or old.get("title") or f"Welcome to {company}")[:80], "source": text.strip()[:20000],
         "use_brain": use_brain, "state": "building", "step": "Reading your material", "modules": old.get("modules") or [],
         "at": time.time()}
    _save(db, training=t)
    if not material.strip():
        t.update(state="failed", step="", error="Add some training material or a few company rules first.")
        _save(db, training=t)
        return t
    _building["on"] = True
    mods: list[dict] = []
    try:
        t.update(step="Writing the lessons and quizzes")
        _save(db, training=t)
        mods = program(text, rules(db), companybrain.facts(db, "employee") if use_brain else [])
        t.update(state="ready" if mods else "failed", step="", modules=mods, built_at=time.time(), quiz_v=2,
                 error="" if mods else "Couldn't make modules from that material. Add a bit more detail.")
    except Exception as exc:  # noqa: BLE001
        log.warning("training build", exc_info=True)
        t.update(state="failed", step="", error=str(exc)[:200])
    finally:
        _building.pop("on", None)
    _save(db, training=t)
    return t


def edit_module(db, mid: int, title: str | None = None, points: list[str] | None = None) -> bool:
    t = training(db)
    for m in t.get("modules") or []:
        if m["id"] == mid:
            if title:
                m["title"] = title.strip()[:60]
            if points is not None:
                m["points"] = [p.strip()[:300] for p in points if p.strip()][:8]
            _save(db, training=t)
            return True
    return False


def remove_module(db, mid: int) -> bool:
    t = training(db)
    keep = [m for m in t.get("modules") or [] if m["id"] != mid]
    if len(keep) == len(t.get("modules") or []):
        return False
    t["modules"] = keep
    _save(db, training=t)
    return True


def my_progress(db) -> dict:
    return dict(db.get_setting(PROGRESS, None) or {})


def progress_summary(db) -> dict:
    """Counts only, sent to the owner with the AI License results: modules done, of how many, average score."""
    mods = training(db).get("modules") or []
    mine = my_progress(db)
    ids = {str(m["id"]) for m in mods}
    done = [v for k, v in mine.items() if k in ids]
    score = round(100 * sum(v.get("score", 0) for v in done) / max(1, sum(v.get("of", 0) for v in done))) if done else None
    return {"done": len(done), "total": len(mods), "score": score}


def _next_module(db) -> dict | None:
    mine = my_progress(db)
    for m in training(db).get("modules") or []:
        if str(m["id"]) not in mine:
            return m
    return None


def _ask_quiz(sess: dict) -> str:
    q = sess["module"]["quiz"][sess["q"]]
    letters = "ABCD"
    return (f"**Question {sess['q'] + 1} of {len(sess['module']['quiz'])}:** {q['q']}\n\n"
            + "\n".join(f"{letters[i]}. {c}" for i, c in enumerate(q["choices"])))


def _pick(text: str, q: dict) -> int | None:
    t = text.strip().lower().rstrip(".!")
    m = re.fullmatch(r"(?:it'?s\s+|answer\s+|option\s+)?\(?([a-d])\)?", t)
    if m:
        i = "abcd".index(m.group(1))
        return i if i < len(q["choices"]) else None
    m = re.fullmatch(r"([1-4])", t)
    if m:
        i = int(m.group(1)) - 1
        return i if i < len(q["choices"]) else None
    for i, c in enumerate(q["choices"]):
        if t == c.lower().rstrip(".!") or (len(t) > 3 and t in c.lower()):
            return i
    return None


# ------------------------------------------------------------------------------------------------ team workflows
def workflows(db) -> list[dict]:
    return _data(db)["workflows"]


def share_workflow(db, skill: dict, by: str = "") -> dict:
    steps = [{k: str(s[k])[:160] for k in ("app", "target", "say", "role") if s.get(k)} | (
        {"type_here": True} if s.get("type_here") else {}) for s in skill.get("steps") or [] if isinstance(s, dict)]
    steps = [s for s in steps if s.get("say") or s.get("target") or s.get("app")][:30]
    wfs = [w for w in workflows(db) if w["name"].lower() != str(skill.get("name", "")).lower()]
    w = {"id": max([x["id"] for x in wfs] or [0]) + 1, "name": str(skill.get("name") or "workflow")[:60],
         "steps": steps, "by": by, "at": time.time()}
    _save(db, workflows=wfs + [w])
    return w


def unshare_workflow(db, wid: int) -> bool:
    wfs = workflows(db)
    keep = [w for w in wfs if w["id"] != wid]
    if len(keep) == len(wfs):
        return False
    _save(db, workflows=keep)
    return True


async def install_workflows(services) -> int:
    """An employee's Roxxe: put the team's workflows in this Mac's skill library, so "show me how to …" and "do …"
    work for them like their own."""
    db = services.db
    link = getattr(services, "link", None)
    if team.info(db).get("role") != "employee" or link is None or not getattr(link, "connected", False):
        return 0
    have = dict(db.get_setting("team_workflows_installed", None) or {})
    n = 0
    for w in workflows(db):
        stamp = f"{w['id']}:{w['at']}"
        if have.get(w["name"]) == stamp:
            continue
        try:
            await link.request("skills", "library", {"op": "save", "name": w["name"], "steps": w["steps"], "kind": "team"},
                               timeout=20)
            have[w["name"]] = stamp
            n += 1
        except Exception:  # noqa: BLE001
            break
    db.set_setting("team_workflows_installed", have)
    return n


# --------------------------------------------------------------------------------------------------- what the UI gets
def view(db) -> dict:
    owner = _owner(db)
    d = _data(db)
    t = d["training"]
    out = {"owner": owner, "rules": d["rules"], "workflows": d["workflows"],
           "training": {k: t.get(k) for k in ("title", "state", "step", "error", "modules", "built_at", "use_brain")},
           "mine": progress_summary(db), "my_done": list(my_progress(db).keys()), "reminders": int(db.get_setting(REMINDED, 0) or 0)}
    if owner:
        out["training"]["source"] = t.get("source", "")
        people = []
        for did, m in (team.info(db).get("members") or {}).items():
            tr = (m.get("progress") or {}).get("training") or {}
            people.append({"name": m.get("name", "Someone"), "done": tr.get("done", 0), "total": tr.get("total", 0),
                           "score": tr.get("score")})
        out["people"] = people
    return out


# --------------------------------------------------------------------------------------------------------- chat
START_RE = re.compile(r"^(?:let'?s\s+|i\s+want\s+to\s+|can\s+i\s+)?(?:start|begin|continue|resume|do|take)\s+(?:my\s+|the\s+)?"
                      r"(?:company\s+|new[- ]hire\s+|employee\s+)?training(?:\s+program)?|^next\s+(?:training\s+)?module\b", _I)
STOP_RE = re.compile(r"^(?:stop|end|pause|quit|exit)\s+(?:the\s+|my\s+)?training|^(?:stop|pause|later)[.!]*$", _I)
RULES_RE = re.compile(r"^(?:what\s+are|show\s+me|list|tell\s+me)\s+(?:the\s+|our\s+|my\s+)?(?:company\s+)?rules\b", _I)
ADD_RULE_RE = re.compile(r"^(?:add\s+(?:a\s+)?(?:company\s+)?rule|new\s+(?:company\s+)?rule)\s*[:,-]?\s*(?P<r>.+)$", _I | re.S)
CHECK_RE = re.compile(r"^(?:check|does|is)\s+(?:this|my\s+screen|what'?s\s+on\s+my\s+screen|my\s+(?:email|draft|message))"
                      r"\s*(?:against|follow|break|okay\s+with|ok\s+with|meet)\s+(?:the\s+|our\s+)?(?:company\s+)?rules", _I)
SHARE_RE = re.compile(r"^(?:share|send|give)\s+(?:the\s+)?(?:workflow\s+|skill\s+)?[\"\u201c]?(?P<n>.+?)[\"\u201d]?\s+"
                      r"(?:with|to)\s+(?:my|the|our|everyone\s+on\s+the)\s+(?:team|staff|employees|company)[.!]*$", _I)


async def handle(orch, text: str, conv, send=None) -> "object | None":
    from . import business
    from .orchestrator import Reply

    db = orch.deps.db
    c = team.info(db)
    if not c.get("role") or not business.is_on(db):
        return None
    t = (text or "").strip()
    conv = conv or 0
    owner = c.get("role") == "owner"

    sess = _sessions.get(conv)
    if sess and time.time() - sess["at"] > SESSION_S:
        _sessions.pop(conv, None)
        sess = None
    if sess:
        sess["at"] = time.time()
        if STOP_RE.match(t):
            _sessions.pop(conv, None)
            return Reply("Training paused. Say \u201ccontinue my training\u201d to pick up where you left off.")
        m = sess["module"]
        said = ""
        if sess["q"] < len(m["quiz"]):
            q = m["quiz"][sess["q"]]
            pick = _pick(t, q)
            if pick is None:
                if re.search(r"\?$|^(?:what|why|how|who|when|where|can|does|is)\b", t, _I):
                    return None  # a question in the middle: answer it, the quiz waits
                await _choices(send, q)
                return Reply("Pick one: A, B" + (", C" if len(q["choices"]) > 2 else "") + " (or tap it).")
            right = pick == q["answer"]
            sess["score"] += int(right)
            said = "Right! " if right else f"Not quite. The answer is **{q['choices'][q['answer']]}**. "
            sess["q"] += 1
            if sess["q"] < len(m["quiz"]):
                await _choices(send, m["quiz"][sess["q"]])
                return Reply(said + "\n\n" + _ask_quiz(sess))
        return await _finish_module(orch, conv, sess, said)

    if START_RE.match(t):
        mods = training(db).get("modules") or []
        if not mods:
            return Reply("There's no company training yet. " + ("Make one in **Rules & Training**: paste your training "
                         "material or use your rules, and I'll build the modules." if owner else
                         "Your manager can set one up in Rules & Training."))
        m = _next_module(db)
        if not m:
            ps = progress_summary(db)
            return Reply(f"You've finished all {ps['total']} modules" + (f" with {ps['score']}% right" if ps["score"] is not None
                         else "") + ". Nice work! Say \u201cwhat are our rules\u201d any time for a refresher.")
        sess = {"module": m, "q": 0, "score": 0, "at": time.time()}
        _sessions[conv] = sess
        idx = [x["id"] for x in mods].index(m["id"]) + 1
        lesson = (f"**{training(db).get('title') or 'Company training'} \u00b7 Module {idx} of {len(mods)}: {m['title']}**\n\n"
                  + "\n".join(f"- {p}" for p in m["points"]))
        if not m.get("quiz"):
            return await _finish_module(orch, conv, sess, lesson + "\n\n")
        await _choices(send, m["quiz"][0])
        return Reply(lesson + "\n\nQuick check:\n\n" + _ask_quiz(sess))

    if RULES_RE.match(t):
        rs = rules(db)
        if not rs:
            return Reply("There are no company rules yet." + (" Add them in **Rules & Training**, or say \u201cadd a rule: "
                         "never promise a delivery date\u201d." if owner else ""))
        return Reply(f"**{c.get('company_name') or 'Company'} rules**\n\n" + "\n".join(f"{i}. {r['text']}" for i, r in enumerate(rs, 1))
                     + "\n\nI remind you when something you ask me for would break one.")

    m = ADD_RULE_RE.match(t)
    if m:
        if not owner:
            return Reply("Only your manager can add company rules. You can suggest one to them in the Team Hub.")
        before = len(rules(db))
        rs = add_rules(db, m.group("r"))
        return Reply(f"Added. You have {len(rs)} company rule{'s' if len(rs) != 1 else ''} now"
                     + ("" if len(rs) > before else " (that one was already there)")
                     + ". Every Roxxe on your team follows them and reminds people when something would break one.")

    waiting = _new_rule.pop(conv, None)
    if waiting and owner and re.match(r"^\W*(?:yes|yeah|yep|yup|sure|ok(?:ay)?|please|do it|add it|save it)\b", t, _I) and time.time() - waiting["at"] < 900:
        add_rules(db, waiting["rule"])
        return Reply(f"Added: \u201c{rulesense.tidy(waiting['rule']).rstrip('.')}.\u201d Every Roxxe on your team follows it now.")
    told = rulesense.looks_like_rule(t)
    if told:
        rule, sure = told
        if not owner:
            return Reply("Only your manager can add company rules. You can suggest it to them in the Team Hub.") if sure else None
        if sure:
            add_rules(db, rule)
            return Reply(f"Added as a company rule: \u201c{rulesense.tidy(rule).rstrip('.')}.\u201d Every Roxxe on your team follows it now. "
                         "You can change it in **Rules & Training**.")
        _new_rule[conv] = {"rule": rule, "at": time.time()}
        return Reply(f"Should I make this a company rule for everyone: \u201c{rulesense.tidy(rule).rstrip('.')}\u201d? Say yes and I'll add it.")

    if CHECK_RE.match(t):
        rs = rules(db)
        if not rs:
            return Reply("There are no company rules to check against yet.")
        screen = ""
        try:
            if orch.deps.link.connected:
                r = await orch.deps.link.request("screen", "context", {"target": "active_window"}, timeout=40)
                screen = str((r or {}).get("text") or "")[:4000]
        except Exception:  # noqa: BLE001
            screen = ""
        if not screen.strip():
            return Reply("I couldn't read your screen. Copy the text into the chat and ask \u201cdoes this follow our rules?\u201d")
        found = await watch(orch, "check this against the company rules", screen)
        if not found:
            return Reply("Looks fine: I didn't see anything on your screen that breaks the company rules.")
        return Reply(reminder_text(found))

    m = SHARE_RE.match(t)
    if m and owner and orch.deps.link.connected:
        try:
            found = (await orch.deps.link.request("skills", "library", {"op": "get", "query": m.group("n")},
                                                  timeout=20)).get("skill")
        except Exception:  # noqa: BLE001
            found = None
        if found and found.get("steps"):
            w = share_workflow(db, found, c.get("your_name") or "")
            return Reply(f"Shared **{w['name']}** ({len(w['steps'])} steps) with your team. On their Roxxe: \u201cshow me how "
                         f"to {w['name']}\u201d points at each step, and \u201cdo {w['name']}\u201d does it for them. "
                         "Manage team workflows in **Rules & Training**.")
    return None


async def _choices(send, q: dict) -> None:
    if send:
        try:
            await send({"type": "choices", "options": [f"{'ABCD'[i]}. {c}"[:60] for i, c in enumerate(q["choices"])]})
        except Exception:  # noqa: BLE001
            pass


async def _finish_module(orch, conv: int, sess: dict, said: str) -> "object":
    from .orchestrator import Reply

    db = orch.deps.db
    _sessions.pop(conv, None)
    m = sess["module"]
    of = len(m.get("quiz") or [])
    mine = my_progress(db)
    mine[str(m["id"])] = {"at": time.time(), "score": sess["score"], "of": of}
    db.set_setting(PROGRESS, mine)
    try:
        await team.report(db, force=True)  # the owner sees it (counts and scores only)
    except Exception:  # noqa: BLE001
        pass
    ps = progress_summary(db)
    tail = (f"**Module done: {m['title']}**" + (f" \u00b7 {sess['score']}/{of} right" if of else "") +
            f"\n\nYou've finished {ps['done']} of {ps['total']}.")
    if ps["done"] < ps["total"]:
        tail += " Say \u201cnext module\u201d when you're ready."
    else:
        tail += " That's the whole program. Well done!"
    return Reply((said + "\n\n" if said else "") + tail)
