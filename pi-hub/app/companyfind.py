"""Finds which of the company's own facts answer a question, without the AI.

Why no AI here: on this kind of computer the small models were measured on 40 staff questions. Writing the answer, they
made up prices and opening days; only choosing the facts, they picked right 8 and 15 times out of 40 and took 3-6
seconds. This is instant, and what people see is always the company's own words.

find() says how sure it is:
  "sure"    these facts answer it
  "close"   related, but maybe not the answer ("do we go to Anoka County?" -> "We serve Hennepin and Ramsey counties")
  "none"    the company never told Roxxe
"""
from __future__ import annotations

import math
import re

_I = re.IGNORECASE
_DAY = r"(?:mon|tues?|wed(?:nes)?|thur?s?|fri|satur?|sun)(?:day)?s?"

# What people ask about: (name, how questions say it, how facts say it, strong). Strong: a fact about it answers the
# question even when the question has other words Roxxe doesn't know ("customer says her kitchen still looks dirty").
TOPICS = [
    ("cancel", r"\bcancel\w*|\breschedul\w*|\bno[- ]?shows?\b|\bcall\w* off\b", r"\bcancel\w*|\breschedul\w*|\bno[- ]?show", True),
    ("unhappy", r"\b(?:not|isn'?t|aren'?t|wasn'?t|un)\s*(?:happy|satisfied|pleased)\b|\bunhappy|\bcomplain\w*|\bupset\b|"
                r"\bdissatisf\w+|\bstill (?:looks? |is )?(?:dirty|broken|leaking|wrong|bad)\b|\bredo\b|\bbad job\b|\bangry\b|"
                r"\bmoney back\b|\brefunds?\b|\bdidn'?t like\b",
     r"\b(?:not|isn'?t|aren'?t|un)\s*(?:happy|satisfied)\b|\bunhappy|\bcomplain\w*|\bre-?clean\b|\bredo\b|\brefunds?\b|"
     r"\bmoney[- ]back\b|\bsatisf\w+|\bmake it right\b", True),
    ("returns", r"\breturns?\b|\bexchang\w+|\bbring (?:it )?back\b", r"\breturns?\b|\bexchang\w+|\brefunds?\b", True),
    ("payment", r"\bpay\b|\bpaying\b|\bpayments?\b|\bcash\b|\bcredit cards?\b|\bcards?\b|\bchecks?\b(?= *\??$)|\bfinanc\w+|"
                r"\binstall?ments?\b|\bdeposits?\b|\binvoic\w+|\bpayment plans?\b|\b(?:get|send|pay)\w* (?:a |the |their |your )?bills?\b",
     r"\b(?:cards?|cash|bank transfer|payments?|financ\w+|deposits?|checks|invoic\w+)\b|\bpay\b|\bpaid\b", True),
    ("hours", rf"\bopen\b|\bclosed?\b|\bopening\b|\bclosing\b|\bhours\b(?! of)|\bwork(?:ing)? (?:on )?(?:weekends?|{_DAY})\b",
     rf"\bopen\b.*(?:\d|{_DAY}|daily)|\bclosed\b|\bopening hours\b|\bhours\b.*\d\s*(?::\d\d)?\s*[ap]\.?m", True),
    ("where", r"\bwhere(?:'s| is| are)? (?:we|you|the (?:shop|store|office)|our)\b.*|\baddress\b|\blocated\b|\blocations?\b|"
              r"\bbased\b", r"\baddress\b|\blocated\b|\blocations?\b|\bbased in\b|\bcompany in [A-Z]|\bin [A-Z]\w+(?: \w+)?, [A-Z]|\bat \d+ [A-Z]\w+", True),
    ("area", r"\b(?:go|travel|come|drive|deliver|work|service) (?:out )?(?:to|in)\b|\bcover\b|\bserve\b|\bcount(?:y|ies)\b|"
             r"\bcities\b|\btowns?\b|\bservice area\b", r"\bserve\b|\bservice area\b|\bcount(?:y|ies)\b|\barea served\b|\bdeliver", False),
    ("insured", r"\binsur\w+|\blicen[sc]\w+|\bbonded\b|\bcertifi\w+", r"\binsur\w+|\blicen[sc]\w+|\bbonded\b|\bcertifi\w+", True),
    ("discount", r"\bdiscounts?\b|\bdeals?\b|\bcoupons?\b|\bpromo\w*|\bcheaper\b|\bsenior\w*|\bveterans?\b|\bmilitary\b|"
                 r"\bmoney off\b|\b% off\b", r"\bdiscounts?\b|%\s*off\b|\bcoupons?\b|\bpromo\w*|\bseniors?\b|\bveterans?\b", True),
    ("warranty", r"\bwarrant\w+|\bguarant\w+", r"\bwarrant\w+|\bguarant\w+", False),
    ("contact", r"\bwho (?:do|should|can|would) (?:i|we|they) (?:call|contact|ask|text|talk|email|speak|go)\b|\bwho handles\b|"
                r"\bwho(?:'s| is) (?:in charge|responsible)\b|\bextension\b|"
                r"\bhow (?:do|can) (?:they|customers?|people|i) (?:reach|contact)\b",
     r"\bhandles\b|\bextension\b|\bphone\b|\b(?:call|text|ask|contact|email) [A-Z]\w+|\bin charge\b|\bwho to ask\b|"
     r"\bcontact\b|\S+@\S+", True),
    ("phone", r"\b(?:phone|telephone|cell)(?: number)?\b|\b(?:our|your|the) number\b", r"(?:\+?1[\s.-]?)?\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}", True),
    ("email", r"\bemail address\b|\b(?:our|your|the|company) e-?mail\b", r"\S+@\S+\.\w+", True),
    ("howlong", r"\bhow long\b|\bhow many (?:hours|minutes|days|weeks)\b|\bhow soon\b|\bturnaround\b",
     r"\b(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten|a few|half an?|an?)[- ]?(?:hour|minute|day|week|month|year)s?\b", False),
    ("urgent", r"\bemergenc\w+|\burgent\w*|\btonight\b|\bafter hours\b|\bmiddle of the night\b|\b24/7\b|\basap\b|\bright now\b|"
               r"\bweekends?\b|\bat night\b", r"\bemergenc\w+|\burgent\w*|\b24/7\b|\bnights?\b|\bafter hours\b|\bweekends?\b", True),
    ("supplies", r"\bsupplies\b|\bvacuums?\b|\bequipment\b|\btools\b|\bchemicals?\b|\bneed to (?:have|provide|supply)\b|"
                 r"\bdo we bring\b", r"\bsuppl(?:y|ies)\b|\bequipment\b|\bbring our\b|\btools\b", True),
    ("pets", r"\bdogs?\b|\bcats?\b|\bpets?\b|\bpupp\w+|\banimals?\b", r"\bdogs?\b|\bcats?\b|\bpets?\b|\banimals?\b", True),
    ("allergy", r"\ballerg\w+|\bgluten\b|\bnuts?\b|\bvegan\b|\bdairy\b", r"\ballerg\w+|\bgluten\b|\bnuts?\b|\bvegan\b|\bdairy\b", False),
    ("visit", r"\bcome out\b|\btake a look\b|\bcall[- ]?out\b|\bdiagnos\w+|\bservice call\b|\btrip (?:fee|charge)\b",
     r"\bcall[- ]?out\b|\bdiagnos\w+|\bservice call\b|\btrip (?:fee|charge)\b|\bvisit fee\b", True),
    ("hourly", r"\bhourly\b|\bper hour\b|\blabou?r (?:rate|cost)\b|\ban hour\b", r"\bper hour\b|\bhourly\b|\ban hour\b|/\s*h(?:ou)?r\b", True),
    ("notice", r"\bhow (?:far|much) (?:in advance|notice|ahead)\b|\bin advance\b|\bnotice\b|\bahead of time\b",
     r"\bnotice\b|\bin advance\b|\bahead\b|\bahead of time\b", False),
    ("do", r"\bwhat (?:do|does) (?:we|you|the company|our company) (?:do|sell|offer|make)\b|\bwhat services\b",
     r"\bis an? [\w\s-]+(?:company|business|shop|agency|bakery|firm|studio)\b|\bwe (?:sell|offer|make|provide)\b|\bservices?\b", True),
    ("booking", r"\bbook\w*\b|\bappointments?\b|\bschedul\w+", r"\bbook\w*\b|\bappointments?\b|\bschedul\w+", False),
]
TOPICS = [(n, re.compile(q, _I), re.compile(f, _I if n not in ("where", "contact") else 0), s) for n, q, f, s in TOPICS]

PRICE_Q = re.compile(r"\bhow much\b(?! notice| time| in advance)|\bprices?\b|\bpricing\b|\bcosts?\b|\bcharges?\b|\bfees?\b|\brates?\b|"
                     r"\bquote\b|\bwhat do we charge\b", _I)
PRICE_F = re.compile(r"[$£€]\s?\d|\b\d+\s*(?:dollars|bucks)\b|\bfree\b", _I)
_MONEY = re.compile(r"\$\s?(\d[\d,]*(?:\.\d{1,2})?)")
_AND = re.compile(r"\s+(?:plus|and|with|\+|&|along with|as well as)\s+(?:an?\s+|the\s+)?", _I)
_WEEKDAY = re.compile(rf"\b{_DAY}\b|\bweekends?\b|\btomorrow\b|\btoday\b|\btonight\b", _I)

ALSO = [set(g.split()) for g in (   # words that mean the same here (as companybrain.stems writes them)
    "regular standard basic normal", "install installation put", "fix repair", "move-out moveout", "toilet commode",
    "phone number call contact", "customer client guest", "employee staff worker crew", "boss owner manager founder",
    "delivery deliver ship shipping", "haul remov removal remove tak take away", "book booking appointment schedul order",
    "wedding bride", "kid child children", "car vehicle van truck", "lawn grass mow", "snow plow", "break broke broken damage", "rain rainy wet", "month monthly", "logo brand")]
# question words that say nothing about which fact is meant
FILLER = set("""much many long cost price charge fee rate quote customer client someone somebody people person ask asked
asking say says said want wants wanted need needs like tell give new old thing things stuff way ok okay fine good any
plu late one time day today tomorrow tonight morning afternoon evening night week next now am pm still even too also lot total
altogether hey hi thanks work go come out in do doing does us they we you i her his their our your use using usual
happen happens happened anything something everything big small little usually currently exactly really right actually answer question call called find look looking take offer policy kind type""".split())


def _stems(t: str) -> frozenset[str]:
    from .companybrain import stems

    return stems(re.sub(r"(?<=[a-z])-(?=[a-z])", " ", re.sub(r"(?<=\w)'(?:s|re|ve|ll|d|m)\b", "", t.replace("\u2019", "'")), flags=_I))


def _content(q: str) -> set[str]:
    return {w for w in _stems(q) if w not in FILLER and not w.isdigit() and not _WEEKDAY.fullmatch(w)}


def _near(a: str, b: str) -> bool:
    """Same word in another form ("clean"/"cleaner"/"cleaning", "warranty"/"warranties")."""
    if a == b:
        return True
    if len(a) >= 5 and len(b) >= 5 and (a.startswith(b[:5]) and abs(len(a) - len(b)) <= 3 and a[:len(b) - 1] == b[:len(b) - 1]
                                        or b[:len(a) - 1] == a[:len(a) - 1] and abs(len(a) - len(b)) <= 3):
        return True
    return any(a in g and b in g for g in ALSO)


def _norm(text: str) -> str:
    """"isnt" -> "isn't", "whats" -> "what is": people don't type apostrophes."""
    t = re.sub(r"\b(is|are|was|do|does|did|wo|ca|have|has)nt\b", r"\1n't", text or "", flags=_I)
    return re.sub(r"\b(what|who|where|when|how)s\b", r"\1 is", t, flags=_I).replace("\u2019", "'")


def find(facts: list[dict], question: str, k: int = 3) -> tuple[str, list[dict]]:
    q = _norm(question)
    from .lessons import JUNK

    fs = [f for f in facts if f.get("status") != "removed" and (f.get("text") or "").strip()
          and not (JUNK.search(f["text"]) and str(f.get("src", "")).startswith("web"))]  # a website's buttons and menus
    if not fs or not q.strip():
        return "none", []
    fstems = [_stems(f["text"]) for f in fs]
    n = len(fs)
    words = _content(q)
    df = {w: sum(1 for st in fstems if any(_near(w, x) for x in st)) for w in words}
    known, unknown = {w for w in words if df[w]}, {w for w in words if not df[w]}
    asked = [(name, frx, strong) for name, qrx, frx, strong in TOPICS if qrx.search(q)]
    price = bool(PRICE_Q.search(q)) and not any(a[0] in ("howlong", "notice") for a in asked)
    # words a topic already accounts for aren't "unknown" ("venmo" stays unknown, "vacuum" is about supplies)
    for _, qrx, _, _ in TOPICS:
        for m in qrx.finditer(q):
            unknown -= _stems(m.group(0))
    topical = {name: sum(1 for f in fs if frx.search(f["text"])) for name, frx, _ in asked}

    scored = []
    for f, st in zip(fs, fstems):
        hit = {w for w in known if any(_near(w, x) for x in st)}
        tops = [(name, strong) for name, frx, strong in asked if frx.search(f["text"])]
        s = sum(math.log(1 + n / df[w]) for w in hit)
        s += sum(1.3 * math.log(1 + n / topical[name]) for name, _ in tops)
        if not s:
            continue
        if price:
            s *= 1.5 if PRICE_F.search(f["text"]) else 0.45
        s *= 1 + 0.08 * (f.get("conf", 2) - 2)
        s *= 0.6 if f.get("status") == "conflict" else 1
        s /= 1 + 0.12 * max(0, len(st) - 12) / 6      # a long rambling fact that happens to mention the word
        scored.append((s, f, hit, [t for t in tops if t[1]], bool(tops)))
    if not scored:
        return "none", []
    scored.sort(key=lambda x: -x[0])

    # "a move-out clean plus the oven": the best fact for each part
    if price and _AND.search(q):
        parts = [p for p in (_content(x) for x in _AND.split(q)) if p]
        got: list[dict] = []
        for p in parts:
            best = max(((sum(math.log(1 + n / df[w]) for w in h & p), s, f) for s, f, h, _, _ in scored
                        if PRICE_F.search(f["text"])), key=lambda x: (x[0], x[1]), default=None)
            if best and best[0] > 0 and best[2] not in got:
                got.append(best[2])
        if len(got) >= 2:
            return ("sure" if not unknown else "close"), got[:4]

    for name in ("phone", "email"):  # only a real number or address will do
        if any(a[0] == name for a in asked) and topical[name]:
            frx = next(a[1] for a in asked if a[0] == name)
            scored = [x for x in scored if frx.search(x[1]["text"])]
            return "sure", [scored[0][1]]
    top, best, hit, strong, any_topic = scored[0]
    # the thing asked about must be in the fact: the rarest known word, or a topic
    need = {w for w in known if df[w] <= max(1, n * 0.5)}
    covered = not need or len(hit & need) / len(need) >= 0.5
    if strong and not (price and not PRICE_F.search(best["text"])):
        sure = True
    elif unknown:
        sure = False
    else:
        sure = bool(hit or any_topic) and covered and (not price or bool(PRICE_F.search(best["text"])))
        sure = sure and (any_topic or len(hit) >= 2 or len(known) == 1)
    if not sure and unknown and not any_topic and (len(hit) < 2 or price):
        # "how much is carpet cleaning": only "cleaning" matches, and that's the whole business
        rare = {w for w in hit if df[w] <= max(1, n * 0.25)}
        if not rare or price:
            return "none", []
    keep = [best]
    for s, f, h, st_, tp in scored[1:]:
        if len(keep) >= k or s < 0.72 * top:
            break
        if price and PRICE_F.search(best["text"]) and hit and len(h) < len(hit):
            continue  # "deep clean" shouldn't bring the standard clean's price along
        keep.append(f)
    return ("sure" if sure else "close"), keep


def foreign(facts: list[dict], question: str) -> set[str]:
    """Words in the question the company never used and no topic explains: "Netflix" in "how do I cancel Netflix?"."""
    q = _norm(question)
    have = [st for st in (_stems(f.get("text") or "") for f in facts if f.get("status") != "removed")]
    left = {w for w in _content(q) if not any(_near(w, x) for st in have for x in st)}
    for _, qrx, _, strong in TOPICS:
        if strong:
            for m in qrx.finditer(q):
                left -= _stems(m.group(0))
    return left


def total(question: str, used: list[dict]) -> str:
    """Two or more prices asked for together, each with one plain price: the sum. Never a guess."""
    if len(used) < 2 or not PRICE_Q.search(question) or not _AND.search(question):
        return ""
    got = [_MONEY.findall(f["text"]) for f in used]
    if any(len(m) != 1 for m in got) or any(re.search(r"\b(?:starts? at|from|per|each|up to|about|around|an hour)\b|%", f["text"], _I)
                                           for f in used):
        return ""
    s = sum(float(m[0].replace(",", "")) for m in got)
    return "$" + (f"{s:,.0f}" if s == int(s) else f"{s:,.2f}")
