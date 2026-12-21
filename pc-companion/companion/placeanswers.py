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
import sys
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
    """(position, text) inserts only; see write_spots for the full list (which can also write ON a blank line)."""
    return [(p, t) for p, t, n in write_spots(doc, items) if n == 0]


def blank_words(question: str, answer: str) -> list[str]:
    """'…at Lexington and ____.' + '…at Lexington and Concord. They were…' -> ['Concord']: the words that go in each
    blank, read off the filled-in sentence. [] when the answer isn't the question with its blanks filled."""
    q = re.sub(r"^\s*\d{1,2}\s*[.)]\s*", "", question or "").strip()
    q = re.sub(r"^\s*\(?(?:[a-h]|i{1,3}|iv|vi{0,3})\s*[.)]+\s*", "", q).strip()  # a part's own label ("a.", "i.)")
    parts = re.split(r"_{3,}", q)
    if len(parts) < 2:
        return []
    pat = r"\s*".join(re.escape(p_.strip()) if p_.strip() else "" for p_ in parts[:1])
    for p_ in parts[1:]:
        tail = p_.strip()
        pat += r"\s*(.{1,60}?)\s*" + (re.escape(tail) if tail else "")
    if not parts[-1].strip():
        pat = pat[:-len(r"\s*")] + r"(?=[.;,!?]|\s|$)" if pat.endswith(r"\s*") else pat
    m = re.search(pat, answer or "", re.I | re.S)
    if not m:
        return []
    words = [g.strip(" .,;") for g in m.groups()]
    return words if all(w and len(w.split()) <= 6 for w in words) else []


def write_spots(doc: str, items: list[dict]) -> list[tuple[int, str, int]]:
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
        line_end = low_doc.find("\n", pos)
        line_end = len(low_doc) if line_end == -1 else line_end
        fill = blank_words(it.get("anchor", ""), it.get("answer", ""))
        blanks = list(re.finditer(r"_{3,}", low_doc[pos:line_end]))
        if fill and len(blanks) == len(fill):  # a fill-in: the word goes IN the blank, like a student writes it
            for b_, w in zip(blanks, fill):
                out.append((pos + b_.start(), w, b_.end() - b_.start()))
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
                out.append((end, " " + fit_answer(it["answer"], it.get("anchor", "")), 0))
                break
            if re.fullmatch(r"[ \t]*(?:(?:answer|a)\s*:)?[ \t_.]*_{3,}[ \t_.]*", nxt, re.I):
                # the blank line under the question ("________"): write the answer ON it, like a student would
                lead = re.match(r"[ \t]*(?:(?:answer|a)\s*:\s*)?", nxt, re.I).group(0)
                out.append((end + 1 + len(lead), fit_answer(it["answer"], it.get("anchor", "")), len(nxt) - len(lead)))
                end = -1
                break
            end = len(low_doc) if nxt_end == -1 else nxt_end
        if end == -1 or (out and out[-1][0] == end):
            continue
        out.append((end, "\n" + (it.get("prefix") or "Answer: ") + fit_answer(it["answer"], it.get("anchor", "")), 0))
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


def in_front(pid: int) -> bool:
    """Is this app still the one in front? Checked right before every key press: if the person switched windows, the keys
    would land in the wrong one."""
    from AppKit import NSWorkspace

    front = NSWorkspace.sharedWorkspace().frontmostApplication()
    return bool(front) and int(front.processIdentifier()) == int(pid)


def _pid_of(el) -> int:
    from ApplicationServices import AXUIElementGetPid

    err, pid = AXUIElementGetPid(el, None)
    return int(pid) if err == 0 else 0


def _fill_box(box: dict, text: str) -> bool:
    """Type one answer into one box: set its value (fast), and if the page didn't take it, click it and paste."""
    from ApplicationServices import AXUIElementPerformAction

    attr, rect, _, set_attr = _ax()
    el = box["el"]
    AXUIElementPerformAction(el, "AXScrollToVisible")
    set_attr(el, "AXFocused", True)
    time.sleep(0.12)
    if set_attr(el, "AXValue", text) == 0:
        time.sleep(0.15)
        if norm(str(attr(el, "AXValue") or ""))[:30] == norm(text)[:30]:
            return True
    from . import macinput

    try:  # web pages sometimes ignore a set value: click into the box and paste like a person would
        r = rect(el) or (box["x"], box["y"], box["w"], box["h"])  # where it is now: the page may have scrolled
        x, y = r[0] + min(20, r[2] / 2), r[1] + min(12, r[3] / 2)
        pid = _pid_of(el)
        if not pid or not in_front(pid):
            return False
        macinput.click(x, y)
        time.sleep(0.15)
        if not in_front(pid) or not attr(el, "AXFocused"):
            return False  # another window is on top of the box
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
    spots = write_spots(text, items)
    if not spots:
        return {"placed": 0, "why": "questions not found in the document"}
    _activate(pid)
    _copy, _create, set_attr, make_value, range_type = docs._ax()
    placed = 0
    for pos, add, n in reversed(spots):  # last first: earlier positions don't move
        set_attr(area, "AXFocused", True)
        if set_attr(area, "AXSelectedTextRange", make_value(range_type, (pos, n))) != 0:
            continue
        old = str(attr(area, "AXValue") or "")
        ok = set_attr(area, "AXSelectedText", add) == 0
        time.sleep(0.12)
        if not ok or str(attr(area, "AXValue") or "") == old:
            from . import macinput  # the app didn't take it directly: paste over the selection

            set_attr(area, "AXSelectedTextRange", make_value(range_type, (pos, n)))
            time.sleep(0.1)
            macinput.paste_text(add)
            time.sleep(0.2)
        if add.strip() and add.strip()[:20] in str(attr(area, "AXValue") or ""):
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


def _drawn_lines(pil, scale: float, h_pt: float) -> list[dict]:
    """Long, thin, dark horizontal lines in a page picture (the lines a student writes on), as '____' text lines
    in PDF points (y = just above the line, like a text baseline)."""
    import numpy as np

    g = np.asarray(pil.convert("L")) < 175
    H, W = g.shape
    k = max(2, int(W * 0.01))  # a scan is often a little tilted: a line drifts up to ~1% of the width
    tall = g.copy()
    for d in range(1, k + 1):  # join a tilted line's pieces from the rows around it
        tall[d:] |= g[:-d]
        tall[:-d] |= g[d:]
    g = tall
    out, run_rows = [], []
    for y in range(H):
        row = g[y]
        if row.sum() < W * 0.35:
            continue
        d = np.diff(np.concatenate(([0], row.astype(np.int8), [0])))
        starts, ends = np.where(d == 1)[0], np.where(d == -1)[0]
        # a ruled line: one long run (a little gap from blur/noise is fine)
        best = max(((e - s_, s_, e) for s_, e in zip(starts, ends)), default=(0, 0, 0))
        if best[0] >= W * 0.35:
            run_rows.append((y, best[1], best[2]))
    groups: list[list[tuple]] = []
    for r in run_rows:
        if groups and r[0] - groups[-1][-1][0] <= 2:  # rows next to each other: one line
            groups[-1].append(r)
        else:
            groups.append([r])
    for grp in groups:
        if len(grp) > 2 * k + 12:  # a thick bar or a filled box, not a writing line
            continue
        yc = sum(r[0] for r in grp) / len(grp)
        x0, x1 = min(r[1] for r in grp), max(r[2] for r in grp)
        out.append({"text": "_" * 40, "x": x0 / scale, "x2": x1 / scale, "y": h_pt - yc / scale + 3, "size": 10.0})
    return out


def ocr_pdf_lines(path: str, page_index: int, scale: float = 2.5) -> list[dict]:
    """A scanned worksheet (a picture inside a PDF, no real text): draw the page and read it with text recognition.
    Lines come back like pdf_lines: PDF points, y up from the bottom."""
    import io

    import Quartz
    from Foundation import NSURL
    from PIL import Image

    from . import ocr

    doc = Quartz.CGPDFDocumentCreateWithURL(NSURL.fileURLWithPath_(path))
    page = Quartz.CGPDFDocumentGetPage(doc, page_index + 1) if doc else None
    if page is None:
        return []
    box = Quartz.CGPDFPageGetBoxRect(page, Quartz.kCGPDFMediaBox)
    w_pt, h_pt = box.size.width, box.size.height
    W, H = int(w_pt * scale), int(h_pt * scale)
    ctx = Quartz.CGBitmapContextCreate(None, W, H, 8, W * 4, Quartz.CGColorSpaceCreateDeviceRGB(),
                                       Quartz.kCGImageAlphaPremultipliedLast)
    Quartz.CGContextSetRGBFillColor(ctx, 1, 1, 1, 1)
    Quartz.CGContextFillRect(ctx, Quartz.CGRectMake(0, 0, W, H))
    Quartz.CGContextScaleCTM(ctx, scale, scale)
    Quartz.CGContextTranslateCTM(ctx, -box.origin.x, -box.origin.y)
    Quartz.CGContextDrawPDFPage(ctx, page)
    img = Quartz.CGBitmapContextCreateImage(ctx)
    data = Quartz.CFDataCreateMutable(None, 0)
    dest = Quartz.CGImageDestinationCreateWithData(data, "public.png", 1, None)
    Quartz.CGImageDestinationAddImage(dest, img, None)
    Quartz.CGImageDestinationFinalize(dest)
    pil = Image.open(io.BytesIO(bytes(data))).convert("RGB")
    lines = []
    for r in sorted(ocr.recognize(pil, fast=False), key=lambda r: (r["y"], r["x"])):
        size = max(7.0, r["h"] / scale * 0.82)
        lines.append({"text": r["text"], "x": r["x"] / scale, "x2": (r["x"] + r["w"]) / scale,
                      "y": h_pt - (r["y"] + r["h"] * 0.85) / scale, "size": size})
    lines += _drawn_lines(pil, scale, h_pt)  # the writing lines (just pixels in a scan, no text)
    # pieces on the same line join (Vision sometimes splits a question from its blank)
    merged: list[dict] = []
    for ln in sorted(lines, key=lambda l: (-round(l["y"]), l["x"])):
        if merged and abs(merged[-1]["y"] - ln["y"]) < ln["size"] * 0.5:
            m = merged[-1]
            m["text"], m["x2"], m["x"] = (m["text"] + " " + ln["text"]).strip(), max(m["x2"], ln["x2"]), min(m["x"], ln["x"])
        else:
            merged.append(dict(ln))
    return merged


_WRITING_LINE = re.compile(r"[\s_.\-]*_{4,}[\s_.\-]*")


def row_layout(answer: str, rows: list[dict], size: float = 11.5) -> tuple[float, list[tuple[dict, str]]] | None:
    """Fit the answer on the worksheet's own writing lines: the biggest size (down to 7.5) where it fits on them.
    Returns (size, [(row, text)]) or None when it won't fit even small."""
    s = min(12.0, size)
    while s >= 6.5:
        out: list[tuple[dict, str]] = []
        rest = (answer or "").replace("\n", " ").split()
        for r in rows:
            got = wrap(" ".join(rest), r["w"] - 6, s)
            if not got or not got[0]:
                break
            out.append((r, got[0]))
            rest = rest[len(got[0].split()):]
            if not rest:
                return s, out
        s -= 0.5
    return None


def _render_page(page, scale: float = 2.0):
    """A PDFKit page drawn into a picture (numpy RGB, top row first)."""
    import numpy as np
    import Quartz
    from AppKit import NSGraphicsContext

    box = page.boundsForBox_(0)
    W, H = int(box.size.width * scale), int(box.size.height * scale)
    ctx = Quartz.CGBitmapContextCreate(None, W, H, 8, W * 4, Quartz.CGColorSpaceCreateDeviceRGB(),
                                       Quartz.kCGImageAlphaPremultipliedLast)
    Quartz.CGContextSetRGBFillColor(ctx, 1, 1, 1, 1)
    Quartz.CGContextFillRect(ctx, Quartz.CGRectMake(0, 0, W, H))
    g = NSGraphicsContext.graphicsContextWithCGContext_flipped_(ctx, False)
    NSGraphicsContext.saveGraphicsState()
    NSGraphicsContext.setCurrentContext_(g)
    Quartz.CGContextScaleCTM(ctx, scale, scale)
    page.drawWithBox_toContext_(0, ctx)
    NSGraphicsContext.restoreGraphicsState()
    img = Quartz.CGBitmapContextCreateImage(ctx)
    data = Quartz.CGDataProviderCopyData(Quartz.CGImageGetDataProvider(img))
    row = Quartz.CGImageGetBytesPerRow(img)
    arr = np.frombuffer(bytes(data), np.uint8).reshape(H, row // 4, 4)[:, :W, :3]
    return arr, box


def highlight_boxes(arr, box, scale: float = 2.0) -> list[dict]:
    """Coloured-in rectangles (a teacher's yellow answer boxes): runs of strongly coloured, light pixels that keep
    the same left and right edge for several rows. In PDF points, y up from the bottom."""
    import numpy as np

    a = arr.astype(np.int16)
    mask = ((a.max(axis=2) - a.min(axis=2)) > 70) & (a.max(axis=2) > 170)
    step = int(scale)  # one row per point
    found: list[dict] = []
    open_: list[dict] = []
    for yi in range(0, mask.shape[0], step):
        row = mask[yi]
        edges = np.flatnonzero(np.diff(np.concatenate(([0], row.view(np.int8), [0]))))
        runs = [(s_, e_) for s_, e_ in zip(edges[::2], edges[1::2]) if e_ - s_ >= 24 * scale]  # (not a map's dot)
        nxt = []
        for s_, e_ in runs:
            m = next((o for o in open_ if abs(o["x0"] - s_) <= 3 * scale and abs(o["x1"] - e_) <= 3 * scale), None)
            if m:
                open_.remove(m)
                m["y1"] = yi
                nxt.append(m)
            else:
                nxt.append({"x0": s_, "x1": e_, "y0": yi, "y1": yi})
        found += [o for o in open_ if (o["y1"] - o["y0"]) >= 7 * scale]
        open_ = nxt
    found += [o for o in open_ if (o["y1"] - o["y0"]) >= 7 * scale]
    h_pt = box.size.height
    out = []
    for o in found:
        w, h = (o["x1"] - o["x0"]) / scale, (o["y1"] - o["y0"] + step) / scale
        if w > 460 or h > 160:
            continue  # a picture, not an answer box
        out.append({"x": o["x0"] / scale + box.origin.x, "y": h_pt - (o["y1"] + step) / scale + box.origin.y,
                    "w": w, "h": h})
    return out


def pdf_marks(path: str) -> list[dict]:
    """Each page's answer spots, exactly where the PDF draws them: every ____ blank, and every coloured-in box."""
    import Quartz
    from Foundation import NSURL

    doc = Quartz.PDFDocument.alloc().initWithURL_(NSURL.fileURLWithPath_(path))
    out = []
    for i in range(doc.pageCount() if doc else 0):
        page = doc.pageAtIndex_(i)
        text = page.string() or ""
        blanks = []
        def u16(i: int, text=text) -> int:  # macOS counts maths letters like 𝑅 as two characters
            return len(text[:i].encode("utf-16-le")) // 2

        for m in re.finditer(r"_{3,}", text):
            sel = page.selectionForRange_((u16(m.start()), u16(m.end()) - u16(m.start())))
            if sel is None:
                continue
            r = sel.boundsForPage_(page)
            if r.size.width > 4:
                blanks.append({"x": r.origin.x, "y": r.origin.y, "w": r.size.width, "h": r.size.height,
                               "n": m.end() - m.start()})
        try:
            arr, box = _render_page(page)
            boxes = highlight_boxes(arr, box)
        except Exception as exc:  # noqa: BLE001
            log.info("couldn't look for coloured answer boxes: %s", exc)
            boxes = []
        out.append({"blanks": blanks, "boxes": boxes})
    return out


def _on_line(mark: dict, ln: dict) -> bool:
    """A blank or a box on this line of text (its baseline is ln['y'])."""
    size = ln.get("size", 11)
    return mark["y"] <= ln["y"] + size * 0.9 and mark["y"] + mark["h"] >= ln["y"] - size * 0.2


def _texty(box: dict, lines: list[dict]) -> bool:
    """A coloured box with words in it is a highlighted heading, not an empty answer box."""
    return any(box["y"] - 2 <= ln["y"] <= box["y"] + box["h"] and ln["x"] < box["x"] + box["w"] - 4 and
               ln.get("x2", ln["x"]) > box["x"] + 4 and re.sub(r"[_\s.%-]", "", ln["text"]) and
               not ln["text"].strip().startswith(("_",)) and len(re.sub(r"[_\s]", "", ln["text"])) > 3 and
               ln["x"] >= box["x"] - 2 for ln in lines)


def _short(answer: str) -> bool:
    return 0 < len((answer or "").split()) <= 5 and len(answer) <= 40


def pdf_spots(pages: list[list[dict]], items: list[dict], page_w: list[float],
              marks: list[dict] | None = None) -> list[dict]:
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
        mk = (marks or [])[pi] if marks and pi < len(marks) else {"blanks": [], "boxes": []}
        # the question may run onto more lines: follow them while they're close and not the next question
        last = li
        while last + 1 < len(lines):
            nxt = lines[last + 1]
            gap = lines[last]["y"] - nxt["y"]
            if gap > lines[last]["size"] * 2.1 or re.match(r"^\s*(?:\d{1,2}|[a-h])\s*[.)]", nxt["text"]) or \
                    _WRITING_LINE.fullmatch(nxt["text"] or ""):
                break
            last += 1
        bottom = lines[last]["y"]
        q_lines = lines[li:last + 1]
        # 1. blanks on the question's own lines: the answer words go IN the blanks ("…since 1975? __8__")
        def mine(m_):
            return id(m_) not in used and any(_on_line(m_, x) for x in q_lines)

        # a coloured box on the line is the surest answer spot (a fraction bar can look like a ____ to the PDF)
        boxed = [bx for bx in mk["boxes"] if mine(bx) and not _texty(bx, lines) and bx["h"] <= 26]
        blanks = boxed or [b_ for b_ in mk["blanks"] if mine(b_) and b_["w"] < 300]
        blanks = sorted(blanks, key=lambda b_: (-round(b_["y"] / 4), b_["x"]))
        words = blank_words(it.get("anchor", ""), it["answer"]) if blanks else []
        if blanks and not words and _short(it["answer"]) and len(blanks) == 1:
            words = [it["answer"]]
        if blanks and words:
            size = max(8.0, min(12.0, ln["size"]))
            spots = []
            for b_, w_ in zip(blanks, words):
                used.add(id(b_))
                cell = next((bx for bx in mk["boxes"] if id(bx) not in used and bx["x"] <= b_["x"] + b_["w"] / 2 <=
                             bx["x"] + bx["w"] and bx["y"] - 3 <= b_["y"] + b_["h"] / 2 <= bx["y"] + bx["h"] + 3), None)
                if cell:
                    used.add(id(cell))
                y = b_["y"] + (b_["h"] - size) / 2 - 1 if b_ in boxed else b_["y"] + 1.5
                spots.append({"x": b_["x"], "y": y, "w": max(b_["w"], 30.0), "text": w_})
            out.append({"key": it["key"], "page": pi, "inline": spots, "size": size, "answer": it["answer"]})
            continue
        # 2. a short answer and an empty coloured box on the same row, to the right (a table's answer cell)
        if _short(it["answer"]):
            cell = min((bx for bx in mk["boxes"] if id(bx) not in used and bx["x"] >= ln["x"] - 2 and
                        any(_on_line(bx, x) or (bx["y"] <= x["y"] <= bx["y"] + bx["h"]) for x in q_lines) and
                        not _texty(bx, lines)), key=lambda bx: bx["x"], default=None)
            if cell:
                used.add(id(cell))
                size = max(8.0, min(12.0, ln["size"]))
                out.append({"key": it["key"], "page": pi, "cell": cell, "size": size, "answer": it["answer"]})
                continue
        # the writing lines under it ("__________"): the answer is written ON them, like a student would
        rows, j = [], last + 1
        while j < len(lines) and _WRITING_LINE.fullmatch(lines[j]["text"] or ""):
            r = lines[j]
            rx2 = r.get("x2") or min(page_w[pi] - 36, r["x"] + len(r["text"].strip()) * r["size"] * 0.5)
            rows.append({"y": r["y"], "x": r["x"], "w": max(120.0, rx2 - r["x"])})
            used.add((pi, j))
            j += 1
        # the next line's letters stand up above its baseline: stop before them
        below = lines[j]["y"] + lines[j]["size"] * 0.8 if j < len(lines) else 36.0
        size = max(8.0, min(12.0, ln["size"]))
        left = ln["x"]
        width = max(120.0, page_w[pi] - left - 36)
        if rows:
            out.append({"key": it["key"], "page": pi, "x": left, "top": bottom - size * 0.5, "w": width,
                        "h": max(size * 1.4, bottom - below - size * 0.6), "size": size, "rows": rows,
                        "answer": fit_answer(it["answer"], it.get("anchor", ""))})
            continue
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
        for i, lines in enumerate(pages):  # a scanned page (no real text): read it like a picture
            if len(lines) < 3 and sys.platform == "darwin":
                try:
                    pages[i] = ocr_pdf_lines(path, i) or lines
                except Exception as exc:  # noqa: BLE001
                    log.info("couldn't read the scanned page: %s", exc)
        widths = [float(p.mediabox.width) for p in reader.pages]
        missed = [it["key"] for it in todo]
        try:
            marks = pdf_marks(path) if sys.platform == "darwin" else None
        except Exception as exc:  # noqa: BLE001
            log.info("couldn't find the blanks and boxes: %s", exc)
            marks = None
        for s in pdf_spots(pages, todo, widths, marks):
            if s.get("inline") or s.get("cell"):  # in the blank / in the coloured answer box itself
                if s.get("inline"):
                    for sp in s["inline"]:
                        size = min(s["size"], 11.0)
                        w = max(sp["w"], len(sp["text"]) * size * 0.55 + 6)
                        writer.add_annotation(page_number=s["page"], annotation=text_box(
                            writer, sp["text"], sp["x"] + 1, sp["y"] + size * 1.25, w, size * 1.3, size))
                else:
                    c = s["cell"]
                    size = min(s["size"], 11.0, _fit(s["answer"], c["w"] - 4, c["h"], s["size"]))
                    top = c["y"] + c["h"] / 2 + size * 0.65
                    writer.add_annotation(page_number=s["page"], annotation=text_box(
                        writer, s["answer"], c["x"] + 3, top, c["w"] - 4, size * 1.3, size))
                placed += 1
                if s["key"] in missed:
                    missed.remove(s["key"])
                continue
            fit = row_layout(s["answer"], s["rows"], s["size"]) if s.get("rows") else None
            if s.get("rows") and not fit:  # a long answer: smaller writing, between the lines too (never past them)
                dense, prev = [], s["rows"][0]["y"]  # never above the first line (that's the question)
                for r in s["rows"]:
                    gap = prev - r["y"]
                    if gap > 14:
                        dense.append({**r, "y": r["y"] + gap / 2 - 1})
                    dense.append(r)
                    prev = r["y"]
                step = min((a["y"] - b["y"]) for a, b in zip(dense, dense[1:])) if len(dense) > 1 else 12
                floor = s["top"] - s["h"]  # where the next question starts
                while dense[-1]["y"] - step > floor + 2:  # still too long: more rows below the lines, same spacing
                    dense.append({**dense[-1], "y": dense[-1]["y"] - step})
                fit = row_layout(s["answer"], dense, min(s["size"], max(7.5, step * 0.78)))
            if fit:  # each line of the answer sitting on one of the worksheet's writing lines
                size, laid = fit
                for r, txt in laid:
                    writer.add_annotation(page_number=s["page"], annotation=text_box(
                        writer, txt, r["x"] + 2, r["y"] + 1.5 + size * 1.3, r["w"] - 2, size * 1.3, size))
                placed += 1
                if s["key"] in missed:
                    missed.remove(s["key"])
                continue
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
