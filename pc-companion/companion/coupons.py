"""Trying coupon codes on the checkout page in the browser (Safari, Chrome...): find the promo/coupon box and its Apply
button, type a code, press Apply, then read the page to see if it worked (an error message, or a lower total).
Only the coupon box is ever typed into: never card numbers, passwords or anything else.
"""
from __future__ import annotations

import logging
import re
import time

log = logging.getLogger("click.coupons")

BROWSERS = ("Safari", "Google Chrome", "Microsoft Edge", "Brave Browser", "Arc", "Firefox")
_BOX = re.compile(r"promo|coupon|discount|voucher|gift\s*card\s*or\s*(?:promo|discount)|offer\s*code|redeem|"
                  r"enter\s*code|have\s*a\s*code|code", re.I)
_NOT_BOX = re.compile(r"zip|postal|post\s*code|area\s*code|card\s*(?:number|no)|security\s*code|cvv|cvc|verification|"
                      r"phone|email|password|search", re.I)
_APPLY = re.compile(r"^(?:apply|redeem|use\s+code|add|submit|ok|go|validate|apply\s+code|apply\s+coupon)$", re.I)
_BAD = re.compile(r"invalid|not\s+valid|isn'?t\s+valid|expired|doesn'?t\s+exist|does\s+not\s+exist|not\s+recogni[sz]ed|"
                  r"can(?:no|')t\s+be\s+applied|unable\s+to\s+apply|not\s+applicable|not\s+eligible|try\s+again|"
                  r"no\s+longer\s+(?:valid|available)|code\s+not\s+found|unknown\s+code", re.I)
_GOOD = re.compile(r"applied|you\s+saved|savings|discount\s+applied|promo\s+applied|coupon\s+applied|code\s+accepted|"
                   r"successfully", re.I)


def _ax():
    from ApplicationServices import (AXUIElementCopyAttributeValue, AXUIElementCreateApplication,
                                     AXUIElementPerformAction, AXUIElementSetAttributeValue, AXValueGetValue,
                                     kAXValueCGPointType, kAXValueCGSizeType)
    return (AXUIElementCopyAttributeValue, AXUIElementCreateApplication, AXUIElementPerformAction,
            AXUIElementSetAttributeValue, AXValueGetValue, kAXValueCGPointType, kAXValueCGSizeType)


def browser() -> tuple[int, str] | None:
    """(pid, app name) of the browser window nearest the front."""
    import Quartz

    for opts in (Quartz.kCGWindowListOptionOnScreenOnly | Quartz.kCGWindowListExcludeDesktopElements,
                 Quartz.kCGWindowListOptionAll):  # then windows on other desktops (Spaces) too
        for w in Quartz.CGWindowListCopyWindowInfo(opts, Quartz.kCGNullWindowID) or []:
            owner = str(w.get("kCGWindowOwnerName", ""))
            b = w.get("kCGWindowBounds", {})
            if owner in BROWSERS and int(w.get("kCGWindowLayer", 0)) == 0 and b.get("Height", 0) > 200:
                return int(w.get("kCGWindowOwnerPID", 0)), owner
    return None


def scan(pid: int) -> dict:
    """The coupon box, the Apply button next to it, and the page's text, in the browser's front window."""
    copy, create, _press, _set, getv, ptype, stype = _ax()

    def attr(e, a):
        err, v = copy(e, a, None)
        return v if err == 0 else None

    def rect(e):
        p, s = attr(e, "AXPosition"), attr(e, "AXSize")
        if p is None or s is None:
            return None
        _, pt = getv(p, ptype, None)
        _, sz = getv(s, stype, None)
        return (pt.x, pt.y, sz.width, sz.height)

    app = create(pid)
    wins = [w for w in [attr(app, "AXFocusedWindow"), attr(app, "AXMainWindow")] + list(attr(app, "AXWindows") or [])
            if w is not None]
    out = {"boxes": [], "buttons": [], "texts": []}
    for win in list(dict.fromkeys(wins))[:6]:  # the checkout may be in any of the browser's windows
        got = _scan_window(win, attr, rect)
        if got["boxes"]:
            return got
        if not out["texts"]:
            out = got
    return out


def _scan_window(win, attr, rect) -> dict:
    out = {"boxes": [], "buttons": [], "texts": []}
    last = [""]
    stack, seen = [(win, 0)], 0
    while stack and seen < 6000:
        el, d = stack.pop(0)
        seen += 1
        role = str(attr(el, "AXRole") or "")
        if role == "AXStaticText":
            v = str(attr(el, "AXValue") or "").strip()
            if v:
                last[0] = v[:80]
                out["texts"].append(v[:200])
        elif role in ("AXTextField", "AXComboBox") and str(attr(el, "AXSubrole") or "") != "AXSecureTextField":
            label = " ".join(str(x) for x in (attr(el, "AXPlaceholderValue"), attr(el, "AXDescription"),
                                              attr(el, "AXTitle"), last[0]) if x)
            r = rect(el)
            if r and _BOX.search(label) and not _NOT_BOX.search(label):
                out["boxes"].append({"el": el, "label": label[:80], "rect": r})
        elif role == "AXButton":
            name = str(attr(el, "AXTitle") or attr(el, "AXDescription") or "").strip()
            r = rect(el)
            if r and name and _APPLY.match(name):
                out["buttons"].append({"el": el, "name": name, "rect": r})
        if d < 40:
            stack.extend((c, d + 1) for c in (attr(el, "AXChildren") or []))
    return out


def totals(texts: list[str]) -> list[float]:
    """Money amounts on the page that look like a total (biggest first)."""
    joined = " ".join(texts)  # "Order total:" and "$72.00" are often separate pieces of text
    final, sub = [], []
    for m in re.finditer(r"(?P<lab>(?:order\s+|estimated\s+|grand\s+)?(?:sub)?total|amount\s+due)[^$]{0,30}?\$\s?"
                         r"(?P<v>[\d,]+\.\d{2})", joined, re.I):
        (sub if m.group("lab").lower().startswith("sub") else final).append(float(m.group("v").replace(",", "")))
    return final + sub  # the order total first, the subtotal only if there's no total


def find_box() -> dict:
    """Is there a coupon box on the checkout page? {"found", "browser", "label", "total"}."""
    b = browser()
    if not b:
        return {"found": False, "browser": ""}
    s = scan(b[0])
    t = totals(s["texts"])
    return {"found": bool(s["boxes"]), "browser": b[1], "label": s["boxes"][0]["label"] if s["boxes"] else "",
            "total": t[0] if t else None}


def try_code(code: str) -> dict:
    """Type one code in the coupon box, press Apply, and say if it worked: {"result": worked|failed|unsure, ...}."""
    from AppKit import NSApplicationActivateIgnoringOtherApps, NSRunningApplication

    from . import macinput

    code = re.sub(r"[^A-Za-z0-9_-]", "", code or "")[:24]
    b = browser()
    if not code or not b:
        return {"result": "failed", "why": "no browser or code"}
    _copy, _create, press, setv, *_ = _ax()
    before = scan(b[0])
    if not before["boxes"]:
        return {"result": "failed", "why": "no coupon box"}
    box = before["boxes"][0]
    total0 = totals(before["texts"])
    bad0 = sum(1 for t in before["texts"] if _BAD.search(t))
    app = NSRunningApplication.runningApplicationWithProcessIdentifier_(b[0])
    if app is not None:
        app.activateWithOptions_(NSApplicationActivateIgnoringOtherApps)
        time.sleep(0.4)
    setv(box["el"], "AXFocused", True)
    setv(box["el"], "AXValue", "")  # clear a code tried before
    time.sleep(0.15)
    macinput.press("cmd+a")
    macinput.press("delete")
    macinput.type_unicode(code)  # typed like a person, so the page notices it
    time.sleep(0.3)
    copy = _ax()[0]
    err, now = copy(box["el"], "AXValue", None)
    if err == 0 and str(now or "").strip().upper() != code.upper():
        setv(box["el"], "AXValue", code)  # the typing didn't land: put the code in directly
    bx, by = box["rect"][0] + box["rect"][2] / 2, box["rect"][1] + box["rect"][3] / 2
    near = sorted(before["buttons"], key=lambda x: abs(x["rect"][0] - bx) + 2 * abs(x["rect"][1] - by))
    if near and abs(near[0]["rect"][1] - by) < 140:
        press(near[0]["el"], "AXPress")
    else:
        macinput.press("return")
    time.sleep(3.0)
    after = scan(b[0])
    total1 = totals(after["texts"])
    new_bad = [t for t in after["texts"] if _BAD.search(t)]
    good = [t for t in after["texts"] if _GOOD.search(t) and code.lower() in " ".join(after["texts"]).lower()]
    if total0 and total1 and total1[0] < total0[0] - 0.009:
        return {"result": "worked", "before": total0[0], "after": total1[0]}
    if good and not new_bad:
        return {"result": "worked", "why": good[0][:120], "before": total0[0] if total0 else None,
                "after": total1[0] if total1 else None}
    if new_bad:  # an "invalid code" message is showing and the total didn't go down
        return {"result": "failed", "why": new_bad[-1][:120]}
    if good:
        return {"result": "worked", "why": good[0][:120], "before": total0[0] if total0 else None,
                "after": total1[0] if total1 else None}
    return {"result": "unsure"}
