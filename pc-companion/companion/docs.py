"""The document you're working in (TextEdit, Pages, Notes, Word...), for homework.

Reading it through Accessibility gets the exact words (reading pixels mixed up "48 x 7" and "1 x 77"). Writing puts
the cursor right after the "Answers:" line, or at the end of the document, never over the questions, and the
document's app is brought to the front first (so the answers can't land in Roxxe's own chat box).
Never reads blocklisted apps (password managers, banking) or Roxxe itself.
"""
from __future__ import annotations

import logging
import os
import re
import time

log = logging.getLogger("click.docs")
_OWN = os.getpid()


def _ax():
    from ApplicationServices import (AXUIElementCopyAttributeValue, AXUIElementCreateApplication,
                                     AXUIElementSetAttributeValue, AXValueCreate, kAXValueCFRangeType)
    return (AXUIElementCopyAttributeValue, AXUIElementCreateApplication, AXUIElementSetAttributeValue, AXValueCreate,
            kAXValueCFRangeType)


def front_window_owner() -> tuple[int, str, str] | None:
    """(pid, app name, window title) of the top normal window that isn't Roxxe's."""
    import Quartz

    opts = Quartz.kCGWindowListOptionOnScreenOnly | Quartz.kCGWindowListExcludeDesktopElements
    wins = list(Quartz.CGWindowListCopyWindowInfo(opts, Quartz.kCGNullWindowID) or [])
    try:  # the app you're actually using comes first (another app's window can float above it)
        from AppKit import NSWorkspace

        front = NSWorkspace.sharedWorkspace().frontmostApplication()
        fpid = int(front.processIdentifier()) if front else -1
        wins = [w for w in wins if int(w.get("kCGWindowOwnerPID", 0)) == fpid] + \
               [w for w in wins if int(w.get("kCGWindowOwnerPID", 0)) != fpid]
    except Exception:  # noqa: BLE001
        pass
    for w in wins:  # front to back
        pid = int(w.get("kCGWindowOwnerPID", 0))
        if pid == _OWN or int(w.get("kCGWindowLayer", 0)) != 0 or float(w.get("kCGWindowAlpha", 1)) < 0.05:
            continue
        b = w.get("kCGWindowBounds", {})
        if b.get("Width", 0) < 200 or b.get("Height", 0) < 120:
            continue
        return pid, str(w.get("kCGWindowOwnerName", "")), str(w.get("kCGWindowName", "") or "")
    return None


def browser_windows() -> list[tuple[int, str, str]]:
    """The web browsers with a window on this screen, front to back: the homework may be behind the window they asked from."""
    import Quartz

    from .adskip import BROWSERS

    opts = Quartz.kCGWindowListOptionOnScreenOnly | Quartz.kCGWindowListExcludeDesktopElements
    out: list[tuple[int, str, str]] = []
    for w in Quartz.CGWindowListCopyWindowInfo(opts, Quartz.kCGNullWindowID) or []:
        pid, name = int(w.get("kCGWindowOwnerPID", 0)), str(w.get("kCGWindowOwnerName", ""))
        if name in BROWSERS and int(w.get("kCGWindowLayer", 0)) == 0 and pid not in [o[0] for o in out] and \
                w.get("kCGWindowBounds", {}).get("Height", 0) > 200:
            out.append((pid, name, str(w.get("kCGWindowName", "") or "")))
    return out


def _text_area(pid: int):
    """The biggest text area in the app's front window (the document body)."""
    copy, create_app, *_ = _ax()

    def attr(e, a):
        err, v = copy(e, a, None)
        return v if err == 0 else None

    app = create_app(pid)
    win = attr(app, "AXFocusedWindow") or attr(app, "AXMainWindow")
    if win is None:
        return None, attr
    best, best_score = None, -1.0
    stack = [(win, 0)]
    seen = 0
    while stack and seen < 6000:
        e, d = stack.pop()
        seen += 1
        role = attr(e, "AXRole")
        if role in ("AXTextArea", "AXTextField") and (attr(e, "AXSubrole") or "") != "AXSecureTextField":
            label = " ".join(str(x) for x in (attr(e, "AXDescription"), attr(e, "AXIdentifier"), attr(e, "AXTitle"),
                                              attr(e, "AXPlaceholderValue")) if x).lower()
            if re.search(r"address|search|url|smart\s*search|location", label):
                pass  # the browser's address bar is never the place for answers
            else:
                size = attr(e, "AXSize")
                area = 0.0
                if size is not None:
                    try:
                        from ApplicationServices import AXValueGetValue, kAXValueCGSizeType

                        _, sz = AXValueGetValue(size, kAXValueCGSizeType, None)
                        area = float(sz.width * sz.height)
                    except Exception:  # noqa: BLE001
                        area = 0.0
                # a document body or answer box: real text areas first, then the bigger one, then the one with text
                score = (2e9 if role == "AXTextArea" else 0) + area + len(str(attr(e, "AXValue") or "")) * 10
                if score > best_score:
                    best, best_score = e, score
        if d < 40:
            stack.extend((c, d + 1) for c in (attr(e, "AXChildren") or []))
    return best, attr


def page_text(pid: int) -> str:
    """All the words on a web page (or any window), read through Accessibility: exact, unlike reading pixels."""
    copy, create_app, *_ = _ax()

    def attr(e, a):
        err, v = copy(e, a, None)
        return v if err == 0 else None

    win = attr(create_app(pid), "AXFocusedWindow") or attr(create_app(pid), "AXMainWindow")
    if win is None:
        return ""
    out, stack, seen = [], [(win, 0)], 0
    while stack and seen < 8000:
        e, d = stack.pop()  # depth-first, in order: words inside links stay in their sentence
        seen += 1
        if attr(e, "AXRole") == "AXStaticText":
            v = str(attr(e, "AXValue") or "").strip()
            if v:
                out.append(v)
        if d < 45:
            stack.extend((c, d + 1) for c in reversed(list(attr(e, "AXChildren") or [])))
    return "\n".join(out)[:20000]


def pdf_file(pid: int) -> str:
    """The path of the PDF open in the front window, or ''."""
    copy, create_app, *_ = _ax()
    try:
        app = create_app(pid)
        err, win = copy(app, "AXFocusedWindow", None)
        if err or win is None:
            err, win = copy(app, "AXMainWindow", None)
        err, doc = copy(win, "AXDocument", None) if win is not None else (1, None)
        doc = str(doc or "") if not err else ""
        if not doc.lower().endswith(".pdf"):
            return ""
        from urllib.parse import unquote, urlparse

        return unquote(urlparse(doc).path) if doc.startswith("file:") else doc
    except Exception:  # noqa: BLE001
        return ""


def pdf_text(pid: int, max_pages: int = 30) -> str:
    """The text of the PDF open in the front window (its file, from Accessibility's AXDocument), all pages."""
    copy, create_app, *_ = _ax()

    def attr(e, a):
        err, v = copy(e, a, None)
        return v if err == 0 else None

    try:
        win = attr(create_app(pid), "AXFocusedWindow") or attr(create_app(pid), "AXMainWindow")
        doc = str(attr(win, "AXDocument") or "") if win is not None else ""
        if not doc.lower().endswith(".pdf"):
            return ""
        from urllib.parse import unquote, urlparse

        path = unquote(urlparse(doc).path) if doc.startswith("file:") else doc
        from pypdf import PdfReader

        reader = PdfReader(path)
        return "\n".join((p.extract_text() or "") for p in reader.pages[:max_pages])[:30000]
    except Exception as exc:  # noqa: BLE001
        log.info("couldn't read the PDF: %s", exc)
        return ""


def _ocr_rows(res: list[dict], img=None) -> list[list[str]]:
    """Text pieces from a picture -> table rows (pieces at the same height), each cell under its column. A cell the
    first read missed (a lone "0" is easy to miss) is read again, close up, so a row never shifts left."""
    import statistics
    from collections import Counter

    if not res:
        return []
    tol = statistics.median(r["h"] for r in res) * 0.6
    rows: list[dict] = []
    for r in sorted(res, key=lambda r: r["y"] + r["h"] / 2):
        mid = r["y"] + r["h"] / 2
        if rows and abs(rows[-1]["mid"] - mid) <= tol:
            rows[-1]["cells"].append(r)
            rows[-1]["mid"] = statistics.mean(c["y"] + c["h"] / 2 for c in rows[-1]["cells"])
        else:
            rows.append({"mid": mid, "cells": [r]})
    split: list[list[dict]] = []
    for row in rows:
        cells = []
        for c in sorted(row["cells"], key=lambda c: c["x"]):
            t = " ".join(c["text"].split())
            m = re.match(r"^(\d{1,3})\s+(\D.*)$", t)  # "12 Mt. Etna": the row number and the name are two cells
            if m:
                cw = c["w"] * len(m.group(1)) / max(1, len(t))
                cells += [{**c, "text": m.group(1), "w": cw}, {**c, "text": m.group(2), "x": c["x"] + cw * 1.5}]
            elif t:
                cells.append({**c, "text": t})
        split.append(cells)
    width = Counter(len(r) for r in split if len(r) >= 2).most_common(1)
    if not width:
        return [[c["text"] for c in r] for r in split]
    width = width[0][0]
    full = [r for r in split if len(r) == width]
    cols = [statistics.median(r[i]["x"] for r in full) for i in range(width)]  # where each column starts
    out, lib_cache = [], {}
    for r, row in zip(split, rows):
        if len(r) >= width or len(r) < 2:
            out.append([c["text"] for c in r])
            continue
        slots: list = [None] * width
        for c in r:  # each cell under the column it starts nearest to
            i = min(range(width), key=lambda k: abs(cols[k] - c["x"]))
            slots[i] = c["text"] if slots[i] is None else slots[i] + " " + c["text"]
        for i, v in enumerate(slots):
            if v is None and img is not None:
                slots[i] = _read_cell(img, cols, i, row, tol, res, lib_cache)
        out.append([v or "" for v in slots])
    return out


def _ink_pieces(gray, x0: int, y0: int, x1: int, y1: int) -> list:
    """The separate marks (characters) in one part of a picture, left to right, each trimmed to its ink."""
    import numpy as np

    box = gray[max(0, y0):max(0, y1), max(0, x0):max(0, x1)] < 140
    if not box.size or not box.any():
        return []
    cols = box.any(axis=0)
    out, start = [], None
    for i, on in enumerate(list(cols) + [False]):
        if on and start is None:
            start = i
        elif not on and start is not None:
            piece = box[:, start:i]
            rows = np.flatnonzero(piece.any(axis=1))
            out.append(piece[rows[0]:rows[-1] + 1])
            start = None
    return out


def _shape(piece):
    import numpy as np
    from PIL import Image

    im = Image.fromarray((piece * 255).astype(np.uint8)).resize((12, 16))
    return np.asarray(im) > 100, piece.shape[0] / max(1, piece.shape[1])


def _glyphs(gray, res: list[dict]) -> dict:
    """What each character looks like in THIS picture, learnt from the cells that were read (a "0.4" teaches "0")."""
    lib: dict = {}
    for r in res:
        t = r["text"].replace(" ", "")
        if not t or len(t) > 8:
            continue
        pieces = _ink_pieces(gray, r["x"] - 2, r["y"] - 2, r["x"] + r["w"] + 2, r["y"] + r["h"] + 2)
        if len(pieces) == len(t):
            for ch, pc in zip(t, pieces):
                lib.setdefault(ch, []).append(_shape(pc))
    return lib


def _match_glyphs(gray, lib: dict, x0, y0, x1, y1) -> str:
    """Read a cell the text reader skipped by matching its marks to the characters learnt from the same picture."""
    pieces = _ink_pieces(gray, int(x0), int(y0), int(x1), int(y1))
    if not pieces or len(pieces) > 6 or not lib:
        return ""
    out = ""
    for pc in pieces:
        shp, ratio = _shape(pc)
        best, score = "", 0.0
        for ch, samples in lib.items():
            for s_, r_ in samples:
                if abs(r_ - ratio) > max(0.6, r_ * 0.35):
                    continue
                sc = float((s_ == shp).mean())
                if sc > score:
                    best, score = ch, sc
        if score < 0.86:
            return ""
        out += best
    return out


def _read_cell(img, cols: list[float], i: int, row: dict, tol: float, res: list[dict] | None = None,
               lib_cache: dict | None = None) -> str:
    """One empty cell, read again: first the text reader close up, then by matching its marks to characters
    learnt from this same table (the text reader skips a lone "0")."""
    try:
        import numpy as np
        from PIL import Image

        from . import ocr

        h = statistics_median([c["h"] for c in row["cells"]])
        x0 = max(0, cols[i] - h * 0.4)
        x1 = cols[i + 1] - h * 0.4 if i + 1 < len(cols) else min(img.size[0], cols[i] + h * 6)
        y0, y1 = max(0, row["mid"] - h * 0.65), min(img.size[1], row["mid"] + h * 0.65)
        crop = img.crop((int(x0), int(y0), int(x1), int(y1)))
        big = Image.new("RGB", (crop.size[0] * 3 + 120, crop.size[1] * 3 + 120), "white")
        big.paste(crop.resize((crop.size[0] * 3, crop.size[1] * 3), Image.LANCZOS), (60, 60))
        got = " ".join(r["text"] for r in ocr.recognize(big, fast=False)).strip()
        if got:
            return got
        gray = np.asarray(img.convert("L"))
        if lib_cache is not None and "lib" not in lib_cache:
            lib_cache["lib"] = _glyphs(gray, res or [])
        return _match_glyphs(gray, (lib_cache or {}).get("lib") or _glyphs(gray, res or []), x0, y0, x1, y1)
    except Exception:  # noqa: BLE001
        return ""


def statistics_median(xs):
    import statistics

    return statistics.median(xs) if xs else 0


def pdf_figures(path: str, max_pages: int = 10) -> list[dict]:
    """Tables that are pictures inside a PDF ("Table 11.3 Volcano List" pasted in as an image): each picture read on its
    own, enlarged, and rebuilt into rows and columns. The PDF's text has none of this, but questions depend on it."""
    try:
        from PIL import Image
        from pypdf import PdfReader

        from . import ocr

        out = []
        for pi, page in enumerate(PdfReader(path).pages[:max_pages]):
            for im in page.images:
                try:
                    pil = im.image.convert("RGB")
                except Exception:  # noqa: BLE001
                    continue
                w, h = pil.size
                if w < 120 or h < 80:
                    continue  # a logo or a caption strip
                if w < 1200:
                    k = min(4, 1200 / w)
                    pil = pil.resize((int(w * k), int(h * k)), Image.LANCZOS)
                rows = _ocr_rows(ocr.recognize(pil, fast=False), pil)
                table = [r for r in rows if len(r) >= 2]
                if len(table) >= 4 and len(table) >= len(rows) * 0.6:
                    out.append({"page": pi + 1, "rows": table})
        return out
    except Exception as exc:  # noqa: BLE001
        log.info("couldn't read the PDF's pictures: %s", exc)
        return []


def front_document(blocked=lambda title, app: False) -> dict:
    """{"app", "title", "pid", "text"} of the document in front ("" text if it can't be read that way)."""
    owner = front_window_owner()
    if not owner:
        return {"app": "", "title": "", "pid": 0, "text": ""}
    pid, app, title = owner
    if blocked(title, app):
        return {"app": app, "title": title, "pid": pid, "text": "", "blocked": True}
    try:
        area, attr = _text_area(pid)
        text = str(attr(area, "AXValue") or "") if area is not None else ""
    except Exception as exc:  # noqa: BLE001
        log.info("couldn't read the document: %s", exc)
        area, text = None, ""
    # editable: there's a box to type the answers into (a document, or a web worksheet's answer box)
    out = {"app": app, "title": title, "pid": pid, "text": text[:20000], "editable": area is not None}
    pdf = pdf_text(pid)  # a PDF worksheet (Preview, Acrobat...): every page, word for word, not just what's showing
    if pdf:
        out.update({"page_text": pdf, "editable": False, "pdf": True})
        path = pdf_file(pid)
        if path:
            out["figures"] = pdf_figures(path)  # tables pasted in as pictures (the questions use them)
        return out
    if len(text.split()) < 25:
        try:  # a web worksheet: the questions are on the page around the (empty) answer box
            out["page_text"] = page_text(pid)
        except Exception as exc:  # noqa: BLE001
            log.info("couldn't read the page: %s", exc)
    return out


def answer_spot(text: str) -> int:
    """Where answers go: right after the line that says 'Answers:' (if there is one), else the end."""
    m = None
    for m in re.finditer(r"(?im)^[ \t]*(?:answers?|my\s+answers?|answer\s+(?:here|below)|work(?:\s+space)?)\s*:?[ \t]*$",
                         text):
        pass  # the last such line
    if m:
        return m.end()
    return len(text.rstrip("\n\t ")) if text.strip() else len(text)


def bring_forward_and_place(pid: int) -> bool:
    """Bring the document's app to the front and put the cursor where the answers go."""
    from AppKit import NSApplicationActivateIgnoringOtherApps, NSRunningApplication

    app = NSRunningApplication.runningApplicationWithProcessIdentifier_(pid)
    if app is None:
        return False
    app.activateWithOptions_(NSApplicationActivateIgnoringOtherApps)
    time.sleep(0.5)
    try:
        _copy, _create, set_attr, make_value, range_type = _ax()
        area, attr = _text_area(pid)
        if area is None:
            return False
        text = str(attr(area, "AXValue") or "")
        spot = answer_spot(text)
        set_attr(area, "AXFocused", True)
        return set_attr(area, "AXSelectedTextRange", make_value(range_type, (spot, 0))) == 0
    except Exception as exc:  # noqa: BLE001
        log.info("couldn't place the cursor: %s", exc)
        return False
