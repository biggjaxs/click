"""Built-in AI tools (the AI tools page): everyday business jobs that people usually pay separate apps for.

Customer replies, review replies, quotes, receipts, file finder, voice notes to tasks, meeting times and the inbox
helper. Everything runs on this Mac. Nothing is ever sent by itself: replies and emails are drafts to copy or approve.
"""

from __future__ import annotations

import asyncio
import csv
import datetime as dt
import html
import logging
import re
import subprocess
import sys

from click_protocol import pcreminders

from click_protocol import winfix
from pathlib import Path

from . import companybrain, team

log = logging.getLogger("click.aitools")

FOLDER = Path.home() / "Documents" / "Roxxe"
_I = re.IGNORECASE


def _company(db) -> str:
    return team.info(db).get("company_name") or ""


def _me(db) -> str:
    return team.info(db).get("your_name") or ""


def _facts_for(db, text: str, k: int = 6) -> list[dict]:
    try:
        from . import companyfind

        fs = companybrain.facts(db, "employee")  # replies go to customers: never the owner-only facts
        first: list[dict] = []
        for part in re.split(r"(?<=[.!?])\s+|\n+", (text or "")[:1500])[:8]:  # each thing they ask about
            level, got = companyfind.find(fs, part)
            first += [f for f in got if level != "none" and f not in first]
        rest = [f for sc, f in companybrain.search(db, text, k=k, viewer="employee") if f not in first and sc >= 2.0]
        return (first + rest)[:k]
    except Exception:  # noqa: BLE001
        return []


def _clean_out(text: str) -> str:
    t = (text or "").strip().strip('"').strip()
    t = re.sub(r"^\s*(?:here(?:'s| is) (?:a |the |your )?(?:draft |possible )?(?:reply|response)[^:\n]*:\s*)", "", t, flags=_I)
    t = re.sub(r"^\s*(?:reply|response|subject:[^\n]*)\s*:?\s*\n", "", t, flags=_I)
    return t.strip()


async def _write(orch, prompt: str, n: int = 260) -> str:
    out = await asyncio.wait_for(orch._small_model(prompt, n=n, role="medium"), timeout=60)
    return _clean_out(out)


# ------------------------------------------------------------------------------------------- 1. customer replies
TONES = {"friendly": "warm and friendly", "professional": "polite and professional", "short": "short and to the point",
         "sorry": "apologetic and caring (something went wrong for them)"}


async def customer_reply(orch, db, message: str, tone: str = "friendly") -> dict:
    """A reply to a customer's message, using only what the Company Brain knows (prices, hours, rules)."""
    message = (message or "").strip()[:4000]
    if len(message) < 3:
        raise ValueError("Paste the customer's message first.")
    fs = _facts_for(db, message)
    known = "\n".join(f"- {f['text']}" for f in fs) or "- (nothing saved about this yet)"
    company, me = _company(db), _me(db)
    asked = _unknown_asks(db, message)
    limits = any(re.search(r"\b(?:up to|within|after|before|unless|at least)\b", f["text"], _I) for f in fs)
    extra = ("\nYou do NOT know about: " + ", ".join(sorted(asked)) + ". Say you'll check on that." if asked else "") + (
        "\nGive any time limit or condition exactly as the fact says it." if limits else "")
    prompt = (f"You write replies to customers for {company or 'a small business'}. Tone: {TONES.get(tone, TONES['friendly'])}.\n"
              f"Facts about the business (use only these; if the answer isn't here, say you'll check and get back to "
              f"them, never make up prices, times or promises):\n{known}\n\n"
              f"Customer's message:\n{message}\n{extra}\n\n"
              f"Write the reply only, under 120 words, ready to send. Don't introduce yourself and don't sign it.")
    if asked and not fs:  # nothing to go on: don't let the AI fill the gap
        return {"text": _sign("Hi! Thanks for getting in touch. I'll check on that for you and get back to you shortly.", me, company),
                "sources": [], "missing": True}
    text = _sign(_no_guesses(_hedge(await _write(orch, prompt)), asked), me, company)
    return {"text": text, "sources": [{"text": f["text"], "from": companybrain.source_words(f)} for f in fs[:4]],
            "missing": not fs}


_CHARGE = re.compile(r"[^.!?\n]*(?:\byou(?:'ll| will| should)? be (?:fine|ok|okay|good)\b|\bsince it'?s\b|\bno (?:fee|charge) (?:for you|will apply)\b)[^.!?\n]*[.!?]\s*|"
                     r"[^.!?\n]*\byou (?:won'?t|will not|will|'ll|would|wouldn'?t) (?:not )?(?:be|get) (?:charged|billed|refunded)\b[^.!?\n]*[.!?]\s*", _I)


def _unknown_asks(db, message: str) -> set[str]:
    """What they ask about that the company never told Roxxe: {"carpet"} in "do you clean carpets, and can I pay cash?"."""
    from . import companyfind

    fs = companybrain.facts(db, "employee")
    out: set[str] = set()
    for part in re.split(r"(?<=[.!?])\s+|\n+|,?\s+(?:and|also|or)\s+(?=(?:do|does|can|could|is|are|how|what|when|where|will|would|may)\b)",
                         message[:1500]):
        if re.match(r"\W*(?:(?:hi|hello|hey)\b[^,.!]{0,20}[,.!]\s*)?(?:do|does|can|could|are|is|will|would|have) (?:you|your|i|we|they|it|there)\b|"
                    r".*\bhow much\b", part, _I) and companyfind.find(fs, part)[0] != "sure":
            out |= {w for w in companyfind.foreign(fs, part) if len(w) > 3}
    return set(sorted(out)[:4])


def _no_guesses(text: str, unknown: set[str]) -> str:
    """Take out any sentence that answers something Roxxe doesn't know, and say it'll be checked instead."""
    if not unknown:
        return text
    checks = re.compile(r"\b(?:check|confirm|find out|look into|get back|not sure|let you know|double-check)\b", _I)
    said, out = False, []
    for sent in re.split(r"(?<=[.!?])(\s+)", text):
        if any(re.search(rf"\b{re.escape(w)}", sent, _I) for w in unknown):
            sent = "" if said else "I'll check on that for you and get back to you."
            said = True
        elif said and re.search(r"\bI(?:'ll| will| can) (?:check|confirm)\b", sent, _I):
            sent = ""  # once is enough
        out.append(sent)
    t = re.sub(r"[ \t]{2,}", " ", "".join(out)).strip()
    return t if said or checks.search(t) else t.rstrip() + " I'll check on the rest and get back to you."


def _hedge(text: str) -> str:
    """The AI may not decide who pays: a sentence saying they will or won't be charged becomes an offer to confirm."""
    if not _CHARGE.search(text):
        return text
    done = []
    def swap(m):
        done.append(1)
        return " I'll confirm how that applies to you. " if len(done) == 1 else ""
    return re.sub(r"[ \t]{2,}", " ", re.sub(r"[ \t]+\n", "\n", _CHARGE.sub(swap, text))).strip()


def _sign(text: str, me: str, company: str) -> str:
    """The sign-off is added here, so the AI can't mix up the people or sign twice."""
    if not me:
        return text
    text = re.sub(rf"\bI(?:'|\u2019)?m {re.escape(me)}(?: (?:from|at) {re.escape(company)})?[.,!]\s*" if company else r"(?!)", "", text, flags=_I)
    text = re.sub(rf"[\s,\-\u2013\u2014]*(?:\b(?:best|thanks|thank you|kind regards|regards|sincerely|cheers|warmly)[,!]?\s*)?"
                  rf"\b{re.escape(me)}(?:[,\s]*(?:from |at )?{re.escape(company) or '(?!)'})?[.!]?\s*$", "", text, flags=_I).rstrip()
    text = text if text.endswith((".", "!", "?")) else text + "."
    return text[:1].upper() + text[1:] + f"\n\n\u2013 {me}" + (f", {company}" if company else "")


# ------------------------------------------------------------------------------------------- 2. review replies
async def review_reply(orch, db, review: str, stars: int = 0) -> dict:
    review = (review or "").strip()[:3000]
    if len(review) < 3:
        raise ValueError("Paste the review first.")
    stars = max(0, min(5, int(stars or 0)))
    mood = ("They were unhappy: thank them, say sorry without arguing or blaming, and invite them to contact you "
            "directly to make it right." if stars and stars <= 2 else
            "Thank them warmly and mention one specific thing they said." if stars >= 4 or not stars else
            "Thank them, and show you heard what could be better.")
    company, me = _company(db), _me(db)
    prompt = (f"Write a public reply from {company or 'the business'} to this online review"
              + (f" ({stars} out of 5 stars)" if stars else "") + f". {mood} Keep it under 70 words, natural, "
              "no hashtags, don't repeat private details, don't offer discounts unless asked to. You don't know the "
              "reviewer's name, so don't greet them by name, and don't sign it."
              + f"\n\nReview:\n{review}\n\nReply only:")
    text = await _write(orch, prompt, 180)
    if me:  # the sign-off is added here, so the AI can't mix up the owner and the reviewer
        text = re.sub(rf"^\s*(?:hi|hello|dear)?\s*{re.escape(me)}\s*[,!]\s*", "", text, flags=_I)
        text = re.sub(rf"[\s,\-\u2013\u2014]*{re.escape(me)}\.?\s*$", "", text, flags=_I).rstrip()
        text = text if text.endswith((".", "!", "?")) else text + "."
        text = (text[:1].upper() + text[1:]) + f"\n\n\u2013 {me}" + (f", {company}" if company else "")
    return {"text": text}


# ------------------------------------------------------------------------------------------- 3. quotes
def _money(v) -> float:
    try:
        return round(float(str(v).replace("$", "").replace(",", "").strip() or 0), 2)
    except ValueError:
        return 0.0


def _fmt(v: float) -> str:
    return f"${v:,.2f}"


def quote(db, customer: str, items: list[dict], notes: str = "", tax: float = 0.0, valid_days: int = 30,
          sample: bool = False) -> dict:
    """A clean quote from rows of (what, how many, price each). Saved as a page you can print or save as PDF."""
    rows = []
    for it in items or []:
        what = str(it.get("what") or "").strip()[:200]
        qty = _money(it.get("qty") or 1) or 1
        price = _money(it.get("price"))
        if what:
            rows.append({"what": what, "qty": qty, "price": price, "total": round(qty * price, 2)})
    if not rows:
        raise ValueError("Add at least one line: what it is and its price.")
    sub = round(sum(r["total"] for r in rows), 2)
    tax = max(0.0, min(30.0, _money(tax)))
    tax_amt = round(sub * tax / 100, 2)
    total = round(sub + tax_amt, 2)
    today = dt.date.today()
    company, me = _company(db) or "Your company", _me(db)
    if sample:
        number = "SAMPLE"
    else:
        n = int(db.get_setting("aitools_quote_n", 0) or 0) + 1
        db.set_setting("aitools_quote_n", n)
        number = f"Q-{today:%Y}-{n:03d}"
    lines = [f"Quote {number} from {company}", f"For: {customer or 'Customer'}", f"Date: {today:%B %-d, %Y}", ""]
    for r in rows:
        q = int(r["qty"]) if r["qty"] == int(r["qty"]) else r["qty"]
        lines.append(f"- {r['what']}: {q} x {_fmt(r['price'])} = {_fmt(r['total'])}")
    lines += ["", f"Subtotal: {_fmt(sub)}"] + ([f"Tax ({tax:g}%): {_fmt(tax_amt)}"] if tax else []) + [f"Total: {_fmt(total)}"]
    if notes.strip():
        lines += ["", notes.strip()[:1000]]
    lines += ["", f"This quote is good for {valid_days} days." + (f" Thank you! {me}" if me else " Thank you!")]
    text = "\n".join(lines)
    e = html.escape
    body = "".join(f"<tr><td>{e(r['what'])}</td><td class=n>{e(str(int(r['qty']) if r['qty'] == int(r['qty']) else r['qty']))}</td>"
                   f"<td class=n>{_fmt(r['price'])}</td><td class=n>{_fmt(r['total'])}</td></tr>" for r in rows)
    page = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>Quote {number}</title><style>
body{{font:15px -apple-system,Helvetica,Arial,sans-serif;color:#1d1d1f;max-width:720px;margin:48px auto;padding:0 24px}}
h1{{font-size:26px;margin:0}} .muted{{color:#6e6e73}} table{{width:100%;border-collapse:collapse;margin:28px 0}}
th,td{{text-align:left;padding:10px 8px;border-bottom:1px solid #e5e5ea}} th{{font-size:12px;text-transform:uppercase;color:#6e6e73}}
.n{{text-align:right;white-space:nowrap}} .tot td{{border:0;padding:4px 8px}} .big td{{font-size:18px;font-weight:600}}
.top{{display:flex;justify-content:space-between;align-items:flex-start}} @media print{{body{{margin:0}}}}
</style></head><body><div class=top><div><h1>{e(company)}</h1><div class=muted>Quote {number}</div></div>
<div class="muted n">{today:%B %-d, %Y}<br>Good for {valid_days} days</div></div>
<p><b>For:</b> {e(customer or 'Customer')}</p>
<table><tr><th>What</th><th class=n>Qty</th><th class=n>Price</th><th class=n>Amount</th></tr>{body}</table>
<table class=tot><tr><td></td><td class=n>Subtotal</td><td class=n>{_fmt(sub)}</td></tr>
{f'<tr><td></td><td class=n>Tax ({tax:g}%)</td><td class=n>{_fmt(tax_amt)}</td></tr>' if tax else ''}
<tr class=big><td></td><td class=n>Total</td><td class=n>{_fmt(total)}</td></tr></table>
{f'<p>{e(notes.strip())}</p>' if notes.strip() else ''}<p class=muted>Thank you{(', ' + e(me)) if me else ''}.</p></body></html>"""
    path = FOLDER / "Quotes" / f"Quote {number} {re.sub(r'[^A-Za-z0-9 ]', '', customer or '')[:30]}".strip()
    path = path.with_suffix(".html")
    if sample:
        return {"number": number, "text": text, "total": total, "path": "", "html": page}
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(page, encoding="utf-8")
    except OSError:
        path = None
    return {"number": number, "text": text, "total": total, "path": str(path) if path else ""}


# ------------------------------------------------------------------------------------------- 4. receipts
MONEY = re.compile(r"(?<![\d.])\$?\s?(\d{1,3}(?:,\d{3})*|\d+)[.,](\d{2})(?!\d)")
DATE_RES = [re.compile(r"\b(\d{1,2})[/-](\d{1,2})[/-](\d{2,4})\b"), re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b"),
            re.compile(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+(\d{1,2}),?\s+(\d{4})\b", _I)]
CATS = [("Fuel", r"\b(gas|fuel|shell|chevron|exxon|mobil|bp|valero|speedway|marathon|circle k|pump)\b"),
        ("Meals", r"\b(restaurant|cafe|coffee|starbucks|grill|pizza|burger|diner|kitchen|bar|taco|subway|mcdonald)\b"),
        ("Supplies", r"\b(home depot|lowe'?s|hardware|menards|ace|supply|lumber|harbor freight)\b"),
        ("Office", r"\b(staples|office ?depot|office ?max|printing|ink|paper|fedex|ups store|usps)\b"),
        ("Software", r"\b(subscription|software|app store|google|microsoft|adobe|apple\.com)\b"),
        ("Travel", r"\b(hotel|inn|airline|airport|uber|lyft|parking|toll|rental)\b")]


def _amount(m) -> float:
    return float(m.group(1).replace(",", "") + "." + m.group(2))


def parse_receipt(text: str) -> dict:
    """Store, date, total, tax and a category guess from a receipt's text."""
    lines = [ln.strip() for ln in (text or "").splitlines() if ln.strip()]
    store = ""
    for ln in lines[:6]:
        if re.search(r"[A-Za-z]{3}", ln) and not re.search(r"receipt|welcome|thank|tel|phone|www\.|http|\d{3}[-.]\d{4}", ln, _I):
            store = re.sub(r"\s{2,}", " ", ln)[:60]
            break
    date = ""
    for rx in DATE_RES:
        m = rx.search(text or "")
        if not m:
            continue
        try:
            if rx is DATE_RES[0]:
                mo, d, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
                y = y + 2000 if y < 100 else y
                date = dt.date(y, mo, d).isoformat()
            elif rx is DATE_RES[1]:
                date = dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3))).isoformat()
            else:
                date = dt.datetime.strptime(f"{m.group(1)[:3]} {m.group(2)} {m.group(3)}", "%b %d %Y").date().isoformat()
            break
        except ValueError:
            continue
    total = tax = 0.0
    for ln in lines:
        low = ln.lower()
        amts = [_amount(m) for m in MONEY.finditer(ln)]
        if not amts:
            continue
        if re.search(r"\b(grand total|total due|amount due|balance due|total)\b", low) and "sub" not in low:
            total = amts[-1]
        elif re.search(r"\btax\b", low) and not tax:
            tax = amts[-1]
    if not total:
        every = [_amount(m) for m in MONEY.finditer(text or "")]
        total = max(every) if every else 0.0
    cat = next((c for c, rx in CATS if re.search(rx, (text or "").lower())), "Other")
    return {"store": store, "date": date or dt.date.today().isoformat(), "total": round(total, 2), "tax": round(tax, 2),
            "category": cat}


def read_receipt(image: Path) -> dict:
    try:
        from companion import ocr  # noqa: PLC0415 - inside the Mac app
    except ImportError as exc:
        raise ValueError("Reading pictures needs the Roxxe Mac app.") from exc
    from PIL import Image  # noqa: PLC0415

    image = orig = Path(image)
    if image.suffix.lower() in (".heic", ".heif", ".pdf") and sys.platform == "darwin":  # iPhone photos, PDFs: to PNG
        png = image.with_suffix(".png")
        subprocess.run(["sips", "-s", "format", "png", str(image), "--out", str(png)], capture_output=True, timeout=60)
        image = png if png.exists() else image
    try:
        img = Image.open(image)
        img.load()
    except Exception as exc:  # noqa: BLE001
        raise ValueError("Roxxe couldn't open that picture. Try a JPG or PNG.") from exc
    if img.mode not in ("RGB", "L"):
        img = img.convert("RGB")
    try:
        lines = ocr.recognize(img, fast=False)
    finally:
        if image != orig:
            image.unlink(missing_ok=True)
    text = ocr.lines_to_text(lines)
    if len(text.strip()) < 5:
        raise ValueError("Roxxe couldn't read any words in that picture. Try a clearer, straighter photo.")
    out = parse_receipt(text)
    out["text"] = text[:3000]
    return out


RECEIPT_COLS = ["Date", "Store", "Category", "Total", "Tax", "Added"]


def save_receipt(row: dict) -> str:
    path = FOLDER / "Receipts.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    new = not path.exists()
    with path.open("a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new:
            w.writerow(RECEIPT_COLS)
        w.writerow([str(row.get("date") or "")[:10], str(row.get("store") or "")[:60], str(row.get("category") or "Other")[:30],
                    f"{_money(row.get('total')):.2f}", f"{_money(row.get('tax')):.2f}", dt.date.today().isoformat()])
    return str(path)


def receipts_summary() -> dict:
    path = FOLDER / "Receipts.csv"
    if not path.exists():
        return {"count": 0, "total": 0.0, "path": str(path), "month": 0.0}
    with path.open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    month = dt.date.today().strftime("%Y-%m")
    return {"count": len(rows), "total": round(sum(_money(r.get("Total")) for r in rows), 2), "path": str(path),
            "month": round(sum(_money(r.get("Total")) for r in rows if str(r.get("Date", "")).startswith(month)), 2)}


# ------------------------------------------------------------------------------------------- 5. file finder
STOP = set("a an the my me i find where is are was that this from of for to in on with file files doc document "
           "documents last week month year ago thing stuff please can you show open get".split())


def search_words(q: str) -> list[str]:
    """A few Spotlight searches for what they asked for: the whole thing, then its key words."""
    q = (q or "").strip()
    words = [w for w in re.findall(r"[A-Za-z0-9][\w'.-]*", q) if w.lower() not in STOP and len(w) > 1]
    out = [q] if q else []
    if words:
        out.append(" ".join(words))
        out += [w for w in sorted(words, key=len, reverse=True)[:2]]
    seen, uniq = set(), []
    for x in out:
        if x.lower() not in seen:
            seen.add(x.lower())
            uniq.append(x)
    return uniq[:4]


def kinds_for(q: str) -> str:
    low = (q or "").lower()
    for k, rx in (("pdf", r"\bpdfs?\b|invoice|receipt|statement|contract"), ("image", r"\b(photo|picture|image|screenshot)s?\b"),
                  ("spreadsheet", r"\b(spreadsheet|excel|sheet|csv|numbers)\b"), ("presentation", r"\b(slides?|presentation|keynote|deck)\b")):
        if re.search(rx, low):
            return k
    return ""


def reveal(path: str) -> None:
    p = Path(path).expanduser()
    if not p.exists():
        raise ValueError("That file isn't there anymore.")
    winfix.reveal(p)


def open_path(path: str) -> None:
    p = Path(path).expanduser()
    if not p.exists():
        raise ValueError("That file isn't there anymore.")
    winfix.open_path(p)


# ------------------------------------------------------------------------------------------- 6. voice notes -> tasks
_VERBS = (r"(?:call|email|text|send|buy|order|book|pay|fix|finish|check|ask|tell|pick|drop|print|post|write|update|clean|"
          r"schedule|set|make|get|follow|reply|review|cancel|renew|plan|prepare|bring|meet|visit|sign|file|invoice|quote)\b")
_FILL = r"(?:um+|uh+|er+|so|okay|ok|and|but|oh|then|also|like|well|yeah|please)"
_SPLIT = re.compile(rf"(?:,\s*|\s+and\s+)(?:{_FILL}[,\s]+)*(?={_VERBS})|" r"(?:[.;!?\n]+|,\s*(?:and\s+)?(?:then|also)\s+|\s+and then\s+|\balso\b,?\s+)", _I)
_TASKY = re.compile(r"^(?:i (?:need|have|gotta|got) to|need to|i should|we need to|we should|don't forget to|"
                    r"remember to|make sure (?:to|i|we)|have to|got to|gotta|i want to|i'll|we'll|let's|todo|to do)\s+", _I)
_WHEN = re.compile(r"\b(today|tonight|tomorrow|this (?:morning|afternoon|evening|week)|next week|on (?:monday|tuesday|"
                   r"wednesday|thursday|friday|saturday|sunday)|(?:monday|tuesday|wednesday|thursday|friday|saturday|"
                   r"sunday)|by (?:\w+ ?){1,2})\b", _I)


def tasks_from(text: str) -> list[dict]:
    """Turn a rambling voice note into short tasks ("I need to call Sam tomorrow and also order more flyers")."""
    out = []
    for part in _SPLIT.split(text or ""):
        p = re.sub(rf"^\s*(?:{_FILL}\b[,\s]*)+", "", part.strip(), flags=_I)
        had = bool(_TASKY.match(p))
        p = _TASKY.sub("", p).strip(" ,.")
        if len(p.split()) < 2:
            continue
        if not had and not re.match(_VERBS, p, _I):
            continue
        when = _WHEN.search(p)
        title = p[0].upper() + p[1:]
        out.append({"title": title[:120], "when": when.group(0).lower() if when else ""})
    seen, uniq = set(), []
    for t in out:
        if t["title"].lower() not in seen:
            seen.add(t["title"].lower())
            uniq.append(t)
    return uniq[:15]


async def tasks_ai(orch, text: str) -> list[dict]:
    """Rules first (instant); the small AI only if the rules found nothing."""
    got = tasks_from(text)
    if got or orch is None:
        return got
    prompt = ("List the to-do items in this voice note, one per line starting with \"- \", short (under 10 words), "
              "starting with a verb. If there are none, write NONE.\n\n" + text[:3000])
    try:
        out = await asyncio.wait_for(orch._small_model(prompt, n=200, role="small"), timeout=20)
    except Exception:  # noqa: BLE001
        return []
    items = [re.sub(r"^[-*\u2022\d.)\s]+", "", ln).strip() for ln in out.splitlines() if ln.strip().startswith(("-", "*", "\u2022"))]
    return [{"title": t[:120], "when": (_WHEN.search(t).group(0).lower() if _WHEN.search(t) else "")} for t in items if t][:15]


def _due(when: str) -> dt.datetime | None:
    w = (when or "").lower()
    today = dt.date.today()
    nine = dt.time(9, 0)
    if not w:
        return None
    if w in ("today", "this morning", "this afternoon", "this evening", "tonight"):
        return dt.datetime.combine(today, dt.time(17, 0) if w != "this morning" else dt.time(10, 0))
    if w == "tomorrow":
        return dt.datetime.combine(today + dt.timedelta(days=1), nine)
    if w in ("next week",):
        return dt.datetime.combine(today + dt.timedelta(days=7 - today.weekday()), nine)
    days = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
    for i, d in enumerate(days):
        if d in w:
            ahead = (i - today.weekday()) % 7 or 7
            return dt.datetime.combine(today + dt.timedelta(days=ahead), nine)
    return None


async def add_reminders(tasks: list[dict]) -> int:
    from .connectors import osa  # noqa: PLC0415
    n = 0
    for t in tasks[:20]:
        title = str(t.get("title") or "").strip()[:200]
        if not title:
            continue
        due = _due(str(t.get("when") or ""))
        if sys.platform != "darwin":
            await asyncio.to_thread(pcreminders.add, title, due.isoformat() if due else None)
            n += 1
            continue
        if due:
            script = '''on run argv
    set d to (current date)
    set year of d to (item 2 of argv as integer)
    set month of d to (item 3 of argv as integer)
    set day of d to (item 4 of argv as integer)
    set time of d to (item 5 of argv as integer)
    tell application "Reminders" to make new reminder with properties {name:(item 1 of argv), due date:d, remind me date:d}
end run'''
            await osa(script, title, str(due.year), str(due.month), str(due.day), str(due.hour * 3600 + due.minute * 60))
        else:
            await osa('on run argv\ntell application "Reminders" to make new reminder with properties {name:(item 1 of argv)}\nend run', title)
        n += 1
    return n


# ------------------------------------------------------------------------------------------- 7. meeting times
def _parse_start(s: str) -> dt.datetime | None:
    try:
        return dt.datetime.fromisoformat(str(s).replace("Z", "")[:19])
    except ValueError:
        return None


def free_slots(events: list[dict], minutes: int = 30, days: int = 5, start_hour: int = 9, end_hour: int = 17,
               now: dt.datetime | None = None, n: int = 3) -> list[dt.datetime]:
    """Open times on weekdays between start_hour and end_hour that don't clash with events (busy = 1 hour if the
    event's length isn't known), spread over different days."""
    now = now or dt.datetime.now()
    busy = []
    for e in events:
        st = _parse_start(e.get("start", ""))
        if not st:
            continue
        if e.get("all_day"):
            continue
        en = _parse_start(e.get("end", "")) or st + dt.timedelta(minutes=60)
        busy.append((st - dt.timedelta(minutes=15), en + dt.timedelta(minutes=15)))
    picks: list[dt.datetime] = []
    day = now.date()
    for _ in range(days + 10):
        if len(picks) >= n:
            break
        if day.weekday() < 5:
            t = dt.datetime.combine(day, dt.time(start_hour, 0))
            if day == now.date():
                t = max(t, (now + dt.timedelta(hours=2)).replace(minute=0, second=0, microsecond=0))
            while t + dt.timedelta(minutes=minutes) <= dt.datetime.combine(day, dt.time(end_hour, 0)):
                end = t + dt.timedelta(minutes=minutes)
                if not any(b0 < end and t < b1 for b0, b1 in busy) and not (12 <= t.hour < 13):
                    picks.append(t)
                    break  # one time per day, so they get a choice of days
                t += dt.timedelta(minutes=30)
        day += dt.timedelta(days=1)
    return picks[:n]


def _when(t: dt.datetime) -> str:
    return t.strftime("%A, %B %-d at %-I:%M %p").replace(":00 ", " ")


def meeting_message(who: str, topic: str, minutes: int, slots: list[dt.datetime], me: str = "") -> str:
    hi = f"Hi {who.split()[0]}," if who.strip() else "Hi,"
    what = f"a {minutes}-minute call" + (f" about {topic.strip().rstrip('.')}" if topic.strip() else "")
    opts = "\n".join(f"- {_when(s)}" for s in slots)
    return (f"{hi}\n\nCould we find time for {what}? Here are a few times that work for me:\n\n{opts}\n\n"
            f"Let me know which one suits you best, or suggest another time.\n\nThanks{(', ' + me) if me else ''}")


async def meeting_times(db, who: str = "", topic: str = "", minutes: int = 30, days: int = 5) -> dict:
    from . import connectors  # noqa: PLC0415
    minutes = max(15, min(240, int(minutes or 30)))
    days = max(1, min(14, int(days or 5)))
    today = dt.date.today()
    events, source = [], ""
    if connectors.is_on(db, "gcal"):
        try:
            events = await connectors.gcal_events(today, days + 3)
            source = "Google Calendar"
        except Exception as exc:  # noqa: BLE001
            log.info("gcal failed: %s", exc)
    if not source and connectors.is_on(db, "outlook_cal"):
        from . import bizconnect  # noqa: PLC0415
        try:
            events = await bizconnect.outlook_events(today, days + 3)
            source = "Outlook Calendar"
        except Exception as exc:  # noqa: BLE001
            log.info("outlook calendar failed: %s", exc)
    if not source:
        try:
            events = await connectors.calendar_local(today, days + 3)
            source = "your Mac's Calendar"
        except Exception as exc:  # noqa: BLE001
            log.info("calendar_local failed: %s", exc)
            raise ValueError("Roxxe couldn't read your calendar. If macOS asked whether Roxxe can use Calendar, choose "
                             "OK, or turn it on in System Settings > Privacy & Security > Automation > Roxxe.") from exc
    slots = free_slots(events, minutes, days)
    return {"slots": [s.isoformat() for s in slots], "labels": [_when(s) for s in slots], "source": source,
            "busy": len(events), "text": meeting_message(who, topic, minutes, slots, _me(db)) if slots else ""}


# ------------------------------------------------------------------------------------------- 8. inbox helper
JUNK = re.compile(r"unsubscribe|newsletter|no-?reply|noreply|% off|\bsale\b|deal|promo|webinar|digest|"
                  r"limited time|special offer|you'?ve been selected|verify your account|weekly update", _I)
FYI = re.compile(r"receipt|order (?:confirmed|shipped)|invoice paid|payment received|notification|has shipped|"
                 r"your (?:order|booking|statement)|confirmation|calendar|accepted:|reminder:", _I)
ASK = re.compile(r"\?|\bcan you\b|\bcould you\b|\bplease\b|\bwould you\b|\blet me know\b|\bquote\b|\bavailable\b|"
                 r"\basap\b|\burgent\b|\bneed\b|\bwhen can\b|\bhow much\b", _I)


def sort_email(m: dict) -> str:
    """'needs' (someone is waiting on you), 'fyi' (good to know) or 'junk' (ads and newsletters)."""
    frm, subj, snip = m.get("from", ""), m.get("subject", ""), m.get("snippet", "")
    whole = f"{frm} {subj} {snip}"
    if JUNK.search(whole):
        return "junk"
    if FYI.search(f"{subj} {snip}") and not re.search(r"\bcan you\b|\bcould you\b", snip, _I):
        return "fyi"
    if ASK.search(f"{subj} {snip}"):
        return "needs"
    return "fyi"


async def mail_local(n: int = 15) -> list[dict]:
    from .connectors import osa  # noqa: PLC0415
    out = await osa('''on run argv
    set out to ""
    set k to 0
    tell application "Mail"
        set msgs to messages of inbox
        repeat with m in msgs
            set k to k + 1
            if k > (item 1 of argv as integer) then exit repeat
            set c to ""
            try
                set c to content of m
                if length of c > 400 then set c to text 1 thru 400 of c
            end try
            set out to out & (id of m) & "\t" & (sender of m) & "\t" & (subject of m) & "\t" & ((date received of m) as «class isot» as string) & "\t" & c & (ASCII character 30)
        end repeat
    end tell
    return out
end run''', str(n), timeout=60)
    mails = []
    for rec in out.split("\x1e"):
        p = rec.split("\t")
        if len(p) >= 4 and p[0].strip():
            mails.append({"id": p[0].strip(), "from": p[1], "subject": p[2], "date": p[3],
                          "snippet": re.sub(r"\s+", " ", "\t".join(p[4:]))[:300]})
    return mails


async def inbox(db, n: int = 15) -> dict:
    from . import connectors  # noqa: PLC0415
    mails, source = [], ""
    if connectors.is_on(db, "gmail"):
        try:
            mails = await connectors.gmail_list("in:inbox newer_than:7d", n)
            source = "gmail"
        except Exception as exc:  # noqa: BLE001
            log.info("gmail inbox failed: %s", exc)
    if not source and connectors.is_on(db, "outlook"):
        from . import bizconnect  # noqa: PLC0415
        try:
            mails = await bizconnect.outlook_list(n)
            source = "outlook"
        except Exception as exc:  # noqa: BLE001
            log.info("outlook inbox failed: %s", exc)
    if not source:
        try:
            mails = await mail_local(n)
        except Exception as exc:  # noqa: BLE001
            raise ValueError("Roxxe couldn't read the Mail app. If macOS asked whether Roxxe can use Mail, choose OK "
                             "(or turn it on in System Settings > Privacy & Security > Automation > Roxxe), or connect "
                             "Gmail in Settings > Plugins.") from exc
        source = "mail"
    for m in mails:
        m["kind"] = sort_email(m)
        m["name"] = connectors.sender_name(m.get("from", ""))
    order = {"needs": 0, "fyi": 1, "junk": 2}
    mails.sort(key=lambda m: order[m["kind"]])
    return {"source": source, "mails": mails,
            "counts": {k: sum(1 for m in mails if m["kind"] == k) for k in order}}


async def email_reply(orch, db, mail: dict) -> dict:
    msg = f"From: {mail.get('from', '')}\nSubject: {mail.get('subject', '')}\n\n{mail.get('snippet', '')}"
    r = await customer_reply(orch, db, msg, "professional")
    r["subject"] = "Re: " + re.sub(r"^\s*re:\s*", "", str(mail.get("subject") or ""), flags=_I)
    return r


async def save_gmail_draft(db, mail: dict, body: str) -> str:
    from . import connectors  # noqa: PLC0415
    to = str(mail.get("from") or "")
    subj = "Re: " + re.sub(r"^\s*re:\s*", "", str(mail.get("subject") or ""), flags=_I)
    if mail.get("source") == "outlook" or (not connectors.is_on(db, "gmail") and connectors.is_on(db, "outlook")):
        from . import bizconnect  # noqa: PLC0415
        return await bizconnect.outlook_draft(to, subj, body)
    return await connectors.gmail_draft(to, subj, body)
