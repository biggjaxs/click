"""How people actually talk: slang, texting shorthand and filler words.

Two jobs:
1. notes(text): when a message uses slang ("my bro said I'm capping"), a short glossary line is added for the AI, so
   even a small model understands it (it gets "capping" = lying right instead of guessing).
2. clean_command(text): filler around a request is removed before Roxxe works out what to do ("yo bet lowkey play some
   drake fr" -> "play some drake"), so slang never stops a command from working.
"""
from __future__ import annotations

import re

SLANG = {
    "cap": "a lie", "capping": "lying", "no cap": "for real, not lying", "cappin": "lying", "fr": "for real",
    "frfr": "for real for real (seriously)", "ong": "on God (I swear)", "on god": "I swear it's true",
    "deadass": "seriously", "lowkey": "kind of / secretly", "highkey": "very / openly", "bet": "okay, sounds good",
    "rizz": "charm, flirting skill", "rizzler": "a charming person", "bussin": "really good (usually food)",
    "mid": "mediocre, not good", "sus": "suspicious", "slay": "did great", "ate": "did amazingly",
    "ate that": "did it amazingly", "periodt": "end of discussion", "bruh": "expression of disbelief", "fam": "friend",
    "bro": "friend", "sis": "friend", "bestie": "best friend", "goat": "greatest of all time", "goated": "the best",
    "drip": "stylish clothes", "fire": "amazing", "lit": "exciting/great", "salty": "upset or bitter",
    "tea": "gossip", "spill the tea": "tell the gossip", "shook": "shocked", "stan": "a big fan / to be a big fan of",
    "simp": "someone who tries too hard for someone they like", "ghosted": "stopped replying with no explanation",
    "ghost": "stop replying suddenly", "vibe": "feeling or atmosphere", "vibing": "relaxing, enjoying it",
    "vibe check": "checking someone's mood", "w": "a win", "l": "a loss", "big w": "a big win", "big l": "a big loss",
    "ratio": "a reply that gets more likes than the post", "glazing": "over-praising someone",
    "glaze": "over-praise", "delulu": "delusional (unrealistic)", "gyat": "exclamation about someone's body",
    "skibidi": "meme word (silly, often means bad or weird)", "sigma": "independent, cool person",
    "aura": "coolness, reputation", "aura points": "coolness points", "cooked": "in trouble / done for",
    "we're cooked": "we're in big trouble", "let him cook": "let him keep going, he's doing well",
    "cooking": "doing something really well", "touch grass": "go outside, get off the internet",
    "based": "admirably yourself", "cringe": "embarrassing", "yeet": "throw with force", "flex": "show off",
    "finsta": "a private second Instagram", "iykyk": "if you know, you know", "ngl": "not gonna lie",
    "tbh": "to be honest", "imo": "in my opinion", "imho": "in my humble opinion", "idk": "I don't know",
    "idc": "I don't care", "ik": "I know", "ikr": "I know, right", "smh": "shaking my head (disapproval)",
    "fyi": "for your information", "btw": "by the way", "rn": "right now", "atm": "at the moment",
    "irl": "in real life", "lmk": "let me know", "hmu": "hit me up (contact me)", "wyd": "what are you doing",
    "wbu": "what about you", "hbu": "how about you", "nvm": "never mind", "ty": "thank you", "tysm": "thank you so much",
    "np": "no problem", "omw": "on my way", "brb": "be right back", "gtg": "got to go", "g2g": "got to go",
    "ttyl": "talk to you later", "jk": "just kidding", "lol": "laughing", "lmao": "laughing a lot",
    "istg": "I swear to God", "fomo": "fear of missing out", "yolo": "you only live once", "tfw": "that feeling when",
    "mfw": "my face when", "pov": "point of view", "dm": "direct message", "slide into dms": "message someone privately",
    "situationship": "an undefined romantic relationship", "red flag": "a warning sign", "green flag": "a good sign",
    "main character": "acting like the star of the story", "npc": "someone who acts like a background character",
    "it's giving": "it looks/feels like", "understood the assignment": "did exactly what was needed",
    "rent free": "can't stop thinking about it", "hits different": "feels special", "say less": "I understand, I'm in",
    "pressed": "upset, bothered", "bougie": "fancy, expensive taste", "extra": "over the top", "basic": "unoriginal",
    "boujee": "fancy, expensive taste", "snatched": "looks great", "valid": "acceptable, good", "bop": "a great song",
    "banger": "a great song", "tweaking": "acting crazy", "trippin": "overreacting", "finna": "going to",
    "boutta": "about to", "gonna": "going to", "wanna": "want to", "gotta": "have to", "kinda": "kind of",
    "sorta": "sort of", "ion": "I don't", "ight": "alright", "aight": "alright", "ard": "alright", "bruv": "friend",
    "innit": "isn't it", "mate": "friend", "dope": "cool", "sick": "awesome", "lowkey fire": "secretly great",
    "no shot": "no way", "on sight": "immediately", "pop off": "do great / get angry", "big yikes": "very awkward",
    "yikes": "awkward or bad", "oop": "oops", "sheesh": "wow, impressive", "bussin bussin": "extremely good",
    "caught in 4k": "caught with clear proof", "chat": "everyone (talking to the audience)", "unc": "an older guy",
    "opp": "an opponent / enemy", "opps": "opponents", "plug": "a supplier / connection", "the ick": "a sudden turn-off",
    "mewing": "a jawline exercise trend", "looksmaxxing": "trying to look better", "fanum tax": "taking someone's food",
}
_ORDER = sorted(SLANG, key=len, reverse=True)
_RX = re.compile(r"\b(" + "|".join(re.escape(k) for k in _ORDER) + r")\b", re.I)
# words that only count as slang in a casual message, not as ordinary English
_AMBIGUOUS = {"w", "l", "chat", "plug", "fire", "sick", "basic", "extra", "valid", "ghost", "tea", "ate", "cooking",
              "cooked", "mate", "bet", "mid", "based", "flex", "fam", "sis", "bro", "drip", "salty", "dope", "lit",
              "pressed", "opp", "aura", "sigma", "vibe", "goat", "gotta", "gonna", "wanna", "kinda", "sorta", "red flag",
              "green flag", "main character", "rent free", "lol"}


def found(text: str) -> list[str]:
    t = text or ""
    hits = []
    for m in _RX.finditer(t):
        w = m.group(1).lower()
        if w in _AMBIGUOUS and not re.search(r"\b(?:mean|means|meaning|slang|said|says|saying|called|is\s+that)\b", t, re.I) \
                and not re.search(r"\b(?:fr|ngl|bruh|lowkey|no\s+cap|deadass|ong|istg|tbh|lmao)\b", t, re.I):
            continue
        if w not in hits:
            hits.append(w)
    return hits[:6]


def notes(text: str) -> str:
    """A one-line glossary for the AI when the message uses slang (empty otherwise)."""
    hits = found(text)
    if not hits:
        return ""
    return "(Slang in this message: " + "; ".join(f"“{w}” = {SLANG[w]}" for w in hits) + ".)"


_FILLER = re.compile(
    r"^(?:(?:yo+|hey+|hi+|ok(?:ay)?|okey|aight|ight|ard|alright|bet|bro|bruh|dude|man|fam|girl|sis|bestie|so|um+|uh+|"
    r"like|lol|lmao|ngl|tbh|lowkey|highkey|deadass|real\s+quick|quick|please|pls|plz|can\s+u|could\s+u|u\s+think\s+u\s+can|"
    r"roxxe|hey\s+roxxe|ayo|ayy+|yessir|sheesh|fr|frfr|ong)[,!.\s]+)+", re.I)
_TAIL = re.compile(r"(?:[,\s]+(?:fr|frfr|ong|no\s+cap|ngl|tbh|lol|lmao|bro|bruh|fam|rn|real\s+quick|pls|plz|please|"
                   r"for\s+me|thx|ty|tysm|asap|bet|deadass|istg|lowkey|highkey|my\s+guy|bestie|g))+\s*[.!?]*$", re.I)


def clean_command(text: str) -> str:
    """'yo bet lowkey play some drake fr' -> 'play some drake'. Only filler at the start and end is removed."""
    t = (text or "").strip()
    for _ in range(3):
        t2 = _TAIL.sub("", _FILLER.sub("", t)).strip()
        if t2 == t:
            break
        t = t2
    t = re.sub(r"\brn\b", "right now", t, flags=re.I)
    t = re.sub(r"\bu\b", "you", t, flags=re.I)
    t = re.sub(r"\bur\b", "your", t, flags=re.I)
    return t or (text or "").strip()
