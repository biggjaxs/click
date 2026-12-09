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
    """(pid, title) of browser windows (or the YouTube web app) showing YouTube. Window titles come from
    Accessibility, so this works even before Screen Recording is allowed."""
    from AppKit import NSWorkspace
    from ApplicationServices import AXUIElementCreateApplication

    from .placeanswers import _ax

    attr = _ax()[0]
    out = []
    for app in NSWorkspace.sharedWorkspace().runningApplications():
        name = str(app.localizedName() or "")
        if name not in BROWSERS and "youtube" not in name.lower():
            continue
        pid = int(app.processIdentifier())
        for w in attr(AXUIElementCreateApplication(pid), "AXWindows") or []:
            title = str(attr(w, "AXTitle") or "")
            if "youtube" in title.lower() or "youtube" in name.lower():
                if attr(w, "AXMinimized"):
                    continue
                out.append((pid, title or name))
                break
    return out


def _label(attr, e, depth: int = 0) -> str:
    t = " ".join(str(attr(e, a) or "") for a in ("AXTitle", "AXDescription", "AXValue")).strip()
    if t or depth >= 2:
        return t
    return " ".join(_label(attr, k, depth + 1) for k in (attr(e, "AXChildren") or [])[:4]).strip()


def _names(attr, e, depth: int = 0) -> list[str]:
    """Each name the button has, separately: Safari often gives the same name twice ('Skip Ad' as its title AND
    its description), so the parts are checked one by one, never glued together."""
    out = [str(attr(e, a) or "").strip() for a in ("AXTitle", "AXDescription", "AXValue", "AXHelp")]
    out = [t for t in out if t]
    if not out and depth < 2:
        for k in (attr(e, "AXChildren") or [])[:4]:
            out += _names(attr, k, depth + 1)
    return out


def is_skip(attr, e) -> bool:
    names = _names(attr, e)
    return any(_SKIP.match(t) for t in names) or (bool(names) and _SKIP.match(" ".join(dict.fromkeys(names))) is not None)


def find_skip(pid: int):
    """The Skip button of a YouTube ad in this browser, or None."""
    from ApplicationServices import AXUIElementCreateApplication

    from .placeanswers import _ax

    attr = _ax()[0]
    app = AXUIElementCreateApplication(pid)
    seen = 0
    own = "youtube" in str(attr(app, "AXTitle") or "").lower()  # the YouTube web app: every window is YouTube
    for win in attr(app, "AXWindows") or []:
        if not own and "youtube" not in str(attr(win, "AXTitle") or "").lower():
            continue
        stack = [win]
        while stack and seen < _BUDGET:
            e = stack.pop()
            seen += 1
            role = attr(e, "AXRole")
            if role == "AXButton" and is_skip(attr, e):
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
        log.info("YouTube ad skipper is on")
        seen, fails = set(), 0
        while not self._stop.is_set():
            wait = 3.0
            try:
                wins = youtube_windows() if self.enabled() else []
                for _, t in wins:
                    if t not in seen:
                        seen.add(t)
                        log.info("watching YouTube for skippable ads: %s", t[:60])
                if wins:
                    wait = 0.8
                    if skip_once():
                        self.on_skip()
                        wait = 3.0  # the next ad (if any) needs a few seconds before it can be skipped
            except Exception as exc:  # noqa: BLE001
                fails += 1
                if fails in (1, 10, 100):
                    log.warning("ad skip check failed: %s", exc)
            self._stop.wait(wait)
