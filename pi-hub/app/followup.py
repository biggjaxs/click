"""Follow-up questions ("How tall is it?", "What else did he write?", "Add 6 to that") only make sense with the
messages before them. A small model often loses track of what "it" or "there" means, and every feature that reads the
words alone (weather, facts, maths, lessons) can't see the conversation at all.

So, before anything else reads it, a follow-up is rewritten into a question that stands on its own:
    "What is the capital of France?" ... "Roughly how many people live there?"
        -> "Roughly how many people live in Paris?"
The model only rewrites the words (it never answers), and the result is checked before it's used.
"""
from __future__ import annotations

import re

# words that point back at something said earlier
_REF = re.compile(
    r"\b(?:it|its|it'?s|he|she|him|her|his|hers|they|them|their|theirs|those|these|there|that\s+one|the\s+same|"
    r"that|this|the\s+(?:first|second|third|last|other)\s+one|which\s+of\s+(?:those|these|them)|backwards|"
    r"instead)\b", re.I)
# "and in 25 dollars?", "what about Spain?", "how about fast?": the rest of the question is in the last message
_ELLIPSIS = re.compile(r"^\s*(?:and|or|but|also|so|then|now|ok(?:ay)?|what\s+about|how\s+about|same\s+for|"
                       r"same\s+with)\b", re.I)
# things that are about the user, the screen or a command: other features already know what "it"/"this" means there
_SKIP = re.compile(
    r"^\s*(?:(?:please|now|ok(?:ay)?|and)\s+)*(?:open|close|quit|click|press|tap|type|paste|play|pause|stop|skip|send|"
    r"delete|remove|move|rename|save|remember|forget|remind|undo|redo|yes|yeah|yep|no|nope|cancel|never\s*mind|"
    r"thanks|thank\s+you|ok|okay|cool|nice|great|good|hello|hi|hey|bye)\b|\b(?:on\s+(?:my|the)\s+screen|this\s+(?:page|window|tab|app|"
    r"site|website|file|folder|document|doc|email|message|photo|picture|image|video|song))\b|"
    r"\b(?:(?:is|will|does)\s+it\s+(?:going\s+to\s+|gonna\s+)?(?:rain|snow|storm|be\s+(?:hot|cold|warm|sunny|windy))|"
    r"(?:what|which)\s+(?:time|day|date|month|year)\s+is\s+it|how\s+(?:hot|cold|warm)\s+is\s+it\s+(?:outside|today|now))\b",
    re.I)


def needs_context(text: str) -> bool:
    t = (text or "").strip()
    words = t.split()
    if not words or len(words) > 16 or _SKIP.search(t):
        return False
    if re.match(r"^\s*(?:i|i'?m|im|my|we|our)\b", t, re.I):
        return False  # "I'm 15", "my dog is Max": telling, not asking about something earlier
    return bool(_REF.search(t) or (_ELLIPSIS.match(t) and len(words) <= 8))


PROMPT = """You rewrite a user's newest chat message so it makes complete sense on its own, without the conversation.

Replace words like it, there, he, she, they, that, those and "what about" with exactly what they refer to. Put in the \
actual names, words or numbers from the conversation. Keep it the same kind of message (a question stays a question, \
an instruction stays an instruction) and keep any rules about how to answer. Short messages like "And Spain?" or \
"What about dogs?" mean: ask the user's previous question again about the new thing. Do NOT answer it. If it already \
makes sense alone, repeat it. Reply with the rewritten message only.

Examples:
- After "What's the capital of Italy?" / "Rome.", the message "And Spain?" becomes "What's the capital of Spain?"
- After "How long do cats live?" / "About 15 years.", the message "What about dogs?" becomes "How long do dogs live?"
- After "Who is Taylor Swift?" / "A singer.", the message "List her albums." becomes "List Taylor Swift's albums."
- After "Write a haiku about rain." / (a haiku), the message "Now one about snow." becomes "Write a haiku about snow."

The conversation:
{convo}

The user's newest message: "{text}"
Rewritten message:"""


def build_prompt(history: list[dict], text: str) -> str | None:
    recent = [m for m in history if m.get("role") in ("user", "assistant") and str(m.get("content") or "").strip()][-4:]
    if not recent:
        return None
    lines = []
    for m in recent:
        who = "User" if m["role"] == "user" else "Assistant"
        body = re.sub(r"\s+", " ", str(m["content"]))[:300]
        lines.append(f"{who}: {body}")
    return PROMPT.format(convo="\n".join(lines), text=text.replace('"', "'"))


def clean(out: str, text: str) -> str | None:
    """The model's rewrite, if it's a usable stand-in for the user's words (else None: keep theirs)."""
    s = (out or "").strip().splitlines()[0].strip() if (out or "").strip() else ""
    s = re.sub(r"^(?:rewritten(?:\s+message)?|message|question)\s*:\s*", "", s, flags=re.I).strip().strip('"“”').strip()
    if not s or len(s.split()) > max(30, len(text.split()) * 4) or s.lower() == text.strip().lower():
        return None
    asked = text.strip().endswith("?") or re.match(r"^\s*(?:what|who|when|where|why|which|how|is|are|do|does|did|can|"
                                                    r"could|and|what\s+about)\b", text, re.I)
    if asked and not (s.endswith("?") or re.match(r"^\s*(?:what|who|when|where|why|which|how|is|are|do|does|did|can|"
                                                  r"could|would|name|list|tell|give|translate|spell|write|say|add|double|convert|explain|describe)\b", s, re.I)):
        return None  # it answered instead of rewriting
    if re.search(r"\b(?:I'?m\s+sorry|as\s+an\s+ai|I\s+can'?t)\b", s, re.I):
        return None
    if _REF.search(s) and len(_REF.findall(s)) >= len(_REF.findall(text)) and s.split()[-3:] == text.split()[-3:]:
        return None  # nothing was filled in
    return s
