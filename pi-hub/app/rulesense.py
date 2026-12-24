"""What a company rule means, however it was typed, and whether a question or a plan runs into one.

"no cold call" is a rule that forbids cold calling, so "can I cold call people?" is a no, worked out here: the small AI
model once said "yes, but it's not company policy", and once looked up cold calling on the web and recommended it.

  read(rule)              what it forbids or asks for, as a set of plain words
  tidy(rule)              the rule as a clear sentence ("no going out to eat during break" -> "No one can go out to eat ...")
  looks_like_rule(text)   someone told Roxxe a rule in the chat
  verdict(rules, text)    ("no" | "must" | "ask" | "about", rule), or None when no rule is about it
"""
from __future__ import annotations

import re
from functools import lru_cache

_I = re.I

# words that mean the same thing at work (the first one is used)
_SAME = [("eat", "eating ate lunch dinner breakfast food meal meals restaurant restaurants snack snacks lunches"),
         ("phone", "phones cellphone cellphones cell mobile smartphone iphone"),
         ("discount", "discounts markdown"), ("smoke", "smoking vape vaping cigarette cigarettes smokes"),
         ("cash", "bills"), ("car", "cars vehicle vehicles"), ("van", "vans truck trucks"),
         ("nametag", "nametags badge badges"), ("break", "breaks breaktime"), ("alcohol", "drinking beer drunk wine"),
         ("swear", "swearing curse cursing cuss cussing profanity"), ("late", "tardy lateness"),
         ("client", "clients customer customers"), ("staff", "employee employees coworker coworkers colleague colleagues"),
         ("refund", "refunds refunding"), ("home", "remotely remote wfh"), ("pet", "pets dog dogs cat cats"),
         ("friend", "friends"), ("allow", "allowed"), ("wear", "wearing wore"), ("go", "going leave leaving went gone")]
_TO = {w: k for k, ws in _SAME for w in (k, *ws.split())}

_SMALL = set("""a an the and or but if of to in on at by for with from as is are was were be been being it its this that these those
i me my we our us you your he she they them their someone anyone anybody nobody everyone everybody one ones can could may might
should would will shall must do does did dont doesnt cant not no never always any all each every some only also just ever
please ok okay fine alright allow permit permitted ban banned prohibited forbidden rule rules policy company work working job
need have has had having get got am im going gonna wanna want wants like about there here when while during what who how why
roxxe hey hi so then than up out off over under into today tomorrow tonight now this week weekend afternoon morning soon later quick
quickly really actually guy guys grab make making made take taking use using new more people person employee""".split())
_KEEP = {"out", "off", "over"}  # small words that carry meaning in a rule ("go out to eat")

_NOT = re.compile(r"^\W*(?:absolutely\s+|strictly\s+)?(?:no(?:\s+one|body)?\b|never\b|do\s+not\b|don'?t\b|dont\b|we\s+(?:do\s+not|don'?t|dont|never|can'?t)\b|"
                  r"(?:you|staff|employees|everyone|team\s+members|workers|nobody|no\s+one)\s+(?:(?:is|are)\s+(?:never|not)\b|can(?:not|'?t|\s+not)\b|"
                  r"may\s+not\b|must\s+not\b|mustn'?t\b|should\s+(?:not|never)\b|shouldn'?t\b|do\s+not\b|don'?t\b|can\b)|avoid\b|stop\b|refrain\s+from\b)", _I)
_BANNED = re.compile(r"\b(?:(?:is|are)\s+)?(?:not\s+(?:allowed|permitted|ok|okay|acceptable)|banned|forbidden|prohibited|against\s+(?:the\s+)?(?:rules|policy)|off[- ]limits)\b", _I)
_AWAY = re.compile(r"^\W*(?:keep\s+)?(?:all\s+|your\s+|personal\s+|cell\s+|mobile\s+|smart\s*)*(?:phones?|cellphones?|devices?|tablets?|headphones|earbuds|airpods|laptops?|music|radios?|hats?|hoods?|food|drinks?|bags?|jackets?|coats?|jewelry)\s+(?:(?:must|should|have\s+to|need\s+to)\s+)?(?:(?:be|stay|are|go|put)\s+)?(?:kept\s+|put\s+|turned\s+)?(?P<w>away|off)\b", _I)  # "phones away on the shop floor"
_MUST = re.compile(r"\b(?:always|must|has\s+to|have\s+to|need\s+to|needs\s+to|required?|make\s+sure|be\s+sure)\b", _I)
_LIMIT = re.compile(r"\b(?:more\s+than|over|above|less\s+than|under|at\s+least|up\s+to|max(?:imum)?|before|after|by|until|past)\s+\$?\d", _I)
_UNLESS = re.compile(r"\b(?:unless|except|without|only\s+if|only\s+when)\b\s*(?P<x>.+)$", _I)
_ONLY = re.compile(r"^\W*only\b", _I)


def _stem(w: str) -> str:
    if w in _TO:
        return _TO[w]
    if len(w) > 5 and w.endswith("ing"):
        w = w[:-3]
        w = w[:-1] if len(w) > 3 and w[-1] == w[-2] and w[-1] not in "ls" else w
    elif len(w) > 4 and w.endswith("ies"):
        w = w[:-3] + "y"
    elif len(w) > 4 and w.endswith("ed"):
        w = w[:-2]
    elif len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
        w = w[:-1]
    w = w[:-1] if len(w) > 4 and w.endswith("e") else w
    return _TO.get(w, w)


@lru_cache(maxsize=4000)
def words(text: str) -> frozenset[str]:
    t = (text or "").lower().replace("\u2019", "'")
    t = re.sub(r"\bname[\s-]+(?:tag|badge)s?\b", "nametag", t)
    t = re.sub(r"\bcell[\s-]+phones?\b", "phone", t)
    t = re.sub(r"\b(?:cold)[\s-]*(call\w*)", r"cold \1", t)
    out = set()
    for w in re.findall(r"[a-z0-9$%]+(?:'[a-z]+)?", t):
        w = w.replace("'", "")
        if w in _SMALL and w not in _KEEP:
            continue
        s = _stem(w)
        if len(s) >= 2 and (s not in _SMALL or s in _KEEP):
            out.add(s)
    return frozenset(out)


@lru_cache(maxsize=1000)
def read(rule: str) -> dict:
    """{"kind": "no" (forbids) | "must" (asks for) | "about", "core": its words, "unless": its exception, "limit": has a number}"""
    t = re.sub(r"\s+", " ", (rule or "").strip())
    unless = _UNLESS.search(t)
    body = t[:unless.start()] if unless and unless.start() > 5 else t
    if _LIMIT.search(t):
        kind = "about"  # a number to compare ("no discounts over 10%"): rulebook.may_i does those
    elif (_NOT.search(t) and not re.match(r"^\W*(?:you|staff|employees|everyone|team\s+members|workers)\s+can\b(?!not|'t|\s+not)", t, _I)) or _BANNED.search(t):
        kind = "no"
    elif (away := _AWAY.search(t)) and not re.match(r"^\W*(?:turn|clean|wipe|sign|clock|log|lights?|machines?|ovens?|take|day|time)", t, _I):
        kind = "no"  # having it out is what isn't allowed
        body = body[:away.start("w")] + body[away.end("w"):]
        body = re.sub(r"\b(?:put|turned|kept|keep|stay)\b", " ", body, flags=_I)
    elif _ONLY.search(t):
        kind = "about"
    elif _MUST.search(t):
        kind = "must"
    else:
        kind = "about"
    return {"kind": kind, "core": words(_BANNED.sub(" ", body)), "unless": (unless.group(0).strip(" .") if unless else ""),
            "limit": bool(_LIMIT.search(t))}


# ---- what the person said ------------------------------------------------------------------------------------------
PERMISSION = re.compile(r"\b(?:can|could|may|should|shall)\s+(?:i|we|they|he|she|staff|employees|someone|anyone|my\s+\w+|the\s+\w+|a\s+\w+|\w+s)\b|"
                        r"\b(?:is|are|am|would|will)\s+(?:it|that|this|i|we|they|there|staff|employees|\w+ing)\b.{0,40}\b(?:ok(?:ay)?|fine|alright|allowed|permitted|cool|"
                        r"against|bad|a\s+problem|a\s+rule|policy)\b|\b(?:is|are)\s+[\w' -]{2,50}\s+(?:allowed|permitted|ok(?:ay)?)\s*\?*$|\ballowed\s+to\b|\b(?:ok(?:ay)?|fine|cool|alright)\s+(?:to|if|for)\b|"
                        r"\bdo\s+(?:we|you\s+guys)\s+(?:allow|take|accept|let|do)\b|\bam\s+i\s+good\s+to\b|\bcool\s+if\b", _I)
PLAN = re.compile(r"\b(?:i'?m|im|i\s+am|we'?re|we\s+are)\s+(?:gonna|going\s+to|about\s+to|planning\s+(?:to|on)|thinking\s+(?:of|about))\b|"
                  r"\b(?:i|we)\s+(?:want|wanna|need|plan|'d\s+like)\s+(?:to\b)?|\bi'?ll\b|\blet'?s\b|\bhelp\s+me\b|"
                  r"^\W*(?:can\s+you\s+|please\s+)*(?:write|make|create|draft|give|build|plan)\s+(?:me\s+)?(?:a|an|some|my)\b", _I)
HAVE_TO = re.compile(r"\b(?:do|does)\s+(?:i|we|they|\w+)\s+(?:(?:really|actually|still)\s+)?(?:have|need)\s+to\b|\bmust\s+(?:i|we)\b|\bshould\s+(?:i|we)\b|\bdo\s+(?:i|we)\s+gotta\b", _I)
ABOUT_RULES = re.compile(r"\b(?:rules?|polic(?:y|ies)|remind(?:er|ing)?|announce\w*|tell(?:ing)?\s+(?:the\s+)?(?:team|staff|everyone|them)|why|instead\s+of|avoid\w*|"
                         r"what\s+(?:is|does|are)|mean(?:s|ing)?|stop(?:ped)?)\b", _I)
NEGATED = re.compile(r"\b(?:not|never|without|n'?t|dont|cant|no)\b", _I)


def verdict(rules: list[dict], text: str) -> tuple[str, dict] | None:
    """The first rule the text is squarely about: "no" (forbidden), "must", "ask" (allowed only with an exception)."""
    t = text or ""
    asks, plans, have = bool(PERMISSION.search(t)), bool(PLAN.search(t)), bool(HAVE_TO.search(t))
    if not (asks or plans or have) or len(t.split()) > 45:
        return None
    said = words(t)
    best = None
    for r in rules:
        rule = read(r["text"])
        core = rule["core"]
        if not core or not core <= said:
            continue
        if rule["kind"] == "no" and not NEGATED.search(t):
            if ABOUT_RULES.search(t) and not re.search(r"\b(?:against|is\s+it|allowed)\b", t, _I):
                continue  # "write a reminder about the no-cold-call rule"
            v = "ask" if rule["unless"] else "no"
        elif rule["kind"] == "must" and have:
            v = "must"
        else:
            continue
        if best is None or len(core) > len(read(best[1]["text"])["core"]):
            best = (v, r)
    return best


def related(rules: list[dict], text: str) -> list[dict]:
    """Rules that are partly about it: enough shared words that the AI should judge with the rule in front of it."""
    said = words(text)
    out = []
    for r in rules:
        core = read(r["text"])["core"]
        hit = core & said - {"go", "client", "staff", "out", "off", "over"}
        if hit:
            out.append((len(hit) / max(1, len(core)), r))
    return [r for sc, r in sorted(out, key=lambda x: -x[0]) if sc >= 0.3][:3]


JUDGE = """A company has this rule: "{rule}"
An employee asks: "{asked}"
Does the rule forbid what they ask about? Think about what the rule means, not only its words.
Answer with one word. NO = the rule forbids it. YES = the rule clearly allows it. OTHER = the rule is about something else."""


# ---- a rule as a clear sentence --------------------------------------------------------------------------------------
_BASE = {"going": "go", "making": "make", "taking": "take", "using": "use", "smoking": "smoke", "leaving": "leave", "coming": "come",
         "giving": "give", "sharing": "share", "wearing": "wear", "eating": "eat", "driving": "drive", "writing": "write",
         "having": "have", "calling": "call", "texting": "text", "drinking": "drink", "bringing": "bring", "posting": "post",
         "talking": "talk", "working": "work", "playing": "play", "sleeping": "sleep", "running": "run", "swearing": "swear",
         "parking": "park", "selling": "sell", "offering": "offer", "promising": "promise", "discussing": "discuss", "vaping": "vape",
         "cursing": "curse", "cussing": "cuss", "yelling": "yell", "arguing": "argue", "accepting": "accept", "skipping": "skip",
         "browsing": "browse", "watching": "watch", "listening": "listen", "letting": "let", "clocking": "clock", "opening": "open",
         "touching": "touch", "borrowing": "borrow", "lending": "lend", "quoting": "quote", "refunding": "refund", "ordering": "order",
         "showing": "show", "being": "be", "getting": "get", "putting": "put", "telling": "tell", "sending": "send", "standing": "stand"}


def tidy(rule: str) -> str:
    """"no going out to eat during break" -> "No one can go out to eat during break". Only the shape changes, never the meaning."""
    t = re.sub(r"\s+", " ", (rule or "").strip())
    m = re.match(r"^no\s+(?P<v>[a-z]+ing)\b(?P<rest>\s+.+)$", t, _I)
    if m and m.group("v").lower() in _BASE and not re.match(r"\s+(?:and|or|\w+ing\b)", m.group("rest"), _I):
        return f"No one can {_BASE[m.group('v').lower()]}{m.group('rest')}"
    if re.match(r"^no\s+cold[\s-]?call(?:s|ing)?\W*$", t, _I):
        return "No one can cold call"
    return t[:1].upper() + t[1:]


_TOLD = re.compile(r"^(?:(?:ok(?:ay)?|hey|so|roxxe)[,\s]+)*(?:(?:from\s+now\s+on|starting\s+(?:today|now|tomorrow|monday)|new\s+(?:company\s+)?(?:rule|policy)|(?:our|the|a|my|another|company)\s+"
                   r"(?:new\s+)?(?:company\s+)?(?:rule|policy)\s+is(?:\s+that)?|make\s+(?:it|this)\s+a\s+(?:company\s+)?rule(?:\s+that)?|it'?s\s+(?:a|our)\s+(?:company\s+)?(?:rule|policy)\s+that)"
                   r"\s*[:,-]?\s+)(?P<r>.{6,300})$", _I | re.S)
_BARE = re.compile(r"^(?P<r>(?:no\s+(?:one|body)\s+(?:can|may|should|is\s+allowed)\b|nobody\s+(?:can|may|should|is\s+allowed)\b|(?:staff|employees|everyone|workers|the\s+team)\s+"
                   r"(?:can'?t|cannot|must|may\s+not|has\s+to|have\s+to|(?:is|are)\s+not\s+allowed)\b|no\s+(?!problem|worries|thanks|thank|way|idea|clue|doubt|need|reason|matter|rush|biggie|kidding)"
                   r"(?:\w+ing|phones?|cold|personal|smoking|discounts?|refunds?|pets?|food|cash|visitors|hats?|jeans|late)\b).{3,200})$", _I | re.S)


def looks_like_rule(text: str) -> tuple[str, bool] | None:
    """(the rule, said outright that it's a rule?) when a manager states one in the chat; None otherwise."""
    t = (text or "").strip()
    if "?" in t or len(t.split()) < 3 or len(t.split()) > 45:
        return None
    m = _TOLD.match(t)
    if m and (read(m.group("r"))["kind"] != "about" or re.match(r"^\W*(?:ok(?:ay)?\W+)?(?:new|our|the|my|another|company|make|it)", t, _I)):
        return m.group("r").strip(), True
    m = _BARE.match(t)
    return (m.group("r").strip(), False) if m else None
