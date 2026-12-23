"""Roxxe for Business: business mode, and the personal features it hides (never deletes).

In business mode Roxxe keeps its work features and hides these. Each can be turned back on in
Settings > Extra features ("extra_features" in the settings), and business mode itself can be turned off there.

Hidden features are stopped at the front door: a request for one gets a short "this is turned off" answer with where to
turn it on, and the Mac app stops suggesting them (hidden_patterns is sent to it with the other settings).
"""
from __future__ import annotations

import re

_I = re.I

# key -> (name, what it does, the words that ask for it)
HIDDEN = {
    "music": ("Music", "Play songs, artists and mixes in Apple Music or Spotify",
              r"^\s*(?:(?:please|can\s+you|could\s+you|hey\s+roxxe,?)\s+)*(?:play|shuffle|queue)\s+(?!(?:the\s+)?(?:video|"
              r"training|recording|meeting|presentation|slides?|demo)\b)\S|\b(?:next|previous|skip\s+(?:this|the))\s+"
              r"(?:song|track)\b|\b(?:pause|stop|resume)\s+(?:the\s+)?(?:music|song|spotify)\b|\bapple\s+music\b|"
              r"\b(?:playlist|music\s+for)\b"),
    "homework": ("Homework help", "Help with school worksheets, homework and quizzes",
                 r"\b(?:homework|worksheet|school\s+assignment|my\s+(?:class|teacher)|answer\s+(?:this|the)\s+quiz|"
                 r"do\s+(?:this|my|the)\s+(?:quiz|assignment))\b"),
    "shopping": ("Coupons and prices", "Find coupon codes and cheaper prices when shopping",
                 r"\b(?:coupons?|promo\s+codes?|discount\s+codes?|cheaper\s+(?:price|one|somewhere)|"
                 r"(?:best|lower|lowest)\s+price\s+(?:for|on)|find\s+(?:a\s+)?deal)\b"),
    "jobs": ("Job applications", "Apply to jobs for you with your resume",
             r"\bapply\s+(?:to|for)\s+(?:\w+\s+){0,4}?(?:jobs?|positions?|roles?)\b|\bjob\s+applications?\b|"
             r"\b(?:here'?s|this\s+is|save)\s+my\s+(?:resume|cv)\b"),
    "fortune": ("Fortune cookie", "A fortune cookie when you open your computer",
                r"\bfortune\s+cookies?\b|\bmy\s+fortune\b"),
    "images": ("Image making", "Draw pictures from a description, and the gallery",
               r"^\s*(?:(?:please|can\s+you|could\s+you|hey\s+roxxe,?)\s+)*(?:draw|paint|sketch|illustrate)\b|"
               r"\b(?:make|create|generate|give\s+me)\s+(?:me\s+)?(?:an?\s+)?(?:image|picture|drawing|painting|"
               r"illustration|wallpaper|art(?:work)?)\s+(?:of|for|with|showing)\b"),
    "youtubers": ("YouTuber finder", "Find YouTube creators by topic and subscriber count",
                  r"\b(?:find|list|get|search\s+for)\s+(?:me\s+)?(?:\d+\s+)?(?:\w+\s+){0,3}?(?:youtubers?|youtube\s+"
                  r"(?:channels?|creators?))\b"),
    "history": ("Clipboard and browser history", "Remember what you copied and the websites you visited",
                r"\b(?:clipboard\s+history|(?:what\s+did\s+i|things?\s+i)\s+copy|i\s+copied|browser\s+history|"
                r"safari\s+history|(?:websites?|sites?|pages?)\s+i\s+(?:visited|went\s+to|was\s+on))\b"),
}
_RE = {k: re.compile(v[2], _I) for k, v in HIDDEN.items()}

# "turn off the music" means stop the song, so turning a FEATURE on/off needs the word "feature" (or "business mode")
SWITCH_RE = re.compile(r"^\s*(?:turn|switch)\s+(on|off)\s+(?:the\s+)?(.+?\s+features?|business\s+mode)\s*[.!]*$|"
                       r"^\s*(enable|disable|hide|unhide)\s+(?:the\s+)?(.+?)(?:\s+features?)?\s*[.!]*$", _I)


def is_on(db) -> bool:
    """Business mode: on unless the owner turned it off in Settings."""
    return bool(db.get_setting("business_mode", True))


MANAGER_SWITCH = "Only a manager can turn business mode off."


def may_switch_off(db) -> bool:
    """Business mode off also means no seat code is asked for, so only a manager whose seat is active may do it."""
    import os

    from . import team
    c = team.info(db)
    return c.get("role") == "owner" and bool(c.get("seat_code") or os.environ.get("ROXXE_NO_SEAT"))


def extras(db) -> dict:
    got = db.get_setting("extra_features", {}) or {}
    return {k: bool(got.get(k, True)) for k in HIDDEN}  # all on unless the owner switched one off


def hidden(db) -> list[str]:
    """The feature keys that are hidden right now."""
    if not is_on(db):
        return []
    on = extras(db)
    return [k for k in HIDDEN if not on[k]]


def which(text: str) -> str | None:
    """The hidden-able feature a request asks for, if any."""
    for k, r in _RE.items():
        if r.search(text or ""):
            return k
    return None


def patterns(db) -> list[str]:
    """For the Mac app: suggestions whose request matches one of these aren't shown."""
    return [HIDDEN[k][2] for k in hidden(db)]


def set_extra(db, key: str, on: bool) -> None:
    got = dict(db.get_setting("extra_features", {}) or {})
    got[key] = bool(on)
    db.set_setting("extra_features", got)


def _feature_named(words: str) -> str | None:
    w = words.lower().strip()
    for k, (name, _desc, _) in HIDDEN.items():
        if w in (k, name.lower()) or w.rstrip("s") == k.rstrip("s") or k in w or name.lower() in w:
            return k
    aliases = {"songs": "music", "spotify": "music", "coupons": "shopping", "deals": "shopping", "pictures": "images",
               "drawing": "images", "image generation": "images", "fortune cookies": "fortune", "job": "jobs",
               "youtube": "youtubers", "clipboard": "history", "browser": "history"}
    for a, k in aliases.items():
        if a in w:
            return k
    return None


def gate(db, text: str) -> tuple[str, bool] | None:
    """(a short answer, whether a switch changed) when the request is for a hidden feature or turns one on/off."""
    m = SWITCH_RE.match(text or "")
    if m:
        verb = (m.group(1) or m.group(3) or "").lower()
        key = _feature_named(re.sub(r"\s+features?$", "", m.group(2) or m.group(4) or "", flags=_I))
        if key:
            on = verb in ("on", "enable", "unhide")
            set_extra(db, key, on)
            name = HIDDEN[key][0]
            return (f"{name} is on. Turn it off any time in Settings \u2192 Extra features." if on else
                    f"{name} is off. Turn it back on any time in Settings \u2192 Extra features."), True
        if re.search(r"\bbusiness\s+mode\b", text, _I):
            from . import team

            on = verb in ("on", "enable", "unhide")
            if not on and team.info(db).get("role") == "employee":
                return MANAGER_SWITCH, False
            db.set_setting("business_mode", on)
            return ("Business mode is on: Roxxe shows work features only. Personal ones are in Settings \u2192 Extra "
                    "features." if on else "Business mode is off: every Roxxe feature is back."), True
    key = which(text)
    if key and key in hidden(db):
        name, desc, _ = HIDDEN[key]
        return (f"**{name}** is turned off in Roxxe for Business. To use it, go to **Settings \u2192 Extra features** "
                f"and turn on {name}, or say \u201cturn on the {name.lower()} feature\u201d."), False
    return None


# Roxxe for Business: the instructions every work answer follows. About 250 words on purpose: on a processor-only Mac
# the AI reads every word before it can start, and this text never changes between questions, so it's read once and
# then remembered. Written from what small models got wrong on Dec 20: "process your refund" in a delay email (made up),
# "$100 per hour" for catering pricing (made up), and "write great content" for Google reviews (too vague).
WORK_PROMPT = """You are {name}, the private AI work assistant for {company}. You run on this computer and nothing leaves it. You are helping {who}{job}.

How you answer:
- Act like a sharp, experienced assistant to a small-business owner: practical, specific, confident, plain English.
- Start with the answer or the finished piece. No warm-up sentence, no "As an AI", no repeating the question.
- Writing (emails, replies, posts, job ads, announcements): write only the finished text, ready to copy. Emails: "Subject:" line, greeting, 2 or 3 short paragraphs, sign-off. No lists, tips or steps inside an email.
- Use only the facts the user gave you. Never add prices, deposits, dates, refunds, discounts, reasons, policies or promises they didn't mention: write a placeholder in square brackets instead, like [new date] or [reason].
- Advice (pricing, marketing, hiring, staff, customers, operations): give 3 to 5 specific steps the person can do this week. Show how to work out numbers (for example: cost per person + 30-40% margin) instead of guessing figures.
- Follow the rules of the platforms you mention: never suggest paying, rewarding or discounting people for reviews (Google and Yelp ban it), fake reviews, spam or buying followers.
- Customer-facing tone: warm, professional and brief. Apologise once, give the fix, thank them.
- Keep answers under 150 words unless they ask for more. Use short lists when they help.
- Short follow-ups ("shorter", "more formal", "again", "make it friendlier") are about your last answer.
- Things on the computer (opening apps, sending, reminders) are done by Roxxe's own system. Never say you did something unless the conversation shows "Done:".
- If you aren't sure, say so in a few words. Never make up facts about the person, the company or the world.
- Never ask for, store or repeat passwords, codes or card numbers.

Example. User: "email a customer that their order is late"
Subject: An update on your order

Hi [customer name],

I'm sorry to let you know your order is running a little late. It should now arrive on [new date].

Thank you for your patience, and please reply if you have any questions.

Best,
[your name]
{company}

Each message may begin with a <context> block (time, memories, screen). Use it when it helps; never repeat it."""


# Said right next to the question (small models follow a note there far better than a rule in the instructions).
# Each one fixes a mistake the mid-size model made on Dec 20.
_WORK_NOTES = [
    (r"\breviews?\b", "Rule: never suggest discounts, freebies, giveaways or any reward for leaving a review (Google and "
                     "Yelp ban it). Good ways: ask in person at the best moment, a QR code or short link on receipts and "
                     "the counter, a follow-up message, and replying to every review."),
    (r"\b(?:price|pricing|charge|quote|cost)\b", "Show how to work the price out (costs + margin, compare local rivals); "
                     "don't make up a final price."),
    (r"\b(?:hire|hiring|job\s+(?:post|ad|description|listing)|interview|applicants?)\b",
     "Keep it fair and legal: no age, gender, family or health requirements."),
    (r"\b(?:refund|complain\w*|angry|upset|unhappy|wrong\s+order|late|delay\w*)\b",
     "Don't promise a refund, credit or discount unless the user said so; use [what we'll do] instead."),
]


def work_note(text: str) -> str:
    t = text or ""
    return " ".join(n for pat, n in _WORK_NOTES if re.search(pat, t, re.I))
