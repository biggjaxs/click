"""Dictation: a small pill at the bottom of the screen. Click it and talk; click again and Roxxe types clean text where
your cursor is, in any app. Everything stays on this Mac:

  microphone -> whisper.cpp (the offline speech engine already inside Roxxe) -> the hub tidies the words
  (pi-hub/app/dictation.py: fillers, spelling, punctuation, lists) -> pasted into the app you're in.

The pill never takes focus away from the app you're typing in. The paste is marked "temporary" so the clipboard
history doesn't keep it, and your own clipboard is put back afterwards. Esc or the x cancels; nothing is kept.
"""
from __future__ import annotations

import logging
import math
import sys
import tempfile
import threading
import time
from pathlib import Path

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QApplication, QWidget

log = logging.getLogger("click.dictate")

MAX_SECONDS = 6 * 60
TRANSIENT = "org.nspasteboard.TransientType"


# ------------------------------------------------------------------------------------------------- typing it in
def paste_clean(text: str, keep: bool = False) -> None:
    """Paste into the front app; the clipboard history skips it and your clipboard comes back afterwards."""
    if sys.platform in ("win32", "linux"):
        return _paste_windows(text, keep)
    from AppKit import NSPasteboard, NSPasteboardTypeString

    from .macinput import press

    pb = NSPasteboard.generalPasteboard()
    old = pb.stringForType_(NSPasteboardTypeString)

    def put(s: str) -> None:
        pb.clearContents()
        pb.declareTypes_owner_([NSPasteboardTypeString, TRANSIENT], None)
        pb.setString_forType_(s, NSPasteboardTypeString)
        pb.setString_forType_("", TRANSIENT)

    put(text)
    time.sleep(0.08)
    press("cmd+v")
    time.sleep(0.45)
    if keep:  # we couldn't tell if it landed: leave it ready for Command+V
        pb.clearContents()
        pb.setString_forType_(text, NSPasteboardTypeString)
    elif old is not None:
        put(str(old))


def _paste_windows(text: str, keep: bool) -> None:
    from .pcsys import system as winsys

    try:
        old = None if winsys.clipboard_is_secret() else winsys.clipboard_text()
    except OSError:
        old = None
    if winsys.text_box_focused() is False and sys.platform == "linux":  # (Wayland: Roxxe can't press keys in other apps)
        return winsys.set_clipboard(text)
    winsys.set_clipboard(text, private=True)
    time.sleep(0.08)
    winsys.tap(0x11, 0x56)  # Ctrl+V
    time.sleep(0.45)
    if keep:
        winsys.set_clipboard(text)
    elif old is not None:
        winsys.set_clipboard(old, private=True)


# ------------------------------------------------------------------------------------------------- the key
CTRL, OPT, CMD, SHIFT, FN = 1 << 18, 1 << 19, 1 << 20, 1 << 17, 1 << 23
KEY_DOWN, KEY_UP, FLAGS = 10, 11, 12
_MOD = {"right_option": (61, OPT), "left_option": (58, OPT), "right_command": (54, CMD), "right_control": (62, CTRL),
        "left_control": (59, CTRL), "fn": (63, FN)}
_BITS = {"ctrl": CTRL, "opt": OPT, "cmd": CMD, "shift": SHIFT}
PRESETS = {"ctrl_opt_space": {"mods": ["ctrl", "opt"], "code": 49}, "ctrl_opt_d": {"mods": ["ctrl", "opt"], "code": 2},
           "right_option": {"mod": "right_option"}, "fn": {"mod": "fn"}}


def key_spec(settings) -> tuple | None:
    """The dictation key from Settings: ("mod", keycode, flag) for one modifier key on its own, ("combo", flags,
    keycode) for a key with modifiers, or None when it's off."""
    name = settings.get("dictation_shortcut", "ctrl_opt_space")
    k = (settings.get("dictation_custom") or {}) if name == "custom" else PRESETS.get(name)
    if not k:
        return None
    if k.get("mod") in _MOD:
        code, flag = _MOD[k["mod"]]
        return ("mod", code, flag)
    try:
        return ("combo", sum(_BITS[m] for m in set(k.get("mods") or []) if m in _BITS), int(k["code"]))
    except (KeyError, TypeError, ValueError):
        return None


def key_event(spec, etype: int, code: int, flags: int, repeat: bool = False) -> str | None:
    """Is this keyboard event the dictation key going "down" or "up"? (None if it's something else.)"""
    if not spec:
        return None
    if spec[0] == "mod":
        if etype == FLAGS and code == spec[1]:
            return "down" if flags & spec[2] else "up"
        return None
    want, key = spec[1], spec[2]
    if code != key:
        return None
    if etype == KEY_DOWN and not repeat and (flags & (CTRL | OPT | CMD | SHIFT)) == want:
        return "down"
    if etype == KEY_UP:
        return "up"
    return None


TEXT_ROLES = {"AXTextField", "AXTextArea", "AXComboBox", "AXSearchField", "AXSecureTextField"}
# things you can click that are clearly not a place to type: a file list, a button, a picture, the desktop...
NOT_TEXT = {"AXList", "AXOutline", "AXTable", "AXBrowser", "AXRow", "AXCell", "AXButton", "AXImage", "AXScrollArea",
            "AXMenu", "AXMenuItem", "AXMenuBar", "AXCheckBox", "AXRadioButton", "AXSlider", "AXPopUpButton",
            "AXToolbar", "AXStaticText", "AXLink", "AXTabGroup", "AXDockItem", "AXDisclosureTriangle"}


def text_box_focused() -> bool | None:
    """Is the cursor in a place you can type (a text box) right now? True, False, or None if macOS won't say."""
    if sys.platform in ("win32", "linux"):
        from .pcsys import system as winsys

        return winsys.text_box_focused()
    try:
        from AppKit import NSWorkspace
        from ApplicationServices import (AXUIElementCopyAttributeValue, AXUIElementCreateApplication,
                                         AXUIElementIsAttributeSettable)

        app = NSWorkspace.sharedWorkspace().frontmostApplication()
        if app is None:
            return None
        err, el = AXUIElementCopyAttributeValue(AXUIElementCreateApplication(app.processIdentifier()),
                                                "AXFocusedUIElement", None)
        finder = app.bundleIdentifier() == "com.apple.finder"
        if err or el is None:
            # -25212 "nothing focused": Chrome-based apps (Claude, Slack, Chrome, VS Code) often say this even with
            # the cursor in a text box, so only Finder (the desktop) counts as sure
            log.info("dictation text box check: %s says nothing is focused (%s)", app.localizedName(), err)
            return False if err == -25212 and finder else None
        role = AXUIElementCopyAttributeValue(el, "AXRole", None)[1]
        log.info("dictation text box check: %s, %s", app.localizedName(), role)
        if role in TEXT_ROLES:
            return True
        if AXUIElementCopyAttributeValue(el, "AXEditable", None)[1]:       # web pages' typing areas
            return True
        err, settable = AXUIElementIsAttributeSettable(el, "AXValue", None)
        if not err and settable and role not in NOT_TEXT:
            return True
        if role in NOT_TEXT or finder:   # Finder: the desktop or a window
            return False
        return None   # an app that doesn't say (Slack, some web pages): type it anyway, and keep a copy
    except Exception:  # noqa: BLE001
        log.debug("couldn't check the focused text box", exc_info=True)
        return None


_activity: dict = {}


def _full_speed(on: bool) -> None:
    """While you dictate, ask macOS not to slow Roxxe down (App Nap): Roxxe runs in the background, and on a busy
    Mac a slowed-down Roxxe took 34 s instead of 3 s to turn 3 seconds of speech into text."""
    try:
        from Foundation import NSProcessInfo

        info = NSProcessInfo.processInfo()
        if on and "a" not in _activity:
            # user-initiated + latency-critical: full speed (the computer may still sleep when idle)
            _activity["a"] = info.beginActivityWithOptions_reason_(0x00FFFFFF | 0xFF00000000, "Dictation")
        elif not on and "a" in _activity:
            info.endActivity_(_activity.pop("a"))
    except Exception:  # noqa: BLE001
        log.debug("couldn't change App Nap", exc_info=True)


def copy_only(text: str) -> None:
    """Put the text on the clipboard so it can be pasted with Command+V."""
    if sys.platform in ("win32", "linux"):
        from .pcsys import system as winsys

        return winsys.set_clipboard(text)
    from AppKit import NSPasteboard, NSPasteboardTypeString

    pb = NSPasteboard.generalPasteboard()
    pb.clearContents()
    pb.setString_forType_(text, NSPasteboardTypeString)


# ------------------------------------------------------------------------------------------------- recording
class Recorder:
    """Records until stopped (no auto-stop: you may pause to think), up to six minutes."""

    def __init__(self):
        self.chunks: list = []
        self.levels: list[float] = []   # one loudness value per chunk (0.05 s), to find the pauses
        self.level = 0.0
        self._on = False
        self._thread: threading.Thread | None = None
        self.error = ""

    def start(self) -> None:
        self.chunks, self.levels, self.error, self._on = [], [], "", True
        self.peak_db, self.heard = -120.0, False
        self._thread = threading.Thread(target=self._run, name="roxxe-dictate-mic", daemon=True)
        self._thread.start()

    def _run(self) -> None:
        import numpy as np
        import sounddevice as sd

        from . import mic

        heard = {"any": False, "zeros": 0}
        self.heard = False

        def cb(indata, frames, t, status):
            chunk = mic.to_16k(indata, rate)
            if not heard["any"]:
                if np.any(chunk):
                    heard["any"] = self.heard = True
                else:
                    heard["zeros"] += 1
            self.chunks.append(chunk)
            rms = float(np.sqrt(np.mean(chunk.astype(np.float32) ** 2))) / 32768.0
            db = 20 * math.log10(max(rms, 1e-6))
            self.level = max(0.0, min(1.0, (db + 52) / 40))
            self.levels.append(self.level)
            self.peak_db = max(getattr(self, "peak_db", -120.0), db)

        t0 = time.time()
        for attempt in (1, 2):
            try:
                dev, rate, name = mic.pick(force=attempt == 2)
                if mic.built_in(name) and mic.lid_closed():
                    self.error = mic.LID_CLOSED  # the built-in mic is switched off with the lid shut
                    log.info("dictation: %s", self.error)
                    break
                self.mic_name = name
                log.info("dictation mic: %s at %d Hz%s", name, rate, " (second try)" if attempt == 2 else "")
                heard["zeros"] = 0
                with sd.InputStream(device=dev, samplerate=rate, channels=1, dtype="int16",
                                    blocksize=int(rate * 0.05), callback=cb):
                    while self._on and time.time() - t0 < MAX_SECONDS:
                        time.sleep(0.05)
                        # Bluetooth mics (AirPods) take 1-3 s to start sending; but 2 s of sound that is exactly
                        # zero means macOS gave Roxxe a microphone that isn't there any more: look again, once
                        if attempt == 1 and not heard["any"] and heard["zeros"] >= 40:
                            break
                if heard["any"] or not self._on or attempt == 2:
                    break
                log.info("dictation: no sound at all from %s, looking for the mic again", name)
            except Exception as exc:  # noqa: BLE001
                log.warning("dictation mic failed (try %d): %s", attempt, exc)
                if attempt == 2:
                    self.error = ("Roxxe can't use the microphone. Turn it on in System Settings > Privacy & Security > "
                                  "Microphone.") if "PortAudio" in type(exc).__name__ or "Error" in type(exc).__name__ else str(exc)
        self._on = False

    def stop(self) -> Path | None:
        import wave

        import numpy as np

        self._on = False
        if self._thread:
            self._thread.join(timeout=2)
        if not self.chunks:
            return None
        audio = np.concatenate(self.chunks)
        self.chunks = []
        if len(audio) < 16000 * 0.4:  # under half a second: nothing said
            return None
        wav = Path(tempfile.mkstemp(suffix=".wav")[1])
        with wave.open(str(wav), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(16000)
            w.writeframes(audio.tobytes())
        return wav

    def halt(self) -> None:
        """Stop the microphone and keep what was recorded."""
        self._on = False
        if self._thread:
            self._thread.join(timeout=2)

    def wav(self, a: int, b: int | None = None) -> Path | None:
        """A .wav of chunks a..b (None if it's under half a second)."""
        import wave

        import numpy as np

        part = self.chunks[a:b]
        if not part:
            return None
        audio = np.concatenate(part)
        if len(audio) < 16000 * 0.4:
            return None
        f = Path(tempfile.mkstemp(suffix=".wav")[1])
        with wave.open(str(f), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(16000)
            w.writeframes(audio.tobytes())
        return f

    def pause_at(self, start: int, min_s: float = 8.0, quiet_s: float = 0.45) -> int | None:
        """If you've talked for a while since `start` and just paused, the chunk in the middle of that pause.
        (8 s, not 4: with more words around them, words are understood better.)"""
        lv, n = self.levels, len(self.levels)
        q = int(quiet_s / 0.05)
        if n - start < int(min_s / 0.05) or n < q + 1:
            return None
        recent = sorted(lv[start:n])
        floor = recent[len(recent) // 10] if recent else 0.0   # the room's own noise
        thr = min(0.32, floor + 0.12)
        if all(x < thr for x in lv[n - q:n]):
            return n - q // 2
        return None

    def cancel(self) -> None:
        self._on = False
        self.chunks = []
        self.levels = []

    @property
    def on(self) -> bool:
        return self._on


def _blank(text: str) -> bool:
    """What the speech engine 'hears' in silence."""
    t = text.lower().strip(" .!")
    return t in ("you", "thank you", "thanks", "bye", "[blank_audio]", "blank audio", "(silence)", "[silence]") or \
        t.startswith("[") and t.endswith("]")


# ------------------------------------------------------------------------------------------------- the pill
class DictationPill(QWidget):
    """idle (a slim bar) -> hover (Dictate) -> listening (live wave, stop and cancel) -> working -> done."""

    _done = Signal(str, str)      # (state, message) from the worker thread

    def __init__(self, voice, hub_url_fn, settings, notify=lambda t: None, on_start=lambda: None):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
                         | Qt.NoDropShadowWindowHint | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_MacAlwaysShowToolWindow)
        self.setMouseTracking(True)
        self.voice, self.hub_url_fn, self.settings, self.notify = voice, hub_url_fn, settings, notify
        self.on_start = on_start  # wakes Roxxe's brain while you talk, so the tidy-up is ready when you stop
        self.rec = Recorder()
        self.state = "idle"           # idle | listening | working | done | error | setup
        self.message = ""
        self.hover = False
        self.t0 = time.monotonic()
        self.levels = [0.0] * 28
        self.hands_free = self._skip_up = self._await_second = False
        self._temp = False
        self._w = 46.0                # the capsule's drawn width (animated)
        self._h = 8.0
        self.anim = QVariantAnimation(self)
        self.anim.setDuration(260)
        self.anim.setEasingCurve(QEasingCurve.OutCubic)
        self.anim.valueChanged.connect(self._size_step)
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self._tick)
        self._done.connect(self._finish)
        self._fit()
        self._target()

    # ---- where and how big
    MX, MT, MB = 10, 6, 8   # room around the pill (the window is only as big as the pill, so it never blocks clicks)

    def _fit(self) -> None:
        """Size the window to the pill and keep it centred just above the bottom of the screen."""
        w, h = int(self._w + 2 * self.MX), int(self._h + self.MT + self.MB)
        scr = QApplication.primaryScreen().availableGeometry()
        self.setFixedSize(w, h)
        self.move(scr.center().x() - w // 2, scr.bottom() - h - 4)

    def _goal(self) -> tuple[float, float]:
        if self.state == "listening":
            return (222.0, 40.0) if self.hands_free else (196.0, 40.0)
        if self.state in ("working", "done", "error", "setup", "copied"):
            return (max(150.0, min(420.0 if self.state == "error" else 280.0, 64 + 6.6 * len(self.message))), 36.0)
        return (118.0, 32.0) if self.hover else (46.0, 8.0)

    def _target(self) -> None:
        w, h = self._goal()
        self.anim.stop()
        self.anim.setStartValue(QPointF(self._w, self._h))
        self.anim.setEndValue(QPointF(w, h))
        self.anim.start()

    def _size_step(self, v) -> None:
        self._w, self._h = v.x(), v.y()
        self._fit()
        self.update()

    def _capsule(self) -> QRectF:
        return QRectF(self.MX, self.MT, self._w, self._h)

    # ---- mouse
    def enterEvent(self, _):
        self.hover = True
        if self.state == "idle":
            self._target()

    def leaveEvent(self, _):
        self.hover = False
        if self.state == "idle":
            self._target()

    def mousePressEvent(self, e):
        p = e.position()
        r = self._capsule()
        if self.state == "listening":
            if p.x() < r.left() + 44:     # the x on the left cancels
                self.cancel()
            else:
                self.stop()
        elif self.state in ("idle", "done", "error", "copied"):
            self.start()
            self.hands_free = True

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape and self.state == "listening":
            self.cancel()

    # ---- the steps
    def start(self) -> None:
        ok, why = self.voice.available()
        if not ok:
            return self._show("error", why or "Dictation isn't available here.")
        if not self.voice.model_ready():
            return self._get_model()
        _full_speed(True)
        getattr(self.voice, "get_better", lambda: None)()  # the better speech model, once, in the background
        self.rec.start()
        self._live_start()
        try:
            self.on_start()
        except Exception:  # noqa: BLE001
            log.debug("dictation wake-up failed", exc_info=True)
        self.state, self.message, self.t0 = "listening", "", time.monotonic()
        self.levels = [0.0] * len(self.levels)
        self.timer.start(16)
        self._target()

    def _get_model(self) -> None:
        self._show("setup", "Getting the speech engine ready\u2026", keep=True)

        def work():
            try:
                self.voice.download_model(lambda pct: None)
                self._done.emit("done", "Ready. Click to dictate")
            except Exception as exc:  # noqa: BLE001
                log.warning("speech model download failed: %s", exc)
                self._done.emit("error", "Couldn't get the speech engine. Check the internet and try again.")

        threading.Thread(target=work, daemon=True, name="roxxe-dictate-setup").start()

    # ---- the key: hold to talk; double-press for hands-free (press once more to finish)
    HOLD_S, DOUBLE_S = 0.35, 0.45

    def key_down(self) -> None:
        now = time.monotonic()
        if self.state == "listening":
            if self.hands_free:            # hands-free: one press finishes and types it
                self._skip_up = True
                return self.stop()
            if self._await_second:         # the second press of a double-press: hands-free
                self._await_second = False
                self.hands_free = True
                self._skip_up = True
                self._target()
                return
            return
        if self.state in ("working", "setup"):
            return
        self.hands_free, self._skip_up, self._await_second = False, False, False
        if not self.isVisible():
            self._temp = True
            self.show()
        self._down_at = now
        log.info("dictation: listening (key down)")
        self.start()                       # listening starts the moment the key goes down

    def key_up(self) -> None:
        if self._skip_up:
            self._skip_up = False
            return
        if self.state != "listening" or self.hands_free:
            return
        if time.monotonic() - getattr(self, "_down_at", 0) >= self.HOLD_S:
            return self.stop()             # held: let go and it's typed
        self._await_second = True          # a quick press: wait for a second one
        QTimer.singleShot(int(self.DOUBLE_S * 1000), self._single_tap)

    def _single_tap(self) -> None:
        """Only one quick press: nothing to type (hold the key to talk, or double-press for hands-free)."""
        if self._await_second and self.state == "listening" and not self.hands_free:
            self._await_second = False
            log.info("dictation: cancelled (the key was only tapped once)")
            self.rec.cancel()
            self.notify_hint()

    def quiet_cancel(self) -> None:
        """Stop listening without a message (the key was part of another shortcut, or only tapped once)."""
        if self.state != "listening":
            return
        log.info("dictation: cancelled (another key was pressed with it)")
        self.rec.cancel()
        _full_speed(False)
        self.state, self.message = "done", ""
        self._back_to_idle()

    def notify_hint(self) -> None:
        self._show("done", "Hold to talk, or press twice for hands-free")

    def toggle(self) -> None:
        """The keyboard shortcut: start listening, or stop and type. Works even when the bar is switched off (it shows
        while you dictate, then hides again)."""
        if self.state == "listening":
            log.info("dictation: stopped by the shortcut or a click")
            return self.stop()
        if self.state in ("working", "setup"):
            return
        if not self.isVisible():
            self._temp = True
            self.show()
        log.info("dictation: listening (shortcut or click)")
        self.start()

    def cancel(self) -> None:
        if self.state != "listening":
            return
        log.info("dictation: cancelled (Esc, Stop or the x)")
        self.rec.cancel()
        self._show("done", "Cancelled")

    # ---- turning speech into text while you talk: at each pause, the part before it is transcribed, so when you stop
    # only the last few seconds are left
    def _hint(self, before: str = "") -> str:
        words = getattr(self, "_words", None) or []
        tail = " ".join(before.split()[-30:])
        return (("Dictation. " + ", ".join(words[:30]) + ". ") if words else "Dictation. ") + tail

    def _live_start(self) -> None:
        self._gen = getattr(self, "_gen", 0) + 1
        self._parts: list[str] = []
        self._cut = 0
        self._words = []
        gen = self._gen
        lock = self._live_lock = threading.Lock()

        def fetch_words():
            url = (self.hub_url_fn() or "").rstrip("/")
            if url:
                try:
                    import httpx

                    self._words = httpx.get(url + "/api/dictate/words", timeout=2).json().get("words") or []
                except Exception:  # noqa: BLE001
                    pass

        def loop():
            fetch_words()
            while self._gen == gen and self.rec.on:
                time.sleep(0.25)
                cut = self.rec.pause_at(self._cut)
                if cut is None:
                    continue
                with lock:
                    wav = self.rec.wav(self._cut, cut)
                    self._cut = cut
                    if wav is None:
                        continue
                    try:
                        text = self.voice.transcribe(wav, hint=self._hint(" ".join(self._parts))).strip()
                    except Exception:  # noqa: BLE001
                        log.info("live transcription failed", exc_info=True)
                        text = ""
                    finally:
                        wav.unlink(missing_ok=True)
                    if self._gen == gen and text and not _blank(text):
                        self._parts.append(text)

        threading.Thread(target=loop, daemon=True, name="roxxe-dictate-live").start()

    def stop(self) -> None:
        self.rec.halt()
        log.info("dictation: stopped after %.1fs (hands-free: %s)", len(self.rec.chunks) * 0.05, self.hands_free)
        if self.rec.error:
            return self._show("error", self.rec.error)
        if not self.rec.chunks or len(self.rec.chunks) * 800 < 16000 * 0.4:
            return self._show("done", "Didn't catch anything")
        self._show("working", "Writing it up\u2026", keep=True)
        threading.Thread(target=self._work, daemon=True, name="roxxe-dictate-work").start()

    def _work(self) -> None:
        import httpx

        gen = self._gen
        t0 = time.monotonic()
        try:
            with self._live_lock:              # wait for a part that's being transcribed right now
                wav = self.rec.wav(self._cut)  # the last few seconds
                self._cut = len(self.rec.chunks)
                if wav is not None:
                    try:
                        text = self.voice.transcribe(wav, hint=self._hint(" ".join(self._parts))).strip()
                    finally:
                        wav.unlink(missing_ok=True)
                    if text and not _blank(text):
                        self._parts.append(text)
            if gen != self._gen:
                return
            raw = " ".join(self._parts).strip()
            t1 = time.monotonic()
            secs, peak = len(self.rec.chunks) * 0.05, getattr(self.rec, "peak_db", -120.0)
            log.info("dictation heard %.1fs of sound, loudest %.0f dB, %d words", secs, peak, len(raw.split()))
            if not raw:
                if peak < -85:   # pure silence: macOS gave Roxxe no sound at all
                    from . import mic
                    name = getattr(self.rec, "mic_name", "") or "the mic"
                    self._done.emit("error", mic.LID_CLOSED if mic.built_in(name) and mic.lid_closed() else
                                    f"No sound from {name}. Check System Settings \u203a Sound \u203a Input")
                else:
                    self._done.emit("done", "Didn't catch anything")
                return
            text, how = raw, "plain"
            url = (self.hub_url_fn() or "").rstrip("/")
            if url:
                try:
                    r = httpx.post(url + "/api/dictate", json={"text": raw}, timeout=12).json()
                    text, how = (r.get("text") or raw).strip(), r.get("how", "?")
                except Exception:  # noqa: BLE001
                    log.info("dictation tidy-up unavailable; typing the plain words", exc_info=True)
            n = len(text.split())
            box = text_box_focused()
            log.info("dictation: %d words, last part %.1fs, tidy-up %.1fs (%s), text box: %s", n, t1 - t0,
                     time.monotonic() - t1, how, box)
            if box is False:   # you clicked away from the text box: keep it for you to paste
                copy_only(text)
                self._done.emit("copied", "Copied \u2014 press Ctrl+V to paste" if sys.platform in ("win32", "linux") else "Copied \u2014 press \u2318V to paste")
                return
            paste_clean(text, keep=box is None)   # not sure it landed: it stays on the clipboard too
            self._done.emit("done", f"Typed {n} word{'s' if n != 1 else ''}" + (" \u00b7 copied too" if box is None else ""))
        except Exception as exc:  # noqa: BLE001
            log.warning("dictation failed: %s", exc)
            self._done.emit("error", "Something went wrong. Try again.")

    def _finish(self, state: str, message: str) -> None:
        self._show(state, message)

    def _show(self, state: str, message: str, keep: bool = False) -> None:
        if state in ("done", "error", "copied"):
            _full_speed(False)
        self.state, self.message = state, message
        self.timer.start(16)
        self._target()
        if not keep:
            QTimer.singleShot(2200 if state == "done" else 6000, self._back_to_idle)

    def _back_to_idle(self) -> None:
        if self.state in ("done", "error", "copied"):
            self.state, self.message = "idle", ""
            self.timer.stop()
            self._target()
            if getattr(self, "_temp", False):  # shown only for the shortcut: hide again
                self._temp = False
                self.hide()

    def _tick(self) -> None:
        if self.state == "listening":
            self.levels = self.levels[1:] + [self.rec.level]
            if not self.rec.on:  # the mic stopped by itself (error or six minutes)
                self.stop()
                return
        self.update()

    # ---- drawing: a dark capsule, white details, one accent colour
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = self._capsule()
        path = QPainterPath()
        path.addRoundedRect(r, r.height() / 2, r.height() / 2)
        idle_thin = self.state == "idle" and not self.hover and self._h < 12
        p.fillPath(path, QColor(20, 20, 24, 150 if idle_thin else 238))
        p.setPen(QPen(QColor(255, 255, 255, 40 if idle_thin else 28), 1))
        p.drawPath(path)
        if r.height() < 20:
            p.end()
            return
        white = QColor(255, 255, 255)
        f = QFont()
        f.setPixelSize(13)
        f.setWeight(QFont.Medium)
        p.setFont(f)
        cy = r.center().y()
        if self.state == "listening":
            # cancel (x) on the left, the live wave in the middle, a white stop square on the right
            x0 = r.left() + 22
            p.setPen(QPen(QColor(255, 255, 255, 150), 1.6, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(x0 - 4, cy - 4), QPointF(x0 + 4, cy + 4))
            p.drawLine(QPointF(x0 - 4, cy + 4), QPointF(x0 + 4, cy - 4))
            bars = len(self.levels)
            left, right = r.left() + 42, r.right() - (72 if self.hands_free else 46)
            if self.hands_free:  # a small lock: hands-free, it keeps listening until you press again
                lx, ly = r.right() - 58, cy
                p.setPen(QPen(QColor(255, 255, 255, 190), 1.5, Qt.SolidLine, Qt.RoundCap))
                p.setBrush(Qt.NoBrush)
                arc = QPainterPath()
                arc.moveTo(lx - 3.5, ly - 1)
                arc.lineTo(lx - 3.5, ly - 3.5)
                arc.cubicTo(lx - 3.5, ly - 8, lx + 3.5, ly - 8, lx + 3.5, ly - 3.5)
                arc.lineTo(lx + 3.5, ly - 1)
                p.drawPath(arc)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(255, 255, 255, 190))
                p.drawRoundedRect(QRectF(lx - 5.5, ly - 1.5, 11, 8), 2, 2)
            step = (right - left) / bars
            p.setPen(Qt.NoPen)
            p.setBrush(white)
            if not getattr(self.rec, "heard", True):  # the mic hasn't sent sound yet (AirPods take 1-3 s to switch on): wait to talk
                a = 0.45 + 0.4 * abs(math.sin(time.monotonic() * 3))
                p.setPen(QColor(255, 255, 255, int(255 * a)))
                p.drawText(QRectF(left, r.top(), right - left, r.height()), Qt.AlignCenter, "Mic starting\u2026")
                p.setPen(Qt.NoPen)
            for i, lv in enumerate(self.levels if getattr(self.rec, "heard", True) else []):
                h = 3 + lv * (r.height() - 16)
                x = left + i * step + step / 2
                p.drawRoundedRect(QRectF(x - 1.25, cy - h / 2, 2.5, h), 1.25, 1.25)
            stop = QRectF(r.right() - 32, cy - 12, 24, 24)
            p.setBrush(QColor(255, 255, 255, 235))
            p.drawEllipse(stop)
            p.setBrush(QColor(20, 20, 24))
            p.drawRoundedRect(QRectF(stop.center().x() - 4.5, stop.center().y() - 4.5, 9, 9), 2, 2)
        elif self.state == "idle":
            # mic + "Dictate"
            self._mic(p, QPointF(r.left() + 26, cy), white)
            p.setPen(white)
            p.drawText(QRectF(r.left() + 40, r.top(), r.width() - 48, r.height()), Qt.AlignVCenter | Qt.AlignLeft, "Dictate")
        else:
            if self.state in ("working", "setup"):
                t = time.monotonic()
                for i in range(3):
                    a = 0.35 + 0.65 * max(0.0, math.sin(t * 6 - i * 0.7))
                    c = QColor(255, 255, 255, int(255 * a))
                    p.setPen(Qt.NoPen)
                    p.setBrush(c)
                    p.drawEllipse(QPointF(r.left() + 18 + i * 8, cy), 2.6, 2.6)
                tx = r.left() + 48
            else:
                ok = self.state in ("done", "copied")
                p.setPen(QPen(QColor("#34c759") if ok else QColor("#ff6961"), 2, Qt.SolidLine, Qt.RoundCap))
                c = QPointF(r.left() + 22, cy)
                if ok:
                    p.drawLine(c + QPointF(-5, 0), c + QPointF(-1.5, 3.5))
                    p.drawLine(c + QPointF(-1.5, 3.5), c + QPointF(5, -4))
                else:
                    p.drawLine(c + QPointF(0, -5), c + QPointF(0, 1.5))
                    p.drawPoint(c + QPointF(0, 5))
                tx = r.left() + 38
            p.setPen(white)
            p.drawText(QRectF(tx, r.top(), r.right() - tx - 14, r.height()), Qt.AlignVCenter | Qt.AlignLeft,
                       p.fontMetrics().elidedText(self.message, Qt.ElideRight, int(r.right() - tx - 14)))
        p.end()

    @staticmethod
    def _mic(p: QPainter, c: QPointF, color: QColor) -> None:
        p.setPen(QPen(color, 1.6, Qt.SolidLine, Qt.RoundCap))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(QRectF(c.x() - 3.5, c.y() - 8, 7, 11), 3.5, 3.5)
        path = QPainterPath()
        path.moveTo(c.x() - 6.5, c.y() - 1)
        path.cubicTo(c.x() - 6.5, c.y() + 6, c.x() + 6.5, c.y() + 6, c.x() + 6.5, c.y() - 1)
        p.drawPath(path)
        p.drawLine(QPointF(c.x(), c.y() + 4.5), QPointF(c.x(), c.y() + 8))
