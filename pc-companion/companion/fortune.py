"""A fortune cookie when you open your computer: when Roxxe starts, and when the Mac wakes up or is unlocked.
At most once every 2 hours. Turn it off with the setting "fortune_on_open": false (or "stop the fortune cookie")."""
from __future__ import annotations

import logging
import re
import sys
import time

log = logging.getLogger("click.fortune")
GAP_S = 2 * 3600
_FALLBACK = ["Today is a good day to finish one small thing.", "Something you started will pay off soon.",
             "A kind word from you will come back to you.", "Your next idea is better than your last one."]


def text() -> str:
    try:
        from app import imagine  # the brain's fortunes (the same one all day)

        raw = imagine.fortune()
    except Exception:  # noqa: BLE001
        import datetime as dt
        import random

        random.seed(dt.date.today().isoformat())
        raw = f"“{random.choice(_FALLBACK)}”"
    raw = re.sub(r"[*_]", "", raw).replace("crack …", "").strip()
    return re.sub(r"\n{2,}", "\n", raw)


class FortuneOnOpen:
    def __init__(self, app):
        self.app = app
        self.last = 0.0
        self._observer = None

    def show(self, why: str = "") -> None:
        today = time.strftime("%Y-%m-%d")
        from .brain import hidden_request

        if hidden_request(self.app, "open my fortune cookie"):
            return  # Roxxe for Business: the fortune cookie is a hidden personal feature (Settings > Extra features)
        if not self.app.settings.get("fortune_on_open", True) or self.app.settings.get("fortune_day") == today:
            return  # once a day: after they've seen today's fortune it doesn't pop up again until tomorrow
        self.last = time.time()
        self.app.settings.set("fortune_day", today)
        try:
            self.app.bridge.companionOffer.emit({"kind": "", "say": "Good to see you! Your fortune cookie: " + text(),
                                                 "label": "Thanks", "question": "", "info": True})
        except Exception as exc:  # noqa: BLE001
            log.info("fortune card failed: %s", exc)

    def watch(self) -> None:
        """Show it again when the Mac wakes from sleep or the screen is unlocked."""
        if sys.platform != "darwin":
            return
        try:
            import objc
            from Foundation import NSDistributedNotificationCenter, NSObject
            from AppKit import NSWorkspace

            owner = self

            class _Obs(NSObject):
                def woke_(self, _note):
                    owner.app_later()

            obs = _Obs.alloc().init()
            ws = NSWorkspace.sharedWorkspace().notificationCenter()
            for name in ("NSWorkspaceDidWakeNotification", "NSWorkspaceScreensDidWakeNotification",
                         "NSWorkspaceSessionDidBecomeActiveNotification"):
                ws.addObserver_selector_name_object_(obs, objc.selector(obs.woke_, signature=b"v@:@"), name, None)
            NSDistributedNotificationCenter.defaultCenter().addObserver_selector_name_object_(
                obs, objc.selector(obs.woke_, signature=b"v@:@"), "com.apple.screenIsUnlocked", None)
            self._observer = obs
        except Exception as exc:  # noqa: BLE001
            log.info("couldn't watch for wake: %s", exc)

    def app_later(self) -> None:
        from PySide6.QtCore import QTimer

        QTimer.singleShot(3000, lambda: self.show("wake"))  # after the screen is back
