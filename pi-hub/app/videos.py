"""Videos from code: "make a video about volcanoes" -> a short script of scenes -> an animated MP4 made on the Mac.

The AI writes the script (a title card, a few scenes of points / a big number / a quote, an end card, and what the
voice says in each); the Mac draws every frame and saves the video in Movies > Roxxe (see pc-companion videomaker.py).
"""
from __future__ import annotations

import json
import re

_I = re.I
# "make a video about ...", "create a short explainer video on ...", "turn this into a video", "video about X please"
WANTS = re.compile(
    r"\b(?:make|create|build|generate|render|produce|do|put\s+together|turn\s+(?:this|that|it)\s+into)\s+"
    r"(?:me\s+|us\s+)?(?:a|an|my|the|one)?\s*(?:(?:short|quick|little|cool|fun|animated|explainer|promo|simple|"
    r"\d+[\s-]*(?:second|sec|minute|min)s?(?:[\s-]*long)?)\s+)*"
    r"(?:video|clip|explainer|animation|animated\s+video|slideshow\s+video|motion\s+graphics?)\b(?!\s*game)", _I)
NOT = re.compile(r"\bvideo\s*games?\b|\byoutube\b.*\b(?:find|search|play|watch)\b|\b(?:watch|play|open|find|search)\s+"
                 r"(?:a|the|this|that)?\s*video", _I)


def wants(text: str) -> bool:
    t = (text or "").strip()
    return bool(WANTS.search(t)) and not NOT.search(t)


def topic(text: str) -> str:
    t = re.sub(r"^.*?\b(?:video|clip|explainer|animation|graphics?)\b\s*", "", text or "", flags=_I).strip()
    t = re.sub(r"^(?:about|on|of|explaining|that\s+(?:explains|shows)|showing|for|to\s+explain)\s+", "", t, flags=_I)
    t = re.sub(r"\b(?:please|pls|thanks?)\b|[?.!]+$", "", t, flags=_I).strip(" ,")
    return t[:200]


def voice_wanted(text: str) -> bool:
    return not re.search(r"\b(?:no|without(?:\s+a)?)\s+(?:voice|narration|talking|sound)\b|\bsilent\b|\bmuted?\b", text or "", _I)


def scene_count(text: str) -> int:
    m = re.search(r"(\d+)\s*[- ]?\s*(second|sec|minute|min)", text or "", _I)
    if not m:
        return 5
    secs = int(m.group(1)) * (60 if m.group(2).lower().startswith("min") else 1)
    return max(3, min(9, round(secs / 6)))


SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "color": {"type": "string"},
        "scenes": {"type": "array", "items": {"type": "object", "properties": {
            "kind": {"type": "string", "enum": ["title", "points", "idea", "big", "end"]},
            "heading": {"type": "string"}, "text": {"type": "string"},
            "points": {"type": "array", "items": {"type": "string"}}, "say": {"type": "string"}},
            "required": ["kind", "heading", "say"]}}},
    "required": ["title", "scenes"],
}

PROMPT = """Write the script for a short animated video. Topic: {topic}

Write {n} scenes in this order: first a "title" scene, then "points" scenes (you may use one "idea" scene and, only if
you know a famous true number about this exact topic, one "big" scene), and last an "end" scene.
Scene kinds:
- title: heading = the video's title (2-6 words about the topic), text = a short subtitle.
- points: heading = a short heading, points = 2 to 4 short points (3-7 words each). This is the main kind.
- idea: text = the single most important idea of the video in one short sentence; heading = "".
- big: heading = a famous, well-known number about this topic, written with digits; text = what it means.
  Never guess a number. If you are not completely sure it is true, write a points scene instead.
- end: heading = a short closing line that fits this topic (a call to action for a business, a takeaway for a lesson),
  text = the title.
- say: what the narrator says during the scene, 1-2 natural spoken sentences (max 30 words) about what's on screen.
Never invent quotes, names, prices or statistics. Simple words a 12-year-old understands.
color: a hex colour that suits the topic.
Reply with JSON only."""

# a "quote" from the AI is often made up: the video shows it as the key idea, with no name attached
_COPIED = {"1,350", "stay curious", "how volcanoes work"}


AD = re.compile(r"\b(?:promo|promotional|ad|advert(?:isement)?|commercial|business|shop|store|service|sell|selling|"
                r"my\s+(?:company|brand|startup|channel))\b", _I)
AD_NOTE = """
This is an ad for the viewer's own business. Talk to customers ("you"): what the business offers, why to choose it,
and how to get in touch or book. Use no numbers at all (no prices, ages, counts or years) and make up no facts about
the owner. Do not use a "big" scene."""


def prompt(text: str) -> str:
    return PROMPT.format(topic=topic(text) or text, n=scene_count(text)) + (AD_NOTE if AD.search(text or "") else "")


def parse(raw: str, text: str) -> dict | None:
    m = re.search(r"\{.*\}", raw or "", re.S)
    if not m:
        return None
    try:
        story = json.loads(m.group(0))
    except json.JSONDecodeError:
        return None
    if not isinstance(story, dict) or not isinstance(story.get("scenes"), list) or not story["scenes"]:
        return None
    scenes = []
    for sc in story["scenes"]:
        if not isinstance(sc, dict):
            continue
        sc = dict(sc)
        if sc.get("kind") in ("idea", "quote"):  # the key idea, never credited to a (possibly made-up) person
            idea = str(sc.get("text") or sc.get("heading") or "")
            if len(idea.split()) < 4:
                continue  # one word or a lone number isn't an idea
            sc.update({"kind": "quote", "text": idea, "heading": ""})
        if sc.get("kind") == "big" and AD.search(text or ""):
            continue  # an ad never shows numbers the AI made up
        if sc.get("kind") == "big":
            num = str(sc.get("heading") or "")
            if not str(sc.get("text") or "").strip():
                sc["text"] = str(sc.get("say") or "")[:90]
            if num.strip().lower() in _COPIED or not re.search(r"\d", num) or num.strip() not in str(sc.get("say") or "") \
                    and re.sub(r"[^\d]", "", num) not in re.sub(r"[^\d]", "", str(sc.get("say") or "")):
                continue  # a number that isn't backed up by what's said (or was copied): leave it out
        if str(sc.get("heading") or "").strip().lower() in _COPIED and sc.get("kind") != "end":
            continue
        if sc.get("kind") == "title":
            sc["points"] = []
        scenes.append(sc)
    if not scenes:
        return None
    story["scenes"] = scenes
    story["voice"] = voice_wanted(text)
    if str(story.get("title") or "").strip().lower() in ("", "title", "video", "my video"):
        first = scenes[0].get("heading") if scenes[0].get("kind") == "title" else ""
        story["title"] = first or ""
    if not story.get("title"):
        story["title"] = (topic(text) or "My video")[:60].title()
    return story
