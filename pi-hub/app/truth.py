"""Nothing about the person that Roxxe doesn't actually know.

The small AI models fill gaps: asked for a bio with nothing saved, one called the owner by someone else's name and gave them an
age. Two guards, neither of which makes an answer wait:

  note(text, facts)     put beside a request that's about the person: what is known, and to leave the rest as [blanks]
  Guard                 watches the answer as it streams. A sentence that states a name, age or home town for the person that
                        isn't known is left out. Only such a sentence is held for a moment; everything else goes straight through.
  said_it(fact, text)   a new memory is only kept if the person said it themself (not the AI)
"""
from __future__ import annotations

import re

_I = re.I
SELF = re.compile(r"\b(?:about|introduce|describe|introducing)\s+(?:me|myself)\b|\bmy(?:\s+(?:own|short|personal|professional|linkedin|instagram|new))*\s+(?:bio|profile|intro(?:duction)?|resume|cv|about\s+page)\b|"
                  r"\b(?:bio|intro(?:duction)?|birthday\s+\w+|profile)\b.{0,25}\b(?:for|of|about)\s+(?:me|myself)\b|\bwho\s+am\s+i\b", _I)
TELL_ME = re.compile(r"^\W*(?:(?:hey|ok|roxxe|please)[,\s]+)*(?:(?:can|could)\s+you\s+)?(?:tell\s+me\s+(?:something\s+|everything\s+(?:you\s+know\s+)?)?about\s+(?:me|myself)|who\s+am\s+i|describe\s+me)\s*[?.!]*$", _I)


def note(text: str, facts: list[str]) -> str:
    if not SELF.search(text or ""):
        return ""
    known = "; ".join(facts[:8]) or "nothing yet"
    return (f"(All you know about this person: {known}. Never state anything else about them: no made-up name, age, town, job, years, numbers or "
            "achievements. Leave a [blank] in square brackets where something is missing, and end by asking for the missing details.)")


def tell(facts: list[str]) -> str:
    """"Tell me about myself": the saved facts, word for word."""
    mine = [re.sub(r"\bmy\b", "your", re.sub(r"\bI'?m\b|\bI am\b", "you're", re.sub(r"\bI\b", "you", f.strip().rstrip("."))), flags=_I) for f in facts][:12]
    if not mine:
        return "I don't know anything about you yet, and I won't guess. Tell me (for example \u201cmy name is \u2026\u201d) and I'll remember it."
    return "Here's what I know about you:\n" + "\n".join(f"- {m[:1].upper() + m[1:]}" for m in mine) + \
        "\n\nIf something is wrong, say \u201cforget that \u2026\u201d and I'll delete it."


# ---- the answer, as it streams -------------------------------------------------------------------------------------------
_FILL = r"(?:(?:only|just|about|now|currently|an?)\s+)?"
# only words that could be leading up to a name, an age or a home town (after "you're" that takes a capital or a number)
_TRIGGER = re.compile(r"\b[Yy]ou(?:(?:'|\u2019)re|\s+are|\s+were|\s+turn(?:ed)?)(?:\s*$|\s+" + _FILL + r"(?:$|[A-Z\d]|(?:only|just|about|now|currently|an?)$))|"
                      r"\b[Yy]ou\s+live(?:\s*$|\s+i?$|\s+in\b)|\b[Yy]our\s+(?:name|age)\b|^\W*(?:Hi|Hello|Hey)\s+(?:there\s+)?(?:$|[A-Z])|\b[Aa]s\s+an?\s+(?:$|\d)")
_TRIGGER_SELF = re.compile(r"\b(?:i(?:'|\u2019)m|i\s+am|my\s+name|i\s+live|years?[-\s]old|years?\s+of\s+age|aged)\b", _I)
_UNSURE = re.compile(r"(?:\b[Yy](?:o(?:u(?:r|(?:'|\u2019)r?e?|\s+(?:a|ar|are|w|we|wer|were|l|li|liv|live|t|tu|tur|turn|turne|turned)|r\s+(?:n|na|nam|a|ag))?\s?)?)?|\b[Aa](?:s(?:\s+an?)?\s?)?|^\W*H(?:i|ey?|ell?o?)?\s*)$")
_UNSURE_SELF = re.compile(r"(?:\b(?:you|your|as|my|i|a|an)\s+)?\b(?:[yhami]|\d)[\w'\u2019 -]{0,12}$", _I)
_AGE = re.compile(r"\byou(?:'|\u2019)?(?:re|\s+are|\s+were|\s+turn(?:ed)?)\s+(?:only\s+|just\s+|about\s+|now\s+|currently\s+|an?\s+)?(\d{1,3})(?=\s*[-\s]?years?[-\s]*old\b|\s*[.,!?;]|\s+and\b|\s*$)|"
                  r"\byour\s+age\s+(?:is|of)\s+(\d{1,3})\b|\bas\s+an?\s+(\d{1,3})[-\s]years?[-\s]old\b", _I)
_AGE_SELF = re.compile(r"\b(\d{1,3})[-\s]years?[-\s]*(?:old|of\s+age)\b|\bi(?:'|\u2019)?\s*(?:m|am)\s+(\d{1,3})(?=\s*[.,!?;]|\s+and\b)|\baged\s+(\d{1,3})\b", _I)
_NAME = re.compile(r"\b(?:[Yy]our\s+name(?:'s|\u2019s|\s+is)|[Yy]ou(?:'|\u2019)re|[Yy]ou\s+are)\s+([A-Z][a-z]{2,})(?=\s*[,.!]|\s+and\s+you)|^\W*(?:Hi|Hello|Hey)\s+(?:there\s+)?([A-Z][a-z]{2,})\s*[,!.]")
_NAME_SELF = re.compile(r"\b(?:I(?:'|\u2019)m|I\s+am|[Mm]y\s+name(?:'s|\u2019s|\s+is))\s+([A-Z][a-z]{2,})(?=\s*[,.!]|\s+and\b|\s+[A-Z])")
_HOME = re.compile(r"\b[Yy]ou\s+live\s+in\s+([A-Z][\w'-]+)")
_NOT_NAMES = {"welcome", "right", "sure", "correct", "there", "everyone", "all", "team", "roxxe", "absolutely", "okay", "great", "good", "not"}


class Guard:
    def __init__(self, known: str, asked: str):
        self.known = f"{known}\n{asked}".lower()
        self.self_too = bool(SELF.search(asked or ""))  # writing as them ("I'm Jordan, 10 years old")
        self.free = bool(re.search(r"\b(?:story|poem|pretend|imagine|role\s*play|character|joke|example|fake|template|lyrics|quote)\b", asked or "", _I))
        self.ages = not re.search(r"\d", asked or "")  # "I was born in 1990, how old am I?": worked out, not made up
        self.greets = not re.search(r"\b(?:write|draft|reply|email|message|text|letter|post|note|script|translate|customer|client)\b", asked or "", _I)
        self.held = ""
        self.cut = 0

    def _knows(self, w: str) -> bool:
        return bool(re.search(rf"(?<![a-z0-9]){re.escape(w.lower())}(?![a-z0-9])", self.known))

    def bad(self, s: str) -> bool:
        if self.ages:
            for rx in (_AGE, *([_AGE_SELF] if self.self_too else [])):
                if any(not self._knows(next(g for g in m.groups() if g)) for m in rx.finditer(s)):
                    return True
        for rx in ((_NAME,) if self.greets or self.self_too else ()) + ((_NAME_SELF,) if self.self_too else ()):
            for m in rx.finditer(s):
                n = next(g for g in m.groups() if g)
                if n.lower() not in _NOT_NAMES and not self._knows(n):
                    return True
        m = _HOME.search(s)
        return bool(m and not self._knows(m.group(1)))

    def feed(self, piece: str) -> str:
        """What can be shown now."""
        if self.free:
            return piece
        self.held += piece
        out = ""
        while True:
            m = _TRIGGER.search(self.held) or (_TRIGGER_SELF.search(self.held) if self.self_too else None)
            if not m:
                # keep back only a word that isn't finished yet (it could be the start of "you're")
                tail = (_UNSURE_SELF if self.self_too else _UNSURE).search(self.held)
                cut = tail.start() if tail else len(self.held)
                out, self.held = out + self.held[:cut], self.held[cut:]
                return out
            start = max((x.end() for x in re.finditer(r"[.!?]\s+|\n+", self.held[:m.start()])), default=0)
            end = re.compile(r"[.!?](?=\s)|\n").search(self.held, m.end())
            out += self.held[:start]
            self.held = self.held[start:]
            if not end:
                if len(self.held) > 160 and not self.bad(self.held):
                    out, self.held = out + self.held, ""
                return out
            stop = end.end() - start
            s, self.held = self.held[:stop], self.held[stop:]
            if self.bad(s):
                self.cut += 1
                self.held = self.held.lstrip(" ")
            else:
                out += s

    def end(self) -> str:
        s, self.held = self.held, ""
        if s and not self.free and self.bad(s):
            self.cut += 1
            return ""
        return s


NOTHING_LEFT = "I don't know that about you yet, and I don't want to guess. Tell me and I'll remember it."


# ---- memory ----------------------------------------------------------------------------------------------------------------
_COMMON = {"the", "user", "user's", "users", "i", "i'm", "i've", "my", "they", "their", "he", "she", "his", "her", "a", "an", "name", "prefers", "likes", "lives", "works", "is", "has", "wants"}


def said_it(fact: str, user_text: str) -> bool:
    """Every number and name in a new memory has to be in the person's own words. (The AI once "remembered" its own guess.)"""
    said = (user_text or "").lower()
    for n in re.findall(r"\d+", fact or ""):
        if not re.search(rf"(?<!\d){n}(?!\d)", said):
            words = "zero one two three four five six seven eight nine ten eleven twelve".split()
            if not (int(n) < len(words) and re.search(rf"\b{words[int(n)]}\b", said)):
                return False
    for w in re.findall(r"\b[A-Z][\w'\u2019-]+", fact or ""):
        w = re.sub(r"['\u2019]s$", "", w).lower()
        if w not in _COMMON and w not in said and not (re.match(re.escape(w.capitalize()), fact) and not _WHO.match(fact)):
            return False
    return True


_WHO = re.compile(r"^(?:[A-Z][\w'-]+)\s+(?:is|lives|works|has|likes)\b")


def drop_unsaid(db) -> list[str]:
    """Once: identity facts saved from a chat whose message never said them are set aside (kept in the history, not used)."""
    gone = []
    for f in db.query("SELECT id, text, source_ref FROM facts WHERE superseded_by IS NULL AND source_type = 'chat' AND category = 'identity'"):
        m = re.fullmatch(r"message:(\d+)", str(f["source_ref"] or ""))
        row = db.one("SELECT role, content FROM messages WHERE id = ?", (int(m.group(1)),)) if m else None
        if row and row["role"] == "user" and not said_it(f["text"], row["content"]):
            db.execute("UPDATE facts SET superseded_by = id WHERE id = ?", (f["id"],))
            gone.append(f["text"])
    return gone
