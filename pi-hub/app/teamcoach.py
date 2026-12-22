"""Roxxe for Business: helping people get better, and helping the owner see what needs attention.

- **Practice partner**: "practice with an angry customer", "practice a cold call", "practice a hard talk with an
  employee". Roxxe plays the other person (using what it knows about the company), then "end practice" gives a score
  out of 10, what went well and what to try next.
- **My record**: "my record" / "write a summary for my review": what this person got done with Roxxe, time saved,
  their license, practice scores and what they taught the company. Theirs to keep.
- **Insights for the owner**: where the team's time goes, who might need a check-in, training, safety, and what the
  Company Brain is missing. Patterns and counts only, never what anyone typed.
- **The weekly report**: every Monday (or "weekly report"): what got done, time and money saved, wins, and what
  needs the owner.
- **Welcome card** for a new team member: a tour of the company from the Company Brain.
"""
from __future__ import annotations

import json
import re
import time

_I = re.I
LOG = "practice_log"

# key, title, who Roxxe plays, their name, opening line, the goal
SCENARIOS = {
    "angry": ("An upset customer", "a customer whose order arrived late and wrong. Frustrated but fair; calms down if "
              "treated well.", "Dana", "Hi. I picked up my order an hour ago and it's wrong. Again. What are you going to "
              "do about it?", "Calm Dana down, own the mistake and agree on a fix."),
    "price": ("A price objection", "an office manager who likes the offer but thinks the price is too high and mentions "
              "a cheaper competitor.", "Mark", "Look, it sounds nice, but honestly you're a lot more expensive than the "
              "place down the street.", "Keep the sale without just dropping the price."),
    "cold": ("A cold call", "a busy front-desk person who gets lots of sales calls and protects the boss's time.", "Lisa",
             "Front desk, this is Lisa. Who's calling, and what's it about?", "Get past the front desk and book a meeting."),
    "question": ("A tricky customer question", "a careful customer who asks detailed questions about what's included, "
                 "payment and what happens if they're not happy.", "Raj", "Before I order, can you tell me exactly what's "
                 "included, and what happens if I'm not happy with it?", "Answer clearly with the company's real policies."),
    "employee": ("A hard talk with an employee", "a team member who has been late three times this month. A bit "
                 "defensive at first; has a real reason (a bus that changed its schedule).", "Chris", "Hey. You wanted to "
                 "see me?", "Be kind and clear, find out why, and agree on a fix."),
    "interview": ("A job interview", "a candidate for a part-time job. Friendly, a little nervous, decent but not perfect "
                  "answers.", "Taylor", "Hi! Thanks for having me in today.", "Find out fairly whether Taylor is a good fit."),
    "upsell": ("Suggesting something extra", "a customer buying one item who might like an add-on, but hates pushy "
               "sellers.", "Sam", "Just the one, thanks. That's all I need.", "Suggest something helpful without being pushy."),
}
ROLE_SCENARIOS = {"Sales": ["cold", "price", "upsell"], "Customer service": ["angry", "question", "upsell"],
                  "Owner or manager": ["employee", "interview", "angry"], "HR and hiring": ["interview", "employee"],
                  "Marketing": ["question", "price"], "Admin and office": ["angry", "question"],
                  "Operations": ["angry", "employee"]}
_KEYS = [("angry", r"angry|upset|mad|complain\w*|furious|rude"), ("price", r"price|expensive|objection|discount|cheaper"),
         ("cold", r"cold[- ]?call|sales\s+call|phone\s+call|front\s+desk|gatekeeper"),
         ("question", r"question|tricky|detailed"), ("employee", r"employee|late|hard\s+(?:talk|conversation)|staff|feedback"),
         ("interview", r"interview|candidate|hiring"), ("upsell", r"upsell|add[- ]?on|extra|sell\s+more")]
START_RE = re.compile(r"^(?:can\s+we\s+|let'?s\s+|i\s+want\s+to\s+|help\s+me\s+)?(?:practice|practise|role[- ]?play|rehearse)"
                      r"(?:\s+(?:with|a|an|for|on|handling|my|some))*\s*(?P<w>.*?)[.!?]*$", _I)
END_RE = re.compile(r"^(?:ok(?:ay)?[, ]+)?(?:end|stop|finish|done(?:\s+with)?)\s+(?:the\s+)?(?:practice|practising|practicing|"
                    r"role[- ]?play)|^(?:score\s+me|how\s+did\s+i\s+do|grade\s+me|that'?s\s+it)[.!?]*$", _I)
RECORD_RE = re.compile(r"^(?:show\s+)?(?:me\s+)?(?:my\s+(?:record|progress(?:\s+report)?|career\s+record|stats|work\s+record)|"
                       r"how\s+am\s+i\s+doing(?:\s+at\s+work)?|(?:write|make|give)\s+(?:me\s+)?(?:a\s+)?summary\s+for\s+my\s+"
                       r"(?:review|performance\s+review|boss|manager))[.!?]*$", _I)
REPORT_RE = re.compile(r"^(?:show\s+(?:me\s+)?)?(?:the\s+|my\s+)?(?:weekly\s+(?:report|summary)|team\s+report|"
                       r"how'?s\s+my\s+team\s+doing|how\s+is\s+my\s+team\s+doing|insights)[.!?]*$", _I)

_practice: dict[int, dict] = {}


def _pick(role: str, words: str) -> str | None:
    for key, pat in _KEYS:
        if re.search(pat, words or "", _I):
            return key
    if len((words or "").split()) >= 3:
        return None  # their own situation
    return (ROLE_SCENARIOS.get(role) or ["angry"])[0]


def scenarios_for(role: str) -> list[dict]:
    keys = ROLE_SCENARIOS.get(role) or ["angry", "question"]
    return [{"key": k, "title": SCENARIOS[k][0], "goal": SCENARIOS[k][4], "say": f"practice {SCENARIOS[k][0].lower()}"}
            for k in keys]


def log_practice(db, title: str, score: int) -> None:
    log = (db.get_setting(LOG, None) or [])[-49:]
    log.append({"at": time.time(), "title": title, "score": int(score)})
    db.set_setting(LOG, log)


def _fallback_score(lines: list[str]) -> int:
    t = " ".join(lines).lower()
    score = 5
    score += bool(re.search(r"\bsorry|apolog", t)) + bool(re.search(r"\bunderstand|hear you|makes sense", t))
    score += bool(re.search(r"\bwhat if|could we|how about|let me|i'?ll\b", t)) + bool(re.search(r"\?", t))
    score -= bool(re.search(r"\bnot my (?:fault|problem)|calm down|whatever\b", t)) * 2
    return max(1, min(9, score))


async def handle(orch, text: str, conv) -> "object | None":
    from . import business, companybrain, team
    from .orchestrator import Reply

    db = orch.deps.db
    c = team.info(db)
    if not c.get("role") or not business.is_on(db):
        return None
    conv = conv or 0
    t = (text or "").strip()
    owner = c.get("role") == "owner"
    role = c.get("job_role") or ("Owner or manager" if owner else "Other")
    company = c.get("company_name") or "the company"

    p = _practice.get(conv)
    if p and time.time() - p["at"] > 3600:
        _practice.pop(conv, None)
        p = None
    if p:
        p["at"] = time.time()
        if END_RE.match(t) or re.fullmatch(r"(?:stop|end|done)[.!]*", t, _I):
            _practice.pop(conv, None)
            mine = [x for who, x in p["turns"] if who == "you"]
            if not mine:
                return Reply("Practice ended. Try again any time: \u201cpractice with an angry customer\u201d.")
            convo = "\n".join(f"{'Employee' if who == 'you' else p['name']}: {x}" for who, x in p["turns"])
            prompt = (f"Score this training role-play for a {role} at {company}. Goal: {p['goal']}\n\n{convo}\n\n"
                      "Reply with JSON only: {\"score\": 1-10, \"did_well\": [2 short points], \"try_next\": [2 short, "
                      "specific tips], \"better_line\": \"one line the employee could have said\"}")
            data = {}
            try:
                data = json.loads(await orch._wait_model(orch._small_model(prompt, 300, "medium", fmt="json"), 60) or "{}")
            except Exception:  # noqa: BLE001
                data = {}
            score = data.get("score") if isinstance(data.get("score"), int) else _fallback_score(mine)
            score = max(1, min(10, score))
            log_practice(db, p["title"], score)
            out = [f"**Practice: {p['title']}. Your score: {score}/10**"]
            if data.get("did_well"):
                out += ["", "**What went well**"] + [f"- {x}" for x in data["did_well"][:3]]
            if data.get("try_next"):
                out += ["", "**Try next time**"] + [f"- {x}" for x in data["try_next"][:3]]
            if data.get("better_line"):
                out += ["", f"A line you could use: \u201c{str(data['better_line']).strip(chr(34))}\u201d"]
            out += ["", "Practice again any time. Your scores go in **My Training \u2192 My record**."]
            return Reply("\n".join(out))
        p["turns"].append(("you", t))
        facts = companybrain.context_note(db, " ".join(x for _, x in p["turns"][-3:]) + " " + p["goal"])
        convo = "\n".join(f"{'Employee' if who == 'you' else p['name']}: {x}" for who, x in p["turns"][-12:])
        prompt = (f"This is a training role-play for staff at {company}. You play {p['name']}, {p['who']} Stay in "
                  f"character. Reply with ONLY {p['name']}'s next line: 1-3 sentences, natural and realistic, a little "
                  "challenging, and warmer when the employee handles you well. Never mention AI or training.\n"
                  + (f"\n{facts}\n" if facts else "") + f"\n{convo}\n{p['name']}:")
        try:
            line = (await orch._wait_model(orch._small_model(prompt, 120, "medium"), 60) or "").strip()
        except Exception:  # noqa: BLE001
            line = ""
        line = re.sub(rf"^{re.escape(p['name'])}\s*:\s*", "", line).strip().strip('"') or "Hmm. Go on..."
        p["turns"].append(("them", line))
        hint = "\n\n*Say \u201cend practice\u201d for your score.*" if len(p["turns"]) in (4, 10) else ""
        return Reply(f"**{p['name']}:** {line}{hint}")

    m = START_RE.match(t)
    if m and not re.search(r"\b(?:license|lesson|test|quiz|flash\s*cards?|spanish|french|german|math|vocab\w*|spelling|"
                           r"piano|guitar|typing|words?)\b", t, _I):
        words = m.group("w") or ""
        key = _pick(role, words)
        if key:
            title, who, name, opening, goal = SCENARIOS[key]
        else:
            title, who, name, opening, goal = (words[:60].capitalize(), f"the other person in this situation: {words}.",
                                               "Them", "", "Handle the situation well.")
        _practice[conv] = {"title": title, "who": who, "name": name, "goal": goal, "at": time.time(),
                           "turns": [("them", opening)] if opening else []}
        head = (f"**Practice: {title}.** I'll play {name if name != 'Them' else 'the other person'}. Goal: {goal} "
                "Say \u201cend practice\u201d any time for your score.")
        return Reply(f"{head}\n\n" + (f"**{name}:** {opening}" if opening else "You start: say your first line."))

    if RECORD_RE.match(t):
        return Reply(record(db))

    if REPORT_RE.match(t):
        if not owner:
            return Reply("The weekly team report is for your manager. Say \u201cmy record\u201d to see your own.")
        return Reply(weekly_report(db))
    return None


def record(db) -> str:
    """This person's work record with Roxxe: theirs to keep (for a review or a raise)."""
    from . import team, workkit

    c = team.info(db)
    st = workkit.summary(db)
    s = workkit._stats(db)
    allc: dict[str, int] = {}
    for d in s["days"].values():
        for k, n in d.items():
            allc[k] = allc.get(k, 0) + n
    total = sum(allc.values())
    p = team.progress(db)
    lic = p.get("license")
    log = db.get_setting(LOG, None) or []
    tools = workkit.my_tools(db)
    taught = int(db.get_setting("taught_n", 0) or 0)
    name = c.get("your_name") or "You"
    out = [f"**Work record: {name}**" + (f", {c.get('job_role')}" if c.get("job_role") else "") +
           (f" at {c.get('company_name')}" if c.get("company_name") else ""), ""]
    if total:
        top = sorted(allc.items(), key=lambda kv: -kv[1])[:5]
        out.append(f"- **{total} tasks** done with Roxxe in the last two months, about **{workkit.minutes(allc) / 60:.1f} hours** "
                   "saved.")
        out.append("- Most: " + ", ".join(f"{workkit.CATS.get(k, (str(k).title(), 0))[0].lower()} ({n})" for k, n in top) + ".")
        if st["last_week_minutes"]:
            ch = round(100 * (st["week_minutes"] - st["last_week_minutes"]) / st["last_week_minutes"])
            out.append(f"- This week vs. last week: {'+' if ch >= 0 else ''}{ch}% time saved.")
    else:
        out.append("- No tasks counted yet. Every request to Roxxe adds up here.")
    if lic:
        out.append(f"- **AI License** {lic['number']}: test {lic['quiz']}/10, practical {lic['practical']}/12, valid until "
                   + time.strftime("%b %-d, %Y", time.localtime(lic["expires"])) + ".")
    if log:
        avg = sum(x["score"] for x in log) / len(log)
        first, last = log[0]["score"], log[-1]["score"]
        out.append(f"- **Practice**: {len(log)} session{'s' if len(log) != 1 else ''}, average {avg:.1f}/10"
                   + (f" (from {first} to {last})" if len(log) > 1 else "") + ".")
    if tools:
        uses = sum(t.get("uses", 0) for t in tools)
        out.append(f"- **Built {len(tools)} tool{'s' if len(tools) != 1 else ''}** with Roxxe"
                   + (f", used {uses} times" if uses else "") + ": " + ", ".join(t["name"] for t in tools[:5]) + ".")
    if taught:
        out.append(f"- **Taught the company** {taught} thing{'s' if taught != 1 else ''} (in the Company Brain for the whole team).")
    if st["flags"]:
        out.append(f"- Safety alerts in the last 30 days: {len(st['flags'])}.")
    out += ["", "Copy this into your review, or say \u201cmake it a paragraph\u201d."]
    return "\n".join(out)


def insights(db) -> list[dict]:
    """What needs the owner's attention, and what's going well. Patterns and counts, never anyone's words."""
    from . import companybrain, team, workkit

    if team.info(db).get("role") != "owner":
        return []
    v = team.team_view(db)
    T = v["totals"]
    names = T["cat_names"]
    now = time.time()
    out = []
    week_tasks = sum(T["week"].values())
    if T["week_minutes"]:
        ch = round(100 * (T["week_minutes"] - T["last_week_minutes"]) / T["last_week_minutes"]) if T["last_week_minutes"] else None
        amount = f"{T['week_hours']} hours" if T["week_minutes"] >= 60 else f"{T['week_minutes']} minutes"
        out.append({"kind": "win", "text": f"Roxxe saved your team about {amount} this week"
                    + (f" ({'+' if ch >= 0 else ''}{ch}% vs. last week)." if ch is not None else ".")})
    if week_tasks >= 10 and T["top"]:
        k, n = T["top"][0]
        if n / week_tasks >= 0.35:
            out.append({"kind": "time", "text": f"{round(100 * n / week_tasks)}% of the team's Roxxe work is "
                        f"{names.get(k, k).lower()} ({n} this week). A shared tool or a saved team example for it would "
                        "make it faster for everyone.", "label": "Open the Team Hub", "panel": "team"})
    for p in v["people"]:
        st = p.get("stats") or {}
        first = p["name"].split()[0]
        if not p.get("you") and st.get("last_week_minutes", 0) >= 60 and st.get("week_minutes", 0) < 0.4 * st["last_week_minutes"]:
            out.append({"kind": "person", "text": f"{first} is using Roxxe much less this week ({st.get('week_minutes', 0)} "
                        f"vs. {st['last_week_minutes']} minutes saved). Worth a friendly check-in.", "who": p["id"]})
        if not p.get("you") and p.get("last_seen") and now - p["last_seen"] > 3 * 86400:
            out.append({"kind": "person", "text": f"{first}'s Roxxe hasn't checked in for {int((now - p['last_seen']) // 86400)} "
                        "days. Are they away, or is their computer off the office Wi-Fi?", "who": p["id"]})
        if len(st.get("flags") or []) >= 2:
            out.append({"kind": "safety", "text": f"{first} has had {len(st['flags'])} safety alerts this month. A quick "
                        "reminder of the safety lesson may help.", "who": p["id"]})
    n_not = sum(1 for p in v["people"] if p["status"] in ("not_started", "expired"))
    if n_not:
        out.append({"kind": "training", "text": f"{n_not} {'person needs' if n_not == 1 else 'people need'} to start or "
                    "renew their AI License.", "label": "Remind them", "action": "nudge"})
    bv = companybrain.view(db)
    cov = bv["coverage"]
    if bv["gaps"]:
        g = bv["gaps"][0]
        out.append({"kind": "brain", "text": f"Your team asked Roxxe {len(bv['gaps'])} question"
                    f"{'s' if len(bv['gaps']) != 1 else ''} it couldn't answer, like \u201c{g['q'][:80]}\u201d. Answer them "
                    "once and everyone knows.", "label": "Answer them", "panel": "brain"})
    if cov["score"] < 60:
        out.append({"kind": "brain", "text": f"Roxxe knows {cov['score']}% of how {v['company_name']} runs. A 10-minute talk "
                    "fills in the rest.", "label": "Start the talk", "ask": "interview me about my company"})
    if bv["conflicts"]:
        out.append({"kind": "brain", "text": f"{len(bv['conflicts'])} thing{'s' if len(bv['conflicts']) != 1 else ''} in the "
                    "Company Brain disagree. Pick which is right.", "label": "Fix it", "panel": "brain"})
    if bv["review"]:
        out.append({"kind": "brain", "text": f"Your team taught Roxxe {len(bv['review'])} new thing"
                    f"{'s' if len(bv['review']) != 1 else ''}. Give them a quick OK.", "label": "Review", "panel": "brain"})
    if T["flags_30d"] and not any(x["kind"] == "safety" for x in out):
        out.append({"kind": "safety", "text": f"{T['flags_30d']} safety alert{'s' if T['flags_30d'] != 1 else ''} in the "
                    "last 30 days. See who and when in the Control Center."})
    return out


def weekly_report(db) -> str:
    from . import companybrain, team

    v = team.team_view(db)
    T = v["totals"]
    names = T["cat_names"]
    cov = companybrain.coverage(db)
    out = [f"**{v['company_name']}: your week with Roxxe**", ""]
    out.append(f"- **{sum(T['week'].values())} tasks** done, about **{T['week_hours']} hours** saved.")
    out.append(f"- Saved in the last 30 days: **${T['money_month']:,}** (about ${T['money_year']:,} a year).")
    if T["top"]:
        out.append("- Most used for: " + ", ".join(f"{names.get(k, k).lower()} ({n})" for k, n in T["top"][:4]) + ".")
    lic = sum(1 for p in v["people"] if p["status"] in ("licensed", "expiring"))
    out.append(f"- AI Licenses: {lic} of {len(v['people'])}.")
    out.append(f"- Company Brain: {cov['facts']} facts, {cov['score']}% complete.")
    best = sorted([p for p in v["people"] if (p.get("stats") or {}).get("week_minutes")],
                  key=lambda p: -p["stats"]["week_minutes"])[:3]
    if best:
        out += ["", "**Top users this week:** " + ", ".join(f"{p['name'].split()[0]} ({round(p['stats']['week_minutes'] / 60, 1)} h saved)"
                                                         for p in best) + "."]
    todo = [i for i in insights(db) if i["kind"] != "win"]
    if todo:
        out += ["", "**Needs you**"] + [f"- {i['text']}" for i in todo[:6]]
    return "\n".join(out)


def cards(db, now: float | None = None) -> dict | None:
    """A pop-up card, at most one a day: the owner's Monday report; a new team member's welcome tour."""
    from . import team

    now = now or time.time()
    c = team.info(db)
    today = time.strftime("%Y-%m-%d", time.localtime(now))
    if c.get("role") == "employee" and c.get("joined") and not db.get_setting("welcomed", False):
        db.set_setting("welcomed", True)
        return {"kind": "welcome", "say": f"Welcome to {c.get('company_name') or 'the team'}! Want a quick tour of how "
                "things work here?", "label": "Show me around", "question": "show me around"}
    if c.get("role") == "owner" and time.localtime(now).tm_wday == 0 and time.localtime(now).tm_hour >= 8 \
            and db.get_setting("report_shown", "") != today and (c.get("members") or {}):
        db.set_setting("report_shown", today)
        return {"kind": "report", "say": "Your weekly Roxxe report is ready: what got done, time saved, and what needs you.",
                "label": "Show it", "question": "weekly report"}
    return None
