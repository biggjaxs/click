"""Call summaries: when a FaceTime, Zoom, Teams, Meet, Webex or Discord call starts, Roxxe asks once for that call
whether to summarize it (it reminds you to make sure everyone's OK with it). Only after you say yes does it listen.

- What it hears: the microphone. On speakers that's both sides of the call; with headphones it's only your side.
- The sound is turned into text on this Mac (the offline speech engine) in 30-second pieces; each piece of sound is
  deleted right after. Only the text stays, and only until the summary is made.
- When the call ends (or you choose "Stop and summarize this call" in the menu bar), the text goes to Roxxe's
  chat part, which writes the summary (key points, decisions, to-dos), saves it to memory and shows it to you.
"""
from __future__ import annotations

import logging
import re
import subprocess
import sys
import tempfile
import threading
import time
import wave
from pathlib import Path

log = logging.getLogger("click.calls")

CHUNK_S = 30.0
ALERT_WINDOW_S = 3.0   # dings without live recognition: 3-second pieces...
ALERT_OVERLAP_S = 1.0  # ...overlapping by 1 second, so a word cut at the edge is still heard
COOL_S = 300.0  # the Mac was too hot: stay light until it's been at full speed this long
GONE_S = 20.0  # the call's window has been gone this long: the call is over

# (app name pattern, window title pattern): a window that means a call is happening right now
_CALLS = [
    (r"^zoom(?:\.us)?$", r"zoom meeting|zoom webinar|^meeting$|meeting controls|participants"),
    (r"^facetime$", r"\S"),  # FaceTime's call window (the app's window list is empty when idle)
    (r"microsoft teams", r"meeting|call with|\| call|in a call"),
    (r"webex", r"meeting|call"),
    (r"^discord$", r"voice connected|in a call|\bcall\b"),
    (r"^slack$", r"huddle"),
    (r"safari|chrome|firefox|edge|brave|arc", r"^meet\s*[-–]|google meet|meet\.google\.com|teams\.microsoft|"
                                              r"zoom\.us/wc|zoom meeting|personal meeting room|whereby|jitsi"),
]


def detect_call(windows) -> str | None:
    """The call app if a call window is open, e.g. 'Zoom', else None."""
    for w in windows or []:
        app, title = (getattr(w, "app", "") or ""), (getattr(w, "title", "") or "")
        for app_pat, title_pat in _CALLS:
            if re.search(app_pat, app, re.I) and re.search(title_pat, title, re.I):
                if app.lower() == "facetime" and title.strip().lower() in ("facetime", ""):
                    continue
                name = {"zoom.us": "Zoom"}.get(app.lower(), app)
                if re.search(r"safari|chrome|firefox|edge|brave|arc", app, re.I):
                    name = "Google Meet" if re.search(r"meet", title, re.I) else "an online meeting"
                return name
    return None


class CallWatcher:
    def __init__(self, app):
        self.app = app
        self.call: str | None = None       # the call app right now
        self._light_off_at: float | None = None
        self.asked_for: float = 0.0        # when we asked about the current call
        self.recording = False
        self.started = 0.0
        self.transcript: list[str] = []
        self._gone_since: float | None = None
        self._stop_rec = threading.Event()
        self._stop = threading.Event()
        self._rec_thread: threading.Thread | None = None
        self.live = None

    def start(self) -> None:
        threading.Thread(target=self._loop, name="click-calls", daemon=True).start()

    # ---- noticing calls ------------------------------------------------------------------------------------------
    def _loop(self) -> None:
        time.sleep(20)
        while not self._stop.is_set():
            try:
                self._stay_light()
                self._check()
            except Exception:  # noqa: BLE001
                log.debug("call check failed", exc_info=True)
            self._stop.wait(4)

    def _stay_light(self, now: float | None = None) -> None:
        """Light mode on while another app uses the microphone, a call window is open or the Mac is too hot; off GONE_S after.
        Always runs, also when call summaries are off or Roxxe is paused: it's about not slowing the Mac down."""
        from . import callmode

        now = time.time() if now is None else now
        if now >= getattr(self, "_heat_at", 0):  # asked every half minute
            self._heat_at, self._heat = now + 30, callmode.too_hot()
        # A hot Mac (a 2018 MacBook Pro is hot most of the day) only rests the background extras: answers keep every
        # core and stay loaded, otherwise every question was 3x slower and reloaded the brain (Dec 20: 27 s -> ~1 s)
        if self._heat:
            self._cool_until = now + COOL_S
        if not callmode._hot and self._heat:
            log.info("%s: background extras rest until it cools down (answers keep full speed)", self._heat)
        callmode.set_hot(now < getattr(self, "_cool_until", 0))
        try:  # rest when nobody is using Roxxe: free the memory, stop the background extras (rest.py)
            from . import brain, rest

            away_s = brain.idle_seconds()
            callmode.set_away(away_s >= rest.AWAY_S)
            rest.check(away_s, now)
        except Exception:  # noqa: BLE001
            log.debug("rest check failed", exc_info=True)
        who = callmode.on_call() or self.call
        if who:
            self._light_off_at, self._was_hot = None, False
            if not callmode.active():
                log.info("light mode on (%s): smaller brains, fewer cores, no looking at the screen by itself", who)
                callmode.set_active(True)
                self._tell_inference(True)
        elif callmode.active():
            if self._light_off_at is None:  # after heat: wait longer, so it doesn't heat up and slow down in turns
                self._light_off_at = now + (COOL_S if getattr(self, "_was_hot", False) else GONE_S)
            if now >= self._light_off_at:
                self._light_off_at = None
                log.info("light mode off")
                callmode.set_active(False)
                self._tell_inference(False)

    def _tell_inference(self, light: bool) -> None:
        inf = getattr(self.app, "inference", None)
        if inf is not None:
            threading.Thread(target=inf.call_mode, args=(light,), name="click-callmode", daemon=True).start()

    def _check(self) -> None:
        a = self.app
        if a.paused or not a.settings.get("call_summaries", True):
            return
        call = detect_call(a.platform.list_windows())
        if call:
            self._gone_since = None
            if self.call is None:
                self.call = call
                self.asked_for = time.time()
                a.bridge.callOffer.emit(call)  # the question shows on screen (main thread)
        elif self.call is not None:
            self._gone_since = self._gone_since or time.time()
            if time.time() - self._gone_since >= GONE_S:
                self.finish()

    # ---- listening (only after the person said yes) ----------------------------------------------------------------
    def begin(self, alerts_only: bool = False) -> None:
        self.alerts_only = alerts_only
        if self.recording:
            return
        self.recording = True
        self.started = time.time()
        self.transcript = []
        self._stop_rec.clear()
        self._rec_thread = threading.Thread(target=self._record, name="click-call-record", daemon=True)
        self._rec_thread.start()
        self.app.bridge.indicator.emit("listen", True)

    def _record(self) -> None:
        """The microphone, read in tenths of a second. Summaries: 30-second pieces. Dings: live recognition (about
        1 second), or if that's unavailable, 3-second pieces that overlap by 1 second so no word is cut in half.
        Turning sound into text happens on worker threads, so listening never pauses."""
        import queue

        import numpy as np
        import sounddevice as sd

        rate = 16000
        summary_q: queue.Queue = queue.Queue()
        alert_q: queue.Queue = queue.Queue(maxsize=2)  # if it falls behind, old pieces are skipped (dings stay fresh)
        workers = [threading.Thread(target=self._worker, args=(summary_q, "summary", rate), daemon=True),
                   threading.Thread(target=self._worker, args=(alert_q, "alert", rate), daemon=True)]
        for w in workers:
            w.start()
        self.live = None
        if self.keywords():
            try:
                from .livehear import LiveHearer

                live = LiveHearer(self._check_keywords, self.keywords())
                self.live = live if live.start() else None
            except Exception:  # noqa: BLE001
                self.live = None
            log.info("call dings: %s", "live (about 1 s)" if self.live else "3-second pieces")
        buf: list = []
        win: list = []
        try:
            from . import mic

            dev, mrate, _ = mic.pick()  # the mic macOS is set to now (AirPods too)
            with sd.InputStream(device=dev, samplerate=mrate, channels=1, dtype="int16", blocksize=mrate // 10) as stream:
                t0 = time.time()
                while not self._stop_rec.is_set():
                    data, _ = stream.read(mrate // 10)
                    piece = mic.to_16k(data, mrate)
                    if not getattr(self, "alerts_only", False):
                        buf.append(piece)
                        if time.time() - t0 >= CHUNK_S:
                            summary_q.put(np.concatenate(buf))
                            buf, t0 = [], time.time()
                    if self.live is None and self.keywords():
                        win.append(piece)
                        if len(win) >= int(ALERT_WINDOW_S * 10):
                            try:
                                alert_q.put_nowait(np.concatenate(win))
                            except queue.Full:
                                pass
                            win = win[-int(ALERT_OVERLAP_S * 10):]
        except Exception as exc:  # noqa: BLE001 - no microphone access...
            log.warning("call listening stopped: %s", exc)
        if self.live is not None:
            self.live.stop()
            self.live = None
        if buf:
            summary_q.put(np.concatenate(buf))
        summary_q.put(None)
        alert_q.put(None)
        workers[0].join(timeout=150)  # the last summary piece is finished before the summary is written

    def _worker(self, q, kind: str, rate: int) -> None:
        while True:
            audio = q.get()
            if audio is None:
                return
            self._transcribe(audio, rate, kind)

    def _transcribe(self, audio, rate: int, kind: str = "summary") -> None:
        from .voice import clean_transcript, engine_path

        exe = engine_path()
        v = getattr(self.app, "voice", None)
        if not exe or v is None or not v.model_ready():
            return
        wav = Path(tempfile.mkstemp(suffix=".wav")[1])
        try:
            with wave.open(str(wav), "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(rate)
                w.writeframes(audio.tobytes())
            # 2 cores and "after you" (nice): this runs during a call, which must never stutter because of Roxxe
            r = subprocess.run(["nice", "-n", "10", str(exe), "-m", str(v.model), "-f", str(wav), "-nt", "-np",
                                "-l", "en", "-t", "2"],
                               capture_output=True, text=True, timeout=120)
            text = clean_transcript(r.stdout)
            if kind == "summary" and text and len(text.split()) > 2:
                self.transcript.append(text)
            if kind == "alert" and text:
                self._check_keywords(text)
        except Exception:  # noqa: BLE001
            pass
        finally:
            wav.unlink(missing_ok=True)  # the sound is never kept

    # ---- dings for your name and keywords -------------------------------------------------------------------------
    def keywords(self) -> list[str]:
        return [str(w).lower() for w in (self.app.settings.get("call_keywords") or []) if str(w).strip()]

    def _check_keywords(self, text: str) -> None:
        with self.__dict__.setdefault("_kw_lock", threading.Lock()):
            self._check_keywords_locked(text)

    def _check_keywords_locked(self, text: str) -> None:
        hits = find_keywords(text, self.keywords())
        now = time.time()
        last = self.__dict__.setdefault("_dinged", {})
        for word, context in hits:
            if now - last.get(word, 0) < 60:
                continue  # once a minute per word
            last[word] = now
            ding()
            self.app.bridge.companionOffer.emit({"kind": "call_alert", "say": f"\U0001F514 Someone said \u201c{word}\u201d: "
                                                 f"\u2026{context}\u2026", "label": "", "question": "ok", "info": True,
                                                 "at": now, "rect": None, "stay_s": 15})

    def finish(self) -> None:
        """The call ended (or Stop and summarize): send the words to be summarized, forget them here."""
        call, self.call = self.call, None
        self._gone_since = None
        if not self.recording:
            return
        self.recording = False
        self._stop_rec.set()
        if self._rec_thread:
            self._rec_thread.join(timeout=150)
        self.app.bridge.indicator.emit("listen", False)
        words = " ".join(self.transcript).strip()
        self.transcript = []
        if getattr(self, "alerts_only", False):
            return  # only listened for keywords: nothing to summarize, nothing kept
        if len(words.split()) < 15:
            self.app.bridge.voiceStatus.emit("The call was too short (or too quiet) to summarize.")
            return
        self.app.server.send_event_threadsafe("system", "call_summary", {
            "app": call or "the call", "started": self.started, "ended": time.time(), "transcript": words[:60000]})
        self.app.bridge.voiceStatus.emit("Writing your call summary…")


def _norm(w: str) -> str:
    w = w.lower().strip(".,!?;:'\"()")
    for suf in ("'s", "ing", "ed", "es", "s"):
        if len(w) > len(suf) + 2 and w.endswith(suf):
            return w[: -len(suf)]
    return w


def _sound(w: str) -> str:
    """A rough 'sounds like' key, so 'Jaxon' matches 'Jackson' and 'Kris' matches 'Chris'."""
    w = w.lower()
    for a, b in (("ck", "k"), ("x", "ks"), ("ph", "f"), ("ch", "k"), ("c", "k"), ("q", "k"), ("z", "s"), ("y", "i")):
        w = w.replace(a, b)
    key = w[:1] + re.sub(r"[aeiouhw]", "", w[1:])
    return re.sub(r"(.)\1+", r"\1", key)


def find_keywords(text: str, keywords: list[str]) -> list[tuple[str, str]]:
    """(keyword, the words around it) for each keyword heard. Forgiving: plurals and -ing forms, and names that
    speech-to-text spells a little differently ("Jaxon" for "Jackson")."""
    import difflib

    words = re.findall(r"[\w']+", text or "")
    normed = [_norm(w) for w in words]
    out = []
    for kw in keywords:
        parts = [_norm(p) for p in kw.split()]
        if not parts:
            continue
        n = len(parts)
        for i in range(len(normed) - n + 1):
            window = normed[i:i + n]
            same = all(a == b or (len(b) >= 4 and (difflib.SequenceMatcher(None, a, b).ratio() >= 0.8
                                                   or _sound(a) == _sound(b)))
                       for a, b in zip(window, parts))
            if same:
                lo, hi = max(0, i - 6), min(len(words), i + n + 6)
                out.append((kw, " ".join(words[lo:hi])))
                break
    return out


def ding() -> None:
    """A soft 'ding' (macOS's Glass sound)."""
    try:
        if sys.platform == "darwin":
            subprocess.Popen(["afplay", "/System/Library/Sounds/Glass.aiff"])
    except Exception:  # noqa: BLE001
        pass
