"""Live listening for call dings: the Mac's own speech recognition turns speech into text word by word as people
talk (on this Mac only: Roxxe asks for on-device recognition and doesn't use it if the Mac can't do that), so
Roxxe can ding you about a second after someone says your word.

Roxxe tells the recognizer your keywords up front ("contextual strings"), so names like "Jackson" are heard right more
often. Nothing is recorded or saved: the sound goes straight into the recognizer and only the words come back.

If live recognition isn't available (permission declined, or this Mac can't do it on-device), calls.py falls back to
checking short, overlapping pieces of sound with Roxxe's own speech engine.
"""
from __future__ import annotations

import logging
import sys
import threading
import time

log = logging.getLogger("click.livehear")

TASK_S = 50.0  # Apple stops a recognition after about a minute: start a fresh one before that


def authorized(timeout: float = 30.0) -> bool:
    """Ask once for Speech Recognition permission (macOS shows its own prompt the first time)."""
    if sys.platform != "darwin":
        return False
    try:
        import Foundation
        import Speech
    except Exception:  # noqa: BLE001
        return False
    # macOS kills the whole app if it asks for speech permission without the explanation text in Info.plist
    # (true when Roxxe runs from the source folder). Without it, use the fallback listener instead.
    if not Foundation.NSBundle.mainBundle().objectForInfoDictionaryKey_("NSSpeechRecognitionUsageDescription"):
        return False
    status = Speech.SFSpeechRecognizer.authorizationStatus()
    if status == 3:  # authorized
        return True
    if status != 0:  # denied or restricted
        return False
    done = threading.Event()
    result = {}

    def handler(s):
        result["s"] = s
        done.set()

    Speech.SFSpeechRecognizer.requestAuthorization_(handler)
    done.wait(timeout)
    return result.get("s") == 3


class LiveHearer:
    """Calls on_words(text) with the newest words heard, about every half second while people talk."""

    def __init__(self, on_words, keywords: list[str]):
        self.on_words = on_words
        self.keywords = keywords
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.engine = None
        self.recognizer = None
        self._holder: dict = {}

    def start(self) -> bool:
        """True if live listening started; False means use the fallback."""
        if sys.platform != "darwin" or not authorized():
            return False
        try:
            import AVFoundation
            import Foundation
            import Speech

            self.recognizer = Speech.SFSpeechRecognizer.alloc().initWithLocale_(
                Foundation.NSLocale.localeWithLocaleIdentifier_("en-US"))
            if self.recognizer is None or not self.recognizer.isAvailable() \
                    or not self.recognizer.supportsOnDeviceRecognition():
                return False  # only ever on this Mac, never Apple's servers
            self.engine = AVFoundation.AVAudioEngine.alloc().init()
            node = self.engine.inputNode()
            fmt = node.outputFormatForBus_(0)
            holder = self._holder

            def tap(buffer, when):
                req = holder.get("req")
                if req is not None:
                    req.appendAudioPCMBuffer_(buffer)

            node.installTapOnBus_bufferSize_format_block_(0, 1024, fmt, tap)
            self.engine.prepare()
            ok, err = self.engine.startAndReturnError_(None)
            if not ok:
                log.warning("live listening couldn't start the microphone: %s", err)
                return False
            self._new_task()
        except Exception:  # noqa: BLE001
            log.warning("live listening unavailable", exc_info=True)
            self.stop()
            return False
        self._thread = threading.Thread(target=self._loop, name="click-livehear", daemon=True)
        self._thread.start()
        return True

    def _new_task(self) -> None:
        import Speech

        old_req, old_task = self._holder.get("req"), self._holder.get("task")
        req = Speech.SFSpeechAudioBufferRecognitionRequest.alloc().init()
        req.setShouldReportPartialResults_(True)
        req.setRequiresOnDeviceRecognition_(True)
        if self.keywords:
            req.setContextualStrings_(list(self.keywords)[:100])
        seen = {"n": 0}

        def result(res, err):
            if res is None:
                return
            words = str(res.bestTranscription().formattedString()).split()
            # only the words that are new (plus a few before them, since the last words can still change)
            new = words[max(0, seen["n"] - 4):]
            seen["n"] = len(words)
            if new:
                try:
                    self.on_words(" ".join(new))
                except Exception:  # noqa: BLE001
                    log.debug("on_words failed", exc_info=True)

        self._holder["req"] = req
        self._holder["task"] = self.recognizer.recognitionTaskWithRequest_resultHandler_(req, result)
        self._holder["since"] = time.time()
        if old_req is not None:
            old_req.endAudio()
        if old_task is not None:
            old_task.finish()

    def _loop(self) -> None:
        while not self._stop.wait(1.0):
            if time.time() - self._holder.get("since", 0) >= TASK_S:
                try:
                    self._new_task()
                except Exception:  # noqa: BLE001
                    log.debug("restart failed", exc_info=True)

    def stop(self) -> None:
        self._stop.set()
        try:
            if self.engine is not None:
                self.engine.inputNode().removeTapOnBus_(0)
                self.engine.stop()
        except Exception:  # noqa: BLE001
            pass
        req, task = self._holder.pop("req", None), self._holder.pop("task", None)
        try:
            if req is not None:
                req.endAudio()
            if task is not None:
                task.cancel()
        except Exception:  # noqa: BLE001
            pass
        self.engine = None
