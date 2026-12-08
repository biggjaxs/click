"""When someone says HOW to answer ("only yes or no", "one word", "exactly 3, one per line", "all capitals",
"digits only", "nothing else"), small models often ignore it. This reads those rules from the message, checks the
answer against them, and fixes what can be fixed exactly (cutting extra lines, capital letters, numbering...).
What can't be fixed exactly is reported, so the AI can be asked once more with the rule spelled out.
"""
from __future__ import annotations

import json
import re

_NUM = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
        "eleven": 11, "twelve": 12, "fifteen": 15, "twenty": 20, "a": 1, "single": 1}
_N = r"(\d+|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|fifteen|twenty)"


def _n(s: str) -> int:
    return int(s) if s.isdigit() else _NUM.get(s.lower(), 0)


def parse(text: str) -> dict:
    """The rules about the answer's form in this message ({} when there are none)."""
    t = (text or "").strip()
    r: dict = {}
    if re.search(r"\b(?:(?:only|just)\s+(?:with\s+)?(?:a\s+)?(?:yes\s+or\s+no|yes/no)|(?:answer|reply|respond)\s+(?:with\s+)?"
                 r"(?:only\s+|just\s+)?(?:a\s+)?(?:yes\s+or\s+no|yes/no)|yes\s+or\s+no\s+only|just\s+say\s+yes\s+or\s+no|"
                 r"(?:a\s+)?yes\s+or\s+no\s+answer)\b", t, re.I):
        r["yesno"] = True
    m = re.search(rf"\b(?:in|with|using|use)?\s*(?P<k>exactly|under|at\s+most|no\s+more\s+than|fewer\s+than|less\s+than|"
                  rf"max(?:imum)?(?:\s+of)?|up\s+to|in)\s+{_N}\s+words?\b", t, re.I)
    if m:
        n = _n(m.group(2))
        r["max_words"] = n - 1 if m.group("k").lower() in ("under", "fewer than", "less than") and n > 1 else n
        if m.group("k").lower() == "exactly":
            r["exact_words"] = n
    if re.search(r"\b(?:(?:in\s+)?(?:one|a\s+single|1)\s+word(?:\s+only)?|one-word(?:\s+answer)?|single\s+word)\b", t, re.I) \
            and not re.search(r"\buse\s+the\s+word\b|\bone\s+word\s+(?:that|to\s+describe\s+\w+\s+and)\b", t, re.I):
        r["max_words"] = 1
    m = re.search(rf"\b(?:exactly\s+)?{_N}\s+bullet(?:\s+points?|s)?\b|\bbullet(?:ed)?\s+(?:list|points?)\s+(?:of|with)\s+{_N}\b",
                  t, re.I)
    if m:
        r["bullets"] = _n(m.group(1) or m.group(2))
    if re.search(r"\bnumbered(?:\s+list)?\b|\bnumber\s+them\b", t, re.I):
        m = re.search(rf"\b{_N}\s+(?!words?\b)[a-z]+", t, re.I)
        if m and _n(m.group(1)) > 1:
            r["numbered"] = _n(m.group(1))
    if re.search(r"\bone\s+per\s+line\b|\beach\s+on\s+(?:its\s+own|a\s+new|a\s+separate)\s+line\b|\bon\s+separate\s+lines\b",
                 t, re.I):
        m = re.search(rf"\b(?:exactly\s+)?{_N}\s+(?!words?\b|per\b)[a-z]+", t, re.I)
        if m and _n(m.group(1)) > 1:
            r["lines"] = _n(m.group(1))
    m = re.search(rf"\b(?:just|only)\s+the\s+{_N}\s+lines\b|\bexactly\s+{_N}\s+lines\b|\bin\s+{_N}\s+lines\b", t, re.I)
    if m:
        r["lines"] = _n(next(g for g in m.groups() if g))
    if re.search(r"\bhaiku\b", t, re.I) and re.search(r"\b(?:just|only)\b", t, re.I):
        r.setdefault("lines", 3)
    if re.search(r"\b(?:all\s+(?:capital|caps|uppercase)|in\s+capitals|in\s+caps|all\s+caps|uppercase\s+(?:only|letters))\b", t, re.I):
        r["caps"] = True
    elif re.search(r"\b(?:all\s+lower\s*case|in\s+lower\s*case|lowercase\s+(?:only|letters))\b", t, re.I):
        r["lower"] = True
    if re.search(r"\b(?:digits?\s+only|using\s+(?:only\s+)?digits|in\s+digits|as\s+(?:a\s+)?(?:number|numeral|digits?)\s+"
                 r"(?:only)?$|numerals?\s+only|just\s+the\s+number|only\s+the\s+number)\b", t, re.I):
        r["digits"] = True
    m = re.search(r"\bstart\s+(?:your\s+)?(?:answer|reply|response)\s+with\s+(?:the\s+word\s+)?[\"'“]?(?P<w>[A-Za-z][\w'-]*)",
                  t, re.I)
    if m:
        r["starts"] = m.group("w")
    if re.search(r"\b(?:only|just)\s+(?:a|the)?\s*json\b|\bjson\s+only\b|\bonly\s+(?:a\s+)?json\s+object\b", t, re.I):
        r["json"] = True
    m = re.search(r"\b(?:say|write|type|repeat)\s+(?:the\s+word\s+|the\s+phrase\s+)?[\"'“]?(?P<w>[A-Za-z][\w' -]{0,30}?)"
                  r"[\"'”]?\s+and\s+nothing\s+else\b", t, re.I)
    if m:
        r["say"] = m.group("w").strip()
    if re.search(r"\b(?:just|only)\s+the\s+(?:letter|title|name|answer|word|number|lines?|list|poem)\b|\bnothing\s+else\b|"
                 r"\bno\s+(?:other\s+)?(?:words|explanation|extra\s+text)\b|\bwithout\s+(?:any\s+)?(?:explanation|extra)\b",
                 t, re.I):
        r["bare"] = True
    if re.search(r"\bjust\s+the\s+letter\b|\banswer\s+with\s+(?:just\s+|only\s+)?(?:the|a|one)\s+letter\b", t, re.I):
        r["letter"] = True
    return r


_LEAD = re.compile(r"^\s*(?:sure|okay|ok|of\s+course|absolutely(?=[!,.]\s)|certainly|here(?:'s|\s+is|\s+are)\b[^\n:]*|"
                   r"the\s+answer\s+is|answer)\s*[:!,.\-]*\s*", re.I)


def _strip_md(s: str) -> str:
    s = re.sub(r"\*\*(.+?)\*\*|__(.+?)__", lambda m: m.group(1) or m.group(2), s)
    s = re.sub(r"^#+\s*", "", s, flags=re.M)
    return s.strip()


def _items(ans: str) -> list[str]:
    """The answer as a list of items: one per line, without bullets/numbers or a 'Here are...' line."""
    lines = [ln.strip() for ln in _strip_md(ans).splitlines() if ln.strip()]
    lines = [ln for ln in lines if not (re.match(r"^(?:here|sure|okay|of\s+course|these|the\s+following)\b", ln, re.I)
                                        and (ln.endswith(":") or len(lines) > 1 and ln.endswith(("!", "."))) )]
    lines = [ln for ln in lines if not re.match(r"^(?:let\s+me\s+know|i\s+hope|hope\s+this|good\s+luck)\b", ln, re.I)]
    out = [re.sub(r"^\s*(?:[-•*–]|\d+[.)])\s+", "", ln).strip() for ln in lines]
    if len(out) == 1 and "," in out[0] and not re.search(r"[.!?]\s+\S", out[0]):
        out = [x.strip(" .") for x in re.split(r",\s*(?:and\s+)?|\s+and\s+", out[0]) if x.strip(" .")]
    return [x for x in out if x]


def check(ans: str, r: dict) -> list[str]:
    """What's still wrong (empty = follows every rule)."""
    a = (ans or "").strip()
    bad = []
    words = re.findall(r"[A-Za-z0-9'’$%.,-]+", a)
    if r.get("yesno") and not re.fullmatch(r"\W*(?:yes|no)\W*", a, re.I):
        bad.append("Answer with only the word Yes or the word No.")
    if r.get("max_words") and len(words) > r["max_words"]:
        bad.append(f"Use at most {r['max_words']} word{'s' if r['max_words'] > 1 else ''}.")
    if r.get("exact_words") and len(words) < r["exact_words"] - 1:
        bad.append(f"Use exactly {r['exact_words']} words.")
    lines = [ln for ln in a.splitlines() if ln.strip()]
    if r.get("lines") and len(lines) != r["lines"]:
        bad.append(f"Write exactly {r['lines']} lines.")
    if r.get("bullets") and len([ln for ln in lines if re.match(r"\s*[-•*]\s", ln)]) != r["bullets"]:
        bad.append(f"Write exactly {r['bullets']} bullet points, each starting with '- '.")
    if r.get("numbered") and len([ln for ln in lines if re.match(r"\s*\d+[.)]\s", ln)]) != r["numbered"]:
        bad.append(f"Write exactly {r['numbered']} numbered lines (1. 2. 3.).")
    if r.get("caps") and re.search(r"[a-z]", a):
        bad.append("Write it all in CAPITAL letters.")
    if r.get("lower") and re.search(r"[A-Z]", a):
        bad.append("Write it all in lowercase letters.")
    if r.get("digits") and not re.fullmatch(r"\W*-?[\d,.]+\W*", a):
        bad.append("Write only the number, in digits.")
    if r.get("starts") and not a.lower().startswith(r["starts"].lower()):
        bad.append(f"Start with the word {r['starts']}.")
    if r.get("json"):
        try:
            json.loads(a)
        except ValueError:
            bad.append("Reply with only a JSON object, nothing else.")
    if r.get("say") and a.strip(" .!\"'").lower() != r["say"].lower():
        bad.append(f"Say only: {r['say']}")
    if r.get("letter") and not re.fullmatch(r"\W*[A-Za-z]\W*", a):
        bad.append("Answer with just the one letter.")
    return bad


def fix(ans: str, r: dict) -> str:
    """The answer made to follow the rules, where that can be done without changing what it says."""
    a = (ans or "").strip()
    if not r or not a:
        return a
    if r.get("json"):
        m = re.search(r"\{.*\}", a, re.S)
        if m:
            try:
                return json.dumps(json.loads(m.group(0)))
            except ValueError:
                pass
        return a
    if r.get("say"):
        if re.search(rf"\b{re.escape(r['say'])}\b", a, re.I):
            return r["say"]
    if r.get("yesno"):
        m = re.match(r"\W*(yes|no|yeah|yep|nope|correct|incorrect|true|false)\b", a, re.I)
        if m:
            w = m.group(1).lower()
            return "Yes." if w in ("yes", "yeah", "yep", "correct", "true") else "No."
        found = set(x.lower() for x in re.findall(r"\b(yes|no)\b", a, re.I))
        if len(found) == 1:
            return found.pop().capitalize() + "."
    if r.get("letter"):
        m = re.search(r"\*\*([A-Za-z])\*\*|[\"'“]([A-Za-z])[\"'”]|\bletter\s+(?:is\s+)?([A-Za-z])\b|^\W*([A-Za-z])\W*$", a)
        if m:
            return next(g for g in m.groups() if g)
    if r.get("digits"):
        nums = re.findall(r"-?\d[\d,]*(?:\.\d+)?", a)
        if len(set(nums)) == 1:
            return nums[0]
    if any(k in r for k in ("lines", "bullets", "numbered")):
        items = _items(a)
        n = r.get("bullets") or r.get("numbered") or r.get("lines")
        if len(items) >= n:
            items = items[:n]
            if r.get("bullets"):
                a = "\n".join(f"- {x}" for x in items)
            elif r.get("numbered"):
                a = "\n".join(f"{i}. {x}" for i, x in enumerate(items, 1))
            else:
                a = "\n".join(items)
    elif r.get("bare") or r.get("max_words"):
        a = _strip_md(a)
        b = _LEAD.sub("", a, count=1).strip()
        if b:
            a = b[0].upper() + b[1:] if a[:1].isupper() else b
        if r.get("max_words") == 1:
            m = re.search(r"\*\*([^*\s]+)\*\*", ans)
            w = re.findall(r"[A-Za-z0-9'’-]+", m.group(1) if m else a)
            if w and len(w) <= 3:
                a = w[0]
        if r.get("bare"):
            a = re.sub(r"^(?:title|name)\s*:\s*", "", a, flags=re.I).strip().strip('"“”*')
    if r.get("caps"):
        a = a.upper()
    elif r.get("lower"):
        a = a.lower()
    if r.get("starts") and not a.lower().startswith(r["starts"].lower()):
        a = f"{r['starts']}! {a}"
    return a.strip()


def reask_prompt(question: str, ans: str, problems: list[str]) -> str:
    return (f"The user asked:\n{question}\n\nThis answer broke the user's instructions:\n{ans}\n\n"
            "Write the answer again so it follows these rules exactly:\n- " + "\n- ".join(problems) +
            "\n\nReply with only the new answer, nothing before or after it.")
