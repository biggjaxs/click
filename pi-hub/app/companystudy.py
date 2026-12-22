"""How Roxxe studies a company (the Company Brain's research side).

- **The whole website**: the site map and links, up to MAX_PAGES pages, each read in full. The machine-readable business
  details that sites publish for search engines (schema.org: hours, address, phone, prices, FAQs) are read exactly,
  without the AI. Every page is remembered by a fingerprint, so a weekly re-check only re-reads what changed, and facts
  from the old version of a changed page are retired.
- **Documents** the owner adds (PDF, Word, Excel, CSV, text). They stay owner-only unless the owner shares them.
- **Only that website.** Research never searches the web by the company's name: other companies share names, and
  their news and reviews were filed as this company's. Sites built as JavaScript apps (no words until the page runs)
  are read through Roxxe's own browser engine on the Mac (pagereader.py).
- **The web** (web(), only when the owner asks for it): reviews and news that mention the company's own web address.
  These are leads, kept from the team until the owner confirms them.
- **Deep reading**: plain rules save the obvious facts at once; the AI then reads every piece carefully, one at a time,
  only when the Mac is cool, somebody is there and nobody is waiting for an answer (a question stops it at once).
- **Smarter questions** for the owner from everything known so far, and a one-page **company profile** made of the facts.
"""
from __future__ import annotations

import asyncio
import hashlib
import html
import json
import logging
import re
import time
from urllib.parse import urldefrag, urljoin, urlparse
from urllib.robotparser import RobotFileParser

from . import companybrain as cb, quiet

log = logging.getLogger("click.study")
_I = re.I
KEY = "company_study"
MAX_PAGES = 60
CHUNK = 3600           # characters per AI reading (fits the model's window with room for the facts)
MAX_QUEUE = 240
STEP_EVERY_S = 240     # background reading: at most one piece every 4 minutes
QUIET_AFTER_Q_S = 90   # and not right after a question (the next one may be coming)
RECHECK_S = 7 * 86400
FIRST_NOW = 6          # pieces read right away when the owner presses Research

_running = False


# ------------------------------------------------------------------------------------------------- the reading list
def _st(db) -> dict:
    s = db.get_setting(KEY, None) or {}
    s.setdefault("queue", [])
    s.setdefault("pages", {})
    s.setdefault("docs", [])
    return s


def _put(db, s: dict) -> None:
    s["queue"] = s["queue"][:MAX_QUEUE]
    db.set_setting(KEY, s)


def chunks(text: str, size: int = CHUNK) -> list[str]:
    """The whole text in pieces that end at a line or sentence, so nothing is cut off or skipped."""
    text = re.sub(r"[ \t]+", " ", re.sub(r"\n\s*\n+", "\n", text or "")).strip()
    out = []
    while len(text) > size:
        cut = max(text.rfind("\n", size // 2, size), text.rfind(". ", size // 2, size) + 1)
        cut = cut if cut > size // 2 else size
        out.append(text[:cut].strip())
        text = text[cut:].strip()
    if text:
        out.append(text)
    return out


def enqueue(db, src: str, text: str, hold: bool = False) -> int:
    """Put a text on the reading list for the AI."""
    s = _st(db)
    parts = [c for c in chunks(text) if len(c) > 60]
    s["queue"] += [{"src": src, "text": c, "hold": hold} for c in parts]
    _put(db, s)
    return len(parts)


def status(db) -> dict:
    s = _st(db)
    return {"queue": len(s["queue"]), "pages": len(s["pages"]), "docs": s["docs"][-40:], "last": s.get("last", 0)}


# ------------------------------------------------------------------------------------------------- exact details
_LD = re.compile(r"""<script[^>]+type\s*=\s*["']application/ld\+json["'][^>]*>(.*?)</script>""", re.I | re.S)
_DAY = {"mo": "Monday", "tu": "Tuesday", "we": "Wednesday", "th": "Thursday", "fr": "Friday", "sa": "Saturday", "su": "Sunday"}


def _s(v) -> str:
    if isinstance(v, dict):
        v = v.get("name") or v.get("@value") or ""
    if isinstance(v, list):
        v = ", ".join(_s(x) for x in v[:12])
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", str(v or "")))).strip()


def _nodes(data) -> list[dict]:
    if isinstance(data, list):
        return [n for d in data for n in _nodes(d)]
    if not isinstance(data, dict):
        return []
    out = [data]
    for k in ("@graph", "mainEntity", "itemListElement", "item", "hasOfferCatalog", "makesOffer", "itemOffered", "hasMenu",
              "hasMenuSection", "hasMenuItem", "department"):
        if k in data:
            out += _nodes(data[k])
    return out


def structured(page: str) -> list[tuple[str, str]]:
    """(section, fact) pairs from what the page publishes for search engines. Exact: no AI, nothing guessed."""
    out: list[tuple[str, str]] = []
    for block in _LD.findall(page or ""):
        try:
            nodes = _nodes(json.loads(html.unescape(block.strip()) if "&quot;" in block else block.strip()))
        except Exception:  # noqa: BLE001 - broken markup is common
            continue
        for n in nodes[:200]:
            kind = _s(n.get("@type")).lower()
            if kind in ("question",):
                a = n.get("acceptedAnswer")
                a = a[0] if isinstance(a, list) and a else a
                ans = _s(a.get("text")) if isinstance(a, dict) else ""
                if _s(n.get("name")) and ans:
                    q = _s(n["name"])
                    out.append((cb.guess_section(q + " " + ans), f"{q} {ans}"[:900]))
                continue
            if "offers" in n or kind in ("product", "service", "menuitem", "offer"):
                name = _s(n.get("name"))
                offers = n.get("offers") if "offers" in n else n
                offers = offers if isinstance(offers, list) else [offers]
                price = next((f"{_s(o.get('priceCurrency')) or '$'} {_s(o.get('price') or o.get('lowPrice'))}" for o in offers
                              if isinstance(o, dict) and _s(o.get("price") or o.get("lowPrice"))), "")
                if name:
                    desc = _s(n.get("description"))[:240]
                    out.append(("offer", f"{name}" + (f" costs {price.replace('USD ', '$').replace('$ ', '$')}" if price else "") +
                                (f": {desc}" if desc else "")))
                continue
            addr = n.get("address")
            if addr:
                a = ", ".join(x for x in (_s(addr.get(k)) for k in ("streetAddress", "addressLocality", "addressRegion",
                                                                    "postalCode")) if x) if isinstance(addr, dict) else _s(addr)
                if a:
                    out.append(("overview", f"Address: {a}"))
            for key, label, sec in (("telephone", "Phone number", "overview"), ("email", "Email", "overview"),
                                    ("foundingDate", "Founded", "overview"), ("priceRange", "Price range", "offer"),
                                    ("paymentAccepted", "Payment accepted", "policies"), ("areaServed", "Area served", "overview"),
                                    ("servesCuisine", "Cuisine", "offer"), ("founder", "Founder", "team"),
                                    ("slogan", "Slogan", "voice")):
                if _s(n.get(key)):
                    out.append((sec, f"{label}: {_s(n[key])[:300]}"))
            hours = []
            spec = n.get("openingHoursSpecification") or []
            for h in spec if isinstance(spec, list) else [spec]:
                if isinstance(h, dict) and _s(h.get("opens")):
                    days = h.get("dayOfWeek") or []
                    days = [_s(d).rsplit("/", 1)[-1] for d in (days if isinstance(days, list) else [days])]
                    hours.append(f"{', '.join(days) or 'Every day'} {_s(h['opens'])[:5]} to {_s(h.get('closes'))[:5]}")
            if not hours and n.get("openingHours"):
                oh = n["openingHours"]
                hours = [re.sub(r"\b(Mo|Tu|We|Th|Fr|Sa|Su)\b", lambda m: _DAY[m[1].lower()], _s(x))
                         for x in (oh if isinstance(oh, list) else [oh])]
            if hours:
                out.append(("overview", "Opening hours: " + "; ".join(hours)[:500]))
            rating = n.get("aggregateRating")
            if isinstance(rating, dict) and _s(rating.get("ratingValue")):
                out.append(("customers", f"Customer rating: {_s(rating['ratingValue'])} from "
                            f"{_s(rating.get('reviewCount') or rating.get('ratingCount')) or 'several'} reviews"))
    m = re.search(r"""<meta[^>]+name\s*=\s*["']description["'][^>]*content\s*=\s*["']([^"']{30,400})["']""", page or "", _I)
    if m:
        out.append(("overview", "In their own words: " + _s(m[1])))
    phones = {_s(x) for x in re.findall(r"""href\s*=\s*["']tel:([+\d().\s-]{7,20})["']""", page or "", _I)}
    if phones and not any(f.startswith("Phone number") for _, f in out):
        out.append(("overview", "Phone number: " + ", ".join(sorted(phones)[:3])))
    social = {u.split("?")[0].rstrip("/") for u in re.findall(
        r"https?://(?:www\.)?(?:instagram|facebook|tiktok|linkedin|youtube|x|twitter)\.com/[\w@./-]{2,60}", page or "", _I)
        if not re.search(r"/(?:sharer|share|intent|plugins|tr|embed|watch)\b", u)}
    if social:
        out.append(("overview", "Social media: " + ", ".join(sorted(social)[:6])))
    return list(dict.fromkeys(out))


# ------------------------------------------------------------------------------------------------- the whole website
_SKIP_FILE = re.compile(r"\.(?:jpe?g|png|gif|webp|svg|ico|css|js|zip|mp4|mp3|woff2?|xml|json|rss)$", _I)
_SKIP_PAGE = re.compile(r"/(?:cart|checkout|account|login|log-in|signin|register|wp-admin|wp-json|feed|tag|author|search|cdn-cgi)\b|"
                        r"[?&](?:add-to-cart|sort|filter|orderby|replytocom)=", _I)


_LEGAL = re.compile(r"privacy|terms|cookie|legal|accessibility|disclaimer|gdpr|ccpa", _I)  # fine print, not how they work
_TODAY = re.compile(r"\b(?:open|closed)\s+(?:today|now)\b|\bopens?\s+at\b.*\btomorrow\b", _I)  # only true right now


def _rank(url: str) -> tuple:
    path = urlparse(url).path
    return (2 if _LEGAL.search(path) else 0 if cb._GOOD_PAGE.search(path) else 1, path.count("/"), len(path))


async def crawl(client, url: str, limit: int = MAX_PAGES, progress=None, public=None) -> list[tuple[str, str]]:
    """(address, raw page) for the site's own public pages, the most useful first. Respects robots.txt."""
    first = await client.get(url)
    first.raise_for_status()
    base = str(first.url)
    host = (urlparse(base).hostname or "").removeprefix("www.")
    if public and not await public(urlparse(base).hostname or ""):
        raise ValueError("That isn't a public website.")
    root = f"{urlparse(base).scheme}://{urlparse(base).netloc}"
    robots = RobotFileParser()
    maps = [root + "/sitemap.xml"]
    try:
        r = await client.get(root + "/robots.txt")
        lines = r.text.splitlines() if r.status_code == 200 and "<html" not in r.text[:300].lower() else []
        robots.parse(lines)
        maps = [ln.split(":", 1)[1].strip() for ln in lines if ln.lower().startswith("sitemap:")][:3] or maps
    except Exception:  # noqa: BLE001
        robots.parse([])

    def ours(u: str) -> bool:
        p = urlparse(u)
        return p.scheme in ("http", "https") and (p.hostname or "").removeprefix("www.") == host and \
            not _SKIP_FILE.search(p.path) and not _SKIP_PAGE.search(u) and robots.can_fetch("Roxxe", u)

    def clean(u: str) -> str:
        return urldefrag(u)[0].rstrip("/")

    todo: set[str] = set()
    for sm in maps:
        try:
            nested = [sm]
            for one in nested[:6]:
                if (urlparse(one).hostname or "").removeprefix("www.") != host:
                    continue
                r = await client.get(one)
                locs = [html.unescape(x.strip()) for x in re.findall(r"<loc>\s*(.*?)\s*</loc>", r.text)]
                nested += [x for x in locs if x.endswith(".xml")]
                todo |= {clean(x) for x in locs if ours(x)}
        except Exception:  # noqa: BLE001 - no site map: the links do
            continue
    pages, done, prints = [(base, first.text)], {clean(base), clean(url)}, {_print(first.text)}

    def links(page_url: str, raw: str) -> set[str]:
        return {clean(u) for u in (urljoin(page_url, html.unescape(h.strip())) for h in cb._LINK.findall(raw)) if ours(u)}

    todo |= links(base, first.text)
    while len(pages) < limit:
        todo -= done
        if not todo:
            break
        link = min(todo, key=_rank)
        done.add(link)
        if progress:
            progress(pages=len(pages), step=f"Reading {urlparse(link).path or '/'}")
        try:
            r = await client.get(link)
            if r.status_code != 200 or "html" not in r.headers.get("content-type", "") or not ours(str(r.url)):
                continue
        except Exception:  # noqa: BLE001
            continue
        done.add(clean(str(r.url)))
        todo |= links(str(r.url), r.text)
        fp = _print(r.text)
        if fp not in prints:  # the same page under two addresses counts once
            prints.add(fp)
            pages.append((str(r.url), r.text))
        await asyncio.sleep(0.15)  # polite to the company's own site
    return pages


def thin(pages: list[tuple[str, str]]) -> bool:
    """True when the pages have almost no words in them (the site draws them with JavaScript)."""
    from . import websearch

    if not pages:
        return False
    words = [len(websearch.html_to_text(raw).split()) for _, raw in pages[:8]]
    return sum(words) / len(words) < 40


async def rendered(orch, url: str, also: list[str]) -> list[tuple[str, str]]:
    """The site as Roxxe's browser engine on the Mac shows it: [(address, page)]. [] when the Mac can't do it."""
    link = getattr(orch.deps, "link", None)
    if link is None or not getattr(link, "connected", True):
        return []
    try:
        r = await link.request("mac", "read_site", {"url": url, "limit": MAX_PAGES, "also": also[:MAX_PAGES]},
                               timeout=220)
    except Exception:  # noqa: BLE001 - no Mac app, too slow: the plain reading stands
        log.info("couldn't open the pages like a browser", exc_info=True)
        return []
    out, prints = [], set()
    for p in (r or {}).get("pages") or []:
        u, raw = str(p.get("url") or ""), str(p.get("html") or "")
        fp = _print(raw)
        if u and raw and fp not in prints and not _SKIP_PAGE.search(u):
            prints.add(fp)
            out.append((u, raw))
    return out


def retire_web(db) -> int:
    """Take out what an earlier research filed from web searches (other companies with the same name). Facts the
    owner confirmed stay."""
    s = cb._store(db)
    n = 0
    for f in s["facts"]:
        if str(f.get("src", "")).startswith("web:") and f.get("status") != "removed" and not f.get("confirmed"):
            f["status"] = "removed"
            n += 1
    if n:
        cb._save(db, s)
    return n


def _print(raw: str) -> str:
    from . import websearch

    text = re.sub(r"\s+", " ", websearch.html_to_text(raw)) + "|".join(f for _, f in structured(raw))
    return hashlib.sha1(text.encode()).hexdigest()[:16]


def _retire(db, src: str) -> int:
    """A page changed: its old facts go (not the ones the owner confirmed), the new version is read fresh."""
    s = cb._store(db)
    n = 0
    for f in s["facts"]:
        if f.get("src") == src and f.get("status") != "removed" and not f.get("confirmed"):
            f["status"] = "removed"
            n += 1
    if n:
        cb._save(db, s)
    return n


async def website(orch, client, url: str, progress, public=None) -> tuple[int, int, list[str]]:
    """Read the site. Returns (pages, new facts, addresses that are new or changed since last time)."""
    from . import websearch

    db = orch.deps.db
    pages = await crawl(client, url, progress=progress, public=public)
    if thin(pages):  # a JavaScript site: the words only appear in a browser
        progress(pages=len(pages), step="Opening the pages like a browser")
        shown = await rendered(orch, str(pages[0][0]) if pages else url, [p for p, _ in pages[1:]])
        if shown:
            pages = shown
    progress(pages=len(pages), step="Learning from the pages")
    known = dict(_st(db)["pages"])
    seen_lines: dict[str, int] = {}
    texts = []
    for link, raw in pages:
        text = websearch.html_to_text(raw)
        texts.append(text)
        for ln in {x.strip() for x in text.splitlines() if x.strip()}:
            seen_lines[ln] = seen_lines.get(ln, 0) + 1
    common = {ln for ln, n in seen_lines.items() if len(pages) >= 4 and n > len(pages) * 0.5}  # menus, banners
    added, changed = 0, []
    for (link, raw), text in zip(pages, texts):
        path = urlparse(link).path.strip("/") or "home page"
        src, fp = f"website: {path}"[:120], _print(raw)
        if known.get(path) == fp:
            continue
        if path in known:
            _retire(db, src)
        changed.append(path)
        known[path] = fp
        for sec, fact in structured(raw):
            added += bool(cb.add_fact(db, sec, fact, src=src, conf=2))
        if _LEGAL.search(path):
            continue
        body = "\n".join(ln for ln in text.splitlines() if ln.strip() not in common and not _TODAY.search(ln))
        for sent in cb._fact_sentences(body):
            added += bool(cb.add_fact(db, cb.guess_section(sent), sent, src=src, conf=2, note="rough"))
        enqueue(db, src, body)
        progress(facts=added)
        await asyncio.sleep(0)
    s = _st(db)
    s["pages"] = known
    _put(db, s)
    return len(pages), added, changed


async def web(db, url: str) -> int:
    """Reviews, news and competitors. Leads only: never shown to the team until the owner confirms them."""
    from . import websearch

    host = (urlparse(url).hostname or "").removeprefix("www.")
    if not host:
        return 0
    asks = [(f'"{host}" reviews', "customers"), (f'"{host}"', "overview")]
    added, seen = 0, set()
    for query, sec in asks:
        try:
            results = await websearch.web_search(query, 6)
        except Exception:  # noqa: BLE001
            continue
        for r in results:
            snip, link = (r.get("snippet") or "").strip(), r.get("url", "")
            site = (urlparse(link).hostname or "the web").removeprefix("www.")
            if not snip or link in seen or site == host:
                continue
            if host not in (r.get("title", "") + " " + snip + " " + link).lower():
                continue  # about another company with the same name
            seen.add(link)
            added += bool(cb.add_fact(db, sec, f"Online ({site}): "
                                      f"{(r.get('title') or '')[:90]}. {snip[:300]}", src=f"web: {site}", conf=1, hold=True))
        await asyncio.sleep(0.5)
    return added


# ------------------------------------------------------------------------------------------------- documents
def add_document(db, filename: str, data: bytes, share: bool = False) -> dict:
    """A document the owner adds: obvious facts now, the rest on the reading list. Owner-only unless shared."""
    from . import extract

    name = re.sub(r"[^\w .()&-]", "", filename or "document").strip()[:80] or "document"
    text = extract.extract_text(filename, data)
    if not text or text.startswith("(Could not read"):
        return {"name": name, "ok": False, "why": "Roxxe can read PDF, Word, Excel, CSV and text files. A scanned PDF has no text to read."}
    if len(text.strip()) < 20:
        return {"name": name, "ok": False, "why": "There's no text in it (a scan or a picture?)."}
    fp = hashlib.sha1(data).hexdigest()[:16]
    s = _st(db)
    if any(d["fp"] == fp and d.get("share") == share for d in s["docs"]):
        return {"name": name, "ok": True, "facts": 0, "again": True}
    src = f"document: {name}"
    s["docs"] = [d for d in s["docs"] if d["name"] != name]  # a new version replaces the old one
    s["queue"] = [q for q in s["queue"] if q["src"] != src]
    s["docs"].append({"name": name, "fp": fp, "at": time.time(), "share": share})
    _put(db, s)
    _retire(db, src)
    n = 0
    for sent in cb._fact_sentences(text):
        n += bool(cb.add_fact(db, cb.guess_section(sent), sent, src=src, conf=2, hold=not share, note="rough"))
    parts = enqueue(db, src, text, hold=not share)
    return {"name": name, "ok": True, "facts": n, "parts": parts}


# ------------------------------------------------------------------------------------------------- the AI's careful reading
async def _yielding(orch, coro):
    """Run AI work nobody is waiting for: a question from the person stops it at once (None)."""
    with quiet.background():
        task = asyncio.ensure_future(coro)
        try:
            while not task.done():
                if getattr(orch, "_answering", 0):
                    task.cancel()
                    await asyncio.gather(task, return_exceptions=True)
                    return None
                await asyncio.wait({task}, timeout=0.3)
            return task.result()
        except asyncio.CancelledError:
            task.cancel()
            raise


async def read_next(orch) -> bool | None:
    """The AI reads the next piece on the list. True: done; None: interrupted (it stays on the list)."""
    db = orch.deps.db
    s = _st(db)
    if not s["queue"]:
        return False
    item = s["queue"][0]
    got = await _yielding(orch, cb.refine(orch, item["text"], src=item["src"], conf=2, hold=item.get("hold", False)))
    if got is None:
        return None
    if got:
        _drop_rough(db, item, {f["id"] for f in got})
    s = _st(db)
    s["last"] = time.time()
    if s["queue"] and s["queue"][0]["text"] == item["text"]:
        tries = s["queue"][0].get("tries", 0) + 1
        if got or tries >= 2:  # nothing found twice: nothing there
            s["queue"].pop(0)
        else:
            s["queue"][0]["tries"] = tries
            s["queue"].append(s["queue"].pop(0))
    _put(db, s)
    return True


def _covers(clean: str, rough: str) -> bool:
    a, b = cb.stems(clean), cb.stems(rough)
    return bool(b) and cb._numbers(rough) <= cb._numbers(clean) and len(a & b) / len(b) >= 0.8


def _drop_rough(db, item: dict, keep: set[int]) -> None:
    """The AI wrote this piece up as clean facts: a sentence copied from it can go once a clean fact says all of it."""
    text = re.sub(r"\s+", " ", item["text"])
    s = cb._store(db)
    kept = [f["text"] for f in s["facts"] if f["id"] in keep]
    for f in s["facts"]:
        if f.get("note") == "rough" and f.get("src") == item["src"] and f["id"] not in keep and not f.get("confirmed") \
                and f["text"] in text and any(_covers(k, f["text"]) for k in kept):
            f["status"] = "removed"
    cb._save(db, s)


_DEEP = ("You are getting to know the small business {company} so you can train its staff. Known facts:\n{facts}\n\n"
         "Write 8 short, specific questions for the owner that these facts do NOT answer. Ask about exceptions, exact "
         "numbers, who decides, what staff get wrong and why things are done this way. Each must mention something "
         "specific from the facts and be under 25 words. Reply with JSON only: {{\"questions\": [{{\"section\": one of {secs}, "
         "\"question\": \"...\"}}]}}")


async def deep_questions(orch) -> int:
    """New questions for the owner, made from what Roxxe already knows (so the talk never runs out)."""
    db = orch.deps.db
    known = _best(db, 32)
    if len(known) < 6:
        return 0
    secs = "[" + ", ".join(k for k in cb.SEC if k not in ("examples", "market")) + "]"
    raw = await _yielding(orch, orch._wait_model(orch._small_model(
        _DEEP.format(company=cb._company(db), facts=known_text(known), secs=secs), 420, "medium", fmt="json"), 150))
    try:
        items = json.loads(raw or "{}").get("questions") or []
    except Exception:  # noqa: BLE001
        return 0
    s = cb._store(db)
    old = [cb.stems(q["q"]) for q in s["deep_q"]] + [cb.stems(q[3]) for q in cb.QUESTIONS]
    n = 0
    for it in items[:10]:
        q = re.sub(r"\s+", " ", str(it.get("question") or "")).strip() if isinstance(it, dict) else ""
        st = cb.stems(q)
        if not 15 < len(q) < 220 or not q.endswith("?") or not st or any(len(st & o) / len(st) >= 0.7 for o in old):
            continue
        s["seq"] += 1
        sec = str(it.get("section") or "")
        s["deep_q"].append({"id": f"d{s['seq']}", "sec": sec if sec in cb.SEC else cb.guess_section(q), "q": q})
        old.append(st)
        n += 1
    s["deep_q"] = s["deep_q"][-60:]
    s["deep_at"] = len(cb.facts(db))
    cb._save(db, s)
    return n


def _best(db, n: int, owner_only: bool = True) -> list[dict]:
    """The most trusted facts, spread over every section."""
    fs = [f for f in cb.facts(db, "owner" if owner_only else "employee") if f.get("status") == "ok" and f.get("conf", 1) >= 2]
    by = {}
    for f in sorted(fs, key=lambda f: (-f.get("conf", 1), -f.get("seen", 1), -f.get("at", 0))):
        by.setdefault(f["sec"], []).append(f)
    out = []
    while len(out) < n and any(by.values()):
        for k in list(by):
            if by[k] and len(out) < n:
                out.append(by[k].pop(0))
    return out


def known_text(fs: list[dict]) -> str:
    return "\n".join(f"- {f['text'][:170]}" for f in fs)


PROFILE = [("What we do", ("overview", "offer"), 7), ("Our customers", ("customers",), 5), ("How work gets done", ("process", "tools"), 7),
           ("Rules that matter", ("policies",), 7), ("Who's who", ("team", "suppliers"), 6), ("How we talk", ("voice",), 3),
           ("Where we're going", ("goals",), 3)]


def profile(db) -> dict | None:
    """One page: how this company works, straight from the most trusted facts (the whole team may see it). Not written by
    the AI on purpose: tried Dec 21, it added things nobody ever said."""
    fs = [f for f in cb.facts(db, "employee") if f.get("status") == "ok" and f.get("conf", 1) >= 2]
    if len(fs) < 8:
        return None
    fs.sort(key=lambda f: (-bool(f.get("confirmed")), -f.get("conf", 1), f.get("note") == "rough", -f.get("seen", 1), len(f["text"])))
    parts = []
    for title, secs, n in PROFILE:
        got = [f["text"] for f in fs if f["sec"] in secs][:n]
        if got:
            parts.append({"title": title, "facts": [t if len(t) <= 220 else t[:217].rsplit(" ", 1)[0] + "\u2026" for t in got]})
    return {"parts": parts}


# ------------------------------------------------------------------------------------------------- always learning, gently
def due(orch, now: float | None = None) -> str | None:
    """What the background study should do now, or None. Never while the Mac is hot, on a call, unattended, or in use."""
    db = orch.deps.db
    now = now or time.time()
    if _running or cb._role(db) != "owner" or quiet.calm() or quiet.resting() or getattr(orch, "_answering", 0) \
            or now - getattr(orch, "_last_question", 0) < QUIET_AFTER_Q_S or not orch.deps.link.connected:
        return None
    s, b = _st(db), cb._store(db)
    if now - s.get("last", 0) < STEP_EVERY_S:
        return None
    r = b["research"]
    if r.get("url") and r.get("state") == "done" and now - r.get("done_at", now) > RECHECK_S:
        return "recheck"
    if s["queue"]:
        return "read"
    n = len(cb.facts(db))
    open_q = [q for q in b["deep_q"] if q["id"] not in b["asked_q"]]
    if n >= 6 and len(open_q) < 4 and n >= b.get("deep_at", 0) + 8:
        return "questions"
    return None


async def step(orch) -> str | None:
    """One small piece of studying (called every few seconds by the team loop; nearly always does nothing)."""
    global _running
    what = due(orch)
    if not what:
        return None
    _running = True
    db = orch.deps.db
    try:
        if what == "recheck":
            await cb.research(orch, deep=False)
        elif what == "read":
            await read_next(orch)
        elif what == "questions":
            await deep_questions(orch)
        s = _st(db)
        s["last"] = time.time()  # also after a failure: try again in a few minutes, not at once
        _put(db, s)
    except Exception:  # noqa: BLE001
        log.warning("study step %s", what, exc_info=True)
    finally:
        _running = False
    return what
