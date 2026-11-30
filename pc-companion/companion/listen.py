"""Listen & take notes: "listen and take notes" (a class, a talk, a meeting in the room). Roxxe listens through the
microphone, turns speech into text on this Mac in 30-second pieces (each piece of sound is deleted right away), and
when you say "stop taking notes" (or after 4 hours, or if the battery gets low) it writes tidy notes into Apple Notes.

Closing the lid:
- the Mac is kept awake while it listens (caffeinate);
- on MacBooks from 2018 on, the BUILT-IN microphone is switched off in hardware when the lid is closed (a privacy
  feature no app can get around), so with the lid closed use AirPods or another external microphone;
- on battery, macOS sleeps when the lid closes; plug in to keep listening with the lid closed.
"""
from __future__ import annotations

import logging
import re
import subprocess
import sys
import threading
import time

log = logging.getLogger("click.listen")

MAX_HOURS = 4.0


def input_device_name() -> str:
    try:
        import sounddevice as sd

        return str(sd.query_devices(kind="input").get("name", ""))
    except Exception:  # noqa: BLE001
        return ""


def built_in_mic(name: str) -> bool:
    return bool(re.search(r"macbook|built-?in|internal", name or "", re.I))


class Listener:
    """Reuses the call listener's recording and offline speech-to-text (calls.py), with its own start/stop."""

    def __init__(self, app):
        self.app = app
        self.active = False
        self.started = 0.0
        self._caffeinate: subprocess.Popen | None = None
        self._watch: threading.Thread | None = None
        self._rec = None

    def start(self, topic: str = "") -> str:
        if self.active:
            return "I'm already listening and taking notes. Say “stop taking notes” when you're done."
        v = getattr(self.app, "voice", None)
        if v is None or not v.model_ready():
            return "My speech model isn't downloaded yet: talk to me once with the mic button, then try again."
        from .calls import CallWatcher

        self._rec = CallWatcher(self.app)  # the same recording + offline transcription, without call detection
        self._rec.call = topic or "notes"
        self._rec.begin()
        self.active, self.started, self.topic = True, time.time(), topic
        if sys.platform == "darwin":
            try:  # keep the Mac awake while listening (no admin rights needed; ends when listening ends)
                self._caffeinate = subprocess.Popen(["caffeinate", "-i", "-s", "-m"])
            except Exception:  # noqa: BLE001
                self._caffeinate = None
        self._watch = threading.Thread(target=self._guard, name="click-listen-guard", daemon=True)
        self._watch.start()
        mic = input_device_name()
        tips = []
        if built_in_mic(mic):
            tips.append("you're on the built-in microphone, which macOS turns off when the lid is closed (use AirPods "
                        "or another mic to close the lid)")
        b = _battery()
        if b and not b[1]:
            tips.append("you're on battery, so closing the lid would put the Mac to sleep (plug in to close it)")
        return ("Listening and taking notes" + (f" on {topic}" if topic else "") + ". Say “stop taking notes” "
                "when you're done and I'll put tidy notes in Apple Notes." + (" Heads up: " + "; ".join(tips) + "."
                                                                                if tips else ""))

    def stop(self) -> str:
        if not self.active:
            return "I wasn't taking notes."
        self.active = False
        if self._caffeinate is not None:
            self._caffeinate.terminate()
            self._caffeinate = None
        rec, self._rec = self._rec, None
        words = " ".join(rec.transcript) if rec else ""
        if rec:
            rec.recording = False
            rec._stop_rec.set()
            if rec._rec_thread:
                rec._rec_thread.join(timeout=150)
            words = " ".join(rec.transcript).strip()
            self.app.bridge.indicator.emit("listen", False)
        mins = max(1, int((time.time() - self.started) / 60))
        if len(words.split()) < 15:
            return f"I listened for {mins} min but didn't hear enough to make notes."
        self.app.server.send_event_threadsafe("system", "listen_notes", {
            "topic": getattr(self, "topic", ""), "started": self.started, "ended": time.time(), "transcript": words[:200000]})
        return f"Got {mins} min of talk. Writing your notes now; they'll be in Apple Notes in a moment."

    def _guard(self) -> None:
        """Stops by itself after MAX_HOURS or when the battery is nearly empty (and says so)."""
        while self.active:
            time.sleep(30)
            b = _battery()
            too_long = time.time() - self.started > MAX_HOURS * 3600
            if (b and b[0] <= 10 and not b[1]) or too_long:
                msg = self.stop()
                self.app.bridge.voiceStatus.emit(("Battery low: " if not too_long else "4 hours: ") + msg)
                return


def _battery():
    try:
        from .brain import battery

        return battery()
    except Exception:  # noqa: BLE001
        return None
