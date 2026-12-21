"""Quizzes on web pages (Canvas, Google Forms, any quiz site): read each question with its choices, then pick the
chosen answers (radio buttons / checkboxes), type short answers and pick from drop-downs.

Reads the page through Accessibility, the way a screen reader does, so it sees the real question text and the real
choices (not a guess from a picture). It never presses Submit / Turn in: the student checks the answers and submits.
"""
from __future__ import annotations

import logging
import re
import time

from . import placeanswers as pa, spots

log = logging.getLogger("click.quiz")

_CHOICE = {"AXRadioButton": "single", "AXCheckBox": "multi"}
_FIELD = {"AXTextField", "AXTextArea"}
# page furniture that isn't part of a question
_NOISE = re.compile(r"^(?:question\s*\d+|\d+(?:\.\d+)?\s*pts?|\d+\s*points?|flag\s+question|not\s+yet\s+answered|"
                    r"marked\s+out\s+of.*|points?\s+possible.*|required|\*|choose\s+one|select\s+(?:one|all\s+that\s+apply)|"
                    r"your\s+answer|answer|previous|next|submit(?:\s+quiz)?|save|quiz\s+saved.*|time\s+(?:elapsed|remaining).*|"
                    r"\d{1,2}:\d{2}(?::\d{2})?|attempt\s+history.*|questions?|instructions?|\*?\s*indicates\s+required.*)$", re.I)
_STOP = {"the", "and", "with", "that", "this", "from", "into", "takes", "place", "mainly", "called", "answer", "which",
         "there", "their", "they", "where", "when", "what", "because", "inside", "most"}
_SUBMIT = re.compile(r"\b(?:submit|turn\s+in|hand\s+in|finish\s+attempt|send|done)\b", re.I)


def _web_area(win, attr):
    stack = [(win, 0)]
    while stack:
        e, d = stack.pop()
        if str(attr(e, "AXRole") or "") == "AXWebArea":
            return e
        if d < 12:
            stack.extend((c, d + 1) for c in reversed(list(attr(e, "AXChildren") or [])))
    return None  # not a web page: app toolbars (font menus...) are never a quiz


def _label(attr, e) -> str:
    for a in ("AXTitle", "AXDescription", "AXValueDescription", "AXHelp"):
        v = attr(e, a)
        if v and str(v).strip() and str(v).strip() not in ("1", "0"):
            return re.sub(r"\s+", " ", str(v)).strip()
    t = attr(e, "AXTitleUIElement")
    if t is not None:
        v = attr(t, "AXValue") or attr(t, "AXTitle")
        if v:
            return re.sub(r"\s+", " ", str(v)).strip()
    return ""


def _flatten(pid: int) -> list[dict]:
    """The quiz page's text and controls, in reading order."""
    win, attr, rect = pa._window(pid)
    if win is None:
        return []
    root = _web_area(win, attr)
    if root is None:
        return []
    out: list[dict] = []
    stack, seen = [(root, 0, 0, None)], 0  # (element, depth, the paragraph it's in, its table cell)
    while stack and seen < 12000:
        e, d, block, cell = stack.pop()
        seen += 1
        role = str(attr(e, "AXRole") or "")
        if role == "AXStaticText":
            v = re.sub(r"\s+", " ", str(attr(e, "AXValue") or "")).strip()
            if v:
                r = rect(e)
                out.append({"kind": "text", "text": v, "block": block, "cell": cell,
                            **(dict(zip("xywh", r)) if r else {})})
            continue
        if role == "AXTable" and d < 60:  # row by row (a table also lists itself by column: that would read it twice)
            rows = list(attr(e, "AXRows") or [])
            if rows:
                todo = []
                for ri, row in enumerate(rows):
                    for ci, c in enumerate(attr(row, "AXChildren") or []):
                        todo.append((c, d + 2, (seen, ri, ci), (seen, ri, ci)))
                stack.extend(reversed(todo))
                continue
        if role in _CHOICE:
            out.append({"kind": _CHOICE[role], "el": e, "label": _label(attr, e),
                        "on": str(attr(e, "AXValue") or "0") in ("1", "True", "true")})
            continue  # its label's text is inside it or right after it (skipped below)
        if role in _FIELD:
            sub = str(attr(e, "AXSubrole") or "")
            lab = _label(attr, e)
            r = rect(e)
            if sub != "AXSecureTextField" and not pa._SKIP_FIELD.search(lab) and r and r[2] > 30:
                out.append({"kind": "field", "el": e, "label": lab, "big": role == "AXTextArea", "block": block,
                            "cell": cell, "value": str(attr(e, "AXValue") or "").strip()[:200],
                            "x": r[0], "y": r[1], "w": r[2], "h": r[3],
                            "empty": not str(attr(e, "AXValue") or "").strip()})
            continue
        if role == "AXPopUpButton":
            out.append({"kind": "select", "el": e, "label": _label(attr, e), "value": str(attr(e, "AXValue") or "")})
            continue
        if role == "AXButton" and _SUBMIT.search(_label(attr, e)):
            out.append({"kind": "end"})  # the end of the quiz (never pressed)
            continue
        if d < 60:
            here = seen if role not in ("AXLink", "AXStaticText") else block
            stack.extend((c, d + 1, here, cell) for c in reversed(list(attr(e, "AXChildren") or [])))
    return out


def group(flat: list[dict]) -> list[dict]:
    """Text followed by its controls = one question. Choices keep their order; a choice's label text that the page
    also shows as plain text right after it is not counted as part of the next question."""
    qs: list[dict] = []
    words: list[str] = []
    cur: dict | None = None
    for it in spots.ask_each_box(flat):
        k = it["kind"]
        if k == "end":
            break
        if k == "field":  # one box, one question
            if cur is not None:
                qs.append(cur)
                cur = None
            qs.append({"question": it.get("q") or "", "kind": k, "options": [], "fields": [it], "told": it.get("told", "")})
            words = []
            continue
        if it.get("used"):
            continue
        if k == "text":
            t = it["text"]
            if cur is not None and cur["options"] and cur["kind"] in ("single", "multi"):
                last = cur["options"][-1]
                if pa.norm(last["label"]) == pa.norm(t):
                    continue  # the button's own label, shown next to it
                if not last.get("filled"):
                    last["label"], last["filled"] = t, True  # a button with no name: the text next to it is its label
                    continue
            if cur is not None:
                qs.append(cur)
                cur = None
            if re.match(r"^(?:question|q)\s*\d+$", t, re.I):
                words.append("\x00")  # "Question 3": a marker (a header before the question, or a hidden legend after it)
            elif not _NOISE.match(t):
                words.append(t)
            continue
        if cur is None or cur["kind"] != k:
            if cur is not None:
                qs.append(cur)
            segs = [x.strip() for x in " \x01 ".join(words).split("\x00")]
            segs = [x.replace("\x01", " ").strip() for x in segs if x.replace("\x01", "").strip()]
            text = segs[-1] if segs else ""
            text = " ".join(text.split())
            if "\x00" not in words:  # no "Question N" headers: the question is the last line (not the page's intro)
                plain = [w for w in words if w != "\x00"]
                text = plain[-1] if plain else ""
                if plain and len(plain) > 1 and len(text) < 25 and not re.search(r"[?:=\d_]", text):
                    text = plain[-2] + " " + text  # a short line ("Choose one.") under the real question
            text = re.sub(r"\s*\bGroup of answer choices$", "", text)  # Canvas says this to screen readers
            if k == "select" and len(text.split()) >= 4 and re.search(
                    r"\b(?:is|are|was|were|the|an?|of|in|by|to|with|called|named|from|at|and|than|as)$", text, re.I):
                text += " ____"  # "The supercontinent was [ Select ]": a blank in a sentence (not a setting's name)
            cur = {"question": text, "kind": k, "options": [], "fields": []}
            words = []
        if k in ("single", "multi"):
            cur["options"].append({"label": it["label"], "el": it["el"], "on": it["on"],
                                   "filled": bool(it["label"])})
        else:
            cur["options"].append({"label": it.get("value", ""), "el": it["el"]})
    if cur is not None:
        qs.append(cur)
    out = []
    for q in qs:
        if not q["question"] and out and not out[-1]["question"]:
            continue
        q["n"] = len(out) + 1
        out.append(q)
    # a real question: some words, and real choices (two or more with names) or a box to type in
    return [q for q in out if len(q["question"].split()) >= 2 and (q["fields"] or q["kind"] == "select" or
                                                                  len([o for o in q["options"] if o["label"]]) >= 2)]


_PLACEHOLDER = re.compile(r"^\W*(?:select|choose|pick|-+|\s*)\W*(?:one|an?\s+(?:option|answer))?\W*$", re.I)


def _ensure_front(pid: int) -> None:
    from AppKit import NSWorkspace

    front = NSWorkspace.sharedWorkspace().frontmostApplication()
    if not front or int(front.processIdentifier()) != pid:
        pa._activate(pid)


def _popup_step(el, k: int, pid: int = 0) -> str | None:
    """Pick the k-th choice of a drop-down (0 = the first) with the keyboard, like a person: open it, go to the top,
    down k times, Return. Keys are spaced out a little (sent all at once, some get dropped). Returns what it shows."""
    from ApplicationServices import AXUIElementPerformAction

    from . import macinput

    attr, _, _, set_attr = pa._ax()
    if pid:
        _ensure_front(pid)
    AXUIElementPerformAction(el, "AXScrollToVisible")
    opened = False
    if pid and not pa.in_front(pid):
        return None
    for _ in range(3):  # open it, and make sure it really opened (a key right after switching apps can get lost)
        set_attr(el, "AXFocused", True)
        time.sleep(0.25)
        macinput.press("space")
        for _ in range(10):
            time.sleep(0.06)
            if attr(el, "AXExpanded"):
                opened = True
                break
        if opened:
            break
    if not opened:
        return None
    time.sleep(0.4)  # the menu takes a moment to start listening to keys
    for _ in range(16):
        macinput.press("up")
        time.sleep(0.015)
    for _ in range(k):
        macinput.press("down")
        time.sleep(0.03)
    time.sleep(0.1)
    macinput.press("return")
    for _ in range(10):
        time.sleep(0.05)
        if not attr(el, "AXExpanded"):
            break
    time.sleep(0.1)
    return str(attr(el, "AXValue") or "")


def _layer_windows(pid: int) -> dict:
    import Quartz

    wins = Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionOnScreenOnly, Quartz.kCGNullWindowID) or []
    return {int(w.get("kCGWindowNumber", 0)): dict(w.get("kCGWindowBounds") or {}) for w in wins
            if int(w.get("kCGWindowOwnerPID", 0)) == pid and int(w.get("kCGWindowLayer", 0)) >= 100}


def _window_image(wid: int):
    """A picture of one window (a menu), straight from the window server: fast, nothing else in it."""
    try:
        import io

        import Quartz
        from AppKit import NSBitmapImageRep, NSPNGFileType
        from PIL import Image

        cg = Quartz.CGWindowListCreateImage(Quartz.CGRectNull, Quartz.kCGWindowListOptionIncludingWindow, wid,
                                            Quartz.kCGWindowImageBoundsIgnoreFraming | Quartz.kCGWindowImageBestResolution)
        if cg is None or Quartz.CGImageGetWidth(cg) < 4:
            return None
        rep = NSBitmapImageRep.alloc().initWithCGImage_(cg)
        img = Image.open(io.BytesIO(bytes(rep.representationUsingType_properties_(NSPNGFileType, None)))).convert("RGB")
        return img if img.getbbox() else None
    except Exception as exc:  # noqa: BLE001
        log.info("menu picture failed: %s", exc)
        return None


def menu_choices(el, pid: int) -> list[str]:
    """Open the drop-down, read its menu with text recognition (browsers keep a drop-down's choices hidden from
    Accessibility), close it again without changing anything. Fast: one picture of the menu."""
    from ApplicationServices import AXUIElementPerformAction

    from . import macinput, ocr
    from .screen import Rect, _grab

    attr, _, _, set_attr = pa._ax()
    try:
        import Quartz

        if not Quartz.CGPreflightScreenCaptureAccess():
            return []  # no Screen Recording permission: can't take the picture (the keyboard way is the backup)
    except Exception:  # noqa: BLE001
        pass
    _ensure_front(pid)
    AXUIElementPerformAction(el, "AXScrollToVisible")
    time.sleep(0.15)
    if not pa.in_front(pid):
        return []
    before = set(_layer_windows(pid))
    for _ in range(3):
        set_attr(el, "AXFocused", True)
        time.sleep(0.2)
        macinput.press("space")
        for _ in range(12):
            time.sleep(0.06)
            if attr(el, "AXExpanded"):
                break
        if attr(el, "AXExpanded"):
            break
    if not attr(el, "AXExpanded"):
        return []
    time.sleep(0.35)  # let it finish appearing
    try:
        new = {k: v for k, v in _layer_windows(pid).items() if k not in before} or _layer_windows(pid)
        if not new:
            return []
        wid = max(new, key=lambda k: float(new[k].get("Height", 0)))
        img = _window_image(wid)
        if img is None:
            b = new[wid]
            img = _grab(Rect(int(b["X"]), int(b["Y"]), int(b["Width"]), int(b["Height"])))
        rows = sorted(ocr.recognize(img, fast=False), key=lambda r: (r["y"], r["x"]))
        out: list[str] = []
        for r in rows:  # pieces on one row are one choice
            if out and abs(r["y"] - out[-1][1]) < r["h"] * 0.6:
                out[-1] = (out[-1][0] + " " + r["text"], out[-1][1])
            else:
                out.append((r["text"], r["y"]))
        cur = str(attr(el, "AXValue") or "")
        res = []
        for t, _ in out:
            t = re.sub(r"^[✓✔]\s*", "", t).strip()
            if cur and pa.norm(t).endswith(pa.norm(cur)) and len(t) - len(cur) <= 2:
                t = cur  # the tick next to the current choice, read as a letter
            if t:
                res.append(t)
        return res
    finally:
        macinput.press("escape")  # closes it, nothing picked
        time.sleep(0.2)


def popup_options(el, pid: int = 0, limit: int = 15) -> list[str]:
    """A drop-down's choices. Browsers don't let them be read while it's closed, so step through them with the
    keyboard (about a second each), then put back what it showed before."""
    attr, _, _, _ = pa._ax()
    before = str(attr(el, "AXValue") or "")
    seen: list[str] = []
    for k in range(limit):
        v = _popup_step(el, k, pid)
        if v is None or (seen and v == seen[-1]):
            v = _popup_step(el, k, pid)  # one more try: a key can get lost
            if v is None or (seen and v == seen[-1]):
                break  # the same as the last one: that was the end of the list
        if v in seen:
            break
        seen.append(v)
    if before in seen and seen and seen[-1] != before:
        _popup_step(el, seen.index(before), pid)
    return seen


def is_homework(qs: list[dict]) -> bool:
    """Mostly real questions, not a settings page or a sign-up form ("Theme", "Default access")."""
    real = [q for q in qs if spots.is_question(q["question"])]
    return bool(real) and len(real) * 2 >= len(qs)


def homework_count(pid: int) -> int:
    """How many questions on this page still need an answer (0 = not homework). Only looks: opens no menus, types nothing."""
    qs = group(_flatten(pid))
    if not is_homework(qs):
        return 0
    return sum(1 for q in qs if (spots.is_question(q["question"]) or len(q["options"]) >= 2) and not (
        any(not f["empty"] for f in q["fields"]) or any(o.get("on") for o in q["options"])))


def read_quiz(pid: int) -> dict:
    flat = _flatten(pid)
    qs = group(flat)
    if not is_homework(qs):
        return {"title": "", "passage": "", "loose": 0, "questions": []}  # and don't open any of its menus
    if any(q["kind"] == "select" for q in qs):
        pa._activate(pid)  # stepping through drop-downs needs the page in front
        for q in qs:
            if q["kind"] == "select":
                q["choices"] = [menu_choices(o["el"], pid) or popup_options(o["el"], pid) for o in q["options"]]
    win, attr, _ = pa._window(pid)
    free = [f for f in flat if f["kind"] == "text" and not f.get("used")]
    return {"title": str(attr(win, "AXTitle") or "")[:150] if win is not None else "",
            "passage": " ".join(f["text"] for f in free)[:12000],  # what the page says around the questions
            "loose": sum(1 for f in free if re.match(r"^\s*\d{1,2}\s*[.)]\s*\S", f["text"])),  # questions with no box
            "questions": [{"n": q["n"], "ask": spots.is_question(q["question"]), "told": q.get("told", ""),
                           "filled": bool(q["fields"]) and not any(f["empty"] for f in q["fields"]), "question": q["question"][:600], "kind": q["kind"],
                           "options": ([c for c in (q.get("choices") or [[]])[0] if not _PLACEHOLDER.match(c)]
                                       if q["kind"] == "select" else
                                       [o["label"][:200] for o in q["options"]] if q["kind"] != "field" else []),
                           "fields": len(q["fields"]), "big": any(f.get("big") for f in q["fields"])}
                          for q in qs]}


def _press(el) -> bool:
    from ApplicationServices import AXUIElementPerformAction

    return AXUIElementPerformAction(el, "AXPress") == 0


def _pick_option(opts: list[dict], want: str) -> dict | None:
    want_n = pa.norm(want)
    if not want_n:
        return None
    m = re.fullmatch(r"\(?([a-h])\)?", want.strip(), re.I)  # "B"
    if m and len(opts) > ord(m.group(1).lower()) - 97:
        return opts[ord(m.group(1).lower()) - 97]
    best, score = None, 0.0
    for o in opts:
        on = pa.norm(o["label"])
        s = 1.0 if on == want_n else pa.similarity(want, o["label"])
        if on and (on in want_n or want_n in on):
            s = max(s, 0.9)
        if s > score:
            best, score = o, s
    return best if score >= 0.55 else None


def _choose_in_popup(el, want: str) -> bool:
    """A drop-down: its choices aren't readable while it's closed, so pick like a person does with the keyboard:
    focus it and type the start of the answer (the browser jumps to the matching choice). Checks what got picked."""
    from ApplicationServices import AXUIElementPerformAction

    from . import macinput

    attr, _, _, set_attr = pa._ax()
    want = re.sub(r"^\W+", "", str(want)).strip()
    if not want:
        return False
    AXUIElementPerformAction(el, "AXScrollToVisible")
    # the whole answer, then its main words, longest first ("the cytoplasm and mitochondria" -> "mitochondria")
    keys = [w for w in re.findall(r"[A-Za-z][A-Za-z'-]{3,}", want) if w.lower() not in _STOP]
    tries = [want[:14]] + sorted(dict.fromkeys(k[:14] for k in keys), key=len, reverse=True)[:4]
    for typed in dict.fromkeys(tries):
        if not typed:
            continue
        set_attr(el, "AXFocused", True)
        time.sleep(1.1)  # the browser forgets earlier typing after a moment
        if not pa.in_front(pa._pid_of(el)) or not attr(el, "AXFocused"):
            return False  # they switched windows: never type into another one
        macinput.type_unicode(typed)
        time.sleep(0.35)
        got = str(attr(el, "AXValue") or "")
        if pa.norm(got) and (pa.norm(want) in pa.norm(got) or pa.norm(got) in pa.norm(want)
                             or pa.similarity(want, got) >= 0.6):
            return True
    return False


def _back_to(pid: int, title: str) -> None:
    """The homework window may be behind another window (or tab) by the time the answers are ready: bring it back."""
    from ApplicationServices import AXUIElementPerformAction

    from .brain import idle_seconds

    for _ in range(40):  # not in the middle of something they're typing somewhere else
        if idle_seconds() >= 2:
            break
        time.sleep(0.5)
    attr, _, create, set_attr = pa._ax()
    app = create(pid)
    if title and str(attr(attr(app, "AXFocusedWindow"), "AXTitle") or "") != title:
        for w in attr(app, "AXWindows") or []:
            if str(attr(w, "AXTitle") or "") == title:
                AXUIElementPerformAction(w, "AXRaise")
                set_attr(w, "AXMain", True)
                break
        else:
            _show_tab(title)
    pa._activate(pid)


def _show_tab(title: str) -> None:
    """Safari: go back to the tab with this name, if it's still open."""
    import subprocess

    script = ('on run argv\ntell application "Safari"\nrepeat with w in windows\nrepeat with t in tabs of w\n'
              'if (name of t) is (item 1 of argv) then\nset current tab of w to t\nset index of w to 1\nreturn "ok"\nend if\n'
              'end repeat\nend repeat\nend tell\nend run')
    try:
        if subprocess.run(["pgrep", "-x", "Safari"], capture_output=True).returncode == 0:
            subprocess.run(["osascript", "-e", script, title], capture_output=True, timeout=10)
            time.sleep(0.8)
    except Exception as exc:  # noqa: BLE001
        log.info("couldn't go back to the homework tab: %s", exc)


def answer_quiz(pid: int, answers: list[dict], title: str = "") -> dict:
    """answers: [{"n", "choose": [labels], "text": "..."}]. Picks/types each one; never submits."""
    _back_to(pid, title)
    now = group(_flatten(pid))
    if not is_homework(now):
        return {"answered": 0, "missed": [], "why": "the homework page isn't in front any more"}
    qs = {q["n"]: q for q in now}
    attr, _, _, _ = pa._ax()
    done, missed, tries = 0, [], 0
    for a in answers:
        if not pa.in_front(pid) and tries < 2:  # something popped up in front: go back once they're not typing, then carry on
            tries += 1
            time.sleep(1.5)
            _back_to(pid, title)
        if not pa.in_front(pid):
            return {"answered": done, "missed": missed + [str(x.get("n")) for x in answers[answers.index(a):]],
                    "why": "you switched to another window, so I stopped"}
        q = qs.get(int(a.get("n") or 0))
        if a.get("q") and (q is None or q["question"][:600] != a["q"]):  # the page changed since it was read: find it again
            q = next((x for x in now if x["question"][:600] == a["q"]), None)
        if q is None:
            missed.append(str(a.get("n")))
            continue
        ok = False
        if q["kind"] in ("single", "multi"):
            wants = [w for w in (a.get("choose") or []) if str(w).strip()][: (1 if q["kind"] == "single" else 8)]
            hits = 0
            for w in wants:
                o = _pick_option(q["options"], str(w))
                if o is None:
                    continue
                if q["kind"] == "multi" and str(attr(o["el"], "AXValue") or "0") in ("1", "True", "true"):
                    hits += 1  # already ticked
                    continue
                if _press(o["el"]):
                    hits += 1
                time.sleep(0.12)
            if q["kind"] == "multi":  # untick ones that aren't the answer
                chosen = {id(_pick_option(q["options"], str(w))) for w in wants}
                for o in q["options"]:
                    if id(o) not in chosen and str(attr(o["el"], "AXValue") or "0") in ("1", "True", "true"):
                        _press(o["el"])
            ok = hits > 0
        elif q["kind"] == "field":
            text, f = str(a.get("text") or "").strip(), q["fields"][0]
            if text and f["empty"]:  # never over something the student wrote
                ok = pa._fill_box(f, pa.fit_answer(text, q["question"], f["w"], f["h"], one_line=not f["big"]))
        elif q["kind"] == "select":
            wants = [str(w) for w in (a.get("choose") or [])]
            for o, w in zip(q["options"], wants):
                # typing the choice's start picks it (fast and reliable); stepping by position is the backup
                if _choose_in_popup(o["el"], w):
                    ok = True
                    continue
                choices = popup_options(o["el"], pid)
                pick = _pick_option([{"label": c} for c in choices if not _PLACEHOLDER.match(c)], w)
                if pick is not None:
                    got = _popup_step(o["el"], choices.index(pick["label"]), pid)
                    ok = pa.norm(got or "") == pa.norm(pick["label"]) or ok
        if ok:
            done += 1
        else:
            missed.append(str(q["n"]))
    return {"answered": done, "missed": missed}
