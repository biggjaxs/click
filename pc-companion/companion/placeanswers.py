"""Homework answers go where they belong, one question at a time, not in a note.

Each answer is put next to ITS question, in the worksheet itself:

  1. Answer boxes (a web worksheet, Google Forms, a fillable PDF or form in an app): the empty box nearest below the
     question gets that question's answer.
  2. A document you can type in (TextEdit, Pages, Word, Notes): a new line right under the question
     ("Answer: ..."), never over the question, never at the bottom.
  3. A PDF worksheet (Preview, Acrobat, a PDF in the browser): a text box sized to the empty space under each
     question (or over its ____ blank), saved as a copy "<name> (answers).pdf" that opens in Preview. The original
     file is never changed. A fillable PDF's own boxes are filled in instead.

Never types into password boxes, address bars, search boxes or chat/email apps (Return there sends).
"""
from __future__ import annotations

import difflib
import logging
import os
import re
import time

log = logging.getLogger("click.placeanswers")
_OWN = os.getpid()

_SKIP_FIELD = re.compile(r"address|search|url|smart\s*search|location|password|e-?mail\s*address|username|"
                         r"find\s+in\s+page|filter", re.I)


# ---- matching questions to places (plain functions, tested on their own) ----------------------------------------
def norm(s: str) -> str:
    s = re.sub(r"_{2,}", " ", s or "")
    s = re.sub(r"^\s*(?:q(?:uestion)?\s*)?\d{1,2}\s*[.):]\s*|^\s*\(?[a-h]\s*[.)]\s+", "", s, flags=re.I)
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def similarity(anchor: str, text: str) -> float:
    """How well a piece of the page's text matches the start of a question (0..1)."""
    a, t = norm(anchor)[:70], norm(text)[:120]
    if not a or not t:
        return 0.0
    if t.startswith(a[:40]) or a.startswith(t[:40]) and len(t) >= 12:
        return 1.0
    if a[:30] in t:
        return 0.95
    return difflib.SequenceMatcher(None, a[: len(t) + 10], t[: len(a) + 10]).ratio()


def best_text(anchor: str, texts: list[dict], min_score: float = 0.62) -> dict | None:
    """The page text (with a position) that is this question."""
    scored = [(similarity(anchor, t["text"]), -t["y"], t) for t in texts if t.get("text")]
    scored = [s for s in scored if s[0] >= min_score]
    if not scored:
        return None
    return max(scored, key=lambda s: s[0])[2]


def nearest_box(q: dict, boxes: list[dict], used: set, next_q_y: float | None) -> dict | None:
    """The answer box for a question: the first empty box at or below the question (before the next question),
    preferring one lined up with it."""
    best, best_d = None, 1e9
    for i, b in enumerate(boxes):
        if i in used:
            continue
        top = b["y"]
        if top < q["y"] - 8:  # above the question: not its box
            continue
        if next_q_y is not None and top > next_q_y + 4:  # past the next question
            continue
        d = (top - q["y"]) + abs(b["x"] - q["x"]) * 0.15
        if d < best_d and top - (q["y"] + q["h"]) < 600:
            best, best_d = i, d
    return None if best is None else {"index": best, **boxes[best]}


def insert_points(doc: str, items: list[dict]) -> list[tuple[int, str]]:
    """For a document you can type in: (position, text) for each answer, right after the end of its question
    (the question's last line, or its existing empty 'Answer:' line). Positions are from the original text; insert
    from the last to the first so earlier positions stay right."""
    out, low_doc = [], doc
    flat = re.sub(r"\s+", " ", low_doc.lower())
    # a map from the flattened text back to the real positions
    back, j = [], 0
    for i, ch in enumerate(low_doc):
        if ch.isspace():
            if j and flat[j - 1:j] == " " and back and low_doc[back[-1]].isspace():
                continue
        back.append(i)
        j += 1
    taken: set[int] = set()
    for it in items:
        anchor = re.sub(r"\s+", " ", (it.get("anchor") or "")).strip().lower()
        anchor = re.sub(r"_{2,}", "____", anchor)
        if len(anchor) < 4:
            continue
        pos = -1
        for size in (60, 40, 24, 14):
            key = anchor[:size].strip()
            if len(key) < 6:
                continue
            k = flat.find(key)
            while k != -1 and k in taken:
                k = flat.find(key, k + 1)
            if k != -1:
                pos = back[min(k, len(back) - 1)]
                taken.add(k)
                break
        if pos == -1:
            continue
        # the end of the question: its line (and the lines that continue it), up to a blank line or the next item
        end = low_doc.find("\n", pos)
        end = len(low_doc) if end == -1 else end
        while end < len(low_doc) - 1:
            nxt_end = low_doc.find("\n", end + 1)
            nxt = low_doc[end + 1: len(low_doc) if nxt_end == -1 else nxt_end]
            if not nxt.strip() or re.match(r"^\s*(?:q(?:uestion)?\s*)?\d{1,2}\s*[.):]|^\s*\(?[a-h]\s*[.)]\s", nxt, re.I):
                break
            if re.match(r"^\s*(?:answer|a)\s*:\s*$", nxt, re.I):  # their own empty "Answer:" line: fill that
                end = end + 1 + len(nxt)
                out.append((end, " " + fit_answer(it["answer"], it.get("anchor", ""))))
                break
            end = len(low_doc) if nxt_end == -1 else nxt_end
        else:
            pass
        if out and out[-1][0] == end:
            continue
        out.append((end, "\n" + (it.get("prefix") or "Answer: ") + fit_answer(it["answer"], it.get("anchor", ""))))
    return sorted(out, key=lambda x: x[0])


# ---- the Mac side ------------------------------------------------------------------------------------------------
def _ax():
    from ApplicationServices import (AXUIElementCopyAttributeValue, AXUIElementCreateApplication,
                                     AXUIElementSetAttributeValue, AXValueGetValue, kAXValueCGPointType,
                                     kAXValueCGSizeType)

    def attr(e, a):
        err, v = AXUIElementCopyAttributeValue(e, a, None)
        return v if err == 0 else None

    def rect(e):
        p, s = attr(e, "AXPosition"), attr(e, "AXSize")
        if p is None or s is None:
            return None
        _, pt = AXValueGetValue(p, kAXValueCGPointType, None)
        _, sz = AXValueGetValue(s, kAXValueCGSizeType, None)
        return float(pt.x), float(pt.y), float(sz.width), float(sz.height)

    return attr, rect, AXUIElementCreateApplication, AXUIElementSetAttributeValue


def _window(pid: int):
    attr, rect, create, _ = _ax()
    app = create(pid)
    return attr(app, "AXFocusedWindow") or attr(app, "AXMainWindow"), attr, rect


def page_parts(pid: int) -> tuple[list[dict], list[dict]]:
    """The window's words (with where they are) and its empty answer boxes."""
    win, attr, rect = _window(pid)
    texts, boxes = [], []
    if win is None:
        return texts, boxes
    stack, seen = [(win, 0)], 0
    while stack and seen < 9000:
        e, d = stack.pop()
        seen += 1
        role = str(attr(e, "AXRole") or "")
        if role == "AXStaticText":
            v = str(attr(e, "AXValue") or "").strip()
            r = rect(e)
            if v and r and r[2] > 2:
                texts.append({"text": v, "x": r[0], "y": r[1], "w": r[2], "h": r[3]})
        elif role in ("AXTextField", "AXTextArea", "AXComboBox"):
            label = " ".join(str(x) for x in (attr(e, "AXDescription"), attr(e, "AXTitle"), attr(e, "AXIdentifier"),
                                              attr(e, "AXPlaceholderValue"), attr(e, "AXHelp")) if x)
            sub = str(attr(e, "AXSubrole") or "")
            r = rect(e)
            if sub != "AXSecureTextField" and not _SKIP_FIELD.search(label) and r and r[2] > 30 and r[3] > 10 \
                    and attr(e, "AXEnabled") is not False:
                val = str(attr(e, "AXValue") or "")
                boxes.append({"el": e, "x": r[0], "y": r[1], "w": r[2], "h": r[3], "empty": not val.strip(),
                              "label": label, "big": role == "AXTextArea"})
        if d < 50:
            stack.extend((c, d + 1) for c in reversed(list(attr(e, "AXChildren") or [])))
    texts.sort(key=lambda t: (round(t["y"] / 4), t["x"]))
    boxes.sort(key=lambda b: (round(b["y"] / 4), b["x"]))
    return texts, boxes


def _activate(pid: int) -> None:
    from AppKit import NSApplicationActivateIgnoringOtherApps, NSRunningApplication

    a = NSRunningApplication.runningApplicationWithProcessIdentifier_(pid)
    if a is not None:
        a.activateWithOptions_(NSApplicationActivateIgnoringOtherApps)
        time.sleep(0.4)


def _fill_box(box: dict, text: str) -> bool:
    """Type one answer into one box: set its value (fast), and if the page didn't take it, click it and paste."""
    attr, rect, _, set_attr = _ax()
    el = box["el"]
    set_attr(el, "AXFocused", True)
    time.sleep(0.1)
    if set_attr(el, "AXValue", text) == 0:
        time.sleep(0.15)
        if norm(str(attr(el, "AXValue") or ""))[:30] == norm(text)[:30]:
            return True
    from . import macinput

    try:  # web pages sometimes ignore a set value: click into the box and paste like a person would
        x, y = box["x"] + min(20, box["w"] / 2), box["y"] + min(12, box["h"] / 2)
        macinput.click(x, y)
        time.sleep(0.15)
        macinput.press("cmd+a")
        macinput.paste_text(text)
        time.sleep(0.2)
        return norm(str(attr(el, "AXValue") or ""))[:20] == norm(text)[:20]
    except Exception as exc:  # noqa: BLE001
        log.info("paste into box failed: %s", exc)
        return False


_SENT = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(])")


def sentences(text: str) -> list[str]:
    return [x.strip() for x in _SENT.split((text or "").strip()) if x.strip()]


def fit_answer(answer: str, question: str = "", w: float = 0, h: float = 0, one_line: bool = False) -> str:
    """The answer, sized for where it goes: what the question asks for ("in one sentence", "in one word", "in 20
    words"), and what fits the box (a one-line box gets just the final answer, not the working; a bigger box gets as
    many whole sentences as fit). w/h = the box in points (0 = no limit, e.g. under a question in a document)."""
    a = re.sub(r"\s+", " ", (answer or "").strip())
    q = (question or "").lower()
    if not a:
        return a
    words = re.search(r"\bin\s+(?:about\s+|under\s+|no\s+more\s+than\s+)?(\d+)\s+words?\b", q)
    if re.search(r"\b(?:in\s+)?(?:one|a\s+single|1)\s+word\b", q):
        core = re.split(r"[\s(;,.]", re.sub(r"^(?:the\s+answer\s+is|it'?s|it\s+is)\s+", "", a, flags=re.I))[0]
        return core or a
    if re.search(r"\b(?:in\s+)?(?:one|a\s+single|1)\s+sentence\b", q):
        a = sentences(a)[0] if sentences(a) else a
    elif re.search(r"\b(?:two|2)\s+sentences\b", q):
        a = " ".join(sentences(a)[:2]) or a
    if words:
        n = int(words.group(1))
        clause = re.split(r",\s|;\s|\s(?:serving|which|who|because|and\s+then)\s", a, 1)[0].strip(" .")
        if len(a.split()) > n * 1.2 and len(clause.split()) <= n * 1.3:
            a = clause + "."
        elif len(a.split()) > n * 1.2:
            a = " ".join(a.split()[:n]).rstrip(",;:") + ("." if not a.split()[:n][-1].endswith(".") else "")
    if one_line:
        # the final answer, not the working: "x = 7  (Get the x terms...)" -> "x = 7"
        a = re.split(r"\s{2,}\(|\s+\((?:get|divide|multiply|add|subtract|because|since|step|first)\b", a, 1,
                     flags=re.I)[0].strip()
        bare = re.sub(r"\s*\((?:[^()]|\([^()]*\))*\)\s*$", "", a).strip()  # "... (factor: (x-3)(x+2) = 0)"
        a = bare or a
        first = sentences(a)
        a = first[0] if first else a
        if w:
            cap = int(w / 7.2)
            if len(a) > cap * 1.5:  # still far too long for the box: its first clause
                a = re.split(r"[;:]\s|,\s(?=which|because|so|and)", a, 1)[0].strip()
        return a
    if w and h:
        cap = max(40, int(w / 7.2) * max(1, int(h / 18)))
        keep = []
        for snt in sentences(a) or [a]:
            if keep and len(" ".join(keep + [snt])) > cap:
                break
            keep.append(snt)
        a = " ".join(keep)
    return a


def place_in_boxes(pid: int, items: list[dict]) -> dict:
    texts, boxes = page_parts(pid)
    empty = [b for b in boxes if b["empty"]]
    if not empty or not texts:
        return {"placed": 0, "why": "no answer boxes"}
    # one big box with all the questions in it is a document, not a form (handled by place_in_text)
    if len(empty) == 1 and empty[0]["big"] and empty[0]["h"] > 300:
        return {"placed": 0, "why": "one document box"}
    _activate(pid)
    anchors = [(it, best_text(it["anchor"], texts)) for it in items]
    ys = sorted({a[1]["y"] for a in anchors if a[1]})
    used, placed, missed = set(), 0, []
    for it, q in anchors:
        if q is None:
            missed.append(it["key"])
            continue
        later = [y for y in ys if y > q["y"] + 2]
        box = nearest_box(q, empty, used, later[0] if later else None)
        if box is None:
            missed.append(it["key"])
            continue
        used.add(box["index"])
        fitted = fit_answer(it["answer"], it.get("anchor", ""), box["w"], box["h"], one_line=not box["big"])
        if _fill_box(box, fitted):
            placed += 1
        else:
            missed.append(it["key"])
    return {"placed": placed, "missed": missed, "how": "boxes"}


def place_in_text(pid: int, items: list[dict]) -> dict:
    """A document: each answer on a new line right under its question."""
    from . import docs

    area, attr = docs._text_area(pid)
    if area is None:
        return {"placed": 0, "why": "no document"}
    text = str(attr(area, "AXValue") or "")
    if len(text.split()) < 4:
        return {"placed": 0, "why": "empty document"}
    spots = insert_points(text, items)
    if not spots:
        return {"placed": 0, "why": "questions not found in the document"}
    _activate(pid)
    _copy, _create, set_attr, make_value, range_type = docs._ax()
    placed = 0
    for pos, add in reversed(spots):  # last first: earlier positions don't move
        set_attr(area, "AXFocused", True)
        if set_attr(area, "AXSelectedTextRange", make_value(range_type, (pos, 0))) != 0:
            continue
        before = len(str(attr(area, "AXValue") or ""))
        ok = set_attr(area, "AXSelectedText", add) == 0
        time.sleep(0.12)
        if not ok or len(str(attr(area, "AXValue") or "")) <= before:
            from . import macinput  # the app didn't take it directly: paste at the cursor

            set_attr(area, "AXSelectedTextRange", make_value(range_type, (pos, 0)))
            time.sleep(0.1)
            macinput.paste_text(add)
            time.sleep(0.2)
        if len(str(attr(area, "AXValue") or "")) > before:
            placed += 1
    return {"placed": placed, "missed": [], "how": "text"}


# ---- PDFs: a text box under each question, in a copy of the file ------------------------------------------------
def pdf_path(pid: int) -> str:
    win, attr, _ = _window(pid)
    doc = str(attr(win, "AXDocument") or "") if win is not None else ""
    if not doc.lower().endswith(".pdf"):
        return ""
    from urllib.parse import unquote, urlparse

    return unquote(urlparse(doc).path) if doc.startswith("file:") else doc


def pdf_lines(reader) -> list[list[dict]]:
    """Each page's lines of text with where they are (PDF points, y up from the bottom)."""
    pages = []
    for page in reader.pages:
        runs: list[dict] = []

        def visit(text, cm, tm, font, size, runs=runs):
            if not text or not text.strip():
                return
            x = tm[4] * cm[0] + tm[5] * cm[2] + cm[4]
            y = tm[4] * cm[1] + tm[5] * cm[3] + cm[5]
            fs = abs((size or 10) * (tm[3] or 1) * (cm[3] or 1)) or 10
            runs.append({"text": text.replace("\n", " "), "x": float(x), "y": float(y), "size": float(fs)})

        try:
            page.extract_text(visitor_text=visit)
        except Exception as exc:  # noqa: BLE001
            log.info("couldn't read page positions: %s", exc)
        # runs on (about) the same baseline join into one line
        lines: list[dict] = []
        for r in sorted(runs, key=lambda r: (-round(r["y"]), r["x"])):
            if lines and abs(lines[-1]["y"] - r["y"]) < max(2.0, r["size"] * 0.35):
                ln = lines[-1]
                ln["text"] = (ln["text"] + ("" if ln["text"].endswith(" ") else " ") + r["text"]).strip()
                ln["x"] = min(ln["x"], r["x"])
                ln["x2"] = max(ln["x2"], r["x"] + len(r["text"]) * r["size"] * 0.5)
            else:
                lines.append({**r, "x2": r["x"] + len(r["text"]) * r["size"] * 0.5})
        pages.append(lines)
    return pages


def pdf_spots(pages: list[list[dict]], items: list[dict], page_w: list[float]) -> list[dict]:
    """Where each answer's text box goes: under its question's last line, as wide as the page allows and as tall as
    the empty space before the next line (at least two lines). Over a ____ blank when the question has one."""
    flat = [(pi, li, ln) for pi, lines in enumerate(pages) for li, ln in enumerate(lines)]
    out, used = [], set()
    for it in items:
        best, score = None, 0.0
        for pi, li, ln in flat:
            if (pi, li) in used:
                continue
            s = similarity(it["anchor"], ln["text"])
            if s > score:
                best, score = (pi, li, ln), s
        if not best or score < 0.6:
            continue
        pi, li, ln = best
        used.add((pi, li))
        lines = pages[pi]
        # the question may run onto more lines: follow them while they're close and not the next question
        last = li
        while last + 1 < len(lines):
            nxt = lines[last + 1]
            gap = lines[last]["y"] - nxt["y"]
            if gap > lines[last]["size"] * 2.1 or re.match(r"^\s*(?:\d{1,2}|[a-h])\s*[.)]", nxt["text"]):
                break
            last += 1
        bottom = lines[last]["y"]
        below = lines[last + 1]["y"] if last + 1 < len(lines) else 36.0
        size = max(8.0, min(12.0, ln["size"]))
        left = ln["x"]
        width = max(120.0, page_w[pi] - left - 36)
        room = bottom - below - size * 0.6  # the empty space under the question
        if room >= size * 1.4:  # answer space under it (lines or blank space)
            height = room - 2
            top = bottom - size * 0.5
        else:  # no room under it: put it in the right margin of the question's line
            top = bottom + size
            height = size * 2.4
        out.append({"key": it["key"], "page": pi, "x": left, "top": top, "w": width, "h": max(size * 1.4, height),
                    "size": size, "answer": fit_answer(it["answer"], it.get("anchor", ""))})
    return out


def _fit(text: str, w: float, h: float, size: float) -> float:
    """The biggest font size (down to 6) that fits the text in the box."""
    s = size
    while s > 6:
        per_line = max(8, int(w / (s * 0.5)))
        lines = sum(max(1, -(-len(p) // per_line)) for p in text.split("\n"))
        if lines * s * 1.25 <= h + 1:
            return s
        s -= 0.5
    return 6.0


def wrap(text: str, w: float, size: float) -> list[str]:
    """Lines that fit a box w points wide (Helvetica is about half an em per letter)."""
    per = max(8, int(w / (size * 0.5)))
    out = []
    for para in (text or "").split("\n"):
        line = ""
        for word in para.split():
            if line and len(line) + 1 + len(word) > per:
                out.append(line)
                line = word
            else:
                line = f"{line} {word}".strip()
        out.append(line)
    return out


def _pdf_str(s: str) -> str:
    s = s.replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"') \
        .replace("\u2013", "-").replace("\u2014", "-").replace("\u2026", "...")
    s = s.encode("latin-1", "replace").decode("latin-1")
    return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def text_box(writer, text: str, x: float, top: float, w: float, h: float, size: float):
    """A PDF text box (a FreeText note you can still click and edit in Preview) with its look drawn in, so every PDF
    viewer shows it: blue answer text, no border, sized to the space."""
    from pypdf.generic import (ArrayObject, DecodedStreamObject, DictionaryObject, FloatObject, NameObject,
                               NumberObject, TextStringObject)

    lines = wrap(text, w - 4, size)
    lead = size * 1.2
    body = [f"/Tx BMC q BT /Helv {size:g} Tf 0.10 0.31 0.84 rg {lead:g} TL 2 {h - size:g} Td"]
    for i, ln in enumerate(lines):
        body.append(("" if i == 0 else "T* ") + f"({_pdf_str(ln)}) Tj")
    body.append("ET Q EMC")
    font = DictionaryObject({NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"),
                             NameObject("/BaseFont"): NameObject("/Helvetica"),
                             NameObject("/Encoding"): NameObject("/WinAnsiEncoding")})
    ap = DecodedStreamObject()
    ap.set_data("\n".join(body).encode("latin-1"))
    ap.update({NameObject("/Type"): NameObject("/XObject"), NameObject("/Subtype"): NameObject("/Form"),
               NameObject("/BBox"): ArrayObject([FloatObject(0), FloatObject(0), FloatObject(w), FloatObject(h)]),
               NameObject("/Resources"): DictionaryObject({NameObject("/Font"): DictionaryObject(
                   {NameObject("/Helv"): writer._add_object(font)})})})
    return DictionaryObject({
        NameObject("/Type"): NameObject("/Annot"), NameObject("/Subtype"): NameObject("/FreeText"),
        NameObject("/Rect"): ArrayObject([FloatObject(x), FloatObject(top - h), FloatObject(x + w), FloatObject(top)]),
        NameObject("/Contents"): TextStringObject(text), NameObject("/F"): NumberObject(4),
        NameObject("/DA"): TextStringObject(f"/Helv {size:g} Tf 0.10 0.31 0.84 rg"),
        NameObject("/Border"): ArrayObject([NumberObject(0), NumberObject(0), NumberObject(0)]),
        NameObject("/T"): TextStringObject("Roxxe"),
        NameObject("/AP"): DictionaryObject({NameObject("/N"): writer._add_object(ap)})})


def place_in_pdf(path: str, items: list[dict], out_path: str | None = None) -> dict:
    """A copy of the PDF with the answers in it: its own form boxes filled in (a fillable PDF), else a text box under
    each question. Returns {"placed", "path"}; the original is never changed."""
    from pypdf import PdfReader, PdfWriter

    reader = PdfReader(path)
    writer = PdfWriter(clone_from=reader)
    placed, missed = 0, []
    base, _ = os.path.splitext(path)
    out_path = out_path or f"{base} (answers).pdf"
    fields = reader.get_fields() or {}
    text_fields = {k: v for k, v in fields.items() if v.get("/FT") == "/Tx"}
    if text_fields:  # a fillable worksheet: match each answer to the box named/placed for its question
        names = list(text_fields)
        for it in items:
            key = re.sub(r"\D", "", it["key"].split()[0]) if it["key"] else ""
            pick = next((n for n in names if re.search(rf"(?:^|\D){re.escape(key)}(?:\D|$)", n) and
                         (not it.get("part") or it["part"].lower() in n.lower())), None) if key else None
            if pick:
                for page in writer.pages:
                    try:
                        writer.update_page_form_field_values(page, {pick: fit_answer(it["answer"], it.get("anchor", ""))},
                                                             auto_regenerate=False)
                    except Exception:  # noqa: BLE001
                        pass
                names.remove(pick)
                placed += 1
            else:
                missed.append(it["key"])
        writer.set_need_appearances_writer(True)
    if not text_fields or missed:
        todo = items if not text_fields else [it for it in items if it["key"] in missed]
        pages = pdf_lines(reader)
        widths = [float(p.mediabox.width) for p in reader.pages]
        missed = [it["key"] for it in todo]
        for s in pdf_spots(pages, todo, widths):
            size = _fit(s["answer"], s["w"], s["h"], s["size"])
            writer.add_annotation(page_number=s["page"], annotation=text_box(writer, s["answer"], s["x"], s["top"],
                                                                             s["w"], s["h"], size))
            placed += 1
            if s["key"] in missed:
                missed.remove(s["key"])
    with open(out_path, "wb") as f:
        writer.write(f)
    return {"placed": placed, "missed": missed, "path": out_path, "how": "pdf"}


def place(pid: int, items: list[dict], app: str = "") -> dict:
    """Put every answer where it goes in the worksheet in front. items: [{"key", "anchor", "answer"}]."""
    pdf = pdf_path(pid) if pid else ""
    if pdf:
        res = place_in_pdf(pdf, items)
        if res["placed"]:
            import subprocess

            subprocess.run(["open", "-a", "Preview", res["path"]], capture_output=True, timeout=15)
        return res
    res = place_in_boxes(pid, items)
    if res.get("placed"):
        if res.get("missed"):  # a few boxes weren't found: the rest go under their questions if it's a document
            rest = [it for it in items if it["key"] in res["missed"]]
            more = place_in_text(pid, rest)
            res["placed"] += more.get("placed", 0)
        return res
    res2 = place_in_text(pid, items)
    if res2.get("placed"):
        return res2
    return {"placed": 0, "why": res.get("why") or res2.get("why") or "nowhere to type"}
