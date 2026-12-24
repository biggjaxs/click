"""Roxxe Companion: the background app on your computer (Windows or Mac).

Start it with:  python -m companion
"""
from __future__ import annotations

from click_protocol import winfix as _winfix  # noqa: F401 - dates on Windows (nothing on a Mac)

import asyncio
import logging
import os
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

from PySide6.QtCore import QEvent, Qt, QTimer

from . import config  # noqa: F401 - sets up the path to the shared protocol package
from .config import Settings

log = logging.getLogger("click")
DICTATES = ("darwin", "win32", "linux")  # where the dictation pill works


class App:
    def __init__(self):
        from PySide6.QtWidgets import QApplication

        from .actions import Actions
        from .files import FileService
        from .gui import Bridge, ConfirmPopup, GhostController, Tray
        from .hardware import detect, pick_models
        from .imagegen import ImageGenerator
        from .inference import Inference
        from .platforms import get_platform
        from .screen import ScreenService
        from .server import CompanionServer

        self.qt = _qt_app()
        self.qt.setQuitOnLastWindowClosed(False)
        if sys.platform != "darwin":
            from .gui import orb_icon, pc_words

            self.qt.setWindowIcon(orb_icon())
            pc_words()
        self.qt.setApplicationName("Roxxe")
        if "--selftest" not in sys.argv and not os.environ.get("CLICK_CI_REALSTART"):
            _move_to_applications()   # opened from the download / disk image: offer to install properly
            _finish_install()         # stamp this version with this Mac's own signature (keeps permissions)
        if "--selftest" not in sys.argv and sys.platform == "darwin":
            _close_other_copies()     # any other Roxxe still running (an older version, a leftover): close it
        if _already_running():
            sys.exit(0)  # the running Roxxe was asked to show itself
        if "--selftest" not in sys.argv and sys.platform in ("win32", "linux"):
            _close_other_copies()     # on Windows, opening Roxxe again shows it; only one that no longer answers is closed
        _hide_dock_icon()
        self.settings = Settings()
        self.platform = get_platform()
        self.hardware = detect()
        self.models = pick_models(self.hardware, self.settings)
        from . import aiengine

        aiengine.pick_url(self.settings, self.hardware)  # before anything talks to the AI
        log.info("Hardware: %s -> models %s", self.hardware, self.models)
        self.paused = False
        self.bridge = Bridge()
        self.ghost = GhostController(self.bridge, self.settings, self.platform)
        self.screen = ScreenService(self.platform, self.settings)

        def _hide_self(hide: bool) -> None:  # (from a background thread: ask the screen thread and wait a moment)
            import threading as _th

            ev = _th.Event()
            self.bridge.captureHide.emit(hide, ev)
            ev.wait(0.4)
            if hide:
                time.sleep(0.05)  # let the screen redraw without it

        from . import screen as _screen_mod

        _screen_mod.HIDE_SELF = _hide_self
        self.files = FileService(self.settings)
        self.inference = Inference(self.settings, self.models)
        from . import rest
        from . import callmode as _cm

        _cm.set_slow_pc(self.inference.slow_pc())  # as measured last time
        rest.attach(self.inference)  # Roxxe rests (frees memory) when nobody uses it, and wakes when you come back
        from .engine import EngineManager

        self.engine = EngineManager(self.settings, config.config_dir())
        self.inference.engine = self.engine
        self.imagegen = ImageGenerator(self.models, self.settings)
        self.actions = Actions(self.bridge, self.ghost, self.screen, self.platform, self.settings)
        if sys.platform in ("win32", "linux"):
            from .winskills import WinSkills as Skills
        else:
            from .skills import Skills

        self.skills = Skills(self)
        self.server = CompanionServer(self)
        self._popups = []

        def show_confirm(req):
            popup = ConfirmPopup(req, self.ghost)
            self._popups.append(popup)
            popup.destroyed.connect(lambda *_: self._popups.remove(popup) if popup in self._popups else None)
            popup.show()
            popup.raise_()
            popup.activateWindow()

        self.bridge.confirmRequest.connect(show_confirm)
        self.bridge.notify.connect(self._show_message)
        self.bridge.toggleTile.connect(lambda: self.toggle_ask() if getattr(self, "ask", None) else self.toggle_tile())
        self.bridge.ghostSummon.connect(self.ghost.summon)
        self.tray = Tray(self)
        self.selftest = "--selftest" in sys.argv
        self._start_hotkeys()
        if not self.selftest and not os.environ.get("CLICK_CI_REALSTART"):
            self._ask_permissions_once()
        self.server.start()
        self.tile = None
        self.ask = None
        self.bubble = None
        self.hub = None
        self.busy = 0
        self._setup_thread = None
        _listen_for_reopen(self)
        self.qt.on_link = self._show_for_link  # roxxe://seat/... from the website
        self.qt.applicationStateChanged.connect(self._activated)
        QTimer.singleShot(0, self._start_click)

    # ---- startup: the box part (on this computer or a Pi), then the tile ------------------------------------
    @property
    def mode(self) -> str:
        # Runs on this computer unless a real Roxxe box (Pi) was paired via "Use a Roxxe box".
        return "box" if self.settings.get("mode") == "box" and self.settings.get("box_paired") else "standalone"

    def _start_click(self) -> None:
        try:
            self._start_click_inner()
        except Exception as exc:  # noqa: BLE001 - show the problem instead of silently not opening
            log.exception("Roxxe failed to start")
            if self.tile:
                self.tile.setup.title.setText("Roxxe couldn't start")
                self.tile.setup.sub.setText(f"{exc}\n\nDetails: ~/Library/Application Support/Roxxe/companion.log")
                self.tile.show_setup()
                self.tile.show_tile()
            if self.bubble:
                self.bubble.set_state("error")

    def _start_click_inner(self) -> None:
        from .bubble import LiquidBubble
        from .config import config_dir
        from .tile import Tile

        self.bubble = LiquidBubble(self.settings["cursor"]["color"])
        self.bubble.clicked.connect(self.toggle_ask)
        self.bubble.holdTalk.connect(self.hold_talk)          # hold the orb 3 s: talk; let go: a text answer
        self.bubble.holdRelease.connect(self.hold_talk_done)
        self.bubble.tuck_enabled = bool(self.settings.get("tuck_orb", True))
        self.bubble.keep_out_fn = lambda: any(w is not None and w.isVisible() for w in
                                              (self.ask, self.tile, getattr(self, "_card", None)))
        self.bubble.moved.connect(self._tile_moved)
        self.bubble.set_state("starting")
        url = f"http://{self.settings['pi_host']}"
        self.tile = Tile(url, str(config_dir() / "web"), self.settings["cursor"]["color"])
        if os.environ.get("ROXXE_SELFCHECK"):  # testing only (tools/live): run "Check everything" once Roxxe is up
            QTimer.singleShot(20000, self.check_everything)
        if os.environ.get("ROXXE_OPEN_TILE"):  # testing only (tools/live): open the mini chat once Roxxe is up
            QTimer.singleShot(int(os.environ.get("ROXXE_OPEN_TILE_MS", "9000")), self.toggle_tile)
        self.tile.place_under(self.bubble)
        self._tile_moved()
        if self.mode == "standalone":
            from .standalone import EmbeddedHub

            self.hub = EmbeddedHub(self.settings, self.models["chat"])
            self.hub.start()
            cert = self.hub.ensure_paired(self.server.identity.cert, self.settings["pc_id"], self.settings["pc_name"],
                                          self.settings["port"])
            if cert:
                self.settings.set("pi_cert_pem", cert)
                self.server.restart_tls()
            self.tile.url = self.hub.url
            self.tile.hub = self.hub
        from .quickask import QuickAsk

        self.ask = QuickAsk(self.tile.url, self.settings["cursor"]["color"])
        self.ask.on_spoken = self._after_spoken
        self.tile.typing_elsewhere = lambda: bool(self.ask and self.ask.isVisible())
        # your bots, as mini orbs floating around the big one
        from .botswarm import BotSwarm

        self.swarm = BotSwarm(self.bubble)
        self.swarm.picked.connect(self._talk_to_bot)
        self.bridge.botsChanged.connect(self.swarm.set_bots)
        self.bridge.botState.connect(self.swarm.set_running)
        self.ask.hub_error = lambda: self.hub.last_error if self.hub else ""
        self.ask.speak_enabled = lambda: bool(self.settings.get("speak_answers", False))
        # voice: talk to Roxxe (offline), and lessons you can talk back to
        from .voice import Voice

        self.voice = Voice(config.config_dir())
        self.lesson = {"active": False}
        self.ask.talk.connect(self.talk)
        self.ask.context_fn = self._lesson_context
        self.ask.command_fn = self._typed_lesson_command
        self.ask.stop_fn = self.stop_everything
        self.ask.keep_fn = lambda: bool(self.lesson.get("active"))
        self.bridge.heard.connect(self._on_heard)
        self.bridge.talkNext.connect(self._talk_next)
        self.talking = False  # a talk with Roxxe, like a phone call: it keeps listening after each answer
        # dictation: a small pill at the bottom of the screen; click, talk, click, and clean text is typed (dictate.py)
        from .dictate import DictationPill

        def _wake_brain():
            if self.server.loop:
                asyncio.run_coroutine_threadsafe(self.inference.warm_up(), self.server.loop)

        self.dictation = DictationPill(self.voice, lambda: self.tile.url if self.tile else None, self.settings,
                                       on_start=_wake_brain)
        self.bridge.dictationShown.connect(lambda on: self.dictation.setVisible(on and sys.platform in DICTATES))
        self.opening = False  # True from the start-up animation until the password is in: nothing else shows or starts
        self.bridge.dictationToggle.connect(lambda: None if self.opening else self.dictation.toggle())
        self.bridge.dictationDown.connect(lambda: None if self.opening else self.dictation.key_down())
        self.bridge.dictationUp.connect(self.dictation.key_up)
        self.bridge.dictationQuiet.connect(self.dictation.quiet_cancel)
        self.bridge.dictationCancel.connect(self.dictation.cancel)
        if self.settings.get("dictation_button", True) and not self.selftest and sys.platform in DICTATES:
            QTimer.singleShot(4000, lambda: None if self.opening else self.dictation.show())
        from .wakeword import WakeWord

        self.wakeword = WakeWord(self, config.config_dir())
        self.bridge.checkDone.connect(self._show_check)
        self.bridge.wake.connect(self._woken)
        if self.settings.get("wake_word", False) and not self.selftest:
            self.wakeword.start()
        self.bridge.voiceLevel.connect(self.ask.mic.set_level)
        self.bridge.voiceStatus.connect(self.ask.set_status)
        # rescue mode: offer help when an error pop-up appears
        from .rescue import Watcher

        self.bridge.rescueOffer.connect(self._offer_rescue)
        self.rescue = Watcher(self)
        if not self.selftest:
            self.rescue.start()
        from .recorder import Library, Recorder

        self.recorder = Recorder(self)
        self.library = Library(self.settings.dir)
        from .updater import Updater

        self.updater = Updater(self.settings, self.notify)
        self.bridge.quitNow.connect(self.quit)
        if not self.selftest and sys.platform == "darwin":
            self.screen.start_index()  # keep an up-to-date list of the Dock and menu bar items
        from .brain import Brain

        from .habits import Habits

        self.habits = Habits(self.settings)
        self.brain = Brain(self)
        self.bridge.autoAction.connect(self._auto_action)
        self.bridge.companionOffer.connect(self._companion_offer)
        self.bridge.relaunch.connect(lambda: QTimer.singleShot(2500, self._relaunch))  # time to read what happens next
        if not self.selftest:
            self.brain.start()
        from .screenmem import ScreenMemory

        self.screen_memory = ScreenMemory(self)
        if not self.selftest:
            self.screen_memory.start()
            QTimer.singleShot(45000, self._ask_buddy_once)
            if sys.platform == "darwin":
                QTimer.singleShot(20000, _offer_trash_old_click)  # Click is now Roxxe: offer to bin the old app
        from .calls import CallWatcher
        from .clipboard import ClipboardWatcher
        from .listen import Listener

        self.clipboard = ClipboardWatcher(self)
        if not self.selftest:
            self.clipboard.start()

        self.listener = Listener(self)
        self.calls = CallWatcher(self)
        self.bridge.callOffer.connect(self._call_offer)
        self.bridge.callSummary.connect(self._show_call_summary)
        if not self.selftest:
            self.calls.start()
        own = lambda: [w for w in (self.ask, self.tile, self.bubble) if w is not None and w.isVisible()]  # noqa: E731
        self.ghost.avoid_fn = lambda: [w.frameGeometry() for w in own() if w.windowOpacity() > 0.5]
        self.ghost.own_windows_fn = lambda: [w for w in (self.ask, self.tile) if w is not None]
        self.screen.own_rects = self._own_rects
        self._own_rects_cache = []
        self._cache_timer = QTimer()
        self._cache_timer.timeout.connect(self._refresh_main_thread_caches)
        self._cache_timer.start(250)
        self._refresh_main_thread_caches()
        if not self.selftest:
            for w in (self.ask, self.tile):
                w.winId()
                self.platform.exclude_from_capture(w)
        self.ask.open_full.connect(self._open_full_chat)
        self._started = time.time()
        self._watchdog = QTimer()
        self._watchdog.timeout.connect(self._watch)
        self._watchdog.start(1000)
        # the web engine makes an empty folder inside Roxxe about 15 s after it starts (and could again later):
        # check every 30 s that Roxxe's signature is intact, so macOS keeps recognising it
        self._sealed_timer = QTimer()
        self._sealed_timer.timeout.connect(self._keep_sealed)
        self._sealed_timer.start(30000)
        QTimer.singleShot(12000, self._keep_sealed)
        QTimer.singleShot(17000, self._keep_sealed)
        if not self.selftest:
            QTimer.singleShot(20000, self._check_access)  # every launch (a new version too): can Roxxe really see?
        self._routine_timer = QTimer()  # routines: "every morning at 8 open mail and calendar"
        self._routine_timer.timeout.connect(self._check_routines)
        self._routine_timer.start(30000)
        from .adskip import AdSkipper  # YouTube: press "Skip" on ads the moment it shows (off while paused)

        self._adskip = AdSkipper(enabled=lambda: not self.paused and bool(self.settings.get("skip_youtube_ads", True)))
        if sys.platform == "darwin":  # (it reads the page the Mac's way)
            self._adskip.start()
        if self.selftest:
            QTimer.singleShot(500, self._selftest_check)
            return
        self._warm()
        from . import __version__

        # The welcome shows the first time and once after each update (menu bar > Show the welcome again
        # brings it back any time). Otherwise Roxxe opens straight to the orb and Ask box.
        def go(until: float = 0.0):
            # after the computer starts, the AI engine may still be starting (or nothing started it): wait for it, or Roxxe
            # thought its AI was missing and went back to setup
            if self.settings.get("setup_done") and not self.selftest:
                from . import aiengine

                url = self.settings["ollama_url"]
                if not aiengine.up(url, 0.5) and (not until or time.time() < until):
                    if until or aiengine.start(url):
                        QTimer.singleShot(400, lambda: go(until or time.time() + 60))
                        return
            if self.settings.get("welcome_version") != __version__ or not self.settings.get("setup_done") \
                    or not self._models_present():
                self._onboard()
            else:
                self._normal_launch()
        self._intro_then(go)
        self._update_timer = QTimer()  # Software Update: a quiet daily look for a newer Roxxe
        self._update_timer.timeout.connect(self.updater.maybe_check)
        self._update_timer.start(3600 * 1000)
        if sys.platform != "darwin" and not self.selftest:  # (a Mac's Reminders app does this itself)
            self._due_timer = QTimer()
            self._due_timer.timeout.connect(self._show_due)
            self._due_timer.start(1000)
        QTimer.singleShot(90000, self.updater.maybe_check)

    def _intro_then(self, then) -> None:
        """The start-up animation, every time Roxxe opens. With a sign-in it turns into the password screen."""
        if os.environ.get("ROXXE_NO_INTRO"):
            then()
            return
        self.opening = True

        def opened():
            self.opening = False
            if self.settings.get("dictation_button", True) and sys.platform in DICTATES:
                QTimer.singleShot(900, self.dictation.show)
            then()
        new = self.settings.get("intro_seen_build") != _this_build()
        self.settings.set("intro_seen_build", _this_build())
        from PySide6.QtCore import QPointF

        from . import __version__
        from .intro import show_intro

        name = ""
        try:
            name = str(self.settings.get("user_name") or "").split()[0]
        except Exception:  # noqa: BLE001
            name = ""
        first = not self.settings.get("onboarded")
        line = ("Welcome to Roxxe" if first else
                (f"Welcome back, {name}" if name else "Welcome back") + (f" \u00b7 Roxxe {'.'.join(__version__.split('.')[:2])}" if new else ""))
        target = None
        try:
            g = self.bubble.frameGeometry()
            if g.width() > 0 and (g.x() or g.y()):
                target = QPointF(g.center())
        except Exception:  # noqa: BLE001
            target = None
        self._intro = show_intro(self.settings["cursor"]["color"], line, target, opened, self._sign_in_needed, self._sign_in,
                                  (self._touch_ready, self._touch_unlock))

    def _sign_in_needed(self) -> bool | None:
        """Is Roxxe waiting for a password? None while its hub is still starting. (Runs in the background.)"""
        import httpx

        url = self.tile.url if self.tile else ""
        if not url:
            return None
        return bool(httpx.get(url.rstrip("/") + "/api/company", timeout=1.5).json().get("locked"))

    def _sign_in(self, password: str) -> str:
        """Try the password: "" when it's right, else what to tell them. Never logged or kept."""
        import httpx

        r = httpx.post(self.tile.url.rstrip("/") + "/api/signin", json={"action": "unlock", "password": password}, timeout=8)
        if r.status_code == 200:
            return ""
        return str(r.json().get("detail") or "That password isn't right.")

    def _own_rects(self):
        """Where Roxxe's own windows are (in screen coordinates), so 'find' never points at them.
        Background helpers (finding a button for "show me...") get the copy the main thread keeps: asking Qt or
        macOS about windows from a background thread makes macOS close the app instantly."""
        import threading

        if threading.current_thread() is not threading.main_thread():
            return list(getattr(self, "_own_rects_cache", []))
        return self._compute_own_rects()

    def _refresh_main_thread_caches(self) -> None:
        """A few times a second on the main thread: what background helpers may need about our windows/screens."""
        try:
            self._own_rects_cache = self._compute_own_rects()
        except Exception:  # noqa: BLE001
            pass
        if sys.platform == "darwin":
            from . import macmap

            macmap.refresh_screen_cache()

    def _compute_own_rects(self):
        from .platforms import Rect

        out = []
        for w in (self.ask, self.tile, self.bubble, getattr(self, "onboarding", None)):
            if w is None or not w.isVisible():
                continue
            g = w.frameGeometry()
            for o in self.ghost.overlays:
                sg = o.smap.screen.geometry()
                if sg.intersects(g):
                    sc = o.smap.scale
                    out.append(Rect(int(o.smap.left + (g.x() - sg.x()) * sc), int(o.smap.top + (g.y() - sg.y()) * sc),
                                    int(g.width() * sc), int(g.height() * sc)))
                    break
        return out

    def _show_orb(self) -> None:
        if not self.selftest and not self.bubble.isVisible():
            self.bubble.show()
            self.platform.configure_overlay(self.bubble, click_through=False)  # float above every app, still clickable
            self._tile_moved()

    def _normal_launch(self) -> None:
        """Start: the orb fades in, Roxxe waves hello, Ask Roxxe opens, and any missing permission is
        stated plainly (so Roxxe never fails silently)."""
        self._show_orb()
        self.tile.url and self.tile.show_chat()  # load the full chat in the background, ready when wanted
        # the Ask box stays closed until you click the orb (less in your way)
        QTimer.singleShot(1400, self.ghost.hello)
        if not self.selftest:  # a fortune cookie when you open your computer (start, wake, unlock)
            from .fortune import FortuneOnOpen

            self.fortune = FortuneOnOpen(self)
            self.fortune.watch()
            QTimer.singleShot(7000, self.fortune.show)
        QTimer.singleShot(2500, self._report_permissions)
        QTimer.singleShot(3000, self._ask_for_seat)

    def _ask_for_seat(self, tries: int = 0) -> None:
        """No seat code yet (a new Roxxe, or one set up before codes existed): open the chat window on the code screen.
        Everything already on this Mac stays; Roxxe just needs the code before it works."""
        if self.selftest or not self.tile or not self.tile.url:
            return
        try:
            import httpx

            c = httpx.get(self.tile.url.rstrip("/") + "/api/company", timeout=1.5).json()
        except Exception:  # noqa: BLE001  (the hub is still starting: look again shortly)
            if tries < 10:
                QTimer.singleShot(3000, lambda: self._ask_for_seat(tries + 1))
            return
        if c.get("your_name"):
            self.settings.set("user_name", str(c["your_name"])[:60])  # the start-up animation says hello by name
        if c.get("locked") or c.get("wants_login") and not c.get("needs_seat"):
            log.info("opening the sign-in screen")
            if not self.tile.isVisible():
                self.toggle_tile()
            return
        if c.get("needs_seat"):
            log.info("no seat code yet: opening the code screen")
            if not self.tile.isVisible():
                self.toggle_tile()
            if self.ask:
                self.ask.set_status("Open the full chat to set up Roxxe.")
            self._offer_codes()

    def _show_for_link(self) -> None:
        if not self.opening and self.tile and self.tile.url and not self.tile.isVisible():
            self.toggle_tile()

    def _offer_codes(self) -> None:
        """While the code screen waits: a code from the website's button, or one that was just copied. Only text that is
        exactly a seat code is looked at, and it stops as soon as the seat is in."""
        import sys as _s

        team, hub = _hub_team(), _s.modules.get("app.main")
        if team is None or not getattr(hub, "services", None) or not team.needs_seat(hub.services.db):
            return
        link = _early_link or _link_in(_s.argv)
        if link and not team.offered()["code"]:
            _offer_seat(link, "link")
        try:
            copied = self.qt.clipboard().text()
            if team.seat_in(copied) and team.seat_in(copied) != team.offered()["code"]:
                _offer_seat(copied, "copied")
        except Exception:  # noqa: BLE001
            pass
        QTimer.singleShot(1500, self._offer_codes)

    def _touch_ready(self) -> bool:
        """May the opening screen offer Touch ID? (Runs in the background.)"""
        hub = sys.modules.get("app.main")
        if sys.platform != "darwin" or not getattr(hub, "services", None):
            return False
        from app import login

        return login.touch_ready(hub.services.db)

    def _touch_unlock(self) -> bool:
        """macOS just said the finger is right."""
        from app import login

        return login.unlock_with_touch(sys.modules["app.main"].services.db)

    def _report_permissions(self) -> None:
        problems = self.platform.check_permissions()
        if problems and self.ask:
            self.ask.set_status("Roxxe needs permission: " + " ".join(problems))
            self.notify("Roxxe needs permission to see and point: " + " ".join(problems))

    def check_clicky(self) -> None:
        """Menu bar > Check Roxxe: test everything Roxxe needs and show the results."""
        from PySide6.QtWidgets import QMessageBox

        lines = []

        def ok(cond, good, bad):
            lines.append(("\u2705 " if cond else "\u274c ") + (good if cond else bad))

        problems = self.platform.check_permissions()
        ok(not problems, "Permissions: Screen Recording and Accessibility are on", "Permissions: " + " ".join(problems))
        for label, getter in (("Dock icons", self.platform.dock_items), ("Menu bar items", self.platform.menu_bar_items),
                              ("Desktop icons", self.platform.desktop_items)):
            try:
                n = len(getter())
                ok(n > 0 or label == "Desktop icons", f"{label}: sees {n}", f"{label}: sees none (Accessibility?)")
            except Exception as exc:  # noqa: BLE001
                ok(False, "", f"{label}: error {exc}")
        try:
            img, _, _, _ = self.screen.capture_image("monitor:1", None)
            ok(img.getbbox() is not None, f"Screenshots work ({img.width}x{img.height})", "Screenshots come back blank")
        except Exception as exc:  # noqa: BLE001
            ok(False, "", f"Screenshots fail: {exc}")
        ok(self._models_present(), f"AI engine ready ({self.models['chat']})", "AI engine or model missing (Ollama)")
        ok(bool(self.hub and self.hub.alive()) or self.mode == "box", "Chat part running",
           "Chat part not running: " + (self.hub.last_error if self.hub else ""))
        ok(self.server.pi_connected, "Roxxe is connected to the chat", "Roxxe isn't connected to the chat")
        ok(not self.paused, "Not paused", "Everything is paused (menu bar > Resume)")
        prev = config.config_dir() / "crash-previous.log"
        if prev.exists():
            ok(False, "", f"Roxxe closed unexpectedly before. Details: {prev}")
        self.ghost.summon("This is Roxxe. If you can see me, the cursor works!", True)
        QTimer.singleShot(3500, self.ghost.rest)
        box = QMessageBox()
        box.setWindowTitle("Check Roxxe")
        box.setText("\n".join(lines))
        box.setInformativeText("Take a screenshot of this and send it if something has a \u274c.")
        box.exec()

    def _open_full_chat(self) -> None:
        """Small chat -> Full chat: the same conversation opens there, even while the answer is still coming in."""
        from . import rest as _rest; _rest.wake("you opened Roxxe")  # noqa: E702
        conv = getattr(self.ask, "conversation_id", None)
        self.ask.hide()
        if not self.tile.isVisible():
            self.toggle_tile()
        self.tile.open_conversation(conv)

    def _auto_action(self, act: dict) -> None:
        """A small, safe thing the brain decided to just do: do it, say so (\u201cundo that\u201d reverses it)."""
        self._self_shown = time.time()
        if self.paused or not self.server.loop:
            return

        async def go():
            try:
                await self.skills.run({"plan": act["plan"], "summary": act.get("say", "")[:80], "preapproved": True})
                self.bridge.companionOffer.emit({"kind": "auto", "say": act["say"], "label": "Undo", "undo": True,
                                                 "question": "undo that", "info": True})
            except Exception as exc:  # noqa: BLE001
                log.info("auto action skipped: %s", exc)
        asyncio.run_coroutine_threadsafe(go(), self.server.loop)

    def _call_offer(self, call_app: str) -> None:
        """A call started: ask (every call) whether to summarize it. Nothing is heard unless they say yes."""
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QMessageBox

        box = QMessageBox()
        box.setWindowTitle("Summarize this call?")
        box.setText(f"Want Roxxe to summarize this {call_app} call when it ends (key points, decisions, to-dos)?")
        box.setInformativeText("Make sure everyone on the call is OK with it. Roxxe listens through the microphone, "
                               "turns the talk into text on this Mac and keeps only the summary: the sound is never "
                               "saved. (With headphones it only hears your side.)")
        yes = box.addButton("Yes, summarize it", QMessageBox.ButtonRole.AcceptRole)
        kw = self.calls.keywords()
        only = box.addButton("Just ding me", QMessageBox.ButtonRole.ActionRole) if kw else None
        if kw:
            box.setInformativeText(box.informativeText() + f"\n\n\U0001F514 I'll also ding you when I hear: {', '.join(kw[:8])}.")
        box.addButton("Not this time", QMessageBox.ButtonRole.RejectRole)
        never = box.addButton("Stop asking", QMessageBox.ButtonRole.DestructiveRole)
        box.setWindowFlag(Qt.WindowStaysOnTopHint, True)

        def done(_r=None):
            if box.clickedButton() is yes:
                if not (self.voice and self.voice.model_ready()):
                    self.notify("Roxxe's speech model isn't downloaded yet: talk to Roxxe once (mic button) and try "
                                "again next call.")
                    return
                self.calls.begin()
                self.notify("Roxxe is listening to summarize this call. Menu bar > Stop and summarize this call "
                            "to finish early.")
            elif only is not None and box.clickedButton() is only:
                if not (self.voice and self.voice.model_ready()):
                    self.notify("Roxxe's speech model isn't downloaded yet: talk to Roxxe once (mic button) first.")
                    return
                self.calls.begin(alerts_only=True)
                self.notify("Listening only for your keywords in this call (nothing is saved).")
            elif box.clickedButton() is never:
                self.settings.set("call_summaries", False)
                try:
                    self.tray.calls_action.setChecked(False)
                except Exception:  # noqa: BLE001
                    pass
        box.finished.connect(done)
        box.open()  # not blocking: the call goes on
        self._call_box = box

    def _show_call_summary(self, text: str) -> None:
        self.notify("Your call summary is ready (it's in Roxxe's chat and memory).")
        if self.ask:
            try:
                self.ask.show_message(text) if hasattr(self.ask, "show_message") else None
            except Exception:  # noqa: BLE001
                pass

    def _ask_buddy_once(self) -> None:
        """Once (after setup): ask if Roxxe may be a computer buddy that remembers what you look at."""
        if self.settings.get("buddy_asked") or not self.settings.get("onboarded") or self.paused:
            return
        if self.settings.get("screen_memory"):
            self.settings.set("buddy_asked", True)  # already on
            return
        from PySide6.QtWidgets import QMessageBox

        self.settings.set("buddy_asked", True)
        box = QMessageBox()
        box.setWindowTitle("Let Roxxe remember for you?")
        box.setText("Roxxe can be your computer buddy: it remembers the websites, prices, files and projects you "
                    "look at, so later you can ask things like \u201chow much were those headphones on Amazon?\u201d or "
                    "\u201cwhat was I working on yesterday?\u201d")
        box.setInformativeText("Everything stays encrypted on this Mac and is never sent anywhere. Banking and password "
                               "apps are never looked at, and card numbers or passwords are never saved. You can pause "
                               "or turn it off any time in the menu bar (\u201cRemember what I see\u201d).")
        yes = box.addButton("Yes, remember for me", QMessageBox.ButtonRole.AcceptRole)
        box.addButton("Not now", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        if box.clickedButton() is yes:
            self.settings.set("screen_memory", True)
            try:
                self.tray.memory_action.setChecked(True)
            except Exception:  # noqa: BLE001
                pass
            self.notify("Roxxe will remember what you look at. Ask me about it any time.")

    def _keep_sealed(self) -> None:
        removed = keep_bundle_sealed()
        if removed:
            log.warning("took out leftovers that would break Roxxe's signature (and Mac permissions): %s", removed)

    def _ask_permissions_once(self) -> None:
        """Let macOS show its own permission prompts only when something is missing, and only once per version of
        Roxxe (they used to pop up on every start). After that, Settings > Mac permissions is the place."""
        try:
            access = self.platform.all_access()
        except Exception:  # noqa: BLE001
            access = {}
        if all(access.get(k, True) for k in ("screen", "read")):
            return
        build = _this_build()
        if self.settings.get("permissions_asked") == build:
            return
        self.settings.set("permissions_asked", build)
        self.platform.request_permissions()

    def _relaunch(self) -> None:
        """Quit and open Roxxe again (macOS applies a new Screen Recording answer only to a fresh start)."""
        if sys.platform in ("win32", "linux"):
            from .pcsys import system

            if getattr(sys, "frozen", False):
                system.reopen_after_quit()
                QTimer.singleShot(200, self.quit)
            return
        me = _bundle_path()
        if not me:
            return
        subprocess.Popen(["/bin/sh", "-c", f'while kill -0 {os.getpid()} 2>/dev/null; do sleep 0.3; done; open "{me}"'],
                         start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        QTimer.singleShot(200, self.quit)

    # Input Monitoring isn't listed: Roxxe's shortcuts use AppKit's key monitor, which needs Accessibility (Apple's docs)
    # and nothing else. A switch flipped by hand in Input Monitoring is also saved for one exact build only, so asking
    # for it meant asking again after every update.
    PERMISSIONS = (  # key, name in System Settings, what it's for
        ("screen", "Screen Recording", "see your screen and read your homework"),
        ("read", "Accessibility", "read apps and point things out"),
        ("mic", "Microphone", "hear you when you talk to it"),
    )

    def _check_access(self) -> None:
        """Every start, including the first start of a new version: ask macOS whether each permission Roxxe uses is
        really on (Screen Recording, Accessibility, Input Monitoring, Microphone). If not, say which, and help."""
        if not self.settings.get("onboarded") or getattr(self, "_access_box", None) is not None:
            return
        try:
            access = self.platform.all_access()
        except Exception:  # noqa: BLE001
            return
        missing = [(k, n, why) for k, n, why in self.PERMISSIONS if not access.get(k, True)]
        log.info("Mac permissions on start: %s", "all on" if not missing else "missing " + ", ".join(n for _, n, _ in missing))
        if not missing:
            return
        from PySide6.QtWidgets import QMessageBox

        names = [n for _, n, _ in missing]
        seen_key = f"{_this_build()}:{','.join(sorted(k for k, _, _ in missing))}"
        if self.settings.get("permission_box_seen") == seen_key:
            return  # already told you for this version: Settings > Mac permissions has it any time, no nagging
        self.settings.set("permission_box_seen", seen_key)
        box = QMessageBox()
        box.setWindowTitle("Roxxe needs a permission" if len(missing) == 1 else "Roxxe needs some permissions")
        box.setText("macOS has these switched off for Roxxe:\n\n"
                    + "\n".join(f"•  {n}: so Roxxe can {why}" for _, n, why in missing))
        box.setInformativeText("1. Press Open Settings and switch Roxxe on"
                               + (" (do it on each page: the next one opens after you press Open Settings again)"
                                  if len(missing) > 1 else "")
                               + ". If System Settings was already open, quit it first with ⌘Q, or it can show an "
                               "old, out-of-date list.\n"
                               "2. Press Restart Roxxe (macOS only applies them after a restart).\n\n"
                               "You can check them any time in Roxxe's Settings > Mac permissions.\n\n"
                               "Roxxe looks switched on but this box keeps coming back? Press Fix it: it clears "
                               "Roxxe's own old entries (nothing else), then switch Roxxe on again.")
        open_btn = box.addButton("Open Settings", QMessageBox.ButtonRole.AcceptRole)
        restart_btn = box.addButton("Restart Roxxe", QMessageBox.ButtonRole.ActionRole)
        fix_btn = box.addButton("Fix it", QMessageBox.ButtonRole.ActionRole)
        box.addButton("Later", QMessageBox.ButtonRole.RejectRole)
        box.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        self._access_box = box
        pages = [k for k, _, _ in missing]
        broken = list(pages)

        def done(_r=None):
            clicked = box.clickedButton()
            self._access_box = None
            if clicked is fix_btn:
                ok = self.platform.reset_own_permissions(broken)
                log.info("cleared Roxxe's old permission entries: %s", ok)
                self.platform.request_permissions()  # macOS asks again, for this version
                self.platform.open_privacy_settings(pages[0])
            elif clicked is open_btn:
                self.platform.open_privacy_settings(pages.pop(0))
                if pages:  # more pages to visit: bring the box back for the next one
                    QTimer.singleShot(400, lambda: (box.show(), setattr(self, "_access_box", box)))
            elif clicked is restart_btn:
                self._relaunch()
            log.info("permission box: %s (%s)", clicked.text() if clicked else "closed", ", ".join(names))

        box.finished.connect(done)
        box.show()

    def check_everything(self) -> None:
        """Menu bar > Check everything: test each part of Roxxe for real and save a report to send."""
        from . import selfcheck

        if getattr(self, "_checking", False):
            return
        self._checking = True
        self.bridge.voiceStatus.emit("Checking everything (about a minute)…")

        def work():
            try:
                lines, path = selfcheck.run(self)
            except Exception as exc:  # noqa: BLE001
                lines, path = [f"{selfcheck.BAD} The check itself failed: {exc}"], None
            finally:
                self._checking = False
            self.bridge.checkDone.emit((lines, path))

        threading.Thread(target=work, name="click-check", daemon=True).start()

    def _show_check(self, result) -> None:
        from PySide6.QtWidgets import QMessageBox

        from . import selfcheck

        lines, path = result
        box = QMessageBox()
        box.setWindowTitle("Check everything")
        box.setText(selfcheck.summary(lines) + "\n\n" + "\n".join(lines))
        if path:
            box.setInformativeText("The report is saved as “Roxxe check.txt”. Press Show report to find it, "
                                   "then send it if something has a ❌. It has nothing personal in it.")
            show = box.addButton("Show report", QMessageBox.ButtonRole.ActionRole)
        box.addButton(QMessageBox.StandardButton.Ok)
        box.exec()
        if path and box.clickedButton() is show and sys.platform == "darwin":
            subprocess.Popen(["open", "-R", str(path)])

    def _warm(self) -> None:
        """Load the AI model into memory now, so the first question doesn't wait for it. If Smart mode's
        bigger model isn't here yet, fetch it quietly in the background (Roxxe works normally meanwhile)."""
        if self.server.loop:
            fut = asyncio.run_coroutine_threadsafe(self.inference.warm_up(), self.server.loop)
            fut.add_done_callback(lambda _f: self._maybe_get_smart())
        if self.settings.get("click_engine", False) and not self.selftest:
            self.engine.start(lambda text: self.bridge.voiceStatus.emit(text))

    def _check_routines(self, now=None) -> list:
        """Run any routine that's due (once a day, up to an hour late if the Mac was asleep). Returns what ran."""
        import datetime as _dt

        if self.paused or not self.ask or self.selftest:
            return []
        now = now or _dt.datetime.now()
        today = now.strftime("%Y-%m-%d")
        ran, changed = [], False
        routines = list(self.settings.get("routines") or [])
        for r in routines:
            h, m = (int(x) for x in r.get("time", "09:00").split(":"))
            due = now.replace(hour=h, minute=m, second=0, microsecond=0)
            if now.weekday() not in r.get("days", range(7)) or r.get("last") == today:
                continue
            if due <= now <= due + _dt.timedelta(hours=1):
                if self.ask.send_text(r["text"], routine=True):
                    r["last"], changed = today, True
                    ran.append(r["text"])
                    self.notify(f"Your {r.get('when_text', 'daily')} routine: {r['text']}")
        if changed:
            self.settings.set("routines", routines)
        return ran

    def add_trained_model(self) -> None:
        """Menu bar > Use a trained model…: the folder from tools/training/train_click_planner.ipynb becomes the model
        Roxxe uses to understand requests (it stays as fast as before, and understands more)."""
        import shutil
        import subprocess as _sp

        from PySide6.QtWidgets import QFileDialog

        folder = QFileDialog.getExistingDirectory(None, "Choose the click-planner folder", str(Path.home() / "Downloads"))
        if not folder:
            return
        if not (Path(folder) / "Modelfile").exists() or not list(Path(folder).glob("*.gguf")):
            self.notify("That folder doesn't look like a trained Roxxe model (it needs click-planner.gguf and a "
                        "Modelfile; train it again with the newest notebook).")
            return
        exe = shutil.which("ollama") or next((p for p in ("/usr/local/bin/ollama", "/opt/homebrew/bin/ollama",
                                                          "/Applications/Ollama.app/Contents/Resources/ollama")
                                              if Path(p).exists()), None)
        if not exe:
            self.notify("Ollama isn't installed, so the trained model can't be added yet.")
            return

        def work():
            self.bridge.voiceStatus.emit("Setting up the trained model (a few minutes)…")
            r = _sp.run([exe, "create", "click-planner", "-f", "Modelfile"], cwd=folder, capture_output=True, text=True)
            if r.returncode != 0:
                self.bridge.voiceStatus.emit(f"Couldn't add the trained model: {(r.stderr or r.stdout)[-160:]}")
                return
            self.settings.set("planner_model", "click-planner")
            if self.server.loop:
                asyncio.run_coroutine_threadsafe(self.inference.refresh_installed(), self.server.loop)
            self.bridge.voiceStatus.emit("Trained model added: Roxxe now uses it to understand requests.")

        threading.Thread(target=work, name="click-add-model", daemon=True).start()

    def set_wake_word(self, on: bool) -> None:
        """Menu bar > Listen for "Hey Roxxe"."""
        self.settings.set("wake_word", bool(on))
        if on:
            self.wakeword.start()
            self.bridge.voiceStatus.emit("Say \u201cHey Roxxe\u201d any time. Everything stays on this Mac.")
        else:
            self.wakeword.stop()

    def _woken(self) -> None:
        """"Hey Roxxe": a little hello, then listen for the question."""
        if self.voice.recording:
            return
        self.bridge.narrate.emit("I'm listening…")
        self.talk()

    def set_click_engine(self, on: bool) -> None:
        """Menu bar > Use Roxxe Engine (beta)."""
        self.settings.set("click_engine", bool(on))
        if on:
            self.engine.start(lambda text: self.bridge.voiceStatus.emit(text))
        else:
            self.engine.stop()
            self.bridge.voiceStatus.emit("Roxxe Engine is off: answers use Ollama again.")

    def set_big_brain(self, on: bool) -> None:
        """Menu bar > Use the big brain. It's a 22 GB download, so Roxxe never fetches it by itself."""
        from .hardware import BIG_BRAIN, BIG_BRAIN_RAM_GB

        self.settings.set("big_brain", bool(on))
        if not on:
            self.bridge.voiceStatus.emit("The big brain is off: Roxxe uses its usual quick brains again.")
        elif BIG_BRAIN not in getattr(self.inference, "_installed", set()):
            self.bridge.voiceStatus.emit("The big brain isn't downloaded on this computer, so Roxxe keeps using its usual ones.")
        elif (self.hardware.get("ram_gb") or 0) < BIG_BRAIN_RAM_GB:
            self.bridge.voiceStatus.emit("The big brain is on, but this computer may not have enough memory for it.")
        else:
            self.bridge.voiceStatus.emit("The big brain is on. The first answer takes a few minutes while it loads.")
        self.settings_changed()
        if self.server.loop:
            asyncio.run_coroutine_threadsafe(self.inference.warm_up(), self.server.loop)

    def _maybe_get_medium(self) -> None:
        """The rest of Roxxe's brains (facts and puzzles, then pictures) download quietly once. Roxxe works meanwhile, and the
        downloads step aside while somebody is using it. A slow computer never gets the mid-size one: it would keep people waiting."""
        inf = self.inference
        if self.selftest or getattr(self, "_medium_downloading", False):
            return
        self._medium_downloading = True

        def work():
            try:
                if inf.slow_pc():  # it may just have been busy that time: look again once nobody is using it
                    while rest.idle_s() < 180:
                        time.sleep(30)
                    inf.measure_speed()
                for which in ("medium", "vision"):
                    if inf.has(which) or which == "medium" and inf.slow_pc():
                        continue
                    if inf.download_smart(which=which, polite=True) and which == "medium" and self.server.loop:
                        asyncio.run_coroutine_threadsafe(inf.warm_up(), self.server.loop)
            finally:
                self._medium_downloading = False

        threading.Thread(target=work, name="click-medium-download", daemon=True).start()

    def _maybe_get_smart(self) -> None:
        self._maybe_get_medium()
        inf = self.inference
        smart = self.models.get("smart")
        if self.selftest or not smart or smart == self.models["chat"] or not self.settings.get("smart_mode", False) \
                or inf.smart_model() or getattr(self, "_smart_downloading", False):
            return
        self._smart_downloading = True

        def work():
            shown = {"pct": -10}

            def progress(pct):
                if pct >= shown["pct"] + 10:  # an occasional, quiet note
                    shown["pct"] = pct
                    self.bridge.voiceStatus.emit(f"Getting Smart mode ready in the background… {pct}%")
            ok = inf.download_smart(progress)
            self._smart_downloading = False
            if ok:
                self.bridge.voiceStatus.emit("Smart mode is ready: Roxxe now understands you better.")
                if self.server.loop:
                    asyncio.run_coroutine_threadsafe(inf.warm_up(), self.server.loop)

        threading.Thread(target=work, name="click-smart-download", daemon=True).start()

    def _onboard(self) -> None:
        """First launch: a short guided welcome; setup runs in the background meanwhile."""
        from . import removal
        from .onboarding import Onboarding
        from .setup import mac_permission_rows, run_setup
        from .tile import SetupView

        view = SetupView()
        self.onboarding = Onboarding(self.settings["cursor"]["color"], view,
                                     lambda: mac_permission_rows(self.platform),
                                     hub_url_fn=lambda: self.tile.url if self.tile else None, quit_fn=self.quit,
                                     remove_fn=self._remove_me if removal.can_remove() else None,
                                     removes_data=not self.settings.get("onboarded"), invite_fn=_opened_invite)
        self.onboarding.show_cursor.connect(self.ghost.demo)

        def setup_done(ok: bool, message: str):
            if ok:
                self.settings.set("setup_done", True)
                view.title.setText("Ready")
                view.sub.setText("Roxxe's brain is downloaded and loaded.")
            else:
                view.title.setText("Setup needs a hand")
                view.sub.setText(message)
                view.cont.setText("Try again")
                view.cont.show()
            self.onboarding.set_setup_done(ok)

        def start():
            models = [self.models["chat"]]  # enough to start; the others follow by themselves (_maybe_get_extras)
            view.cont.hide()
            view.title.setText("Setting up Roxxe")
            view.sub.setText("This happens once. Roxxe downloads its AI so everything runs privately on this computer.")
            self._setup_thread = run_setup(view, self.settings["ollama_url"], models, setup_done)

        view.continue_clicked.connect(start)  # "Try again" (connected once: each failure used to add another setup on top)

        def finished():
            from . import __version__

            self.settings.set("onboarded", True)
            self.settings.set("welcome_version", __version__)
            self._normal_launch()

        self.onboarding.finished.connect(finished)
        self.onboarding.show()
        self.onboarding.raise_()
        self.onboarding.activateWindow()
        if self.settings.get("setup_done") and self._models_present():
            setup_done(True, "")  # already set up: nothing to download, Skip works at once
            self._show_orb()
        else:
            start()

    def _after_hub_start(self) -> None:
        cert = self.hub.ensure_paired(self.server.identity.cert, self.settings["pc_id"], self.settings["pc_name"],
                                      self.settings["port"])
        if cert:
            self.settings.set("pi_cert_pem", cert)
            self.server.restart_tls()
        if self.tile.url != self.hub.url:
            self.tile.url = self.hub.url
            self.ask.link.url = self.hub.url.replace("http://", "ws://") + "/ws"
        if self.tile.isVisible():
            self.tile.show_chat()

    def _heal_link(self) -> None:
        """The chat part must be connected to this computer part. If it isn't after ~25 seconds, fix it:
        close any other Roxxe that holds the connection point and pair the two parts again."""
        if self.mode != "standalone" or not self.hub or self.paused or self.selftest:
            return
        now = time.time()
        if self.server.pi_connected:
            self._unlinked_since = None
            return
        if not getattr(self, "_unlinked_since", None):
            self._unlinked_since = now
        if now - self._unlinked_since < 15 or now - getattr(self, "_last_heal", 0) < 30 \
                or getattr(self, "_healing", False):
            return
        self._last_heal, self._healing = now, True

        def heal():
            import httpx

            try:
                try:
                    reason = httpx.get(f"{self.hub.url}/api/status", timeout=5).json()["pc"].get("last_error", "")
                except Exception as exc:  # noqa: BLE001
                    reason = f"chat part not answering: {exc}"
                log.warning("Chat isn't connected to Roxxe (%s); repairing the link", reason or "no reason given")
                self._link_problem = reason
                _close_other_copies()
                self.settings.set("standalone_paired", False)
                cert = self.hub.ensure_paired(self.server.identity.cert, self.settings["pc_id"],
                                              self.settings["pc_name"], self.settings["port"])
                if cert:
                    self.settings.set("pi_cert_pem", cert)
                self.server.restart_tls()
            except Exception:  # noqa: BLE001
                log.exception("link repair failed")
            finally:
                self._healing = False

        threading.Thread(target=heal, name="click-heal", daemon=True).start()

    def _update_status(self) -> None:
        """Header shows the truth: Ready / Starting / Paused, plus how much memory the AI is using."""
        import httpx

        if self.paused:
            self.tile.header.set_status("Paused", "#a1a1aa")
            return
        if not self.server.pi_connected:
            waited = time.time() - (getattr(self, "_unlinked_since", None) or time.time())
            self.tile.header.set_status("Starting…" if waited < 15 else "Reconnecting…", "#a1a1aa")
            return
        gb = 0.0
        try:
            ps = httpx.get(f"{self.settings['ollama_url']}/api/ps", timeout=1).json().get("models", [])
            gb = sum(m.get("size", 0) for m in ps) / 1e9
        except Exception:  # noqa: BLE001
            pass
        self.tile.header.set_status(f"Ready · AI using {gb:.1f} GB" if gb else "Ready", "#16a34a")

    def toggle_ask(self) -> None:
        """Clicking the orb opens the Ask panel (or the setup screen until Roxxe is ready)."""
        from . import rest as _rest; _rest.wake("you opened Roxxe")  # noqa: E702
        if not self.settings.get("setup_done") and self.tile:
            self.toggle_tile()
            return
        if self.tile and self.tile.isVisible():
            self.tile.hide_tile()
        self.ask.toggle(self.bubble)

    def _talk_to_bot(self, bot: dict) -> None:
        """A mini bot orb was clicked: open the Ask box ready to talk to that bot."""
        if not self.ask:
            return
        if not self.ask.isVisible():
            self.ask.toggle(self.bubble)
        if bot.get("conversation_id"):  # its own chat: everything typed goes to the bot
            self.ask.talk_to(bot["conversation_id"], str(bot.get("name", "")).strip())
            self.ask.input.clear()
        else:
            self.ask.input.setText(f"@{bot.get('name', '')} ")
        self.ask.input.setFocus()
        self.ask.input.end(False)

    def toggle_tile(self) -> None:
        from . import rest as _rest; _rest.wake("you opened Roxxe")  # noqa: E702
        if not self.tile:
            return
        if self.tile.isVisible():
            self.tile.hide_tile()
        else:
            self.tile.place_under(self.bubble)
            self.tile.show_tile()
            if self.tile.stack.currentWidget() is not self.tile.web and self.settings.get("setup_done"):
                self.tile.show_chat()

    def _watch(self) -> None:
        """Every second: keep the chat part alive and keep the bubble's mood in sync."""
        if self.hub and not self.hub.alive():
            self.bubble.set_state("error")
            now = time.time()
            if now - getattr(self, "_last_restart", 0) < min(60, 5 * (self.hub.failures + 1)):
                return  # back off: don't hammer a failing start
            self._last_restart = now
            self.hub.restart()
            if self.hub.alive():
                self._after_hub_start()
            return
        self._tick = getattr(self, "_tick", 0) + 1
        self._heal_link()
        if self._tick % 5 == 1 and self.tile:
            self._update_status()
        if self.paused:
            self.bubble.set_state("paused")
        elif self.ghost.flags.get("control"):
            self.bubble.set_state("acting")
        elif self.busy > 0:
            self.bubble.set_state("thinking")
        elif not self.server.pi_connected:
            self.bubble.set_state("starting")
        else:
            self.bubble.set_state("idle")

    def _models_present(self) -> bool:
        import httpx

        try:
            tags = httpx.get(f"{self.settings['ollama_url']}/api/tags", timeout=2).json().get("models", [])
        except Exception:  # noqa: BLE001
            return False
        names = {m["name"] for m in tags} | {m["name"].removesuffix(":latest") for m in tags}
        return self.models["chat"] in names

    def _run_setup(self) -> None:
        from .setup import mac_permission_rows, run_setup

        view = self.tile.setup
        self.tile.show_setup()
        self.tile.header.set_status("Setting up…")

        def done(ok: bool, message: str):
            if not ok:
                view.title.setText("Setup needs a hand")
                view.sub.setText(message)
                view.cont.setText("Try again")
                view.cont.show()
                self._on_continue(self._run_setup)
                return
            self.settings.set("setup_done", True)
            view.title.setText("Roxxe is ready")
            view.sub.setText("Everything runs privately on this computer.")
            rows = mac_permission_rows(self.platform)
            view.show_permissions(rows)
            if rows and not all(r[2] for r in rows):
                view.sub.setText("Turn on Roxxe in each list below. If you just turned one on, press Check again; "
                                 "if it still shows as off, quit Roxxe from the menu bar and open it again "
                                 "(macOS only notices some permissions after a restart).")
                view.add_recheck(lambda: view.show_permissions(mac_permission_rows(self.platform)))
            view.cont.setText("Start using Roxxe")
            view.cont.show()
            self._on_continue(self._finish_setup)
            if not rows or all(r[2] for r in rows):
                self._finish_setup()

        view.cont.hide()
        models = [self.models["chat"]]
        self._setup_thread = run_setup(view, self.settings["ollama_url"], models, done)

    def _activated(self, state) -> None:
        """Opening Roxxe from Applications/Spotlight while it's running brings it back."""
        from PySide6.QtCore import Qt as _Qt

        if self.opening:  # the password screen is up: that's what they came for
            return
        if state == _Qt.ApplicationActive and self.bubble and not self.selftest and self.settings.get("onboarded"):
            self._show_orb()
            self.bubble.raise_()
            # Clicking Roxxe in Applications/Dock/Spotlight while it runs brings Ask Roxxe back. Wait a moment
            # first: grabbing the orb (or clicking any of Roxxe's own windows) also makes Roxxe the active app,
            # and that must not open the chat (the orb's own click decides that).
            QTimer.singleShot(300, self._activated_open)

    def _clicked_own_window(self) -> bool:
        """Did Roxxe just become active because you pressed one of its own windows (the orb, a card…)?"""
        from PySide6.QtCore import Qt as _Qt
        from PySide6.QtWidgets import QApplication

        if QApplication.mouseButtons() != _Qt.NoButton:
            return True  # still holding the mouse on something of Roxxe's (e.g. dragging the orb)
        return time.time() - getattr(self.bubble, "last_press", 0) < 1.0

    def _activated_open(self) -> None:
        if self._clicked_own_window():
            return
        if self.settings.get("onboarded") and self.ask and not self.ask.isVisible() \
                and not (self.tile and self.tile.isVisible()) and time.time() - getattr(self, "_started", 0) > 3 \
                and time.time() - getattr(self, "_self_shown", 0) > 8 and not self._card_showing():
            self.ask.toggle(self.bubble)

    def _on_continue(self, fn) -> None:
        view = self.tile.setup
        if getattr(self, "_continue_fn", None):
            view.continue_clicked.disconnect(self._continue_fn)
        self._continue_fn = fn
        view.continue_clicked.connect(fn)

    def _finish_setup(self) -> None:
        self.settings.set("setup_done", True)
        self.tile.show_chat()
        QTimer.singleShot(1200, self.ghost.demo)  # show the cursor once so you know what to look for

    def _tile_moved(self) -> None:
        """The cursor appears from the tile, so its movement is easy to follow."""
        if not self.bubble:
            return
        g0 = (self.bubble.home_geometry() if hasattr(self.bubble, 'home_geometry') else self.bubble.frameGeometry())
        from PySide6.QtCore import QPoint

        pos = QPoint(g0.left() - 26, g0.center().y() - 6)  # dock: just left of the orb
        for o in self.ghost.overlays:
            g = o.smap.screen.geometry()
            if g.contains(pos):
                lx, ly = pos.x() - g.x(), pos.y() - g.y()
                self.ghost.set_home(o.smap.left + lx * o.smap.scale, o.smap.top + ly * o.smap.scale)
                return

    def _selftest_ui(self) -> None:
        """Load the real chat page in the real chat window; report whether it displays."""
        def done(ok):
            print("SELFTEST UI", "OK" if ok else "FAILED", flush=True)
            self.qt.exit(0 if ok else 3)

        self.tile.web.loadFinished.connect(done)
        self.tile._want_chat = False
        self.tile.web.setUrl(__import__("PySide6.QtCore", fromlist=["QUrl"]).QUrl(self.tile.url + "/?tile=1"))
        QTimer.singleShot(60000, lambda: done(False))

    def _selftest_check(self, tries: int = 0) -> None:
        """Used by the automatic Mac build to prove the app starts: hub up + link connected."""
        import httpx

        try:
            st = httpx.get(f"{self.tile.url}/api/status", timeout=2).json()
            if st["pc"]["connected"]:
                if sys.platform in DICTATES:  # everything voice needs must be inside the app
                    try:
                        import sounddevice  # noqa: F401  (the microphone library must load inside the app)

                        from .voice import engine_path

                        print("SELFTEST VOICE", "OK" if engine_path() else "NO ENGINE", flush=True)
                        try:
                            from click_engine.model import lib as _engine_lib

                            _engine_lib()
                            print("SELFTEST ENGINE OK", flush=True)
                        except Exception as exc:  # noqa: BLE001
                            print("SELFTEST ENGINE MISSING", exc, flush=True)
                    except Exception as exc:  # noqa: BLE001
                        print("SELFTEST VOICE FAILED", exc, flush=True)
                up = self.updater.check()  # (only a note: the page may be busy)
                print("SELFTEST UPDATE", "OK" if up.get("state") in ("available", "current") else up.get("error"), flush=True)
                print("SELFTEST OK", st["pc"]["pc_name"], flush=True)
                if "--ui" in sys.argv:
                    self._selftest_ui()
                    return
                self.qt.exit(0)
                return
        except Exception as exc:  # noqa: BLE001
            log.info("selftest waiting: %s", exc)
        if tries > 150:
            print("SELFTEST FAILED", flush=True)
            self.qt.exit(1)
            return
        QTimer.singleShot(500, lambda: self._selftest_check(tries + 1))

    # ---- status & events -------------------------------------------------------------------------------
    def _show_message(self, text: str):
        from PySide6.QtWidgets import QSystemTrayIcon

        if sys.platform == "darwin":
            self.tray.icon.showMessage("Roxxe", text, QSystemTrayIcon.Information, 6000)
        elif (text, time.time() // 20) != getattr(self, "_last_balloon", None):  # the same words twice in a row: once
            self._last_balloon = (text, time.time() // 20)
            self.tray.icon.showMessage("Roxxe", text, self.tray.icon.icon(), 6000)  # Roxxe's own icon, not a blue "i"

    def news_cmd(self, text: str) -> None:
        """Menu bar > News alerts: pass it to the brain (it answers with a notification)."""
        try:
            self.server.send_event_threadsafe("system", "news_cmd", {"text": text})
        except Exception as exc:  # noqa: BLE001
            log.info("news command failed: %s", exc)

    def notify(self, text: str) -> None:
        from .cards import no_emoji

        self._self_shown = time.time()
        self.bridge.notify.emit(_winfix.say(no_emoji(text)))

    def on_pi_connection(self, connected: bool) -> None:
        if self.mode == "box":
            self.notify("Connected to your Roxxe box." if connected else "The Roxxe box disconnected.")
        if not connected:
            self.bridge.indicator.emit("watch", False)

    def on_pi_event(self, service: str, action: str, payload: dict) -> None:
        if (service, action) == ("system", "settings"):
            cursor = self.settings["cursor"]
            for src, dst in (("cursor_color", "color"), ("cursor_style", "style"), ("cursor_label", "label")):
                if payload.get(src):
                    cursor[dst] = payload[src]
            self.settings.set("cursor", cursor)
            if payload.get("dictation_shortcut") in ("ctrl_opt_space", "ctrl_opt_d", "right_option", "fn", "custom", "off"):
                self.settings.set("dictation_shortcut", payload["dictation_shortcut"])
            if isinstance(payload.get("dictation_custom"), dict):
                self.settings.set("dictation_custom", payload["dictation_custom"])
            if "dictation_button" in payload and getattr(self, "dictation", None) is not None:
                on = bool(payload["dictation_button"])
                self.settings.set("dictation_button", on)
                self.bridge.dictationShown.emit(on and not self.selftest)
            if "hidden_patterns" in payload:  # Roxxe for Business: hidden personal features aren't suggested
                self.settings.set("hidden_requests", [str(p) for p in payload.get("hidden_patterns") or []])
            self.bridge.styleChanged.emit()
            self.bridge.indicator.emit("watch", bool(payload.get("watch_mode")) and not payload.get("paused"))
            self._set_paused(bool(payload.get("paused")), from_pi=True)
        elif (service, action) == ("cursor", "rest"):
            self.bridge.ghostRest.emit()
        elif (service, action) == ("cursor", "narrate"):
            self.bridge.narrate.emit(str(payload.get("text", ""))[:160])
        elif (service, action) == ("system", "pause"):
            self._set_paused(bool(payload.get("paused")), from_pi=True)
        elif (service, action) == ("system", "stop_all"):
            self.stop_everything(from_pi=True)
        elif (service, action) == ("system", "call_summary_ready"):
            self.bridge.callSummary.emit(str(payload.get("text", ""))[:4000])
        elif (service, action) == ("system", "start_over"):  # close and open again; the new start deletes everything first
            self.bridge.relaunch.emit()
        elif (service, action) == ("system", "bots"):  # your bots changed: update the mini orbs
            self.bridge.botsChanged.emit([b for b in (payload.get("bots") or []) if isinstance(b, dict)])
        elif (service, action) == ("system", "bot_state"):
            self.bridge.botState.emit(str(payload.get("id", "")), bool(payload.get("running")))
        elif (service, action) == ("system", "bot_result"):  # a scheduled bot finished: tell them
            name = str(payload.get("name") or "Your bot").strip()
            self.notify(f"{name}: {str(payload.get('text', ''))[:160]}")
            self.bridge.botState.emit(str(payload.get("id", "")), False)
        elif (service, action) == ("system", "news_alert"):  # important news on a topic you follow
            topic = str(payload.get("topic") or "news")
            title = str(payload.get("title", ""))[:200]
            src = str(payload.get("source", ""))[:60]
            self.notify(f"{topic.title()}: {title}" + (f" ({src})" if src else ""))
            self.bridge.companionOffer.emit({"kind": "", "say": f"Breaking news: {title}" + (f" · {src}" if src else ""),
                                             "label": "Read it", "question": "", "info": False,
                                             "url": str(payload.get("link", "")), "at": time.time(), "rect": None})
        elif (service, action) == ("system", "suggest"):  # the chat part noticed something (a number to save...)
            offer = {k: payload.get(k) for k in ("kind", "say", "label", "question", "info")}
            offer.update({"at": time.time(), "rect": None})
            if offer.get("say"):
                self.bridge.companionOffer.emit(offer)
        elif (service, action) == ("system", "lesson_cmd"):
            cmd = payload.get("cmd")
            if self.lesson.get("active") and cmd in ("next", "back", "repeat", "stop"):
                self.lesson["cmd"] = cmd
                self.lesson["interrupt"].set()

    def stop_everything(self, from_pi: bool = False) -> None:
        """Stop: the lesson, any task Roxxe is doing, speaking and listening. (Timers and music you started
        keep going; say "stop the music" or "stop the focus timer" for those.)"""
        self.talking = False  # a talk with Roxxe ends too
        d = getattr(self, "dictation", None)
        if d is not None and d.state == "listening":  # Stop stops dictation too (nothing is typed)
            QTimer.singleShot(0, d.cancel)
        calls = getattr(self, "calls", None)
        if calls is not None and calls.recording:  # Stop stops listening to a call too (what was heard is summarized)
            threading.Thread(target=calls.finish, name="click-call-finish", daemon=True).start()
        if self.lesson.get("active"):
            self.lesson["cmd"] = "stop"
            self.lesson["interrupt"].set()
        self.actions.killed.set()  # every running step checks this and stops
        try:
            from .voice import stop_speaking

            stop_speaking()
            if getattr(self, "voice", None) is not None:
                self.voice.stop()
        except Exception:  # noqa: BLE001
            pass
        self.bridge.ghostRest.emit()

        def release():
            if not self.paused:
                self.actions.killed.clear()

        threading.Timer(1.5, release).start()
        if not from_pi:
            self.server.send_event_threadsafe("system", "stop", {})

    async def capabilities(self) -> dict:
        if not getattr(self.inference, "_installed", None):
            await self.inference.refresh_installed()
        brain = self.inference.big_brain()
        return {
            "protocol": 1, "pc_name": self.settings["pc_name"], **self.hardware,
            "models": {"chat": brain or self.models["chat"], "vision": brain or self.models["vision"],
                       "smart": brain or self.inference.smart_model() or ""},
            "patience": self.inference.patience,  # the big brain is slow on Intel: the hub waits longer for it
            "vision_in_chat": self.inference.vision_in_chat,
            # On processor-only computers a screenshot costs many seconds to read; the OCR text is enough.
            "cpu_only": self.hardware.get("device") == "cpu",
            "installed_models": await self.inference.installed_models(),
            "loaded_models": await self.inference.loaded_models(),
            "image": self.imagegen.capability(),
            "services": dict(self.settings["permissions"]),
            "approved_folders": self.settings["approved_folders"],
        }

    # ---- pause / kill switch --------------------------------------------------------------------------------
    def _set_paused(self, paused: bool, from_pi: bool = False) -> None:
        self.paused = paused
        self.bridge.indicator.emit("paused", paused)
        if paused:
            self.bridge.ghostHide.emit()
            self.bridge.indicator.emit("watch", False)
            self.actions.killed.set()
            for job in list(self.imagegen._jobs):
                self.imagegen.cancel(job)
        else:
            self.actions.killed.clear()
        if not from_pi:
            self.server.send_event_threadsafe("system", "pause", {"paused": paused})

    def toggle_pause(self) -> None:
        self._set_paused(not self.paused)
        if self.bubble:
            self.bubble.set_state("paused" if self.paused else "idle")

    # ---- voice -------------------------------------------------------------------------------------------------------
    def talk(self) -> None:
        """Control + Space or the mic button: listen (again to stop). Everything stays on this Mac."""
        from . import rest as _rest; _rest.wake("you opened Roxxe")  # noqa: E702
        import threading

        from .voice import stop_speaking

        if self.voice.recording:
            self.voice.stop()
            return
        self._text_only = False
        ok, why = self.voice.available()
        if not ok:
            self.ask.status.setText(why)
            return
        if self.ask and not self.ask.isVisible():
            self.ask.toggle(self.bubble)
        if not self.voice.model_ready():
            self._get_voice()
            return
        stop_speaking()  # you're talking now
        self.ask.set_listening(True)
        threading.Thread(target=self._listen, daemon=True).start()

    def hold_talk(self) -> None:
        """The orb was held down for 3 seconds: listen for as long as it's held. The answer comes back as text in
        the Ask box, never out loud. Everything stays on this Mac."""
        import threading

        from .voice import stop_speaking

        self._text_only = True
        if self.ask and not self.ask.isVisible():
            self.ask.toggle(self.bubble)
        ok, why = self.voice.available()
        if not ok:
            self.ask.set_status(why)
            return
        if not self.voice.model_ready():
            self._get_voice()
            return
        if self.voice.recording:
            return
        stop_speaking()
        self.ask.set_listening(True, "Listening… let go of the orb when you're done")
        threading.Thread(target=self._listen, kwargs={"held": True}, daemon=True).start()

    def hold_talk_done(self) -> None:
        if self.voice.recording:
            self.voice.stop()  # what you said so far is turned into text and answered

    def _listen(self, held: bool = False) -> None:
        try:
            # held: it listens until you let go (a pause to think doesn't cut you off), up to 60 seconds
            text, err = (self.voice.listen(max_seconds=60, silence=60, on_level=self.bridge.voiceLevel.emit) if held
                         else self.voice.listen(on_level=self.bridge.voiceLevel.emit)), ""
        except Exception as exc:  # noqa: BLE001
            text, err = "", str(exc)
        self.bridge.heard.emit(text, err)

    # ---- talking with Roxxe like a phone call ("let's talk", "interview me about my company", "end the call") --------
    TALK_START = __import__("re").compile(
        r"\b(?:let'?s\s+(?:talk|chat|have\s+a\s+(?:call|chat))|talk\s+mode|(?:start|begin)\s+(?:a|the|my)\s+(?:call|talk|"
        r"interview)|teach\s+(?:you|roxxe)\s+(?:about\s+)?(?:my|our|the)\s+(?:company|business)|interview\s+me)\b", 2)
    TALK_END = __import__("re").compile(
        r"\b(?:end|stop|finish|hang\s+up)\s+(?:the\s+|our\s+|this\s+)?(?:call|talk|interview)\b|^\s*(?:ok(?:ay)?\s+)?"
        r"(?:bye|goodbye|that'?s\s+all(?:\s+for\s+now)?|talk\s+later)\b", 2)

    def _after_spoken(self, answer: str) -> None:
        if not self.talking:
            return
        import threading
        import time as _t

        from .voice import speaking

        def wait():
            end = _t.time() + 120
            _t.sleep(0.3)
            while speaking() and _t.time() < end and self.talking:
                _t.sleep(0.2)
            if self.talking:
                self.bridge.talkNext.emit()
        threading.Thread(target=wait, daemon=True).start()

    def _talk_next(self) -> None:
        if self.talking and not self.voice.recording and not (self.ask and self.ask.busy):
            self.talk()

    def _on_heard(self, text: str, err: str) -> None:
        from .voice import lesson_command

        if self.talking and not err and not text:
            self.talking = False  # nobody answered: the talk ends quietly
            self.ask.set_listening(False, "Talk ended. Press the mic to talk again.")
            return
        if text and self.TALK_END.search(text):
            self.talking = False
        elif text and self.TALK_START.search(text) and not getattr(self, "_text_only", False):
            self.talking = True  # Roxxe keeps listening after each answer until "end the call"
        if err:
            self.ask.set_listening(False, f"Couldn't hear you: {err}")
            return
        if not text:
            self.ask.set_listening(False, "I didn't catch that. Hold the orb and talk again." if getattr(self, "_text_only", False)
                                   else "I didn't catch that. Press the mic and try again.")
            self._text_only = False
            return
        self.ask.set_listening(False, f"You said: “{text}”")
        reply = self.brain.answer_pending(text) if getattr(self, "brain", None) else None
        if reply:
            self.ask.set_status(reply)
            return
        if self.lesson.get("active"):
            cmd = lesson_command(text)
            if cmd:  # "next", "repeat", "go back", "stop"
                self.lesson["cmd"] = cmd
                self.lesson["interrupt"].set()
                self.ask.status.setText({"next": "Next step", "repeat": "Again", "back": "Going back",
                                         "stop": "Stopping the lesson"}[cmd])
                return
        text_only, self._text_only = getattr(self, "_text_only", False), False
        self.ask.send_text(text, voice=not text_only, quiet=text_only)  # holding the orb: answered in text, never out loud

    def _typed_lesson_command(self, text: str) -> bool:
        from .voice import lesson_command

        reply = self.brain.answer_pending(text) if getattr(self, "brain", None) else None
        if reply:  # "no thanks" / "stop suggesting that" right after an offer
            self.ask.set_status(reply)
            return True
        import re as _re

        speaking = False
        try:
            from .voice import speaking as _speaking

            speaking = _speaking()
        except Exception:  # noqa: BLE001
            pass
        if _re.fullmatch(r"(?:ok(?:ay)?[, ]+)?(?:stop|stop it|stop that|stop everything|cancel|cancel it|cancel that|"
                         r"never ?mind|halt|enough|that'?s enough|quit it|shut up|be quiet|hush)(?: please)?[.!]*",
                         text.strip().lower()) and (self.ask.busy or self.lesson.get("active") or speaking):
            self.ask.stop_all()  # "stop" while something is going on: stop it all, right now
            return True
        if not self.lesson.get("active"):
            return False
        cmd = lesson_command(text)
        if cmd:
            self.lesson["cmd"] = cmd
            self.lesson["interrupt"].set()
            self.ask.status.setText({"next": "Next step", "repeat": "Again", "back": "Going back",
                                     "stop": "Stopping the lesson"}[cmd])
            return True
        return False

    def _card_showing(self) -> bool:
        card = getattr(self, "_card", None)
        try:
            return bool(card is not None and card.isVisible())
        except Exception:  # noqa: BLE001
            return False

    def _companion_offer(self, offer: dict) -> None:
        """Roxxe noticed something it can help with: the orb comes out of the wall and a card slides out beside it."""
        self._self_shown = time.time()  # Roxxe showed this itself: don't treat it as "open the chat"
        if self.bubble:
            self.bubble.come_out()
        self._suggestion_card().show_offer(offer, self.bubble.home_geometry() if self.bubble else None)
        if offer["kind"] in ("battery", "meeting"):
            if sys.platform == "darwin":  # (on Windows and Linux both pop up on top of each other)
                self.notify(offer["say"])  # also in Notification Center, for the ones that can't wait

    def _show_due(self) -> None:
        """A timer went off or it's time for a reminder: a card, a sound, and the computer's own notification."""
        from click_protocol import pcreminders

        try:
            rows = pcreminders.due()
        except OSError:
            return
        if not rows:
            return
        say = "\n".join("Your timer is done." if r["text"].lower().startswith("timer done") else f"Reminder: {r['text']}" for r in rows[:4])
        old = getattr(self._card, "offer", None) if self._card_showing() else None
        if old and old.get("kind") == "reminder":
            say = old["say"] + "\n" + say  # not answered yet: keep that one too (any other card makes room for a timer)
        from .pcsys import system

        threading.Thread(target=system.chime, name="click-chime", daemon=True).start()
        self._companion_offer({"kind": "reminder", "say": say, "label": "ok", "info": True})

    def _suggestion_card(self):
        if getattr(self, "_card", None) is None:
            from .cards import SuggestionCard

            self._card = SuggestionCard(self.settings["cursor"]["color"])
            self._card.accepted.connect(self._card_accepted)
            self._card.dismissed.connect(lambda o: self.brain.feedback(o["kind"], False) if o.get("kind") not in (None, "reminder") else None)
            if not self.selftest:
                self._card.winId()
                self.platform.exclude_from_capture(self._card)
        return self._card

    def _card_accepted(self, offer: dict) -> None:
        if offer.get("undo"):
            if self.ask:
                self.ask.ask_shown(self.bubble, "undo that")  # a small thing Roxxe did by itself: put it back
            return
        if str(offer.get("url", "")).startswith("https://"):  # a news alert: open the story in Safari
            from PySide6.QtCore import QUrl
            from PySide6.QtGui import QDesktopServices

            QDesktopServices.openUrl(QUrl(offer["url"]))  # (the default browser, on every kind of computer)
            return
        self.brain.accepted(offer) if offer.get("kind") else None
        q = offer.get("question")
        if q and q not in ("ok", "OK") and self.ask:
            if self.tile and self.tile.isVisible():
                self.tile.hide_tile()
            self.ask.ask_shown(self.bubble, q)  # you said yes: open the chat so you see the answer

    def _offer_rescue(self, d: dict) -> None:
        """A troubling pop-up is on screen: Roxxe appears beside it and offers to explain it."""
        from .rescue import question_for

        r = d.get("rect")
        if r:
            x, y = self.ghost.clear_spot(r[0] + r[2] + 10, r[1] + 20)
        else:
            x, y = self.ghost.primary_center()
        self.bridge.ghostMove.emit(float(x), float(y), "Need help with this? Click the orb, or press Control + Space "
                                                       "and ask me.")
        if self.ask:
            self.ask.offer("Help with this pop-up", question_for(d))
        self.notify(f"Need help with that message from {d.get('app') or 'an app'}? Click the orb.")

    def _lesson_context(self) -> str:
        """While a lesson runs, questions are about the step you're on."""
        ls = self.lesson
        if not ls.get("active"):
            return ""
        return (f"(I'm in the lesson \"{ls.get('title')}\", on step {ls.get('step')} of {ls.get('total')}: "
                f"\"{ls.get('say')}\". Answer briefly about this step.) ")

    def _get_voice(self) -> None:
        """First time: download Roxxe's offline speech model (about 140 MB)."""
        import threading

        from PySide6.QtWidgets import QMessageBox

        if getattr(self, "_voice_downloading", False):
            return
        if QMessageBox.question(None, "Talk to Roxxe",
                                "To understand your voice without sending it anywhere, Roxxe needs its offline "
                                "speech model (about 140 MB, once).\n\nDownload it now?") != QMessageBox.Yes:
            return
        self._voice_downloading = True

        def work():
            try:
                self.voice.download_model(lambda pct: self.bridge.voiceStatus.emit(f"Getting Roxxe's voice… {pct}%"))
                self.bridge.voiceStatus.emit("Voice ready! Press the mic (or Control + Space) and talk.")
            except Exception as exc:  # noqa: BLE001
                self.bridge.voiceStatus.emit(f"Couldn't download the voice: {exc}")
            finally:
                self._voice_downloading = False

        threading.Thread(target=work, daemon=True).start()

    def kill(self) -> None:
        """Ctrl+Alt+Esc: stop all watching and actions instantly and release control."""
        self._set_paused(True, from_pi=True)
        self.server.send_event_threadsafe("system", "kill", {"reason": "hotkey"})
        self.notify("Stopped. Everything is paused. Resume from the menu bar icon or the chat.")

    def _start_hotkeys(self) -> None:
        """Ctrl+Alt+Esc stops everything; Cmd+Shift+Space (Ctrl+Shift+Space on Windows) shows/hides the tile."""
        if sys.platform == "darwin":
            self._start_mac_hotkeys()
            return
        if sys.platform in ("win32", "linux"):
            try:
                from . import winkeys

                self._hotkey = winkeys.start(self)
            except Exception as exc:  # noqa: BLE001
                log.warning("shortcuts unavailable: %s", exc)
            return
        try:
            from pynput import keyboard

            toggle = "<cmd>+<shift>+<space>" if sys.platform == "darwin" else "<ctrl>+<shift>+<space>"
            self._hotkey = keyboard.GlobalHotKeys({self.settings["kill_hotkey"]: self.kill,
                                                   toggle: self.bridge.toggleTile.emit})
            self._hotkey.daemon = True
            self._hotkey.start()
        except Exception as exc:  # noqa: BLE001
            log.warning("hotkeys unavailable: %s", exc)

    def _start_mac_hotkeys(self) -> None:
        """macOS: watch for the shortcuts with AppKit on the MAIN thread. (A keyboard listener on a background
        thread makes new macOS versions kill the app; that was the "Roxxe just closes sometimes" bug.)"""
        try:
            from AppKit import NSEvent

            from . import dictate as dk

            ctrl, opt, cmd, shift = 1 << 18, 1 << 19, 1 << 20, 1 << 17
            mask_keydown = 1 << 10
            mask_all = (1 << 10) | (1 << 11) | (1 << 12)  # key down, key up, and modifier keys (Option, Fn...)
            self._dict_held = False

            def dictation_key(event) -> bool:
                """The dictation key: hold to talk, double-press for hands-free. True if the event was it."""
                d = getattr(self, "dictation", None)
                if d is None:
                    return False
                etype, code, flags = int(event.type()), event.keyCode(), event.modifierFlags()
                spec = dk.key_spec(self.settings)
                rep = bool(event.isARepeat()) if etype in (dk.KEY_DOWN, dk.KEY_UP) else False
                what = dk.key_event(spec, etype, code, flags, rep)
                if what == "down" and not self._dict_held:
                    self._dict_held = True
                    self.bridge.dictationDown.emit()
                    return True
                if what == "up" and self._dict_held:
                    self._dict_held = False
                    self.bridge.dictationUp.emit()
                    return True
                if (etype == dk.KEY_DOWN and self._dict_held and spec and spec[0] == "mod"
                        and d.state == "listening" and not d.hands_free):
                    self._dict_held = False  # Option + a letter: you were typing, not dictating
                    self.bridge.dictationQuiet.emit()
                return what is not None

            def check(event):
                try:
                    if dictation_key(event):
                        return
                    if int(event.type()) != 10:
                        return
                    code, flags = event.keyCode(), event.modifierFlags()
                    if code == 53 and flags & ctrl and flags & opt:
                        self.kill()
                    elif code == 49 and flags & cmd and flags & shift:
                        self.bridge.toggleTile.emit()
                    elif code == 53 and getattr(self, "dictation", None) is not None and self.dictation.state == "listening":
                        self.bridge.dictationCancel.emit()  # Esc cancels dictation
                    elif code == 49 and flags & ctrl and not flags & cmd and not flags & opt:
                        self.talk()  # Control + Space: talk to Roxxe
                except Exception:  # noqa: BLE001
                    log.exception("hotkey handler")

            def local(event):
                check(event)
                return event

            self._hotkey = (NSEvent.addGlobalMonitorForEventsMatchingMask_handler_(mask_all, check),
                            NSEvent.addLocalMonitorForEventsMatchingMask_handler_(mask_all, local))
        except Exception as exc:  # noqa: BLE001
            log.warning("hotkeys unavailable: %s", exc)

    # ---- pairing / settings --------------------------------------------------------------------------------------
    def pair(self) -> None:
        import httpx
        from PySide6.QtWidgets import QInputDialog, QLineEdit, QMessageBox

        code, ok = QInputDialog.getText(
            None, "Pair with Roxxe",
            "On your Roxxe box's chat (http://click.local) open Settings, Your computer, Pair a computer.\n"
            "Type the 6-digit code shown there:",
            QLineEdit.Normal, "")
        if not ok or not code.strip():
            return
        host = self.settings["pi_host"]
        body = {"code": code.strip(), "pc_id": self.settings["pc_id"], "name": self.settings["pc_name"],
                "port": self.settings["port"], "cert_pem": self.server.identity.cert}
        for _attempt in range(2):
            try:
                r = httpx.post(f"http://{host}/api/pair/complete", json=body, timeout=10)
                if r.status_code != 200:
                    detail = r.json().get("detail", r.text) if r.headers.get("content-type", "").startswith("application/json") else r.text
                    QMessageBox.warning(None, "Pairing failed", str(detail))
                    return
                data = r.json()
                self.settings.set("pi_cert_pem", data["pi_cert_pem"])
                self.settings.set("pi_host", host)
                self.settings.set("mode", "box")
                self.settings.set("box_paired", True)
                self.settings.set("standalone_paired", False)
                self.server.restart_tls()
                QMessageBox.information(None, "Paired!", "This computer is now paired with your Roxxe box. "
                                                         "Quit and reopen Roxxe to switch over.")
                return
            except (httpx.ConnectError, httpx.ConnectTimeout, socket.gaierror):
                host, ok = QInputDialog.getText(
                    None, "Can't find the Roxxe box",
                    f"Couldn't reach '{host}'. Type the Roxxe box's IP address\n"
                    "(shown in the Roxxe chat under Settings → Your computer):", QLineEdit.Normal, "")
                if not ok or not host.strip():
                    return
                host = host.strip()
        QMessageBox.warning(None, "Pairing failed", "Couldn't reach the Roxxe box. Check it is on the same network.")

    def unpair(self) -> None:
        self.settings.set("pi_cert_pem", None)
        self.server.restart_tls()

    def open_settings(self) -> None:
        from .gui import SettingsDialog

        dlg = SettingsDialog(self)
        dlg.exec()

    def settings_changed(self) -> None:
        from .hardware import pick_models

        self.models.update(pick_models(self.hardware, self.settings))
        if self.server.loop and self.server.ws:
            from click_protocol import make_message

            async def push():
                await self.server.send(make_message("event", "system", "capabilities", await self.capabilities()))
            asyncio.run_coroutine_threadsafe(push(), self.server.loop)

    def use_this_computer(self) -> None:
        """Switch back to running everything on this computer (no Pi)."""
        self.settings.set("mode", "standalone")
        self.settings.set("standalone_paired", False)
        self.notify("Quit and reopen Roxxe to switch to this-computer mode.")

    def _remove_me(self) -> None:
        """The setup window's "Remove Roxxe from this computer"."""
        from . import removal
        from .config import config_dir

        removal.start(config_dir(), with_data=not self.settings.get("onboarded"))
        self.quit()

    def quit(self) -> None:
        if getattr(self, "onboarding", None) is not None:
            self.onboarding._leaving_ok = True
        # a download or a stuck helper must never keep Roxxe alive after "Quit"
        last = threading.Timer(8, lambda: os._exit(0))
        last.daemon = True
        last.start()
        self.bridge.ghostHide.emit()
        if self.hub:
            self.hub.stop()
        try:
            from . import aiengine

            aiengine.stop()
        except Exception:  # noqa: BLE001
            log.debug("closing the AI engine", exc_info=True)
        self.qt.quit()

    # ---- request handlers (called by the server; "blocking" ones run in a worker thread) ---------------------
    def screen_capture(self, p: dict) -> dict:
        if not p.get("watch"):
            self.bridge.indicator.emit("capture", True)
            self.tray.alert()
        return self.screen.capture(p.get("target"), p.get("region"))

    async def screen_context(self, p: dict) -> dict:
        """Fast "what's on screen": windows + text + small screenshot, optionally a close visual look."""
        self.bridge.indicator.emit("capture", True)
        self.tray.alert()
        res = await asyncio.to_thread(self.screen.context, p.get("target"), True)
        if p.get("describe"):
            q = p.get("question") or "the user's question"
            d = await self.inference.describe({"image_b64": res["image_b64"],
                                               "prompt": f"Describe this screen to help with: {q}. Give exact text of any errors. "
                                                         "Black boxes are hidden private apps; don't guess what's in them."})
            res["description"] = d.get("text", "")
        if not p.get("image"):
            res.pop("image_b64", None)
        return res

    # ---- lookups on this Mac (macdata.py) -----------------------------------------------------------------------
    def mac_history(self, p: dict) -> dict:
        if not self.settings.get("browser_history", True):
            return {"pages": [], "off": True}
        from . import macdata

        pages = macdata.browser_history(str(p.get("query", "")), int(p.get("days", 60)))
        safari_blocked = False
        if macdata._SAFARI.exists():
            import shutil

            tmp = macdata._copy_db(macdata._SAFARI)  # readable only with Full Disk Access
            safari_blocked = tmp is None
            if tmp is not None:
                shutil.rmtree(tmp.parent, ignore_errors=True)
        return {"pages": pages, "safari_blocked": bool(safari_blocked)}

    def mac_search(self, p: dict) -> dict:
        from . import macdata

        allowed = [str(f) for f in (self.settings.get("folders") or [])]
        hits = macdata.spotlight([str(q) for q in p.get("queries", [])][:6], kinds=str(p.get("kinds", "")))
        if allowed:  # only folders you allowed Roxxe to look in
            from pathlib import Path

            roots = [str(Path(f).expanduser()) for f in allowed]
            hits = [h for h in hits if any(h["path"].startswith(r) for r in roots)]
        return {"files": hits}

    def mac_trash(self, p: dict) -> dict:
        from . import macdata

        return {"trash": macdata.in_trash(str(p.get("query", ""))), "time_machine": macdata.time_machine()}

    def mac_restore(self, p: dict) -> dict:
        from . import macdata

        return {"restored_to": macdata.restore_from_trash(str(p.get("path", "")))}

    def screen_document(self, p: dict) -> dict:
        """The document in front (not Roxxe, never a blocklisted app): its exact text, for homework."""
        from . import docs
        from .safety import is_blocked

        return docs.front_document(lambda title, app_: is_blocked(title, app_, self.settings["blocklist"]))

    def mac_make_video(self, p: dict) -> dict:
        """Videos from code: draw the script's scenes and save an MP4 in Movies > Roxxe, then open it."""
        from . import videomaker

        res = videomaker.make(p.get("story") or {})
        if res.get("path"):
            subprocess.run(["open", res["path"]], capture_output=True)
        return res

    def mac_coupon(self, p: dict) -> dict:
        """Coupons at checkout: is there a coupon box ('find'), or try one code ('try'). Only that box is typed in."""
        from . import coupons

        if p.get("op") == "try":
            return coupons.try_code(str(p.get("code", "")))
        return coupons.find_box()

    def mac_terminal(self, p: dict) -> dict:
        """For Terminal lessons (READ ONLY: Roxxe never types in Terminal for you): is Terminal open, where its
        window is, the end of what's in it, whether a command is still running, and whether a path exists
        (to check 'mkdir' worked). Only paths inside your home folder are checked."""
        import os
        import subprocess

        op = p.get("op", "state")
        if op == "exists":
            path = os.path.realpath(os.path.expanduser(str(p.get("path", ""))))
            home = os.path.realpath(os.path.expanduser("~"))
            ok = path.startswith(home + os.sep) or path == home
            return {"exists": bool(ok and os.path.exists(path)), "is_dir": bool(ok and os.path.isdir(path))}
        running = subprocess.run(["pgrep", "-x", "Terminal"], capture_output=True).returncode == 0
        if not running:
            return {"running": False, "windows": 0}
        script = """tell application "Terminal"
    if (count of windows) is 0 then return "0"
    set w to front window
    set t to selected tab of w
    set b to bounds of w
    set h to history of t
    if (length of h) > 4000 then set h to text -4000 thru -1 of h
    return (count of windows as text) & (ASCII character 30) & ((item 1 of b) as text) & "," & ((item 2 of b) as text) ¬
        & "," & ((item 3 of b) as text) & "," & ((item 4 of b) as text) & (ASCII character 30) & ((busy of t) as text) ¬
        & (ASCII character 30) & h
end tell"""
        r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=15)
        if r.returncode != 0:
            err = r.stderr.strip()
            if "-1743" in err or "not allowed" in err.lower():
                raise PermissionError("Roxxe isn't allowed to read Terminal yet: System Settings > Privacy & Security > "
                                      "Automation > Roxxe > turn on Terminal.")
            raise RuntimeError(err or "couldn't read Terminal")
        parts = r.stdout.rstrip("\n").split("\x1e")
        if parts[0].strip() == "0":
            return {"running": True, "windows": 0}
        x1, y1, x2, y2 = (int(v) for v in parts[1].split(","))
        return {"running": True, "windows": int(parts[0]), "rect": [x1, y1, x2 - x1, y2 - y1],
                "busy": parts[2].strip() == "true", "text": parts[3] if len(parts) > 3 else ""}

    def mac_prepare(self, p: dict) -> dict:
        """Think ahead: while you're still typing a command, get it ready in the background (nothing is done or
        shown): for music, Music opens hidden, your library list is refreshed and the song/artist is looked up."""
        import subprocess as sp

        from . import music

        steps = [s for s in (p.get("plan") or []) if isinstance(s, dict)]
        for st in steps:
            if st.get("skill") != "play_music" or st.get("player") == "spotify" or \
                    self.settings.get("music_app") == "spotify":
                continue
            try:
                running = "Music" in sp.run(["osascript", "-e", 'tell application "System Events" to get name of '
                                             "every process whose background only is false"], capture_output=True,
                                            text=True, timeout=5).stdout
                if not running:
                    sp.run(["open", "-g", "-j", "-a", "Music"], capture_output=True, timeout=10)  # hidden, no focus
                if time.time() - music._index.get("at", 0) > 600:
                    raw = sp.run(["osascript", "-"], input=music.INDEX_SCRIPT, capture_output=True, text=True,
                                 timeout=60).stdout
                    if raw:
                        music._index = music.parse_index(raw)
                req = {k: st[k] for k in ("kind", "song", "artist", "album", "playlist", "name", "hint") if st.get(k)}
                req = req or {"kind": "any", "name": st.get("query", "")}
                pick = music.choose(req, music._index)
                who = req.get("artist") or req.get("name") or st.get("query", "")
                if who:
                    music.catalog_search(who, "musicArtist", who)
                if pick.get("how") == "catalog":
                    music.catalog_search(pick.get("term") or st.get("query", ""), pick.get("entity", "song"),
                                         pick.get("want", ""), pick.get("by", ""))
            except Exception as exc:  # noqa: BLE001 - only a head start
                log.info("prepare skipped: %s", exc)
        return {"ok": True}

    def _quiz_pid(self) -> tuple[int, str]:
        from . import docs
        from .safety import is_blocked

        owner = docs.front_window_owner()
        if not owner:
            return 0, "no quiz in front"
        if is_blocked(owner[2], owner[1], self.settings["blocklist"]):
            return 0, "that app is on the blocklist"
        return owner[0], ""

    def mac_read_quiz(self, p: dict) -> dict:
        """A quiz page in front (Canvas, Google Forms...): each question with its choices."""
        from . import docs, quiz
        from .safety import is_blocked

        pid, why = (int(p["pid"]), "") if p.get("pid") else self._quiz_pid()
        if not pid:
            return {"questions": [], "why": why}
        # only web browsers: other apps are built from web pages too, and their settings look just like a quiz
        browsers = docs.browser_windows()
        res = quiz.read_quiz(pid) if pid in [b[0] for b in browsers] else {"questions": []}
        res["pid"] = pid
        if not p.get("pid") and not res["questions"]:
            for other, name, title in browsers:  # asked from another window: the homework is behind it
                if other == pid or is_blocked(title, name, self.settings["blocklist"]):
                    continue
                more = quiz.read_quiz(other)
                if sum(1 for q in more["questions"] if q["ask"]) >= 2:
                    return {**more, "pid": other}
        return res

    def mac_answer_quiz(self, p: dict) -> dict:
        """Pick the chosen answers and type the short ones. Never presses Submit."""
        from . import quiz

        from . import docs

        pid, why = (int(p["pid"]), "") if p.get("pid") else self._quiz_pid()
        if not pid:
            return {"answered": 0, "why": why}
        if pid not in [b[0] for b in docs.browser_windows()]:
            return {"answered": 0, "why": "the homework isn't in a web browser window I can see"}
        return quiz.answer_quiz(pid, list(p.get("answers") or [])[:100], str(p.get("title") or ""))

    def mac_place_answers(self, p: dict) -> dict:
        """Homework: put each answer in its own answer box / under its question / in a PDF text box."""
        from . import docs, placeanswers
        from .safety import is_blocked

        pid = int(p.get("pid") or 0)
        if not pid:
            owner = docs.front_window_owner()
            pid = owner[0] if owner else 0
            if owner and is_blocked(owner[2], owner[1], self.settings["blocklist"]):
                return {"placed": 0, "why": "that app is on the blocklist"}
        if not pid:
            return {"placed": 0, "why": "no worksheet in front"}
        items = [i for i in (p.get("items") or []) if i.get("answer") and i.get("anchor")][:80]
        return placeanswers.place(pid, items)

    def mac_app_data(self, p: dict) -> dict:
        from . import macdata

        return macdata.app_data(str(p.get("app", "")), int(p.get("limit", 40)))

    def mac_backup(self, p: dict) -> dict:
        from . import macdata

        return macdata.time_machine()

    def mac_duplicates(self, p: dict) -> dict:
        from . import macdata, tidy

        return {"groups": macdata.duplicates(tidy.place(str(p.get("folder", "downloads"))))}

    def mac_clipboard_set(self, p: dict) -> dict:
        from .clipboard import put_on_clipboard

        put_on_clipboard(str(p.get("text", ""))[:20000])
        return {"ok": True}

    def mac_hide_apps(self, p: dict) -> dict:
        """Focus: hide (not quit) distracting apps, so they're out of sight but nothing is lost."""
        if sys.platform != "darwin":
            return {"hidden": []}
        hidden = []
        for name in [str(a) for a in p.get("apps", [])][:20]:
            r = subprocess.run(["osascript", "-e", f'tell application "System Events" to if exists process "{name}" '
                                                   f'then set visible of process "{name}" to false'],
                               capture_output=True, text=True, timeout=10)
            if r.returncode == 0:
                hidden.append(name)
        return {"hidden": hidden}

    def screen_ocr(self, p: dict) -> dict:
        self.bridge.indicator.emit("capture", True)
        return self.screen.ocr(p.get("region"))

    def screen_list_windows(self, p: dict) -> dict:
        return self.screen.list_windows()

    def screen_dialog(self, p: dict) -> dict:
        """The pop-up in front (app, title, message, buttons), or {"found": False}. Skips password dialogs."""
        from .safety import is_blocked

        d = self.platform.front_dialog()
        if not d or is_blocked(d.get("title", ""), d.get("app", ""), self.settings["blocklist"]):
            return {"found": False}
        return {"found": True, **{k: d.get(k) for k in ("app", "title", "text", "buttons")}}

    def screen_active_window(self, p: dict) -> dict:
        return self.screen.get_active_window()

    def screen_ui_elements(self, p: dict) -> dict:
        return self.screen.get_ui_elements(p.get("window"))

    def screen_find_element(self, p: dict) -> dict:
        return self.screen.find_ui_element(p.get("query", ""), p.get("window"), deep=p.get("deep", True))

    def files_list(self, p: dict) -> dict:
        return self.files.list_folder(p.get("path", ""))

    def files_read(self, p: dict) -> dict:
        return self.files.read_file(p.get("path", ""))

    def files_search(self, p: dict) -> dict:
        return self.files.search_files(p.get("query", ""), p.get("by", "name"), p.get("folder"))

    def files_rename(self, p: dict) -> dict:
        return self.files.rename_file(p.get("path", ""), p.get("new_name", ""))

    def files_move(self, p: dict) -> dict:
        return self.files.move_file(p.get("path", ""), p.get("destination_folder", ""))

    async def cursor_move(self, p):
        return await self.actions.move(p)

    async def cursor_highlight(self, p):
        return await self.actions.highlight(p)

    async def cursor_inspect(self, p):
        return await self.actions.inspect(p)

    async def cursor_summon(self, p):
        self.bridge.ghostSummon.emit(str(p.get("label") or "Hi! I'm Roxxe."), bool(p.get("center", True)))
        await asyncio.sleep(0.8)
        return {"status": "visible"}

    async def cursor_hide(self, p):
        return await self.actions.hide(p)

    async def cursor_teach(self, p):
        return await self.actions.teach_step(p)

    async def action_click(self, p):
        return await self.actions.click(p)

    async def action_type(self, p):
        return await self.actions.type_text(p)

    async def action_keys(self, p):
        return await self.actions.press_keys(p)

    async def action_scroll(self, p):
        return await self.actions.scroll(p)

    async def skills_record(self, p):
        """Teach-once recording: start / stop."""
        if p.get("op") == "stop":
            if not self.recorder.recording:
                return {"name": "", "steps": [], "saved": False, "note": "I wasn't recording."}
            return self.recorder.stop()
        if sys.platform != "darwin":
            raise RuntimeError("Recording skills is Mac-only for now.")
        return {"message": self.recorder.start(str(p.get("name") or "my skill"))}

    async def skills_library(self, p):
        op = p.get("op")
        if op in ("find", "get"):
            return {"skill": self.library.find(str(p.get("query", "")))}
        if op == "save":  # a workflow the manager shared with the team (just steps, never code)
            from .recorder import clean_step

            steps = [s for s in (clean_step(x) for x in (p.get("steps") or []) if isinstance(x, dict)) if s]
            if not steps or not str(p.get("name") or "").strip():
                return {"saved": False}
            self.library.save(str(p["name"])[:60], steps[:30], "team")
            return {"saved": True}
        if op == "delete":
            return {"deleted": self.library.delete(str(p.get("name", "")))}
        if op == "export":
            from pathlib import Path as _P

            dest = self.library.export(_P.home() / "Desktop" / "Roxxe skills.clickskills")
            return {"path": str(dest), "count": len(self.library.all())}
        return {"skills": [{"name": d["name"], "steps": len(d["steps"]), "kind": d.get("kind", "")}
                           for d in self.library.all()]}

    async def skills_replay(self, p):
        try:
            return await self.skills.replay(p)
        finally:
            self.bridge.ghostRest.emit()

    def import_skills(self) -> None:
        """Menu bar > Import skills…: add skills someone shared with you (they're just steps, never code)."""
        from PySide6.QtWidgets import QFileDialog

        path, _ = QFileDialog.getOpenFileName(None, "Import Roxxe skills", "", "Roxxe skills (*.clickskills *.json)")
        if path:
            try:
                n = self.library.import_file(path)
                self.notify(f"Imported {n} skill{'s' if n != 1 else ''}. Say “show me how to …” or “do …” to use them.")
            except Exception as exc:  # noqa: BLE001
                self.notify(f"Couldn't import that file: {exc}")

    async def screen_page(self, p):
        """The page in the browser in front: its title and address (to summarize it)."""
        import subprocess as _sp

        w = await asyncio.to_thread(self.platform.active_window)
        from .brain import BROWSERS
        from .safety import is_blocked

        if sys.platform == "darwin" and (not w or w.app not in BROWSERS):
            # "this page" means the page in the browser, even if Roxxe's chat (or another app) is in front
            from types import SimpleNamespace

            import Quartz

            opts = Quartz.kCGWindowListOptionOnScreenOnly | Quartz.kCGWindowListExcludeDesktopElements
            for cw in Quartz.CGWindowListCopyWindowInfo(opts, Quartz.kCGNullWindowID) or []:  # front to back
                owner = str(cw.get("kCGWindowOwnerName", ""))
                if owner in BROWSERS and int(cw.get("kCGWindowLayer", 0)) == 0 and cw.get("kCGWindowName"):
                    w = SimpleNamespace(app=owner, title=str(cw.get("kCGWindowName")))
                    break
        out = {"app": w.app if w else "", "title": w.title if w else ""}

        if not w or is_blocked(w.title, w.app, self.settings["blocklist"]):
            return {"app": "", "title": "", "url": ""}
        if sys.platform == "darwin" and w.app in BROWSERS and w.app != "Firefox":
            if w.app == "Safari":
                script = 'tell application "Safari" to return URL of front document'
            else:
                script = f'tell application "{w.app}" to return URL of active tab of front window'
            try:
                r = await asyncio.to_thread(_sp.run, ["osascript", "-e", script], capture_output=True, text=True,
                                            timeout=8)
                out["url"] = r.stdout.strip() if r.returncode == 0 else ""
            except Exception:  # noqa: BLE001
                out["url"] = ""
        return out

    async def mac_try_page(self, p):
        """Open a page Roxxe just wrote out of sight and press its buttons: {"ok", "problems", "buttons"}."""
        from .pagecheck import check

        return await check(str(p.get("html") or ""))

    async def app_about(self, p):
        """Settings > General > About: version, build, Mac permissions and Software Update."""
        from . import __version__

        try:
            access = await asyncio.to_thread(self.platform.all_access)
        except Exception:  # noqa: BLE001
            access = {}
        names = {k: n for k, n, _ in self.PERMISSIONS}
        mac = ""
        try:
            import platform as _pf

            mac = _pf.mac_ver()[0] or (f"{_pf.release()} ({_pf.version()})" if sys.platform == "win32" else _linux_name() if sys.platform == "linux" else "")
        except Exception:  # noqa: BLE001
            pass
        upd = self.updater.view()
        return {"version": __version__, "build": str(upd["current"].get("build") or "local"),
                "build_id": _this_build()[:12], "macos": mac, "permissions": {names.get(k, k): bool(v) for k, v in access.items()
                                                                            if k in names},
                "update": upd}

    async def app_update(self, p):
        op = p.get("op")
        if op == "auto":
            self.settings.set("auto_update_check", bool(p.get("on", True)))
            return self.updater.view()
        if op == "install":
            return self.updater.install(lambda: self.bridge.quitNow.emit())
        return await asyncio.to_thread(self.updater.check)

    async def mac_read_site(self, p):
        """Company Brain: the company's website as a browser shows it (sites built as JavaScript apps have no words
        until the page runs). {"pages": [{"url", "title", "html"}]}"""
        from .pagereader import read_site

        return {"pages": await read_site(str(p.get("url") or ""), int(p.get("limit") or 40), list(p.get("also") or []))}

    async def mac_permissions(self, p):
        """Settings > Mac permissions: is each permission Roxxe uses really on? With "open": open that page;
        "restart": quit and reopen Roxxe (macOS applies new permissions only to a fresh start)."""
        if p.get("open"):
            self.platform.request_permissions()
            self.platform.open_privacy_settings(str(p["open"]))
        if p.get("restart"):
            QTimer.singleShot(800, self._relaunch)
            return {"restarting": True}
        access = await asyncio.to_thread(self.platform.all_access)
        items = [{"key": k, "name": n, "why": why, "on": bool(access.get(k, True))} for k, n, why in self.PERMISSIONS]
        log.info("Mac permissions checked from Settings: %s",
                 ", ".join(f"{i['name']} {'on' if i['on'] else 'OFF'}" for i in items))
        return {"items": items, "all_on": all(i["on"] for i in items)}

    async def system_state(self, p):
        """What's going on right now (so "stop it", "cancel that", "how long is left" make sense)."""
        import time as _t

        st = {"paused": bool(self.paused)}
        f = getattr(self, "focus", None)
        if f is not None and f.active:
            st["focus"] = {"active": True, "minutes_left": f.minutes_left(),
                           "minutes_total": int((f.until - f.started) // 60)}
        if getattr(self, "recorder", None) is not None and self.recorder.recording:
            st["recording"] = self.recorder.name
        if getattr(self, "lesson", {}).get("active"):
            st["lesson"] = {"title": self.lesson.get("title"), "step": self.lesson.get("step"),
                            "total": self.lesson.get("total")}
        try:
            w = await asyncio.to_thread(self.platform.active_window)
            if w and w.app not in ("Roxxe", "Python"):
                from .safety import is_blocked

                st["front"] = {"app": w.app, "title": "" if is_blocked(w.title, w.app, self.settings["blocklist"])
                               else (w.title or "")[:120]}
        except Exception:  # noqa: BLE001
            pass
        if sys.platform == "darwin":
            try:
                r = await asyncio.wait_for(asyncio.to_thread(
                    __import__("subprocess").run, ["osascript", "-e",
                                                   'if application "Music" is running then tell application "Music" '
                                                   'to return (player state as text) & "|" & (name of current track)'],
                    capture_output=True, text=True, timeout=3), 4)
                state, _, track = r.stdout.strip().partition("|")
                if state == "playing":
                    st["music"] = {"playing": True, "track": track[:80]}
            except Exception:  # noqa: BLE001
                pass
        st["at"] = _t.time()
        return st

    async def skills_briefing(self, p):
        return await self.skills.briefing(p)

    def screen_snapshot(self, p):
        """What's on screen right now, for a live lesson (see tutor.py)."""
        from .tutor import collect

        return collect(self.platform, self.screen, self.settings, p.get("goal", ""), p.get("ocr", True))

    async def skills_tutor(self, p):
        """A live lesson, one step at a time: begin / step / end (Roxxe only points; you click)."""
        if not hasattr(self, "tutor"):
            from .tutor import Tutor

            self.tutor = Tutor(self)
        op = p.get("op")
        if op == "begin":
            self.tutor.begin(p.get("title") or "Lesson")
            return {"ok": True}
        if op == "end":
            self.tutor.end(bool(p.get("finished")))
            return {"ok": True}
        if op == "thinking":  # while the next step is worked out
            self.bridge.narrate.emit(p.get("text") or "Looking at your screen…")
            return {"ok": True}
        return await self.tutor.show_step(p)

    async def skills_guide(self, p):
        try:
            return await self.skills.guide(p)
        finally:
            self.bridge.ghostRest.emit()

    async def skills_run(self, p):
        try:
            return await self.skills.run(p)
        finally:
            self.bridge.ghostRest.emit()

    async def inference_describe(self, p):
        return await self.inference.describe(p)

    def run(self) -> int:
        return self.qt.exec()


_INSTANCE = "app.roxxe.assistant.instance"


def _this_build() -> str:
    """This exact build of Roxxe (many builds share one version number), so "once per update" really is per update."""
    me = _bundle_path()
    if me:
        return _build_id(me)
    from . import __version__
    return __version__


def _bundle_path():
    """This Roxxe.app's location (macOS packaged app only), else None."""
    from pathlib import Path

    if sys.platform != "darwin" or not getattr(sys, "frozen", False):
        return None
    exe = Path(sys.executable).resolve()
    for parent in exe.parents:
        if parent.suffix == ".app":
            return parent
    return None


def _offer_trash_old_click() -> None:
    """Once: the app used to be called Click. If the old Click app is still in Applications, offer to move it to
    the Trash (it can be put back from there), so there's only one."""
    from pathlib import Path

    from PySide6.QtWidgets import QMessageBox

    s = config.Settings()
    if s.get("asked_old_click"):
        return
    old = next((p for p in (Path("/Applications/Click.app"), Path.home() / "Applications" / "Click.app") if p.exists()),
               None)
    if old is None:
        return
    s.set("asked_old_click", True)
    box = QMessageBox()
    box.setWindowTitle("Roxxe replaces Click")
    box.setText("Click is now called Roxxe. Your chats, memories and settings came along.\n\nMove the old Click app "
                "to the Trash? (You can put it back from the Trash.)")
    yes = box.addButton("Move to Trash", QMessageBox.ButtonRole.AcceptRole)
    box.addButton("Keep it", QMessageBox.ButtonRole.RejectRole)
    box.exec()
    if box.clickedButton() is yes:
        try:
            from Foundation import NSURL, NSFileManager

            NSFileManager.defaultManager().trashItemAtURL_resultingItemURL_error_(NSURL.fileURLWithPath_(str(old)),
                                                                                    None, None)
        except Exception:  # noqa: BLE001
            pass


def _close_other_copies() -> None:
    """Close every OTHER running Roxxe (an older version, a copy from the disk image or Downloads, or one
    left behind by an update). Two copies fight over the same connection point: the new one then shows
    "Starting..." forever and its questions go to the old one. Only one Roxxe may run."""
    import os
    import signal
    import time as _t

    victims = _other_click_pids()
    for pid in victims:
        try:
            os.kill(pid, signal.SIGTERM)
        except OSError:
            pass
    if victims:
        logging.getLogger("click").info("closed other Roxxe copies: %s", victims)
        _t.sleep(1.5)
        for pid in victims:
            try:
                os.kill(pid, signal.SIGKILL)
            except (OSError, AttributeError):  # (Windows has no SIGKILL: the first one already closed it)
                pass


def _other_click_pids() -> list[int]:
    import os
    import subprocess

    if sys.platform in ("win32", "linux"):
        from .pcsys import system

        return system.other_copies()
    try:
        out = subprocess.run(["ps", "-axo", "pid=,command="], capture_output=True, text=True, timeout=5).stdout
    except Exception:  # noqa: BLE001
        return []
    mine = {os.getpid(), os.getppid()}
    pids = []
    for line in out.splitlines():
        pid_s, _, cmd = line.strip().partition(" ")
        if not pid_s.isdigit() or int(pid_s) in mine:
            continue
        if ("Roxxe.app/Contents/MacOS/Roxxe" in cmd or "Click.app/Contents/MacOS/Click" in cmd) \
                and "--selftest" not in cmd:  # (Click is this app's old name: an old copy must close too)
            pids.append(int(pid_s))
    return pids


def _sign_copy(app) -> bool:
    """Stamp an installed copy with this Mac's own signature (see selfsign.py). Never blocks Roxxe."""
    try:
        from .selfsign import Signer

        Signer(config.config_dir()).sign(app)
        _reset_old_permissions()
        return True
    except Exception as exc:  # noqa: BLE001
        logging.getLogger("click").warning("couldn't sign Roxxe on this Mac: %s", exc)
        return False


def _reset_old_permissions() -> None:
    """Once: forget permissions granted to builds with the old shared signature, so that signature
    (which is now public) can never be used to get them. Roxxe asks again with its new signature."""
    marker = config.config_dir() / "permissions-reset-v2"
    if marker.exists():
        return
    import subprocess

    for service in ("ScreenCapture", "Accessibility"):
        subprocess.run(["tccutil", "reset", service, "app.click.assistant"], capture_output=True, timeout=15)
    marker.write_text("done")


def _build_id(app) -> str:
    """This exact build (not just its version number: several builds can share one, and each must get stamped)."""
    import subprocess

    try:
        r = subprocess.run(["codesign", "-dvvv", str(app)], capture_output=True, text=True, timeout=30)
        for line in (r.stderr + r.stdout).splitlines():
            if line.startswith("CDHash="):
                return line.split("=", 1)[1].strip()
    except Exception:  # noqa: BLE001
        pass
    from . import __version__
    return __version__


def _finish_install() -> None:
    """Running from Applications but not yet stamped with this Mac's signature (a fresh download):
    make a stamped copy, swap it in after Roxxe quits, and reopen. Takes a few seconds, once per update."""
    import os
    import subprocess

    me = _bundle_path()
    if not me or not str(me).startswith("/Applications/"):
        return
    from .selfsign import Signer

    if Signer.signed_by_us(me):
        return
    tried = config.config_dir() / "install-attempt"
    build = _build_id(me)
    if tried.exists() and tried.read_text().strip() == build:
        return  # already tried for this exact build: never loop
    tried.write_text(build)
    staging = me.with_name(".Roxxe-installing.app")
    try:
        subprocess.run(["chmod", "-R", "u+w", str(staging)], timeout=60, capture_output=True)
        subprocess.run(["rm", "-rf", str(staging)], timeout=60)
        subprocess.run(["ditto", str(me), str(staging)], check=True, timeout=300)
        if not _sign_copy(staging):
            subprocess.run(["chmod", "-R", "u+w", str(staging)], timeout=60, capture_output=True)
            subprocess.run(["rm", "-rf", str(staging)], timeout=60)
            return
    except Exception as exc:  # noqa: BLE001
        logging.getLogger("click").warning("finishing install failed: %s", exc)
        return
    swap = (f'while kill -0 {os.getpid()} 2>/dev/null; do sleep 0.3; done; '
            f'chmod -R u+w "{me}"; rm -rf "{me}" && mv "{staging}" "{me}" && open "{me}"')
    subprocess.Popen(["/bin/sh", "-c", swap], start_new_session=True,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    sys.exit(0)


def _move_to_applications() -> None:
    """Opened from the disk image, Downloads or anywhere outside Applications: offer to move Roxxe into
    Applications (replacing any old copy) and reopen from there. macOS's "Quit & Reopen" after granting
    permissions reopens the copy in Applications, so an old copy there would come back otherwise."""
    import shutil
    import subprocess

    me = _bundle_path()
    if not me or str(me).startswith("/Applications/"):
        return
    from PySide6.QtWidgets import QMessageBox

    box = QMessageBox()
    box.setWindowTitle("Move Roxxe to Applications?")
    box.setText("Roxxe works best from your Applications folder.\n\nMove it there now? "
                "Any older Roxxe in Applications will be replaced.")
    move = box.addButton("Move to Applications", QMessageBox.AcceptRole)
    box.addButton("Not now", QMessageBox.RejectRole)
    box.exec()
    if box.clickedButton() is not move:
        return
    dest = "/Applications/Roxxe.app"
    try:
        subprocess.run(["pkill", "-f", dest + "/Contents/MacOS/Roxxe"], timeout=5)
        if shutil.os.path.exists(dest):
            subprocess.run(["chmod", "-R", "u+w", dest], timeout=60, capture_output=True)  # signed copies are part read-only
            shutil.rmtree(dest)
        subprocess.run(["ditto", str(me), dest], check=True, timeout=300)
        _sign_copy(Path(dest))
        subprocess.run(["open", "-n", dest], timeout=30)
    except Exception as exc:  # noqa: BLE001
        QMessageBox.warning(None, "Couldn't move Roxxe",
                            f"Please drag Roxxe into Applications yourself.\n\n({exc})")
        return
    if str(me).startswith("/Volumes/"):  # opened from the disk image: eject it
        subprocess.Popen(["/bin/sh", "-c", f'sleep 3; hdiutil detach "{me.parent}" -quiet'],
                         start_new_session=True)
    sys.exit(0)


def _link_in(args: list[str]) -> str:
    """The roxxe://seat/... link Roxxe was opened with (Windows and Linux put it after the program's name)."""
    return next((a[:80] for a in args[1:] if a.lower().startswith("roxxe:")), "")


def _hub_team():
    """The box part, when it runs inside this app."""
    if "app.main" not in sys.modules:
        return None
    from app import team

    return team


def _offer_seat(text: str, how: str) -> bool:
    """Hand an invite's code to the screen that's waiting for one. The person still presses Join."""
    global _early_link
    if how == "link" and not text.lower().startswith("roxxe:"):
        return False
    team = _hub_team()
    if team is None:
        if how == "link":
            _early_link = text[:80]  # Roxxe is still starting: kept until the code screen is ready
        return False
    return team.offer_seat(text, how)


_early_link = ""


def _opened_invite() -> str:
    """The code from an invite link the person opened (the setup window fills it in), or ""."""
    team = _hub_team()
    if team is None:
        return ""
    link = _early_link or _link_in(sys.argv)
    if link and not team.offered()["code"]:
        _offer_seat(link, "link")
    o = team.offered()
    return o["code"] if o["how"] == "link" else ""


def _qt_app():
    """The Qt app, which also receives roxxe:// links (a Mac hands them over as an event to the app itself). Never an app-wide
    event filter: with one, every event of every web page went through Python, and that crashed the chat window."""
    from PySide6.QtWidgets import QApplication

    class RoxxeApp(QApplication):
        on_link = None

        def event(self, e):
            if e.type() == QEvent.Type.FileOpen and e.url().scheme().lower() == "roxxe":
                _offer_seat(e.url().toString(), "link")
                if self.on_link:
                    self.on_link()
                return True
            return super().event(e)

    return QApplication.instance() or RoxxeApp(sys.argv)


def _already_running() -> bool:
    """If Roxxe is already running, ask it to show its chat and return True."""
    from PySide6.QtNetwork import QLocalSocket

    sock = QLocalSocket()
    sock.connectToServer(_INSTANCE)
    if sock.waitForConnected(300):
        sock.write(_link_in(sys.argv).encode() or b"show")
        sock.waitForBytesWritten(300)
        sock.disconnectFromServer()
        return True
    return False


def _listen_for_reopen(app) -> None:
    from PySide6.QtNetwork import QLocalServer

    QLocalServer.removeServer(_INSTANCE)  # clears a stale one left by a crash
    server = QLocalServer()
    server.listen(_INSTANCE)

    def on_conn():
        conn = server.nextPendingConnection()
        if conn:
            said = bytes(conn.readAll()) if conn.bytesAvailable() or conn.waitForReadyRead(200) else b""
            _offer_seat(said[:80].decode("utf-8", "replace"), "link")
            conn.close()
        if app.opening:
            if getattr(app, "_intro", None) is not None:
                app._intro.raise_()
            return
        if app.bubble:
            app.bubble.show()
        if app.tile and not app.tile.isVisible():
            app.toggle_tile()

    server.newConnection.connect(on_conn)
    app._instance_server = server


def _hide_dock_icon() -> None:
    if sys.platform == "darwin":
        try:
            from AppKit import NSApplication

            NSApplication.sharedApplication().setActivationPolicy_(1)  # accessory: menu bar only
        except Exception:  # noqa: BLE001
            pass


def _linux_name() -> str:
    try:
        import platform

        return platform.freedesktop_os_release().get("PRETTY_NAME", "Linux")
    except OSError:
        return "Linux"


def _webengine_env() -> None:
    import os

    flags = os.environ.get("QTWEBENGINE_CHROMIUM_FLAGS", "")
    # The chat page is served from this computer; never send it through a system proxy or VPN.
    flags += " --no-proxy-server"
    if getattr(sys, "frozen", False):
        # Chromium's sandbox helper often fails inside a packaged (unnotarized) app and the page never
        # loads. The page is Roxxe's own local chat, so it's safe to run without it.
        flags += " --no-sandbox"
        os.environ["QTWEBENGINE_DISABLE_SANDBOX"] = "1"
        # Tell the web engine exactly where its files are. Left to guess inside the packaged app, it looked one
        # folder too high and created an empty QtWebEngineCore.framework/Versions/Resources inside Roxxe itself,
        # which broke Roxxe's signature: macOS then refused Screen Recording and Accessibility even though
        # Settings showed them on (and every new install looked like a stranger).
        res = _webengine_resources()
        if res:
            os.environ.setdefault("QTWEBENGINE_RESOURCES_PATH", str(res))
            os.environ.setdefault("QTWEBENGINE_LOCALES_PATH", str(res / "qtwebengine_locales"))
    os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = flags.strip()


def _webengine_resources():
    """The packaged web engine's real Resources folder (QtWebEngineCore.framework/Versions/A/Resources)."""
    from pathlib import Path

    base = Path(getattr(sys, "_MEIPASS", "")) / "PySide6" / "Qt" / "lib" / "QtWebEngineCore.framework" / "Versions"
    for v in ("A", "Current"):
        if (base / v / "Resources" / "qtwebengine_resources.pak").exists():
            return (base / v / "Resources").resolve()
    return None


_VERSIONS_DIRS: list | None = None


def keep_bundle_sealed() -> list[str]:
    """Safety net: take out any empty folder that appeared inside a framework's Versions folder of the running,
    packaged Roxxe (it breaks the signature, and with it the Mac permissions). Only empty, non-version folders.
    (The frameworks are found once; after that each check only looks in those few folders.)"""
    global _VERSIONS_DIRS
    if not getattr(sys, "frozen", False):
        return []
    from pathlib import Path

    app = Path(sys.executable).resolve().parents[2]  # .../Roxxe.app
    if app.suffix != ".app":
        return []
    try:
        if _VERSIONS_DIRS is None:
            _VERSIONS_DIRS = [v for v in app.rglob("*.framework/Versions") if v.is_dir() and not v.is_symlink()]
        removed = []
        for versions in _VERSIONS_DIRS:
            current = versions / "Current"
            keep = {current.resolve().name} if current.is_symlink() else set()
            for entry in versions.iterdir():
                if entry.name == "Current" or entry.name in keep or entry.is_symlink() or not entry.is_dir():
                    continue
                if not any(entry.iterdir()):
                    entry.rmdir()
                    removed.append(str(entry.relative_to(app)))
        return removed
    except Exception:  # noqa: BLE001
        return []


def _crash_log() -> None:
    """If Roxxe ever closes unexpectedly, the reason is written to crash.log (Check Roxxe shows it)."""
    import faulthandler

    try:
        path = config.config_dir() / "crash.log"
        if path.exists() and path.stat().st_size > 0:
            old = path.with_name("crash-previous.log")
            path.replace(old)
            logging.getLogger("click").warning("Roxxe closed unexpectedly last time; details in %s", old)
        global _crash_file
        _crash_file = open(path, "w")  # noqa: SIM115 - kept open for the life of the app
        faulthandler.enable(_crash_file, all_threads=True)
        import signal

        if hasattr(signal, "SIGTRAP"):  # macOS "dispatch assert" crashes arrive as SIGTRAP
            faulthandler.register(signal.SIGTRAP, _crash_file, all_threads=True, chain=True)
    except Exception:  # noqa: BLE001
        pass


_crash_file = None


def main() -> int:
    if "--engine-server" in sys.argv:  # Roxxe's own AI engine, running as a helper (see engine.py)
        from .engine import run_server_from_argv

        return run_server_from_argv(sys.argv)
    if "--pagecheck" in sys.argv:  # tries out a page Roxxe wrote, out of sight (see pagecheck.py)
        from .pagecheck import main as try_page

        try_page(sys.argv[sys.argv.index("--pagecheck") + 1])
        return 0
    if "--pageread" in sys.argv:  # reads a website as a browser shows it, out of sight (see pagereader.py)
        from .pagereader import main as read_pages

        read_pages(sys.argv[sys.argv.index("--pageread") + 1:])
        return 0
    if "--selftest-sign" in sys.argv:  # build check: can this Mac stamp Roxxe with its own signature?
        from .selfsign import selftest

        return selftest(_bundle_path())
    if sys.platform in ("win32", "linux"):
        from .pcsys import system as winsys

        if sys.platform == "linux":  # Roxxe's orb and pill sit on top of other windows: only X11 (or XWayland) lets them
            import os as _os

            _os.environ.setdefault("QT_QPA_PLATFORM", "xcb")
        winsys.fix_output()
        winsys.quiet_helpers()
    _webengine_env()
    if sys.platform == "darwin" and "--selftest" not in sys.argv and not os.environ.get("CLICK_CI_REALSTART"):
        _close_other_copies()  # first: an old Click/Roxxe still running must not write into the data folder we move
    if "--selftest" not in sys.argv:
        from . import startover

        startover.finish(config.config_dir())  # "Start over" was pressed: forget everything before anything opens
    # Roxxe checks which AI models are loaded every 5 seconds: when that works, it isn't worth a line in the log each time
    logging.getLogger("httpx").addFilter(lambda r: not ("/api/ps" in r.getMessage() and " 200 " in r.getMessage()))
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s",
                        handlers=[logging.StreamHandler(),
                                  logging.FileHandler(config.config_dir() / "companion.log", encoding="utf-8")])
    try:
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QGuiApplication

        QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    except Exception:  # noqa: BLE001
        pass
    _crash_log()
    app = App()
    code = app.run()
    try:  # a normal quit: no crash to report
        if _crash_file:
            _crash_file.close()
            (config.config_dir() / "crash.log").unlink(missing_ok=True)
    except Exception:  # noqa: BLE001
        pass
    return code
