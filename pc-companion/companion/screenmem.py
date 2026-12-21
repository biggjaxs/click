"""Screen memory, the computer buddy's eyes (off unless you turn it on). When what's in front of you changes (another
page, document or app; checked every 15 seconds), a short note goes to Roxxe's encrypted memory on this computer:
the app, the window or page title, the web address in a browser, and a little of the visible text. Then you can ask
"how much were those headphones on Amazon?" or "what was I doing Thursday at 3?". Blocked apps (banks, password
managers...) and anything while paused are skipped; card numbers and passwords are cut out before saving
(pi-hub/app/buddy.py). Detailed notes are kept 90 days, a one-line summary per day after that."""
from __future__ import annotations

import logging
import threading
import time

from . import callmode

log = logging.getLogger("click.screenmem")


class ScreenMemory:
    def __init__(self, app, every: float = 15.0):
        self.app = app
        self.every = every
        self.last = ("", "", 0.0)
        self._stop = threading.Event()

    def start(self) -> None:
        threading.Thread(target=self._loop, name="click-screenmem", daemon=True).start()

    def note(self) -> dict | None:
        """One note of what's in front, or None if it shouldn't (or needn't) be noted."""
        app = self.app
        if app.paused or not app.settings.get("screen_memory", False):
            return None
        if callmode.calm():
            return None  # on a call: no reading the screen (it's work, and other people may be on it)
        w = app.platform.active_window()
        if not w or w.app in ("Roxxe", "Python", "loginwindow", "ScreenSaverEngine"):
            return None
        from .safety import is_blocked

        if is_blocked(w.title, w.app, app.settings["blocklist"]):
            return None
        same = (w.app, w.title) == self.last[:2]
        if same and time.time() - self.last[2] < 300:
            return None  # nothing changed: don't keep re-noting the same page
        text = ""
        try:
            from .ocr import lines_to_text, recognize

            img, _rect, _blocked, _ = app.screen.capture_image("active_window", None)
            text = lines_to_text(recognize(img, fast=True))[:1500]
        except Exception:  # noqa: BLE001 - title alone is still useful
            pass
        self.last = (w.app, w.title, time.time())
        note = {"app": w.app, "title": w.title, "text": text, "at": time.time()}
        url = browser_url(w.app)
        if url:
            note["url"] = url
        return note

    def _loop(self) -> None:
        time.sleep(30)
        while not self._stop.is_set():
            try:
                n = self.note()
                if n:
                    self.app.server.send_event_threadsafe("system", "seen", n)
            except Exception:  # noqa: BLE001
                log.debug("screen memory note failed", exc_info=True)
            self._stop.wait(self.every)


_URL_SCRIPTS = {
    "Safari": 'tell application "Safari" to get URL of front document',
    "Google Chrome": 'tell application "Google Chrome" to get URL of active tab of front window',
    "Microsoft Edge": 'tell application "Microsoft Edge" to get URL of active tab of front window',
    "Brave Browser": 'tell application "Brave Browser" to get URL of active tab of front window',
    "Arc": 'tell application "Arc" to get URL of active tab of front window',
}


def browser_url(app_name: str) -> str:
    """The web address in front, for browsers that tell it (no private/incognito windows: those aren't asked)."""
    import subprocess
    import sys

    script = _URL_SCRIPTS.get(app_name or "")
    if sys.platform != "darwin" or not script:
        return ""
    try:
        r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=3)
        url = (r.stdout or "").strip()
        return url if url.startswith(("http://", "https://")) else ""
    except Exception:  # noqa: BLE001
        return ""
