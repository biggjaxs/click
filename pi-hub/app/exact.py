"""Questions with one exact answer that small AI models get wrong, because they read words in chunks, not letters,
and don't know today's date: spelling backwards, counting letters, the first letter, what comes next in a pattern,
"this coming Friday", "10 days from today". Roxxe works these out itself, instantly. Each one returns None when the
question isn't one of these (then the AI answers as usual).
"""
from __future__ import annotations

import datetime as dt
import re

_Q = r"[\"'“”‘’]"
_WORD = rf"{_Q}?(?P<w>[A-Za-z][A-Za-z'-]*){_Q}?"
_NUMWORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
             "ten": 10, "eleven": 11, "twelve": 12, "a": 1, "an": 1, "a couple of": 2, "a few": 3, "fourteen": 14,
             "fifteen": 15, "twenty": 20, "thirty": 30, "a hundred": 100}
_ORD = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5, "sixth": 6, "seventh": 7, "eighth": 8,
        "ninth": 9, "tenth": 10, "1st": 1, "2nd": 2, "3rd": 3, "4th": 4, "5th": 5, "6th": 6, "7th": 7, "8th": 8,
        "9th": 9, "10th": 10}
_DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


def _n(s: str) -> int | None:
    s = (s or "").strip().lower()
    if s.isdigit():
        return int(s)
    return _NUMWORDS.get(s)


def _just(text: str) -> bool:
    """They want the bare answer ('just the letter', 'nothing else')."""
    return bool(re.search(r"\b(?:just|only|nothing\s+else|one\s+word|no\s+other)\b", text, re.I))


# ---- letters and words ---------------------------------------------------------------------------------------------

def words(text: str) -> str | None:
    t = (text or "").strip()
    bare = _just(t)
    # "spell computer backwards" / "what is cat spelled backwards" / "reverse the word hello"
    m = (re.search(rf"\b(?:spell|write|say)\s+(?:the\s+word\s+)?{_WORD}\s+(?:backwards?|in\s+reverse|reversed)\b", t, re.I)
         or re.search(rf"\b(?:reverse|flip)\s+(?:the\s+(?:word|letters\s+(?:in|of))\s+)?{_WORD}\s*(?:[?.!]|$)", t, re.I)
         or re.search(rf"\b(?:what\s+is|what'?s)\s+(?:the\s+word\s+)?{_WORD}\s+(?:spelled|spelt|written)\s+backwards?\b", t, re.I)
         or re.search(rf"\b{_WORD}\s+(?:spelled|spelt|written)\s+backwards?\b", t, re.I))
    if m:
        w = m.group("w")
        r = w[::-1].lower() if w.islower() or w.istitle() else w[::-1]
        return r if bare else f"{w} backwards is **{r}**."
    # "how many r's are in strawberry" / "how many times does the letter r appear in strawberry"
    m = (re.search(rf"\bhow\s+many\s+(?:times\s+(?:does|do|is)\s+)?(?:the\s+)?(?:letter\s+)?{_Q}?(?P<l>[a-z]){_Q}?(?:'?s)?\s+"
                   rf"(?:(?:letters?\s+)?(?:are\s+(?:there\s+)?|is\s+(?:there\s+)?)?(?:appear|show\s+up|occur)?\s*)?"
                   rf"(?:in|does)\s+(?:the\s+word\s+)?{_WORD}", t, re.I))
    if m and len(m.group("w")) > 1:
        letter, w = m.group("l").lower(), m.group("w")
        c = w.lower().count(letter)
        if bare:
            return str(c)
        return f"There {'is' if c == 1 else 'are'} **{c}** “{letter}”{'' if c == 1 else 's'} in {w}."
    # "how many letters are in elephant"
    m = re.search(rf"\bhow\s+many\s+(?:letters|characters)\s+(?:are\s+)?(?:there\s+)?(?:in|does)\s+(?:the\s+word\s+)?{_WORD}",
                  t, re.I)
    if m:
        w = m.group("w")
        n = sum(ch.isalpha() for ch in w)
        return str(n) if bare else f"{w} has **{n}** letters."
    # "how many vowels are in banana"
    m = re.search(rf"\bhow\s+many\s+(?P<k>vowels|consonants)\s+(?:are\s+)?(?:there\s+)?(?:in|does)\s+(?:the\s+word\s+)?{_WORD}",
                  t, re.I)
    if m:
        w = m.group("w").lower()
        v = sum(ch in "aeiou" for ch in w)
        n = v if m.group("k").lower() == "vowels" else sum(ch.isalpha() for ch in w) - v
        return str(n) if bare else f"{m.group('w')} has **{n}** {m.group('k').lower()}."
    # "what is the first / last / third letter of elephant"
    m = re.search(rf"\b(?:the\s+)?(?P<o>first|last|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|\d+(?:st|nd|rd|th))"
                  rf"\s+letter\s+(?:of|in)\s+(?:the\s+word\s+)?{_WORD}", t, re.I)
    if m:
        w, o = m.group("w"), m.group("o").lower()
        letters = [ch for ch in w if ch.isalpha()]
        i = len(letters) if o == "last" else _ORD.get(o)
        if not i or i > len(letters):
            return f"{w} only has {len(letters)} letters."
        ch = letters[i - 1].lower()
        return ch.upper() if bare else f"The {o} letter of {w} is **{ch.upper()}**."
    # "spell elephant" / "how do you spell necessary" (letters one by one)
    m = re.search(rf"^(?:(?:can\s+you|please|now)\s+)*(?:spell|how\s+(?:do\s+you|do\s+i|to)\s+spell)\s+(?:the\s+word\s+)?{_WORD}"
                  rf"\s*(?:out\s*)?(?:for\s+me\s*)?[?.!]*$", t, re.I)
    if m and len(m.group("w")) > 1:
        w = m.group("w")
        return "-".join(w.upper()) if bare else f"{w}: **{'-'.join(w.upper())}**"
    # "how many words are in this sentence: ..."
    m = re.search(r"\bhow\s+many\s+words\s+(?:are\s+)?(?:there\s+)?in\s+(?:this|the|that)?\s*(?:sentence|phrase|text)?\s*[:\-]?\s*"
                  rf"{_Q}?(?P<s>[^\"“”]+?){_Q}?\s*[?.!]*$", t, re.I)
    if m and len(m.group("s").split()) >= 2:
        n = len(re.findall(r"[A-Za-z0-9'-]+", m.group("s")))
        return str(n) if bare else f"That has **{n}** words."
    # "is racecar a palindrome"
    m = re.search(rf"\bis\s+(?:the\s+word\s+)?{_WORD}\s+a\s+palindrome\b", t, re.I)
    if m:
        w = re.sub(r"[^a-z]", "", m.group("w").lower())
        yes = w == w[::-1]
        return ("Yes" if yes else "No") + ("." if bare else f", {m.group('w')} {'reads' if yes else 'does not read'} "
                                                             "the same backwards.")
    # "put these words in alphabetical order: pear, apple, mango"
    m = re.search(r"\b(?:alphabetical(?:\s+order)?|alphabeti[sz]e|a\s+to\s+z)\b.*?[:\-]\s*(?P<l>.+)$", t, re.I) or \
        re.search(r"\b(?:alphabeti[sz]e|sort|put)\s+(?:these|this\s+list|the\s+words)?\s*(?P<l>[A-Za-z' ]+(?:,\s*(?:and\s+)?"
                  r"[A-Za-z' ]+){2,})\s+(?:in\s+)?(?:alphabetical(?:ly|\s+order)|a\s+to\s+z)", t, re.I)
    if m:
        items = [re.sub(r"^\s*and\s+", "", x).strip(" .?!") for x in re.split(r",|\band\b", m.group("l")) if x.strip(" .?!")]
        items = [x for x in items if x and re.match(r"^[A-Za-z][A-Za-z' -]*$", x)]
        if len(items) >= 2:
            return ", ".join(sorted(items, key=str.lower))
    return None


# ---- patterns: "what comes next" -----------------------------------------------------------------------------------

def _next_num(xs: list[float]) -> float | None:
    if len(xs) < 3:
        return None
    d = [b - a for a, b in zip(xs, xs[1:])]
    if all(abs(x - d[0]) < 1e-9 for x in d):
        return xs[-1] + d[0]  # +2 each time
    if all(x != 0 for x in xs[:-1]):
        r = [b / a for a, b in zip(xs, xs[1:])]
        if all(abs(x - r[0]) < 1e-9 for x in r):
            return xs[-1] * r[0]  # x2 each time
    if len(xs) >= 4 and all(abs(xs[i] - (xs[i - 1] + xs[i - 2])) < 1e-9 for i in range(2, len(xs))):
        return xs[-1] + xs[-2]  # 1, 1, 2, 3, 5
    dd = [b - a for a, b in zip(d, d[1:])]
    if len(dd) >= 2 and all(abs(x - dd[0]) < 1e-9 for x in dd):
        return xs[-1] + d[-1] + dd[0]  # 1, 4, 9, 16 (the gaps grow by the same amount)
    return None


def sequence(text: str) -> str | None:
    t = (text or "").strip()
    if not re.search(r"\b(?:next|comes\s+(?:next|after)|missing|continue|pattern|sequence|follows?)\b", t, re.I):
        return None
    bare = _just(t)
    nums = re.search(r"(?P<s>-?\d+(?:\.\d+)?(?:\s*,\s*-?\d+(?:\.\d+)?){2,})", t)
    if nums:
        xs = [float(x) for x in re.split(r"\s*,\s*", nums.group("s"))]
        nx = _next_num(xs)
        if nx is None:
            return None
        s = str(int(nx)) if float(nx).is_integer() else f"{nx:g}"
        return s if bare else f"The next number is **{s}**."
    lets = re.search(r"(?<![A-Za-z])(?P<s>[A-Za-z](?:\s*,\s*[A-Za-z]){2,})(?![A-Za-z])", t)
    if lets:
        xs = [ord(c.strip().upper()) - 64 for c in lets.group("s").split(",")]
        nx = _next_num([float(x) for x in xs])
        if nx is None or not 1 <= nx <= 26:
            return None
        ch = chr(int(nx) + 64)
        if lets.group("s")[0].islower():
            ch = ch.lower()
        return ch if bare else f"The next letter is **{ch}**."
    return None


# ---- dates ----------------------------------------------------------------------------------------------------------

def _fmt(d: dt.date) -> str:
    return d.strftime("%A, %B ") + str(d.day) + d.strftime(", %Y")


def dates(text: str, today: dt.date | None = None) -> str | None:
    t = (text or "").lower().strip(" ?!.")
    today = today or dt.date.today()
    if re.search(r"\bhow\s+old\b|\bage\b|\b(?:will|would)\s+(?:i|we|you|he|she|they)\s+be\b(?!\s+(?:on|in)\s+\w+day)", t):
        return None  # "how old will I be in 3 years?": an age, not a date
    if re.search(r"\b(?:i|my|we|our)\s+(?:was|were|am|have|had|will|birthday)\b", t) and not re.search(
            r"\b(?:from\s+(?:today|now)|ago)\b", t):
        return None
    days = "|".join(_DAYS)
    # "what's the date this coming friday" / "next tuesday" / "this saturday" / "last monday"
    m = re.search(rf"\b(?P<w>this\s+coming|coming|this|next|last|previous|on)\s+(?P<d>{days})\b", t)
    if m and re.search(r"\b(?:date|what\s+day|when|which\s+day|what'?s|what\s+is|is\s+it)\b", t):
        want = _DAYS.index(m.group("d"))
        ahead = (want - today.weekday()) % 7
        w = m.group("w")
        if w in ("last", "previous"):
            back = (today.weekday() - want) % 7 or 7
            return f"Last {m.group('d').title()} was **{_fmt(today - dt.timedelta(days=back))}**."
        if w == "next":
            ahead = ahead or 7  # "next Friday": the coming one (and a week on, if today is Friday)
        elif ahead == 0:
            return f"Today is {m.group('d').title()}, **{_fmt(today)}**."
        label = {"this coming": "This coming", "coming": "This coming", "this": "This", "next": "Next",
                 "on": "That"}[w]
        return f"{label} {m.group('d').title()} is **{_fmt(today + dt.timedelta(days=ahead))}**."
    # "10 days from today" / "in 3 weeks" / "2 weeks ago" / "what day will it be in 10 days"
    n_re = r"(?P<n>\d+|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|fourteen|fifteen|twenty|thirty|a|an)"
    m = re.search(rf"\b{n_re}\s+(?P<u>days?|weeks?|months?|years?)\s+(?P<k>from\s+(?:today|now)|after\s+today|ago|"
                  r"before\s+today|later|from\s+tomorrow)\b", t) or \
        re.search(rf"\b(?:in|after)\s+{n_re}\s+(?P<u>days?|weeks?|months?|years?)(?P<k>)\s*(?:time|from\s+now)?\s*$", t)
    if m and re.search(r"\b(?:date|day|when|what|which|be)\b", t) and not re.search(r"\bif\s+today\s+is\b", t):
        n = _n(m.group("n"))
        if n is None:
            return None
        u = m.group("u").rstrip("s")
        sign = -1 if m.group("k") in ("ago", "before today") else 1
        start = today + dt.timedelta(days=1) if "tomorrow" in (m.group("k") or "") else today
        if u == "day":
            d = start + dt.timedelta(days=sign * n)
        elif u == "week":
            d = start + dt.timedelta(weeks=sign * n)
        else:
            months = n * (12 if u == "year" else 1) * sign
            y, mo = divmod(start.month - 1 + months, 12)
            day = min(start.day, [31, 29 if (start.year + y) % 4 == 0 else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][mo])
            d = dt.date(start.year + y, mo + 1, day)
        when = re.sub(r"^(?:in|after)\s+", "", m.group(0).strip())
        if not m.group("k"):
            when += " from today"
        return f"{when[0].upper() + when[1:]} {'is' if sign > 0 else 'was'} **{_fmt(d)}**."
    # "if today is Monday, what day will it be in 10 days"
    m = re.search(rf"\bif\s+today\s+is\s+(?P<d>{days}).*?\b(?:in|after)\s+{n_re}\s+days?\b", t)
    if m and _n(m.group("n")) is not None:
        i = (_DAYS.index(m.group("d")) + _n(m.group("n"))) % 7
        return f"**{_DAYS[i].title()}**."
    m = re.search(rf"\bif\s+today\s+is\s+(?P<d>{days}).*?\b{n_re}\s+days?\s+ago\b", t)
    if m and _n(m.group("n")) is not None:
        i = (_DAYS.index(m.group("d")) - _n(m.group("n"))) % 7
        return f"**{_DAYS[i].title()}**."
    # "what's tomorrow's date" / "what was yesterday's date" / "what day is tomorrow"
    m = re.search(r"\b(?:what(?:'s|\s+is|\s+was|\s+will\s+be)?\s+(?:the\s+date\s+)?(?:tomorrow|yesterday)(?:'s\s+date)?|"
                  r"what\s+day\s+(?:is|was|will\s+it\s+be)\s+(?:it\s+)?(?:tomorrow|yesterday)|(?:tomorrow|yesterday)'?s\s+date|"
                  r"the\s+day\s+after\s+tomorrow|the\s+day\s+before\s+yesterday)\b", t)
    if m:
        s = m.group(0)
        off = 2 if "after tomorrow" in s else -2 if "before yesterday" in s else 1 if "tomorrow" in s else -1
        d = today + dt.timedelta(days=off)
        who = ("The day after tomorrow" if off == 2 else "The day before yesterday" if off == -2
               else "Tomorrow" if off == 1 else "Yesterday")
        return f"{who} {'is' if off > 0 else 'was'} **{_fmt(d)}**."
    # "what day of the week is/was July 4, 2026" / "what day is christmas this year"
    months = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
              "november", "december"]
    m = re.search(r"\bwhat\s+day(?:\s+of\s+the\s+week)?\s+(?:is|was|will|does|did)\s+(?:it\s+be\s+(?:on\s+)?)?(?P<mo>"
                  + "|".join(months) + r")\s+(?P<d>\d{1,2})(?:st|nd|rd|th)?(?:,?\s+(?P<y>\d{4}))?", t)
    if m:
        y = int(m.group("y")) if m.group("y") else today.year
        try:
            d = dt.date(y, months.index(m.group("mo")) + 1, int(m.group("d")))
        except ValueError:
            return None
        verb = "was" if d < today else "is"
        return f"{d.strftime('%B')} {d.day}, {d.year} {verb} a **{d.strftime('%A')}**."
    return None


# ---- trick questions with one sure answer --------------------------------------------------------------------------

_COMPASS = ["north", "east", "south", "west"]


def puzzles(text: str) -> str | None:
    t = (text or "").lower()
    # "I'm facing north. I turn right, then right again. Which way am I facing?"
    m = re.search(r"\b(?:fac(?:e|es|ing)|pointing|heading|walking)\s+(?P<d>north|east|south|west)\b", t)
    if m and re.search(r"\bwhich\s+(?:way|direction)|what\s+direction|where\s+(?:am\s+i|are\s+you|is\s+\w+)\s+facing", t):
        rest, i, last = t[m.end():], _COMPASS.index(m.group("d")), 0
        for tm in re.finditer(r"\b(left|right|around|u-?turn|about[\s-]face|180)\b(?:\s+(again|twice|two\s+times|three\s+times|"
                              r"3\s+times|2\s+times))?|\b(again|twice)\b", rest):
            word = tm.group(1)
            step = {"left": -1, "right": 1}.get(word or "", 2 if word else last)
            times = 1
            rep = tm.group(2) or tm.group(3) or ""
            if rep in ("twice", "two times", "2 times"):
                times = 2 if word else 1
            elif rep in ("three times", "3 times"):
                times = 3
            if not word and rep == "again":
                times = 1
            i = (i + step * times) % 4
            last = step
        if last or re.search(r"\bturn", rest):
            return f"You're facing **{_COMPASS[i]}**."
    # "A farmer has 17 sheep. All but 9 run away. How many are left?"
    m = re.search(r"\ball\s+but\s+(?P<n>\d+|one|two|three|four|five|six|seven|eight|nine|ten)\b", t)
    if m and re.search(r"\bhow\s+many\b", t):
        n = _n(m.group("n"))
        if n is not None:
            return f"**{n}**. (\u201cAll but {m.group('n')}\u201d means {m.group('n')} are left.)"
    return None


def answer(text: str, today: dt.date | None = None) -> str | None:
    """The exact answer, if this is one of these questions."""
    for f in (words, sequence, puzzles):
        try:
            a = f(text)
        except Exception:  # noqa: BLE001 - never break a chat over a helper
            a = None
        if a:
            return a
    try:
        return dates(text, today)
    except Exception:  # noqa: BLE001
        return None
