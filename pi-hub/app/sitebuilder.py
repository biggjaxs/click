"""Roxxe builds the website (or logo) itself: "make me a website for my bakery".

The AI writes the content for that business (name, headline, about, services, testimonials, contact), and it's put
into a polished, modern one-page design with colors that suit the business. The site is saved in
Documents/Roxxe/Sites/<name>/ and opened in Safari straight away: no account, no internet, nothing to sign up for.
Changes are one sentence away ("make it blue", "change the name to Sweet Crumbs", "add a menu section"). Putting it
online is optional and the person's choice (Roxxe opens Netlify Drop and shows the folder to drag in).
"""
from __future__ import annotations

import html
import json
import re
from pathlib import Path

SITES = Path.home() / "Documents" / "Roxxe" / "Sites"

CONTENT_PROMPT = """Write the content for a modern one-page website. The request: "{ask}".
Make it specific to this business (real-sounding services, warm and professional wording). If the business name isn't
given, invent a short, catchy one. No prices, phone numbers or addresses unless given (use "[your phone]" style
placeholders in contact).
Answer with JSON only:
{{"name": "...", "tagline": "6-10 word headline", "intro": "one or two sentences under the headline",
"about": "3-4 sentences", "services": [{{"title": "...", "text": "one sentence", "icon": "one emoji"}}] (3 to 6),
"why": ["short reason 1", "short reason 2", "short reason 3"],
"testimonials": [{{"quote": "...", "who": "first name, city"}}] (2),
"cta": "button text, 2-4 words", "contact": "one sentence inviting them to get in touch",
"kind": "one word for the business type"}}"""
SCHEMA = {"type": "object", "properties": {
    "name": {"type": "string"}, "tagline": {"type": "string"}, "intro": {"type": "string"}, "about": {"type": "string"},
    "services": {"type": "array", "items": {"type": "object", "properties": {"title": {"type": "string"},
                 "text": {"type": "string"}, "icon": {"type": "string"}}, "required": ["title", "text"]}},
    "why": {"type": "array", "items": {"type": "string"}},
    "testimonials": {"type": "array", "items": {"type": "object", "properties": {"quote": {"type": "string"},
                     "who": {"type": "string"}}, "required": ["quote"]}},
    "cta": {"type": "string"}, "contact": {"type": "string"}, "kind": {"type": "string"}},
    "required": ["name", "tagline", "intro", "about", "services", "cta"]}

# (accent, deep, soft background, heading font) by kind of business
THEMES = [
    (r"bak|cake|pastr|cafe|coffee|donut|cookie|dessert|bread", ("#c2410c", "#431407", "#fff7ed", "serif")),
    (r"lawn|garden|landscap|tree|farm|plant|flower|nursery|eco|organic", ("#15803d", "#052e16", "#f0fdf4", "sans")),
    (r"salon|beauty|nail|spa|lash|makeup|bridal|wedding|boutique|fashion", ("#be185d", "#500724", "#fdf2f8", "serif")),
    (r"gym|fitness|train|sport|boxing|yoga|crossfit|coach", ("#dc2626", "#111827", "#fafafa", "sans")),
    (r"tech|software|app|it\b|computer|web|digital|ai\b|startup|agency|marketing", ("#4f46e5", "#0b1020", "#f5f7ff", "sans")),
    (r"law|legal|account|tax|financ|insur|consult|real\s+estate|realtor|bank", ("#1e3a8a", "#0b1533", "#f8fafc", "serif")),
    (r"restaurant|food|pizza|taco|grill|bbq|kitchen|catering|diner|burger", ("#b91c1c", "#1c1917", "#fffbeb", "serif")),
    (r"clean|maid|wash|plumb|electric|hvac|roof|repair|handyman|construct|paint", ("#0369a1", "#082f49", "#f0f9ff", "sans")),
    (r"photo|art|design|studio|music|band|creative|portfolio|film", ("#7c3aed", "#1e1b4b", "#faf5ff", "serif")),
    (r"pet|dog|cat|vet|groom", ("#d97706", "#422006", "#fffbeb", "sans")),
    (r"school|tutor|teach|class|learn|daycare|kids", ("#0891b2", "#083344", "#ecfeff", "sans")),
]
COLORS = {"blue": ("#2563eb", "#0b1533", "#eff6ff"), "red": ("#dc2626", "#1f0a0a", "#fef2f2"),
          "green": ("#16a34a", "#052e16", "#f0fdf4"), "purple": ("#7c3aed", "#1e1b4b", "#faf5ff"),
          "pink": ("#db2777", "#500724", "#fdf2f8"), "orange": ("#ea580c", "#431407", "#fff7ed"),
          "black": ("#111827", "#030712", "#f9fafb"), "gold": ("#b45309", "#1c1917", "#fffbeb"),
          "teal": ("#0d9488", "#042f2e", "#f0fdfa"), "navy": ("#1e3a8a", "#0b1533", "#f8fafc"),
          "brown": ("#92400e", "#2b1406", "#fdf8f3"), "yellow": ("#ca8a04", "#1c1917", "#fefce8")}

WANTS = re.compile(
    r"^(?:(?:can|could)\s+(?:you|u)\s+|please\s+|pls\s+|i\s+(?:want|need)\s+(?:you\s+)?to\s+|i\s+wanna\s+|help\s+me\s+)*"
    r"(?:build|make|create|design|code|put\s+together|whip\s+up|generate|set\s+up|start)\s+(?:me\s+|us\s+)?(?:a|an|my|our|the)?\s*"
    r"(?:new\s+|simple\s+|quick\s+|nice\s+|modern\s+|professional\s+|cool\s+|basic\s+|one[- ]page\s+|small\s+)*"
    r"(?P<what>web\s*site|site|landing\s+page|web\s*page|home\s*page|portfolio(?:\s+site)?|logo)\b(?P<rest>.*)$", re.I)
ON_PLATFORM = re.compile(r"\b(?:on|with|in|using)\s+(?:wix|squarespace|shopify|wordpress|webflow|godaddy|carrd|"
                         r"google\s+sites|weebly)\b", re.I)


# a page that DOES something ("with a button that counts clicks", "that converts miles to km") is a little program, not a
# business's website: coding.py writes those
_THING = (r"(?:calculator|counter|timer|stop\s*watch|clock|countdown|quiz|game|to-?\s?do\s+list|converter|generator|tracker|"
          r"dice|spinner|piano|drawing\s+(?:board|pad))s?")
_DOES = re.compile(
    r"\bbuttons?\s+(?:that|which|to|i\s+can|you\s+can)\b|\b(?:when|whenever|if)\s+(?:i|you|someone|it'?s)\s+(?:click|press|tap|type)|"
    r"\b(?:that|which|where\s+(?:i|you|we|people)\s+can|(?:that\s+)?lets?\s+(?:me|you|us|people)|to)\s+"
    r"(?:count|calculate|convert|generate|roll|flip|pick|track|draw|type|play|guess|time|add\s+up|keep\s+track)s?\b|"
    rf"\b(?:with|has|have|having)\s+(?:a\s+|an\s+|some\s+)?(?:[\w-]+\s+){{0,2}}{_THING}\b", re.I)
_OWNER = re.compile(r"\bfor\s+(?:my|our|his|her|their)\s+(?!(?:class|kids?|home\s*work|school|project|stud(?:y|ies|ying)|workouts?|"
                    r"friends?|self)\b)|\b(?:business|company|shop|store|restaurant|brand)\b", re.I)


def is_program(rest: str) -> bool:
    """What comes after "a web page": True if it describes something that works, not a business to show off."""
    does, owner = _DOES.search(rest or ""), _OWNER.search(rest or "")
    return bool(does) and not (owner and owner.start() < does.start())


def wants(text: str) -> dict | None:
    """'make me a website for my bakery' -> {"kind": "site", "ask": ...}; a logo -> {"kind": "logo"}. Building on a
    named platform ('on Wix', 'a Shopify store') stays with the guided helper."""
    t = (text or "").strip().rstrip("?.! ")
    if ON_PLATFORM.search(t) or re.search(r"\b(?:shopify|online\s+(?:store|shop)|e-?commerce|sell\s+(?:online|my\s+\w+\s+online)|"
                                           r"show\s+me\s+how|guide\s+me|teach)\b", t, re.I):
        return None
    m = WANTS.match(t)
    if not m:
        return None
    if re.match(r"(?:web\s*)?(?:site|page)|home", m.group("what"), re.I) and is_program(m.group("rest")):
        return None
    return {"kind": "logo" if m.group("what").lower() == "logo" else "site", "ask": t}


def theme_for(text: str) -> tuple[str, str, str, str]:
    for pat, th in THEMES:
        if re.search(pat, text or "", re.I):
            return th
    return ("#4f46e5", "#0b1020", "#f6f7fb", "sans")


def slug(name: str) -> str:
    return re.sub(r"-+", "-", re.sub(r"[^a-z0-9]+", "-", (name or "my-site").lower())).strip("-")[:40] or "my-site"


def _e(x) -> str:
    return html.escape(str(x or ""))


def render(c: dict, theme: tuple) -> str:
    accent, deep, soft, font = theme
    heading = ('"New York", "Iowan Old Style", Georgia, serif' if font == "serif" else
               '-apple-system, "SF Pro Display", "Helvetica Neue", Arial, sans-serif')
    services = "".join(
        f'<div class="card"><div class="icon">{_e(s.get("icon") or "✦")}</div><h3>{_e(s.get("title"))}</h3>'
        f'<p>{_e(s.get("text"))}</p></div>' for s in (c.get("services") or [])[:6])
    why = "".join(f"<li><span>✓</span>{_e(w)}</li>" for w in (c.get("why") or [])[:4])
    quotes = "".join(f'<figure><blockquote>“{_e(q.get("quote"))}”</blockquote><figcaption>— {_e(q.get("who") or "Happy customer")}'
                     f"</figcaption></figure>" for q in (c.get("testimonials") or [])[:3])
    initials = "".join(w[0] for w in re.findall(r"[A-Za-z0-9]+", c.get("name") or "R")[:2]).upper()
    name = _e(c.get("name"))
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{name}</title><meta name="description" content="{_e(c.get('intro'))}">
<style>
:root {{ --accent: {accent}; --deep: {deep}; --soft: {soft}; --ink: #111318; --muted: #5b6270; }}
* {{ box-sizing: border-box; margin: 0; padding: 0; }}
html {{ scroll-behavior: smooth; }}
body {{ font: 17px/1.65 -apple-system, "SF Pro Text", "Helvetica Neue", Arial, sans-serif; color: var(--ink); background: #fff;
  -webkit-font-smoothing: antialiased; }}
h1, h2, h3 {{ font-family: {heading}; letter-spacing: -0.02em; line-height: 1.1; }}
a {{ color: inherit; }}
.wrap {{ max-width: 1120px; margin: 0 auto; padding: 0 28px; }}
nav {{ position: sticky; top: 0; z-index: 10; backdrop-filter: saturate(180%) blur(18px); -webkit-backdrop-filter: saturate(180%) blur(18px);
  background: rgba(255,255,255,.72); border-bottom: 1px solid rgba(0,0,0,.06); }}
nav .wrap {{ display: flex; align-items: center; justify-content: space-between; height: 64px; }}
.brand {{ display: flex; align-items: center; gap: 10px; font-weight: 700; text-decoration: none; }}
.mark {{ width: 34px; height: 34px; border-radius: 10px; display: grid; place-items: center; color: #fff; font-size: 14px;
  background: linear-gradient(135deg, var(--accent), var(--deep)); box-shadow: 0 6px 18px -6px var(--accent); }}
nav .links a {{ margin-left: 26px; text-decoration: none; color: var(--muted); font-size: 15px; }}
nav .links a:hover {{ color: var(--ink); }}
.btn {{ display: inline-block; padding: 14px 26px; border-radius: 999px; background: var(--accent); color: #fff; text-decoration: none;
  font-weight: 600; box-shadow: 0 10px 30px -10px var(--accent); transition: transform .2s ease, box-shadow .2s ease; }}
.btn:hover {{ transform: translateY(-2px); box-shadow: 0 16px 36px -12px var(--accent); }}
.btn.ghost {{ background: transparent; color: var(--ink); box-shadow: inset 0 0 0 1.5px rgba(0,0,0,.12); margin-left: 10px; }}
.hero {{ position: relative; overflow: hidden; padding: 120px 0 110px; background:
  radial-gradient(1200px 500px at 85% -10%, color-mix(in srgb, var(--accent) 22%, transparent), transparent 60%),
  radial-gradient(800px 400px at -10% 110%, color-mix(in srgb, var(--accent) 14%, transparent), transparent 60%), var(--soft); }}
.hero h1 {{ font-size: clamp(42px, 6.4vw, 78px); max-width: 15ch; }}
.hero p {{ font-size: 20px; color: var(--muted); max-width: 52ch; margin: 22px 0 36px; }}
.eyebrow {{ display: inline-block; font-size: 13px; font-weight: 600; letter-spacing: .12em; text-transform: uppercase;
  color: var(--accent); margin-bottom: 18px; }}
section {{ padding: 96px 0; }}
section h2 {{ font-size: clamp(32px, 4vw, 46px); margin-bottom: 14px; }}
.lead {{ color: var(--muted); max-width: 60ch; font-size: 18px; }}
.grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 22px; margin-top: 44px; }}
.card {{ background: #fff; border: 1px solid rgba(0,0,0,.06); border-radius: 22px; padding: 30px;
  box-shadow: 0 1px 2px rgba(0,0,0,.04), 0 18px 40px -24px rgba(0,0,0,.18); transition: transform .25s ease, box-shadow .25s ease; }}
.card:hover {{ transform: translateY(-4px); box-shadow: 0 1px 2px rgba(0,0,0,.04), 0 28px 50px -24px rgba(0,0,0,.25); }}
.icon {{ width: 52px; height: 52px; border-radius: 16px; display: grid; place-items: center; font-size: 26px; margin-bottom: 18px;
  background: color-mix(in srgb, var(--accent) 12%, #fff); }}
.card h3 {{ font-size: 21px; margin-bottom: 8px; }}
.card p {{ color: var(--muted); font-size: 16px; }}
.split {{ display: grid; grid-template-columns: 1.1fr .9fr; gap: 64px; align-items: center; }}
.panel {{ border-radius: 28px; padding: 44px; color: #fff; background: linear-gradient(150deg, var(--accent), var(--deep));
  box-shadow: 0 30px 60px -30px var(--deep); }}
.panel ul {{ list-style: none; display: grid; gap: 16px; }}
.panel li {{ display: flex; gap: 14px; font-size: 18px; }}
.panel li span {{ flex: none; width: 26px; height: 26px; border-radius: 50%; background: rgba(255,255,255,.2); display: grid;
  place-items: center; font-size: 14px; }}
.quotes {{ background: var(--soft); }}
figure {{ background: #fff; border-radius: 22px; padding: 32px; border: 1px solid rgba(0,0,0,.05); }}
blockquote {{ font-family: {heading}; font-size: 21px; line-height: 1.45; }}
figcaption {{ margin-top: 16px; color: var(--muted); font-size: 15px; }}
.cta {{ text-align: center; }}
.cta .box {{ border-radius: 32px; padding: 72px 28px; background: var(--deep); color: #fff; position: relative; overflow: hidden; }}
.cta .box::before {{ content: ""; position: absolute; inset: -40%; background: radial-gradient(circle at 30% 30%,
  color-mix(in srgb, var(--accent) 55%, transparent), transparent 55%); }}
.cta .box > * {{ position: relative; }}
.cta p {{ color: rgba(255,255,255,.78); margin: 14px auto 32px; max-width: 50ch; }}
footer {{ padding: 40px 0 60px; color: var(--muted); font-size: 14px; }}
footer .wrap {{ display: flex; justify-content: space-between; flex-wrap: wrap; gap: 12px; }}
.reveal {{ opacity: 0; transform: translateY(18px); transition: opacity .8s ease, transform .8s ease; }}
.reveal.on {{ opacity: 1; transform: none; }}
@media (max-width: 820px) {{ .split {{ grid-template-columns: 1fr; }} nav .links {{ display: none; }} .hero {{ padding: 90px 0 80px; }} }}
</style></head>
<body>
<nav><div class="wrap"><a class="brand" href="#top"><span class="mark">{_e(initials)}</span>{name}</a>
<div class="links"><a href="#services">Services</a><a href="#about">About</a><a href="#reviews">Reviews</a><a href="#contact">Contact</a></div></div></nav>
<header class="hero" id="top"><div class="wrap">
<span class="eyebrow">{_e(c.get('kind') or 'Welcome')}</span>
<h1>{_e(c.get('tagline'))}</h1><p>{_e(c.get('intro'))}</p>
<a class="btn" href="#contact">{_e(c.get('cta') or 'Get in touch')}</a><a class="btn ghost" href="#services">See what we do</a>
</div></header>
<section id="services"><div class="wrap reveal"><span class="eyebrow">What we do</span><h2>Services</h2>
<p class="lead">Everything you need from {name}, done with care.</p><div class="grid">{services}</div></div></section>
<section id="about"><div class="wrap split reveal"><div><span class="eyebrow">About us</span><h2>Why {name}</h2>
<p class="lead">{_e(c.get('about'))}</p></div><div class="panel"><ul>{why}</ul></div></div></section>
<section class="quotes" id="reviews"><div class="wrap reveal"><span class="eyebrow">Kind words</span><h2>What people say</h2>
<div class="grid">{quotes}</div></div></section>
<section class="cta" id="contact"><div class="wrap reveal"><div class="box"><h2>Let's get started</h2>
<p>{_e(c.get('contact') or 'Get in touch today.')}</p><a class="btn" href="mailto:hello@example.com">{_e(c.get('cta') or 'Contact us')}</a>
</div></div></section>
<footer><div class="wrap"><span>© {name}</span><span>Made with Roxxe</span></div></footer>
<script>
const io = new IntersectionObserver(es => es.forEach(e => e.isIntersecting && e.target.classList.add("on")), {{ threshold: .12 }});
document.querySelectorAll(".reveal").forEach(el => io.observe(el));
</script>
</body></html>"""


def logo_svg(name: str, theme: tuple, tagline: str = "") -> str:
    accent, deep, _soft, font = theme
    initials = "".join(w[0] for w in re.findall(r"[A-Za-z0-9]+", name or "R")[:2]).upper()
    fam = "Georgia, 'New York', serif" if font == "serif" else "-apple-system, 'Helvetica Neue', Arial, sans-serif"
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="900" height="300" viewBox="0 0 900 300">
<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{accent}"/><stop offset="1" stop-color="{deep}"/></linearGradient></defs>
<rect width="900" height="300" fill="#ffffff"/>
<rect x="40" y="60" width="180" height="180" rx="48" fill="url(#g)"/>
<text x="130" y="175" text-anchor="middle" font-family="{fam}" font-size="84" font-weight="700" fill="#fff">{_e(initials)}</text>
<text x="260" y="158" font-family="{fam}" font-size="64" font-weight="700" fill="{deep}" letter-spacing="-1">{_e(name)}</text>
<text x="262" y="205" font-family="-apple-system, 'Helvetica Neue', Arial, sans-serif" font-size="24" fill="{accent}" letter-spacing="4">{_e(tagline.upper()[:40])}</text>
</svg>"""


def save(c: dict, theme: tuple, kind: str = "site") -> Path:
    folder = SITES / slug(c.get("name"))
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "site.json").write_text(json.dumps({"content": c, "theme": list(theme)}, indent=2), encoding="utf-8")
    (folder / "logo.svg").write_text(logo_svg(c.get("name", ""), theme, c.get("kind", "")), encoding="utf-8")
    if kind == "site":
        (folder / "index.html").write_text(render(c, theme), encoding="utf-8")
        return folder / "index.html"
    return folder / "logo.svg"


EDIT = re.compile(r"^(?:make|change|turn|switch|set)\s+(?:it|the\s+(?:site|website|page|colou?rs?|theme|logo)|my\s+"
                  r"(?:site|website|logo))\s+(?:to\s+|more\s+|look\s+)?(?P<color>" + "|".join(COLORS) + r")\b|"
                  r"^(?:change|rename|set)\s+(?:the\s+)?(?:business\s+|site\s+|website\s+)?name\s+(?:to\s+)?(?P<name>.{2,40})$|"
                  r"^(?:change|make|set)\s+(?:the\s+)?(?:headline|title|tagline)\s+(?:to\s+|say\s+)?(?P<headline>.{3,80})$", re.I)
PUBLISH = re.compile(r"\b(?:put|get|publish|host|launch|post)\s+(?:my\s+|the\s+|it|this)?\s*(?:web\s*site|site|page|it)?\s*"
                     r"(?:on\s*line|on\s+the\s+(?:internet|web)|live)\b|\bmake\s+(?:it|my\s+(?:web)?site)\s+live\b", re.I)
