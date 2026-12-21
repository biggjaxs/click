"""When someone asks Roxxe to build or set up something it can't make on its own (a real website, an online store, a
HighLevel account, a logo, a newsletter...), Roxxe picks a good online tool, opens it in Safari, and either GUIDES them
(a live lesson pointing at each button) or DOES the work it safely can (writes all the content and types it in as they
go). Logins, passwords, payments, CAPTCHAs and the final publish/submit are always the person's.
"""
from __future__ import annotations

import re

# what they want -> (the tool, its start page, what Roxxe can write for it)
TOOLS = [
    (r"\b(?:high\s*level|go\s*high\s*level|ghl)\b", "HighLevel", "https://app.gohighlevel.com/",
     "a short business description, the first email in a welcome sequence, and a simple funnel page headline"),
    (r"\b(?:online\s+store|e-?commerce|shop|sell\s+(?:online|products|stuff))\b", "Shopify", "https://www.shopify.com/",
     "a store name idea, a short about-us, and three product descriptions"),
    (r"\b(?:logo|flyer|poster|thumbnail|instagram\s+post|social\s+media\s+post|banner|business\s+card)\b", "Canva",
     "https://www.canva.com/", "the words for the design (name, slogan, short tagline)"),
    (r"\b(?:newsletter|email\s+list|mailing\s+list)\b", "Mailchimp", "https://mailchimp.com/",
     "a newsletter name, a sign-up line, and the first newsletter"),
    (r"\b(?:survey|sign-?up\s+form|form|quiz\s+form|rsvp)\b", "Google Forms", "https://forms.google.com/",
     "the form's title, description and questions"),
    (r"\b(?:resume|cv)\b", "Google Docs", "https://docs.google.com/document/create",
     "a resume summary, skills list and job bullet points"),
    (r"\b(?:presentation|slides|slide\s*deck|slideshow)\b", "Google Slides", "https://slides.google.com/",
     "the slide titles and the points for each slide"),
    (r"\b(?:youtube\s+channel|channel)\b", "YouTube Studio", "https://studio.youtube.com/",
     "a channel name, description and first video ideas"),
    (r"\b(?:portfolio|blog)\b", "Google Sites", "https://sites.google.com/new",
     "a site title, a short about-me, and page sections"),
    (r"\b(?:web\s*site|site|landing\s+page|web\s*page|home\s*page)\b", "Wix", "https://www.wix.com/",
     "a site title, a headline, an about section, and a list of services"),
]
_BUILD = re.compile(
    r"^(?:(?:can|could)\s+(?:you|u)\s+|please\s+|pls\s+|help\s+me\s+|i\s+(?:want|need)\s+(?:you\s+)?to\s+|i\s+wanna\s+)*"
    r"(?:build|make|create|set\s+up|setup|start|design|launch|get)\s+(?:me\s+)?(?:a\s+|an\s+|my\s+|the\s+|our\s+)?"
    r"(?:real\s+|new\s+|own\s+|full\s+|professional\s+|simple\s+)?(?P<thing>.{2,80}?)\s*[?.!]*$", re.I)
_ON = re.compile(r"\b(?:on|with|in|using|at)\s+(?P<site>wix|squarespace|shopify|canva|carrd|godaddy|wordpress|google\s+sites|"
                 r"mailchimp|substack|high\s*level|go\s*high\s*level|weebly|webflow|etsy)\b", re.I)
_SITE_URL = {"squarespace": "https://www.squarespace.com/", "carrd": "https://carrd.co/", "godaddy": "https://www.godaddy.com/",
             "wordpress": "https://wordpress.com/", "substack": "https://substack.com/", "weebly": "https://www.weebly.com/",
             "webflow": "https://webflow.com/", "etsy": "https://www.etsy.com/sell"}


def wants(text: str) -> dict | None:
    """{"thing", "tool", "url", "content"} for 'build me a website for my bakery' / 'set up HighLevel for me', or None.
    Simple things Roxxe makes by itself (a one-page calculator/game, a note, a file) are NOT this."""
    t = (text or "").strip()
    m = _BUILD.match(t)
    on = _ON.search(t)
    if not m and not (on and re.search(r"\b(?:set\s*up|build|make|create)\b", t, re.I)):
        return None
    thing = (m.group("thing") if m else t).strip()
    # what's being built is the words before "about / for / on / that...": the rest is its topic ("a video about how
    # rainbows FORM" is a video, not a form; "a poster for my blog" is a poster, not a blog)
    head = re.split(r"\b(?:about|for|on|of|that|which|who|explaining|showing|where|when|how|why|to|with)\b", thing,
                    maxsplit=1, flags=re.I)[0]
    if re.search(r"\b(?:calculator|timer|game|to-?do\s+list|program|script|function|note|file|folder|flash\s*cards?|"
                 r"quiz\s+me|playlist|reminder|plan\b|schedule|video|clip|animation|explainer|movie)\b", head, re.I) and not on:
        return None  # Roxxe makes these itself (coding help, notes, plans, videos...)
    from .sitebuilder import is_program

    if not on and re.search(r"\b(?:web\s*)?(?:site|page)\b", head, re.I) and is_program(thing):
        return None  # "a web page with a button that counts clicks": Roxxe codes that itself
    for pat, tool, url, content in TOOLS:
        if re.search(pat, head if not on else t, re.I):
            if on:
                name = on.group("site")
                key = re.sub(r"\s+", "", name.lower())
                tool = {"highlevel": "HighLevel", "gohighlevel": "HighLevel", "googlesites": "Google Sites"}.get(key,
                                                                                                                name.title())
                url = _SITE_URL.get(key, url)
            return {"thing": thing, "tool": tool, "url": url, "content": content}
    return None


CONTENT_PROMPT = """The person wants: {thing}. They'll build it with {tool}.
Write {content} for it: ready to paste, friendly and professional, in plain text with short headings in CAPITALS.
Use what they told you; where you don't know something (their business name, prices, phone), write [their name] style
placeholders instead of inventing it."""

GUIDE_GOAL = "build {thing_clean} with {tool} (the {tool} website is already open in Safari)"


def goal(info: dict) -> str:
    """'website for my bakery' -> 'build a website for my bakery with Wix (... already open in Safari)'."""
    thing = re.sub(r"\s+(?:on|with|in|using)\s+\w+(?:\s+\w+)?$", "", info["thing"]).strip()
    thing = thing if re.match(r"^(?:a|an|my|the)\b", thing, re.I) else ("a " + thing)
    return GUIDE_GOAL.format(thing_clean=thing, tool=info["tool"])


def plan_text(info: dict, mode: str) -> str:
    """What Roxxe will do, and what stays theirs."""
    if mode == "guide":
        return (f"I'll open **{info['tool']}** in Safari and walk you through it step by step, pointing at each button. "
                "You click; I watch and move on with you.")
    return (f"I'll open **{info['tool']}** in Safari and write everything you'll need ({info['content']}), saved in a "
            "note. Then I'll walk you through the site and type each part into the right box when you say "
            "“type it”.\n\nI'll stop and hand it to you for **logins, passwords, payments, CAPTCHAs and the final "
            "publish**: those are always yours.")
