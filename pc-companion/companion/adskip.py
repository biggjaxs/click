"""YouTube ad skipper: while a YouTube video is on screen in a browser, the moment the ad's "Skip" button appears,
Roxxe presses it for you. Only YouTube windows are looked at, only the Skip button is pressed (never an ad link),
nothing is sent anywhere, and Pause stops it like everything else."""
from __future__ import annotations

import logging
import re
import threading
import time

log = logging.getLogger("click.adskip")

BROWSERS = {"Safari", "Google Chrome", "Arc", "Microsoft Edge", "Brave Browser", "Firefox", "Opera", "Vivaldi",
            "Chromium", "Safari Technology Preview"}
_SKIP = re.compile(r"^\s*skip(?:\s+ads?)?\s*[›>»]?\s*$", re.I)  # "Skip", "Skip Ad", "Skip Ads" (not "Skip navigation")
_BUDGET = 3000  # page parts looked at per check: the player comes early on the page, the comments come later


def youtube_windows() -> list[tuple[int, str]]:
    """(pid, title) of browser windows showing YouTube on screen."""
    import Quartz

    out = []
    for w in Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionOnScreenOnly, Quartz.kCGNullWindowID) or []:
        if w.get("kCGWindowOwnerName") in BROWSERS and int(w.get("kCGWindowLayer", 0)) == 0 and \
                "youtube" in str(w.get("kCGWindowName") or "").lower():
            out.append((int(w["kCGWindowOwnerPID"]), str(w.get("kCGWindowName"))))
    return out


def _label(attr, e, depth: int = 0) -> str:
    t = " ".join(str(attr(e, a) or "") for a in ("AXTitle", "AXDescription", "AXValue")).strip()
    if t or depth >= 2:
        return t
    return " ".join(_label(attr, k, depth + 1) for k in (attr(e, "AXChildren") or [])[:4]).strip()


def find_skip(pid: int):
    """The Skip button of a YouTube ad in this browser, or None."""
    from ApplicationServices import AXUIElementCreateApplication

    from .placeanswers import _ax

    attr = _ax()[0]
    app = AXUIElementCreateApplication(pid)
    seen = 0
    for win in attr(app, "AXWindows") or []:
        if "youtube" not in str(attr(win, "AXTitle") or "").lower():
            continue
        stack = [win]
        while stack and seen < _BUDGET:
            e = stack.pop()
            seen += 1
            role = attr(e, "AXRole")
            if role == "AXButton" and _SKIP.match(_label(attr, e)):
                return e
            kids = attr(e, "AXChildren") or []
            stack.extend(reversed(kids))  # page order: the player before the comments
    return None


def skip_once() -> bool:
    from ApplicationServices import AXUIElementPerformAction

    for pid, title in youtube_windows():
        btn = find_skip(pid)
        if btn is not None and AXUIElementPerformAction(btn, "AXPress") == 0:
            log.info("skipped a YouTube ad (%s)", title[:60])
            return True
    return False


class AdSkipper:
    """Checks about once a second while YouTube is on screen (every few seconds otherwise)."""

    def __init__(self, enabled=lambda: True, on_skip=lambda: None):
        self.enabled, self.on_skip = enabled, on_skip
        self._stop = threading.Event()

    def start(self) -> None:
        threading.Thread(target=self._run, name="click-adskip", daemon=True).start()

    def stop(self) -> None:
        self._stop.set()

    def _run(self) -> None:
        while not self._stop.is_set():
            wait = 3.0
            try:
                if self.enabled() and youtube_windows():
                    wait = 0.8
                    if skip_once():
                        self.on_skip()
                        wait = 3.0  # the next ad (if any) needs a few seconds before it can be skipped
            except Exception as exc:  # noqa: BLE001
                log.debug("ad skip check failed: %s", exc)
            self._stop.wait(wait)
