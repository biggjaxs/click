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
    for w in Quartz.CGWindowListCopyWindowInfo(opts, Quartz.kCGNullWindowID) or []:  # front to back
        pid = int(w.get("kCGWindowOwnerPID", 0))
        if pid == _OWN or int(w.get("kCGWindowLayer", 0)) != 0 or float(w.get("kCGWindowAlpha", 1)) < 0.05:
            continue
        b = w.get("kCGWindowBounds", {})
        if b.get("Width", 0) < 200 or b.get("Height", 0) < 120:
            continue
        return pid, str(w.get("kCGWindowOwnerName", "")), str(w.get("kCGWindowName", "") or "")
    return None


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
    best, best_len = None, -1
    stack = [(win, 0)]
    seen = 0
    while stack and seen < 4000:
        e, d = stack.pop()
        seen += 1
        role = attr(e, "AXRole")
        if role in ("AXTextArea", "AXTextField") and (attr(e, "AXSubrole") or "") != "AXSecureTextField":
            n = len(str(attr(e, "AXValue") or ""))
            if n > best_len:
                best, best_len = e, n
        if d < 25:
            stack.extend((c, d + 1) for c in (attr(e, "AXChildren") or []))
    return best, attr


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
        text = ""
    return {"app": app, "title": title, "pid": pid, "text": text[:20000]}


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
