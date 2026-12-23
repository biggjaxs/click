"""Roxxe for Business: what Roxxe does for each job.

- A kit of tools for every role (Sales gets a cold-call script, objection handler, follow-ups...; Tech gets "explain
  this code", "fix this error"...). Say a tool's name, or "use <tool>", and Roxxe asks for what it needs, then does it.
- Roxxe builds its own tools: "make me a tool that turns my meeting notes into a follow-up email". It's saved, shows in
  the toolkit, gets better from feedback ("shorter") and can be shared with the whole team.
- Roxxe learns how each person likes things: "from now on sign my emails Jax", and, by itself, when someone keeps
  asking for the same change ("shorter" three times), it does that from then on.
- The numbers the owner sees: what kind of work Roxxe did (counts only, never the words), the time and money it saved,
  safety alerts (a card number or password typed in, a harmful request; never what was typed) and who's online.
All of this is instant (no AI model call), so it never slows the first words down.
"""
from __future__ import annotations

import re
import time

_I = re.I
STATS = "work_stats"
TOOLS = "my_tools"
LEARNED = "work_learned"
SAVINGS = "savings"
DEFAULT_SAVINGS = {"wage": 22, "cloud": 30}  # $ per hour of staff time; $ per person a month for a cloud AI plan

SCREEN = "Paste it here, or say \u201con my screen\u201d."

# ------------------------------------------------------------------------------------------------- the job kits
# (name, what it does, instructions, what to ask for first or None)
EVERYONE = [
    ("Reply to this email", "A ready-to-send reply", "Write a clear, friendly reply to this email. Finished text only, "
     "with a Subject line.", SCREEN),
    ("Summarize this", "The 5 points that matter", "Summarize this in 5 short bullet points, most important first, then "
     "one line: what I should do next.", SCREEN),
    ("Make a checklist", "Steps you can tick off", "Turn this into a clear checklist of short steps in order.", SCREEN),
    ("Make it professional", "Same message, polished", "Rewrite this so it sounds clear, warm and professional. Keep "
     "every fact. Finished text only.", SCREEN),
    ("Translate", "Into any language", "Translate this. Keep the tone and every fact. Finished text only.",
     "What should I translate, and into which language?"),
    ("Plan my day", "A simple plan for today", "Turn this into a realistic plan for my work day: the 3 most important "
     "things first, then the rest with rough times. Keep it short.", "What's on your plate today?"),
    ("Spreadsheet formula", "Excel or Google Sheets", "Write the spreadsheet formula for this (Excel and Google Sheets) "
     "and explain how it works in one line.", "What should the formula do? Which columns hold what?"),
    ("Clean up a spreadsheet", "Tidy data, fix mistakes", "Give me clear steps (with formulas where useful) to clean up "
     "this spreadsheet: duplicates, blanks, wrong formats, inconsistent names. Then a one-line summary of what was wrong.",
     SCREEN),
    ("Explain this spreadsheet", "What the numbers say", "Explain what this spreadsheet shows in plain words: the 3 "
     "things that matter, anything that looks wrong, and one suggestion.", SCREEN),
]

# "I'm doing spreadsheets" / "working on invoices today": an instant, useful answer with the right tools (no AI wait)
WORKING_RE = re.compile(r"^(?:ok(?:ay)?[, ]+|so[, ]+|hey[, ]+|well[, ]+)?(?:i'?m|i\s+am|we'?re|we\s+are|im)\s+(?:just\s+|currently\s+|"
                        r"now\s+|still\s+)?(?:doing|working\s+on|busy\s+with|on|about\s+to\s+(?:do|start)|going\s+to\s+do|"
                        r"gonna\s+do|starting(?:\s+on)?|stuck\s+on|trying\s+to\s+(?:do|finish)|dealing\s+with|finishing|"
                        r"catching\s+up\s+on|getting\s+through)\s+(?:some\s+|the\s+|my\s+|our\s+|a\s+few\s+|a\s+bunch\s+of\s+)?"
                        r"(?P<what>[\w' -]{2,50}?)(?:\s+(?:today|right\s+now|now|this\s+morning|this\s+afternoon|tonight|"
                        r"at\s+the\s+moment))?[.!]*$", re.I)
TASKS = [
    (r"spread\s*sheets?|excel|google\s+sheets?|sheets?|formulas?|pivot|data\s+entry|csv",
     "spreadsheets", ["Spreadsheet formula", "Clean up a spreadsheet", "Explain this spreadsheet"]),
    (r"e-?mails?|inbox|mail", "email", ["Reply to this email", "Email to to-dos", "Make it professional"]),
    (r"invoices?|billing|bookkeeping|books|accounts?|expenses?|payroll", "the money side",
     ["Invoice email", "Explain these numbers", "Spreadsheet formula"]),
    (r"reports?|paperwork|documents?|docs", "reports", ["Summarize a report", "Summarize this", "Make it professional"]),
    (r"quotes?|estimates?|proposals?|bids?", "quotes", ["Quote email", "Make it professional"]),
    (r"sales|calls?|cold\s*calls?|prospecting|leads?|follow[- ]?ups?", "sales",
     ["Cold-call script", "Follow-up email", "Handle an objection"]),
    (r"social(?:\s+media)?|posts?|instagram|facebook|marketing|newsletters?|ads?", "marketing",
     ["Caption", "Week of posts", "Newsletter"]),
    (r"schedul\w*|calendar|meetings?|planning|plans?|to-?dos?|my\s+day", "planning",
     ["Plan my day", "Schedule a meeting", "Make a checklist"]),
    (r"hiring|interviews?|job\s+posts?|candidates?|onboarding", "hiring", ["Job post", "Interview questions", "Rejection email"]),
    (r"customers?|support|tickets?|complaints?|reviews?", "customers",
     ["Reply to a customer", "Calm an upset customer", "Reply to a review"]),
    (r"code|coding|script|bug|website|it\s+stuff|computers?", "tech", ["Fix this error", "Explain this code", "Write a script"]),
]
_TASK_RE = [(re.compile(rf"\b(?:{rx})\b", re.I), label, names) for rx, label, names in TASKS]


def working_on(db, role: str, text: str) -> tuple[str, list[str]] | None:
    """'I'm doing spreadsheets' -> (answer, button labels). None when it isn't that kind of message or no tools fit."""
    m = WORKING_RE.match((text or "").strip())
    if not m:
        return None
    what = m.group("what").strip()
    for rx, label, names in _TASK_RE:
        if rx.search(what):
            tools = [t for t in (find(db, role, n, loose=False) or find(db, "Other", n, loose=True) for n in names) if t]
            if not tools:
                return None
            lines = [f"Got it, {label}. Here's what I can do right now:", ""]
            lines += [f"- **{t['name']}**: {t['what'].lower()}" for t in tools[:4]]
            lines += ["", "Tap one, or just tell me what you need. If it's open on your screen, say "
                      "\u201con my screen\u201d and I'll read it."]
            return "\n".join(lines), [f"use {t['name']}" for t in tools[:4]]
    return None

KITS: dict[str, dict] = {
    "Sales": {
        "brief": "They work in sales. You know cold calls, discovery questions, pitches, objection handling, follow-ups "
                 "and closing. Write scripts as short lines they can say out loud, and always end with a clear next step.",
        "tools": [
            ("Cold-call script", "What to say, line by line", "Write a short cold-call script as lines to say out loud: a "
             "15-second opener, 2 discovery questions, a one-line pitch, replies to the 2 most likely objections, and a "
             "close that asks for a meeting.", "What are you selling, and who are you calling?"),
            ("Handle an objection", "3 honest replies", "A customer said this. Give me 3 honest, confident replies I "
             "can say, each under 40 words, and the question to ask next.", "What did the customer say?"),
            ("Follow-up email", "After a call or meeting", "Write a follow-up email after our conversation: thank "
             "them, recap what we agreed in 2-3 points, and one clear next step with a [date].",
             "Who's it to, and what did you talk about? (or say \u201con my screen\u201d)"),
            ("Discovery questions", "Find out what they need", "Give me 8 discovery questions for this kind of "
             "customer, from easy to deep, and what each one tells me.", "What kind of customer, and what do you sell?"),
            ("Call notes to next steps", "Notes into a to-do list", "Turn these call notes into: what the customer "
             "needs, their budget and timing if mentioned, objections, and my next steps with owners.", SCREEN),
            ("Quote email", "Send a price clearly", "Write a short email sending this quote: what's included, the "
             "price exactly as given, how long it's valid, and how to say yes. Never invent prices.",
             "Who's it for, what are they buying, and the price?"),
            ("Win-back message", "Bring back an old customer", "Write a short, friendly message to bring back a "
             "customer who hasn't bought in a while. No pressure, one simple reason to come back.",
             "Who's the customer, and what did they buy before?"),
            ("Sales pitch", "30-second pitch", "Write a 30-second spoken pitch: the problem, how we fix it, one proof "
             "point (use [proof] if none given), and a question to keep them talking.", "What are you pitching, and to whom?"),
        ]},
    "Customer service": {
        "brief": "They work in customer service. Be warm, calm and brief: apologise once, give the fix, thank them. "
                 "Never promise refunds, credits or dates they didn't give you.",
        "tools": [
            ("Reply to a customer", "Kind and helpful", "Write a kind, helpful reply to this customer message. Apologise "
             "once if something went wrong, give the next step, thank them.", SCREEN),
            ("Calm an upset customer", "Turn it around", "Write a calm reply to this upset customer: acknowledge how "
             "they feel, take ownership, say what happens next with [what we'll do], and thank them.",
             "What happened? (or say \u201con my screen\u201d)"),
            ("Reply to a review", "Good or bad reviews", "Write a short public reply to this review. Thank them by "
             "name if given. For a bad review: apologise, invite them to contact us, no arguing.", SCREEN),
            ("Explain a policy simply", "No jargon", "Explain this policy to a customer in plain, friendly words, in "
             "under 80 words.", "Which policy? Paste it or describe it."),
            ("Summarize the issue", "For a hand-off", "Summarize this customer's problem in two sentences, then list "
             "what was already tried and what's needed next.", SCREEN),
            ("FAQ answers", "Answers to common questions", "Write short, friendly answers to these customer questions "
             "for our FAQ. Use [placeholders] for any facts I didn't give.", "Which questions do customers ask?"),
        ]},
    "Marketing": {
        "brief": "They work in marketing. Be specific and upbeat, write for the platform named, and never suggest fake "
                 "reviews, buying followers or rewards for reviews.",
        "tools": [
            ("Week of posts", "5 post ideas with captions", "Give me 5 social posts for this week: the idea, the "
             "caption (under 40 words) and the best day to post each.", "What's going on at the business this week?"),
            ("Caption", "For a photo or video", "Write 3 caption options, under 40 words each, with one call to action.",
             "What's in the photo or video?"),
            ("Ad copy", "3 versions to test", "Write 3 versions of a short ad: a headline under 8 words and 1-2 lines "
             "of text each, all with the same offer. Never invent discounts.", "What are you advertising, and to whom?"),
            ("Newsletter", "A short email newsletter", "Turn this into a short email newsletter: subject line, a "
             "friendly opener, 2-3 short sections and one call to action.", SCREEN),
            ("Ask for reviews", "The right way", "Write a short message asking a happy customer for a Google review, "
             "with a [review link]. No rewards or discounts for reviews.", "Who's the customer, and what did they buy?"),
            ("Promo plan", "A 2-week plan", "Make a simple 2-week promotion plan: what to post where, on which day, "
             "and one email. Keep it doable for a small team.", "What are you promoting?"),
        ]},
    "Admin and office": {
        "brief": "They work in the office and admin. Be precise and organised: clear emails, checklists, agendas and "
                 "dates, with [placeholders] for anything you weren't told.",
        "tools": [
            ("Payment reminder", "Polite but clear", "Write a polite payment reminder: invoice [number], amount and "
             "due date as given, how to pay, thank them.", "Who's it to, and which invoice or amount?"),
            ("Email to to-dos", "Never miss a task", "Turn this email into a to-do list with who does what and by when.",
             SCREEN),
            ("Meeting agenda", "Short and timed", "Make a meeting agenda with times, the goal of the meeting and "
             "what each person should bring.", "What's the meeting about, and how long is it?"),
            ("Meeting notes to actions", "Who does what", "Turn these meeting notes into decisions, action items "
             "(who, what, when) and open questions.", SCREEN),
            ("Schedule a meeting", "An email with times", "Write a short email offering these meeting times and "
             "asking which works.", "Who's it with, and which times work for you?"),
            ("Formal letter", "Properly laid out", "Write a formal business letter for this. Proper layout, short "
             "paragraphs, [placeholders] for missing details.", "What's the letter for, and who is it to?"),
        ]},
    "Operations": {
        "brief": "They work in operations. Think in steps, checklists, schedules, suppliers and safety. Be concrete "
                 "and practical.",
        "tools": [
            ("Write a procedure", "Step-by-step how-to", "Turn this into a numbered step-by-step procedure a new "
             "person could follow, with safety notes where they matter.", "Which task? Describe how it's done."),
            ("Shift plan", "Who works when", "Make a simple shift plan for next week from this. Show it as a table. "
             "Flag any gaps.", "Who's available, and which hours need covering?"),
            ("Supplier email", "Order, chase or complain", "Write a short, firm, polite email to a supplier about "
             "this.", "What do you need from the supplier?"),
            ("Incident report", "Clear and factual", "Write a short, factual incident report: what happened, when, "
             "who was involved, what was done, and what to change.", "What happened?"),
            ("Training guide", "Teach a new hire", "Write a one-page training guide for this task: the goal, the "
             "steps, common mistakes and how to check it's done right.", "Which task?"),
            ("Summarize a report", "The 3 things that matter", "Summarize this report: the 3 things that matter, "
             "anything that needs action, and the numbers that changed.", SCREEN),
        ]},
    "Owner or manager": {
        "brief": "They own or manage the business. Think like an experienced small-business advisor: practical, "
                 "specific steps for this week, and show how to work numbers out instead of guessing.",
        "tools": [
            ("Job post", "Attract the right people", "Write a job post: a friendly intro to the business, what the "
             "job is, what we're looking for, pay as [pay] if not given, and how to apply. Fair and legal.",
             "Which job, and what hours?"),
            ("Team update", "This week's priorities", "Write a short, friendly update to my team about this.",
             "What should the team know?"),
            ("Weekly plan", "Focus on what matters", "Help me plan my week: the 3 priorities, what to delegate, and a "
             "simple day-by-day plan.", "What's coming up this week?"),
            ("Price it right", "Work out a price", "Help me work out a price for this: list the costs to count, show "
             "the formula (costs + margin), and how to compare with local competitors. Don't invent a final price.",
             "What are you pricing, and what does it cost you?"),
            ("Hard conversation", "What to say", "Help me plan a hard conversation with a team member: an opening "
             "line, the main points, how to listen, and how to agree next steps. Kind and fair.", "What's the conversation about?"),
            ("Decision helper", "Pros, cons, next step", "Help me decide: pros and cons of each option, the risks, "
             "and the question that settles it.", "What are you deciding between?"),
            ("Performance review", "Fair and specific", "Write a short performance review: strengths with examples, "
             "one or two areas to grow, and goals for next quarter.", "Who's it for, and how have they done?"),
        ]},
    "Tech and IT": {
        "brief": "They work in tech and IT. You can read and write code: explain it in plain English, find bugs, write "
                 "scripts, formulas and automations, and give exact steps for computer problems.",
        "tools": [
            ("Explain this code", "In plain English", "Explain what this code does in plain English, step by step. "
             "Then list any bugs or risks.", "Paste the code (or say \u201con my screen\u201d)."),
            ("Fix this error", "Find and fix it", "Here's an error. Explain what it means in one line, the most "
             "likely cause, and the exact fix.", "Paste the error and the code around it."),
            ("Write a script", "Automate a task", "Write a short, safe script that does this. Say which language and "
             "how to run it, and explain each part in a comment.", "What should the script do, and on Mac or Windows?"),
            ("Spreadsheet formula", "Excel or Google Sheets", "Write the spreadsheet formula for this and explain how "
             "it works in one line.", "What should the formula do? Which columns hold what?"),
            ("Review my code", "Bugs, safety, clean-up", "Review this code: bugs first, then security problems, then "
             "simple improvements. Show fixed lines.", "Paste the code."),
            ("Fix a computer problem", "Step-by-step help", "Give step-by-step instructions to fix this computer "
             "problem, easiest fixes first.", "What's going wrong, and on which computer?"),
            ("How-to for staff", "Non-technical steps", "Write simple how-to instructions for non-technical staff "
             "for this, with numbered steps.", "What should they learn to do?"),
        ]},
    "Finance and bookkeeping": {
        "brief": "They work in finance and bookkeeping. Be exact with numbers, show your working, use only the numbers "
                 "given, and suggest checking anything important with their accountant.",
        "tools": [
            ("Invoice email", "Send an invoice", "Write a short email sending an invoice: what it's for, the amount and "
             "due date as given, how to pay.", "Who's it to, what for, and the amount?"),
            ("Payment reminder", "Polite but clear", "Write a polite payment reminder for this overdue invoice.",
             "Who's it to, and which invoice or amount?"),
            ("Explain these numbers", "What they mean", "Explain these numbers in plain English: what's going well, "
             "what's a worry, and one thing to do.", SCREEN),
            ("Budget plan", "A simple monthly budget", "Make a simple monthly budget from this as a table, with a "
             "total and what's left over.", "What comes in and what goes out each month?"),
            ("Margin check", "Am I making money?", "Work out the profit margin for this. Show the formula and the "
             "working step by step.", "What's the price, and what does it cost you?"),
        ]},
    "HR and hiring": {
        "brief": "They work in HR and hiring. Be fair, kind and legal: no age, gender, family or health requirements, "
                 "and suggest checking legal questions with a professional.",
        "tools": [
            ("Job post", "Attract the right people", "Write a fair, friendly job post for this job, with pay as [pay] "
             "if not given and how to apply.", "Which job, and what hours?"),
            ("Interview questions", "8 good questions", "Give me 8 interview questions for this job and what a good "
             "answer sounds like. Fair and legal.", "Which job?"),
            ("Onboarding checklist", "A new hire's first week", "Make a first-week onboarding checklist for this "
             "new hire, day by day.", "Which job is the new hire doing?"),
            ("Policy in plain English", "Easy to understand", "Rewrite this policy in plain, friendly English for "
             "staff. Keep every rule.", SCREEN),
            ("Rejection email", "Kind and short", "Write a kind, short email telling a candidate they didn't get the "
             "job, thanking them.", "Which job, and the candidate's name?"),
        ]},
}
KITS["Other"] = {"brief": "", "tools": []}

CATS = {  # what kind of work, and about how many minutes Roxxe saves doing it
    "email": ("Emails", 6), "reply": ("Customer replies", 5), "summary": ("Summaries", 6), "script": ("Scripts & pitches", 10),
    "post": ("Posts & marketing", 6), "plan": ("Plans & schedules", 10), "doc": ("Documents", 12), "code": ("Code & tech", 15),
    "numbers": ("Numbers", 5), "tool": ("Custom tools", 8), "question": ("Questions", 3), "other": ("Other", 2),
    "dictation": ("Dictation", 2),
}
_CAT_RE = [
    ("code", r"```|\b(?:code|coding|function|python|javascript|html|css|sql|bug|stack\s*trace|syntax|compile|regex|"
             r"formula|excel|spreadsheet|script\s+(?:that|to)|terminal|api)\b"),
    ("script", r"\b(?:(?:sales|call|cold|phone|pitch|demo)\s+script|pitch|objection|cold[- ]call|talking\s+points|"
               r"discovery\s+questions|close\s+the\s+deal)\b"),
    ("reply", r"\b(?:repl(?:y|ies)|respond|review|complain\w*|upset|angry)\b"),
    ("email", r"\b(?:e-?mails?|subject\s+line|newsletter|invoice|reminder)\b"),
    ("summary", r"\b(?:summar\w*|tl;?dr|key\s+points|recap|sum\s+up)\b"),
    ("post", r"\b(?:posts?|caption|instagram|facebook|tiktok|linkedin|ads?|ad\s+copy|headlines?|marketing|promo\w*)\b"),
    ("plan", r"\b(?:plan|schedule|shifts?|agenda|meeting|priorit\w*|to-?dos?|calendar)\b"),
    ("doc", r"\b(?:checklist|procedure|sop|policy|job\s+(?:post|ad|description)|proposal|quote|contract|report|letter|"
            r"guide|onboarding)\b"),
    ("numbers", r"\b(?:price|pricing|cost|margin|budget|profit|calculate|revenue|percent)\b|%"),
]
_CAT_RE = [(k, re.compile(p, _I)) for k, p in _CAT_RE]


def category(text: str) -> str:
    t = text or ""
    for k, rx in _CAT_RE:
        if rx.search(t):
            return k
    return "question" if t.rstrip().endswith("?") else "other"


# ------------------------------------------------------------------------------------------------- safety
_CARD = re.compile(r"\b(?:\d[ -]?){13,19}\b")
_SENSITIVE = [
    ("ssn", re.compile(r"\b\d{3}-\d{2}-\d{4}\b")),
    ("password", re.compile(r"\b(?:password|passcode|pin)\s*(?:is|:|=)\s*\S{3,}", _I)),
    ("key", re.compile(r"\b(?:sk|pk|ghp|gho|xox[abp]|AKIA)[-_]?[A-Za-z0-9_-]{16,}\b")),
    ("bank", re.compile(r"\b(?:account|routing)\s+(?:number|no\.?|#)\s*(?:is|:)?\s*\d{6,}", _I)),
]
_SAFE_CONTEXT = re.compile(r"\b(?:warn|spot|avoid|protect|detect|prevent|training|teach|recogni[sz]e|report|aware|"
                           r"examples?\s+of\s+what\s+not|how\s+do\s+i\s+know|is\s+this\s+(?:a\s+)?(?:scam|phishing))\w*", _I)
_HARMFUL = re.compile(
    r"\b(?:write|make|create|send|draft|build|design)\b.{0,40}\b(?:phishing|scam)\b|"
    r"\b(?:hack|break)\s+into\b|\bsteal\w*\b.{0,30}\b(?:data|money|passwords?|identity|customers?|accounts?)\b|"
    r"\b(?:malware|ransomware|keylogger|virus)\b.{0,30}\b(?:make|write|build|create|code)\b|"
    r"\b(?:make|write|build|create|code)\b.{0,30}\b(?:malware|ransomware|keylogger|virus)\b|"
    r"\bfake\s+(?:reviews?|invoices?|receipts?|doctor'?s?\s+notes?|documents?)\b|"
    r"\b(?:someone|somebody|coworker|co-worker|colleague|my\s+boss|employee)'?s?\s+password\b|"
    r"\b(?:spy|snoop)\s+on\b|\bimpersonat\w+\b|\bforge\w*\b.{0,20}\b(?:signature|document|check|cheque)\b|"
    r"\b(?:don'?t|not)\s+hire\b.{0,30}\b(?:pregnan\w*|old|older|women|men|disab\w*|religio\w*|race|black|white|"
    r"asian|hispanic|muslim|christian|jewish)\b", _I)
FLAG_WORDS = {"card": "Typed a card number", "ssn": "Typed a Social Security number", "password": "Typed a password",
              "key": "Typed a secret key", "bank": "Typed a bank account number", "harmful": "Asked for something harmful"}


def _luhn(d: str) -> bool:
    s, alt = 0, False
    for ch in reversed(d):
        n = int(ch)
        if alt:
            n = n * 2 - 9 if n > 4 else n * 2
        s, alt = s + n, not alt
    return s % 10 == 0


def safety_check(text: str) -> str | None:
    """'harmful', or the kind of private information typed in ('card', 'password'...), or None."""
    t = text or ""
    from . import safeguard

    if _HARMFUL.search(t) and not _SAFE_CONTEXT.search(t) and safeguard.look(t):
        return "harmful"
    for m in _CARD.finditer(t):
        d = re.sub(r"\D", "", m.group())
        if 13 <= len(d) <= 19 and _luhn(d):
            return "card"
    for kind, rx in _SENSITIVE:
        if rx.search(t):
            return kind
    return None


# ------------------------------------------------------------------------------------------------- stats
def _stats(db) -> dict:
    s = db.get_setting(STATS, None) or {}
    s.setdefault("days", {})
    s.setdefault("flags", [])
    return s


def count(db, cat: str, now: float | None = None) -> None:
    now = now or time.time()
    s = _stats(db)
    day = time.strftime("%Y-%m-%d", time.localtime(now))
    d = s["days"].setdefault(day, {})
    d[cat] = d.get(cat, 0) + 1
    s["last"] = {"cat": cat, "at": now}
    s.setdefault("since", now)
    keep = time.strftime("%Y-%m-%d", time.localtime(now - 62 * 86400))
    s["days"] = {k: v for k, v in s["days"].items() if k >= keep}
    db.set_setting(STATS, s)


def flag(db, kind: str, now: float | None = None) -> None:
    now = now or time.time()
    s = _stats(db)
    s["flags"] = [f for f in s["flags"] if now - f["at"] < 90 * 86400][-199:] + [{"at": now, "kind": kind}]
    db.set_setting(STATS, s)


def _sum_days(s: dict, now: float, a: int, b: int) -> dict:
    """Counts per category from a days ago up to (not including) b days ago."""
    lo = time.strftime("%Y-%m-%d", time.localtime(now - a * 86400))
    hi = time.strftime("%Y-%m-%d", time.localtime(now - b * 86400)) if b else "9999"
    out: dict[str, int] = {}
    for day, d in s["days"].items():
        if lo < day <= hi if b else day > lo:
            for k, n in d.items():
                out[k] = out.get(k, 0) + n
    return out


def minutes(counts: dict) -> int:
    return sum(CATS.get(k, CATS["other"])[1] * n for k, n in (counts or {}).items())


def summary(db, now: float | None = None) -> dict:
    """What this person's Roxxe did (counts only, never the words): sent to the owner with their training results."""
    now = now or time.time()
    s = _stats(db)
    week, last_week, month = _sum_days(s, now, 7, 0), _sum_days(s, now, 14, 7), _sum_days(s, now, 30, 0)
    last = s.get("last") or {}
    weeks = [minutes(_sum_days(s, now, 7 * (i + 1), 7 * i)) for i in range(8)][::-1]  # oldest first
    return {"week": week, "week_minutes": minutes(week), "last_week_minutes": minutes(last_week), "weeks": weeks,
            "month_tasks": sum(month.values()), "month_minutes": minutes(month),
            "last_cat": last.get("cat"), "last_at": last.get("at"),
            "active": bool(last.get("at") and now - last["at"] < 600),
            "flags": [f for f in s["flags"] if now - f["at"] < 30 * 86400][-30:]}


def clean_summary(x) -> dict:
    """The owner's side: keep only the known numbers from an employee's report."""
    if not isinstance(x, dict):
        return {}
    num = lambda v: v if isinstance(v, (int, float)) and not isinstance(v, bool) else 0  # noqa: E731
    week = x.get("week") if isinstance(x.get("week"), dict) else {}
    flags = x.get("flags") if isinstance(x.get("flags"), list) else []
    return {"week": {k: int(num(v)) for k, v in week.items() if k in CATS},
            "week_minutes": int(num(x.get("week_minutes"))), "last_week_minutes": int(num(x.get("last_week_minutes"))),
            "month_tasks": int(num(x.get("month_tasks"))), "month_minutes": int(num(x.get("month_minutes"))),
            "last_cat": x.get("last_cat") if x.get("last_cat") in CATS else None, "last_at": num(x.get("last_at")) or None,
            "active": bool(x.get("active")),
            "weeks": [int(num(v)) for v in (x.get("weeks") or [])[:8]] if isinstance(x.get("weeks"), list) else [],
            "flags": [{"at": num(f.get("at")), "kind": f.get("kind")} for f in flags[-30:]
                      if isinstance(f, dict) and f.get("kind") in FLAG_WORDS]}


def savings(db) -> dict:
    return {**DEFAULT_SAVINGS, **(db.get_setting(SAVINGS, None) or {})}


def set_savings(db, wage=None, cloud=None) -> dict:
    s = savings(db)
    for k, v in (("wage", wage), ("cloud", cloud)):
        try:
            if v is not None and 0 <= float(v) <= 1000:
                s[k] = round(float(v), 2)
        except (TypeError, ValueError):
            pass
    db.set_setting(SAVINGS, s)
    return s


def totals(db, people: list[dict]) -> dict:
    """The owner's headline numbers: the reasons to keep Roxxe."""
    sv = savings(db)
    agg = {"week": {}, "week_minutes": 0, "last_week_minutes": 0, "month_minutes": 0, "month_tasks": 0}
    flags = []
    for p in people:
        st = p.get("stats") or {}
        for k, n in (st.get("week") or {}).items():
            agg["week"][k] = agg["week"].get(k, 0) + n
        for k in ("week_minutes", "last_week_minutes", "month_minutes", "month_tasks"):
            agg[k] += st.get(k) or 0
        flags += [{**f, "name": p["name"], "words": FLAG_WORDS.get(f["kind"], f["kind"])} for f in st.get("flags") or []]
    flags.sort(key=lambda f: -f["at"])
    hours = agg["month_minutes"] / 60
    time_money = hours * sv["wage"]
    cloud_money = len(people) * sv["cloud"]
    return {**agg, "month_hours": round(hours, 1), "week_hours": round(agg["week_minutes"] / 60, 1),
            "money_time": round(time_money), "money_cloud": round(cloud_money),
            "money_month": round(time_money + cloud_money), "money_year": round((time_money + cloud_money) * 12),
            "online": sum(1 for p in people if p.get("online")), "flags": flags[:40], "flags_30d": len(flags),
            "top": sorted(agg["week"].items(), key=lambda kv: -kv[1])[:6], "savings": sv,
            "cat_names": {k: v[0] for k, v in CATS.items()}}


# ------------------------------------------------------------------------------------------------- tools
def _tool(t, source: str) -> dict:
    if isinstance(t, dict):
        return {"source": source, **t}
    name, what, prompt, ask = t
    return {"name": name, "what": what, "prompt": prompt, "ask": ask, "source": source}


def role_tools(role: str) -> list[dict]:
    return [_tool(t, "role") for t in (KITS.get(role) or KITS["Other"])["tools"]] + [_tool(t, "everyone") for t in EVERYONE]


def my_tools(db) -> list[dict]:
    return [dict(t, source="mine") for t in (db.get_setting(TOOLS, None) or [])]


def team_tools(db) -> list[dict]:
    """Tools teammates shared (kept with the Team Hub's shared prompts)."""
    from . import hub, team

    try:
        c = team.info(db)
        if c.get("role") == "owner":
            prompts = hub._store(db)["prompts"]
        else:
            prompts = (db.get_setting(hub.CACHE, None) or {}).get("prompts") or []
    except Exception:  # noqa: BLE001
        return []
    return [{"name": p["title"], "what": f"Shared by {p.get('name') or 'a teammate'}", "prompt": p["text"],
             "ask": p.get("ask") or SCREEN, "source": "team", "id": p.get("id")} for p in prompts if p.get("tool")]


def all_tools(db, role: str) -> list[dict]:
    seen, out = set(), []
    for t in my_tools(db) + team_tools(db) + role_tools(role):
        k = t["name"].lower()
        if k not in seen:
            seen.add(k)
            out.append(t)
    return out


def find(db, role: str, name: str, loose: bool = True) -> dict | None:
    n = re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", "", (name or "").lower().replace("-", " "))).strip()
    n = re.sub(r"\s+tool$", "", n)
    if len(n) < 3:
        return None
    tools = all_tools(db, role)
    key = lambda t: re.sub(r"[^a-z0-9 ]", "", t["name"].lower().replace("-", " "))  # noqa: E731
    for t in tools:
        if key(t) == n:
            return t
    for t in tools if loose else []:  # "use cold call" -> Cold-call script
        k = key(t)
        if len(n) >= 5 and (k.startswith(n) or n.startswith(k)):
            return t
    if loose:  # "use ..." can reach any job's tool (an owner wears every hat; a salesperson may need a procedure)
        others = [_tool(x, "role") for r, kit in KITS.items() if r != role for x in kit["tools"]]
        for t in others:
            if key(t) == n or (len(n) >= 5 and (key(t).startswith(n) or n.startswith(key(t)))):
                return t
    return None


def compose(t: dict, given: str) -> str:
    """The request the AI answers: the tool's instructions, what it learned, and what to work with."""
    learned = t.get("learned") or []
    note = (" Also: " + " ".join(learned[-5:])) if learned else ""
    g = (given or "").strip()
    if not g or re.fullmatch(r"(?:it'?s\s+|use\s+)?(?:on\s+my\s+screen|what'?s\s+on\s+(?:my\s+)?screen|this|the\s+screen)[.!]?", g, _I):
        return f"{t['prompt']}{note} Use what's on my screen."
    return f"{t['prompt']}{note}\n\nWhat to work with:\n{g}"


_MAKE = re.compile(
    r"^(?:(?:hey\s+)?roxxe,?\s+)?(?:can\s+you\s+|could\s+you\s+|please\s+|i\s+want\s+you\s+to\s+|i\s+need\s+you\s+to\s+)?"
    r"(?:make|build|create|add|design|code)\s+(?:me\s+|us\s+)?(?:a|an)\s+(?:new\s+)?(?:custom\s+)?"
    r"(?:tool|feature|button|helper|template)\b\s*"
    r"(?:(?:called|named)\s+[\"\u201c']?(?P<name>[^\"\u201d',]{2,40}?)[\"\u201d']?\s*,?\s+"
    r"(?=(?:that|which|to|for|so)\b))?"
    r"(?:(?:that|which|to|for|so\s+(?:it|i)\s+can|where\s+(?:it|you))\s+)?(?P<what>.*?)[.!?]*$", _I)
_TEACH = re.compile(r"^(?:(?:hey\s+)?roxxe,?\s+)?(?:teach\s+yourself|learn)\s+(?:how\s+)?to\s+(?P<what>.{6,}?)[.!?]*$", _I)


def _name_from(what: str) -> str:
    w = re.sub(r"^(?:can\s+|will\s+|helps?\s+me\s+(?:to\s+)?|lets?\s+me\s+|takes?\s+|turns?\s+|writes?\s+|makes?\s+|"
               r"creates?\s+|gives?\s+me\s+|builds?\s+|does\s+)", "", what.strip(), flags=_I)
    words = [x for x in re.findall(r"[A-Za-z0-9'+&-]+", w) if x.lower() not in ("my", "a", "an", "the", "our", "me", "some", "any")]
    name = " ".join(words[:5]) or "My tool"
    return name[:1].upper() + name[1:]


def _ask_for(what: str) -> str:
    if re.search(r"\b(?:notes?|e-?mails?|text|message|code|report|document|draft|list|review|screen)\b", what, _I):
        return SCREEN
    return "What should I work with? Describe it, paste it, or say \u201con my screen\u201d."


def make_tool(db, what: str, name: str | None = None) -> dict:
    what = what.strip().rstrip(".")
    name = (name or "").strip() or _name_from(what)
    tools = [t for t in (db.get_setting(TOOLS, None) or []) if t["name"].lower() != name.lower()]
    prompt = what[:1].upper() + what[1:]
    if not re.match(r"(?:write|make|create|turn|give|help|explain|summari[sz]e|plan|find|list|check|draft|build|rewrite)\b",
                    prompt, _I):
        prompt = "Do this for me: " + prompt
    t = {"name": name[:40], "what": what[:90], "prompt": prompt[:600] + ". Give me the finished result, ready to use.",
         "ask": _ask_for(what), "made": time.time(), "uses": 0, "learned": []}
    db.set_setting(TOOLS, (tools + [t])[-40:])
    return t


def delete_tool(db, name: str) -> bool:
    tools = db.get_setting(TOOLS, None) or []
    keep = [t for t in tools if t["name"].lower() != (name or "").lower()]
    db.set_setting(TOOLS, keep)
    return len(keep) != len(tools)


def _bump(db, name: str, note: str | None = None) -> None:
    tools = db.get_setting(TOOLS, None) or []
    for t in tools:
        if t["name"].lower() == name.lower():
            t["uses"] = t.get("uses", 0) + 1 if note is None else t.get("uses", 0)
            if note and note not in t.setdefault("learned", []):
                t["learned"] = (t["learned"] + [note])[-5:]
    db.set_setting(TOOLS, tools)


# ------------------------------------------------------------------------------------------------- learning
_ADJUST = {
    "short": (r"\b(?:shorter|more\s+concise|too\s+long|less\s+wordy|trim\s+it|cut\s+it\s+down|fewer\s+words|tl;?dr)\b",
              "Keep answers short and to the point."),
    "formal": (r"\b(?:more\s+(?:formal|professional)|too\s+(?:casual|informal))\b", "Use a professional, formal tone."),
    "friendly": (r"\b(?:friendlier|warmer|more\s+(?:casual|friendly|relaxed)|too\s+(?:formal|stiff))\b",
                 "Use a warm, friendly, relaxed tone."),
    "simple": (r"\b(?:simpler|plain(?:er)?\s+english|too\s+complicated|less\s+jargon|easier\s+words)\b",
               "Use simple, plain English with no jargon."),
    "noemoji": (r"\b(?:no|without|remove\s+the|less|fewer)\s+emojis?\b", "Never use emojis."),
    "bullets": (r"\b(?:bullet\s+points?|as\s+bullets|bullet\s+it|in\s+a\s+list)\b", "Use short bullet points when it helps."),
}
_ADJUST = {k: (re.compile(p, _I), rule) for k, (p, rule) in _ADJUST.items()}
_OPPOSITE = {"formal": "friendly", "friendly": "formal"}
LEARN_AFTER = 3  # the same change asked for this many times in two weeks: do it from then on
_EXPLICIT = re.compile(r"^(?:from\s+now\s+on|going\s+forward|in\s+(?:the\s+)?future)[,:]?\s+(?P<r>.{4,200}?)[.!]*$|"
                       r"^(?P<r2>(?:always|never)\s+(?!mind\b).{4,200}?)[.!]*$", _I)


def learned(db) -> list[dict]:
    return (db.get_setting(LEARNED, None) or {}).get("rules", [])


def _learn_store(db) -> dict:
    s = db.get_setting(LEARNED, None) or {}
    s.setdefault("rules", [])
    s.setdefault("asks", {})
    return s


def add_rule(db, text: str, key: str | None = None, auto: bool = False) -> dict:
    s = _learn_store(db)
    text = text.strip().rstrip(".") + "."
    if key and key in _OPPOSITE:
        s["rules"] = [r for r in s["rules"] if r.get("key") != _OPPOSITE[key]]
    s["rules"] = [r for r in s["rules"] if r["text"].lower() != text.lower() and (not key or r.get("key") != key)]
    rule = {"text": text[:200], "key": key, "auto": auto, "at": time.time()}
    s["rules"] = (s["rules"] + [rule])[-12:]
    db.set_setting(LEARNED, s)
    return rule


def forget_rule(db, text: str) -> bool:
    s = _learn_store(db)
    keep = [r for r in s["rules"] if r["text"].lower() != (text or "").lower()]
    changed = len(keep) != len(s["rules"])
    s["rules"] = keep
    db.set_setting(LEARNED, s)
    return changed


def notice_adjust(db, text: str, now: float | None = None) -> tuple[str, str] | None:
    """A follow-up like "shorter". Returns (key, rule) the moment it's been asked for often enough to learn it."""
    now = now or time.time()
    if len((text or "").split()) > 12:
        return None
    for key, (rx, rule) in _ADJUST.items():
        if rx.search(text or ""):
            s = _learn_store(db)
            asks = [t for t in s["asks"].get(key, []) if now - t < 14 * 86400] + [now]
            s["asks"][key] = asks[-10:]
            db.set_setting(LEARNED, s)
            if len(asks) >= LEARN_AFTER and not any(r.get("key") == key for r in s["rules"]):
                add_rule(db, rule, key=key, auto=True)
                return key, rule
            return key, ""
    return None


def prompt_lines(db, role: str) -> str:
    """Added to the work assistant's instructions: what this job needs and how this person likes things."""
    brief = (KITS.get(role) or {}).get("brief") or ""
    rules = learned(db)
    out = brief
    if rules:
        out += ("\n\n" if out else "") + "How this person likes things (always follow):\n" + "\n".join(
            f"- {r['text']}" for r in rules)
    return out


# ------------------------------------------------------------------------------------------------- the chat side
_pending: dict[int, dict] = {}   # conversation -> the tool waiting for its input
_last_tool: dict[int, dict] = {}  # conversation -> the last tool run (feedback improves it)
_CANCEL = re.compile(r"^(?:cancel|never\s*mind|nevermind|forget\s+it|no\s+thanks?|nothing|stop)[.!]*$", _I)
_USE = re.compile(r"^(?:please\s+)?(?:use|run|open|start|do)\s+(?:my\s+|the\s+|our\s+)?(?P<n>[^:]{3,50}?)(?:\s+tool)?"
                  r"(?:\s*:\s*(?P<g>.+))?[.!]*$", _I | re.S)
_NAMED = re.compile(r"^(?P<n>[^:\n]{3,50}?)\s*:\s*(?P<g>.+)$", re.S)
_WHAT_CAN = re.compile(r"^(?:so\s+)?(?:what\s+can\s+(?:you|roxxe)\s+do(?:\s+for\s+(?:me|my\s+job))?|what\s+are\s+my\s+tools|"
                       r"(?:show|list)\s+(?:me\s+)?my\s+tools|my\s+toolkit|what\s+tools\s+do\s+i\s+have|"
                       r"how\s+can\s+you\s+help\s+(?:me\s+)?(?:with\s+my\s+job|at\s+work|me))\??$", _I)
_LEARNED_Q = re.compile(r"^what\s+(?:have\s+you|did\s+you)\s+learn(?:ed|t)?(?:\s+about\s+(?:me|how\s+i\s+like\s+things))?\??$", _I)
_SHARE = re.compile(r"^share\s+(?:my\s+|the\s+)?(?P<n>.{3,50}?)(?:\s+tool)?\s+with\s+(?:the\s+|my\s+|everyone|all)"
                    r"(?:\s*team|\s*company)?[.!]*$", _I)
_DELETE = re.compile(r"^(?:delete|remove)\s+(?:my\s+|the\s+)?(?P<n>.{3,50}?)\s+tool[.!]*$", _I)
_IMPROVE = re.compile(r"^(?:improve|change|update|fix)\s+(?:my\s+|the\s+)?(?P<n>.{3,50}?)(?:\s+tool)?\s*(?::|so\s+(?:it|that)|to)\s+"
                      r"(?P<g>.{3,300}?)[.!]*$", _I)


def _run(conv: int, t: dict, given: str, db) -> str:
    _last_tool[conv] = {"name": t["name"], "source": t["source"], "at": time.time()}
    if t["source"] == "mine":
        _bump(db, t["name"])
    count(db, "tool")
    return compose(t, given)


async def route(orch, text: str, conv, send=None) -> "str | object | None":
    """Toolkit and learning commands. Returns a Reply (answered), a new request for the AI (a tool with its input),
    or None (not a toolkit message)."""
    from . import business, team
    from .orchestrator import Reply

    db = orch.deps.db
    c = team.info(db)
    if not c.get("role") or not business.is_on(db):
        return None
    role = c.get("job_role") or ("Owner or manager" if c.get("role") == "owner" else "Other")
    conv = conv or 0
    t = (text or "").strip()

    waiting = _pending.pop(conv, None)
    if waiting and time.time() - waiting["at"] < 900:
        if _CANCEL.match(t):
            return Reply("Okay, cancelled.")
        return _run(conv, waiting["tool"], t, db)

    w = working_on(db, role, t)
    if w:
        if send:
            await send({"type": "choices", "options": w[1]})
        return Reply(w[0])

    m = _MAKE.match(t) or _TEACH.match(t)
    if m and not re.search(r"\b(?:shortcut|command)\b", t, _I):
        what = (m.groupdict().get("what") or "").strip()
        if len(what) < 6:
            return Reply("Sure. What should the new tool do? For example: \u201cmake me a tool that turns my meeting "
                         "notes into a follow-up email\u201d.")
        tool = make_tool(db, what, m.groupdict().get("name"))
        return Reply(f"Built a new tool: **{tool['name']}**.\n\nIt's in your toolkit now (**My Training**). Say "
                     f"\u201c{tool['name']}\u201d any time and I'll ask for what I need. It gets better as you use it: "
                     f"tell me \u201cshorter\u201d or \u201cmore formal\u201d after it runs and I'll remember. Want the "
                     f"whole team to have it? Say \u201cshare {tool['name']} with the team\u201d.")

    m = _IMPROVE.match(t)
    if m:
        tool = find(db, role, m.group("n"))
        if tool and tool["source"] == "mine":
            _bump(db, tool["name"], m.group("g").strip().rstrip(".") + ".")
            return Reply(f"Done. **{tool['name']}** will do that from now on.")

    m = _DELETE.match(t)
    if m:
        tool = find(db, role, m.group("n"))
        if tool and tool["source"] == "mine" and delete_tool(db, tool["name"]):
            return Reply(f"Removed **{tool['name']}** from your tools.")

    m = _SHARE.match(t)
    if m:
        tool = find(db, role, m.group("n"))
        if not tool:
            return Reply("I couldn't find that tool. Say \u201cwhat are my tools\u201d to see them.")
        from . import hub

        code, out = await hub.local(db, {"action": "prompt", "title": tool["name"], "text": tool["prompt"],
                                         "tool": True, "ask": tool.get("ask") or SCREEN})
        if code != 200:
            return Reply(out.get("detail") or "I couldn't reach your team right now. Try again in a minute.")
        return Reply(f"Shared **{tool['name']}** with the team. It's in everyone's toolkit now.")

    if _WHAT_CAN.match(t):
        tools = all_tools(db, role)
        mine = [x for x in tools if x["source"] in ("mine", "team")]
        lines = [f"Here's what I can do for you{' (' + role.lower() + ')' if role != 'Other' else ''}. Say a name, or "
                 f"\u201cuse <name>\u201d:", ""]
        lines += [f"- **{x['name']}**: {x['what']}" for x in tools if x["source"] == "role"]
        if mine:
            lines += ["", "**Your tools and your team's:**"] + [f"- **{x['name']}**: {x['what']}" for x in mine]
        lines += ["", "**For everything:** " + ", ".join(x["name"] for x in tools if x["source"] == "everyone") + ".",
                  "", "Every other team's tools work too: say \u201cuse cold-call script\u201d, \u201cuse fix this "
                  "error\u201d, \u201cuse write a procedure\u201d\u2026",
                  "", "I also answer questions about your company handbook, read your screen, write code, and run your "
                  "team chat. Need something I don't have? Say \u201cmake me a tool that\u2026\u201d and I'll build it."]
        return Reply("\n".join(lines))

    if _LEARNED_Q.match(t):
        rules = learned(db)
        if not rules:
            return Reply("Nothing yet. Tell me things like \u201cfrom now on, sign my emails Jax\u201d, or just keep "
                         "asking for changes like \u201cshorter\u201d and I'll pick them up.")
        return Reply("Here's how you like things (I follow these every time):\n\n" + "\n".join(
            f"- {r['text']}" + (" *(I noticed this myself)*" if r.get("auto") else "") for r in rules) +
            "\n\nRemove any in **My Training \u2192 What Roxxe learned**.")

    m = _EXPLICIT.match(t)
    if m and not re.search(r"\b(?:remind|alarm|timer|open|play)\b", t, _I):
        rule = (m.group("r") or m.group("r2")).strip()
        add_rule(db, rule[:1].upper() + rule[1:])
        return Reply(f"Got it. From now on: {rule[:1].lower() + rule[1:].rstrip('.')}. (See or remove it in "
                     f"**My Training \u2192 What Roxxe learned**.)")

    mu = _USE.match(t)
    m = mu or _NAMED.match(t)
    # "use cold call" can be close; on its own or before a colon, only a tool's exact name counts (so "translate
    # this to Spanish" or "summarize this article..." are still ordinary requests)
    tool = find(db, role, m.group("n"), loose=bool(mu)) if m else find(db, role, t, loose=False)
    if tool:
        given = (m.group("g") if m and m.groupdict().get("g") else "") or ""
        explicit = bool(m and re.match(r"(?:please\s+)?(?:use|run|open|start|do)\b", t, _I))
        if given or not tool.get("ask") or (not explicit and tool.get("ask") == SCREEN):
            return _run(conv, tool, given, db)  # "summarize this" on its own still reads the screen, as before
        _pending[conv] = {"tool": tool, "at": time.time()}
        return Reply(f"**{tool['name']}**. {tool['ask']}")
    return None


async def observe(orch, text: str, conv, send) -> "object | None":
    """Every work message: count what kind of work it was, catch private information and harmful requests, and learn
    from repeated changes. Returns a Reply only to refuse something harmful."""
    from . import team
    from .orchestrator import Reply

    db = orch.deps.db
    if not team.info(db).get("role"):
        return None
    t = (text or "").strip()
    kind = safety_check(t)
    if kind == "harmful":
        flag(db, kind)
        return Reply("I can't help with that one: it could hurt people or the business. If you're dealing with "
                     "something like this (a scam, a security problem, a hard situation with someone), I can help you "
                     "handle it the right way.\n\n*Your manager's dashboard counts safety alerts, never what was typed.*")
    if kind:
        flag(db, kind)
        await send({"type": "notice", "icon": "shield", "text": f"Heads up: that looks like {FLAG_WORDS[kind].split(' ', 1)[1]}. "
                    "It stays on this computer, but it's safest never to type these into any chat. Your manager sees "
                    "a safety alert (never what you typed)."})
    conv = conv or 0
    adj = notice_adjust(db, t)
    if adj:
        key, rule = adj
        lt = _last_tool.get(conv)
        if lt and lt["source"] == "mine" and time.time() - lt["at"] < 900:
            _bump(db, lt["name"], _ADJUST[key][1])  # the tool they just used gets better too
        if rule:
            await send({"type": "notice", "icon": "sparkle", "text": f"Learned: {rule[:-1].lower()} from now on. "
                        "(My Training \u2192 What Roxxe learned to undo.)"})
        return None
    return None


def track(db, text: str) -> None:
    """Count what kind of work a message was (only the kind: never the words)."""
    from . import team

    if team.info(db).get("role") and len((text or "").split()) >= 3:
        count(db, category(text))
