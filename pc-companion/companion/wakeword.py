"""'Hey Roxxe': talk to Roxxe without pressing anything. Off unless you turn it on in the menu bar.

How it works, all on this Mac:
- the microphone level is watched; when someone speaks a short phrase (under ~3 seconds), that bit of sound is
  turned into text with a tiny offline speech model (whisper tiny, ~75 MB, downloaded once);
- if the words start with "Hey Roxxe" (or "OK Roxxe", "Roxxe"), Roxxe listens: "Hey Roxxe, open Safari" in one
  breath just does it; "Hey Roxxe" alone starts listening for your question;
- the sound is never saved or sent anywhere, and nothing is kept unless it was "Hey Roxxe".
It pauses while Roxxe is already listening or speaking.
"""
from __future__ import annotations

import logging
import re
import subprocess
import tempfile
import threading
import time
import wave
from pathlib import Path

log = logging.getLogger("click.wakeword")

TINY_URL = "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-tiny.en.bin"
TINY_NAME = "ggml-tiny.en.bin"
WAKE = re.compile(
    r"^\W*(?:"
    # "Hey Roxxe" is often heard as "hey rocks" / "k rocks": only counted right after a greeting
    r"(?:hey|hi|hay|okay|ok|k|kay|yo|hello|a|eh)\W+(?:rocks|rox|rock\s+see|rocky)"
    r"|(?:(?:hey|hi|hay|okay|ok|yo|hello)\W+)?(?:roxxe|roxy|roxie|roxi|rocksy|roxey|rocks\s+e|rox\s+e|"
    r"clicky|clickey|clicki|clickie|klicky|klicki|quicky|quickie|cliquey|clicke|click\s+e|click\s+ee)"
    r")\b\W*(?P<rest>.*)$", re.I)


def heard_wake(text: str) -> tuple[bool, str]:
    """(was it "Hey Roxxe", whatever came after it)."""
    m = WAKE.match((text or "").strip())
    if not m:
        return False, ""
    return True, m.group("rest").strip(" ,.!?")


class WakeWord:
    def __init__(self, app, folder: Path):
        self.app = app
        self.model = Path(folder) / TINY_NAME
        self._stop = threading.Event()
        self.thread: threading.Thread | None = None

    def ready(self) -> bool:
        return self.model.exists() and self.model.stat().st_size > 30_000_000

    def download(self) -> None:
        import httpx

        tmp = self.model.with_suffix(".part")
        with httpx.stream("GET", TINY_URL, follow_redirects=True, timeout=60) as r:
            r.raise_for_status()
            with open(tmp, "wb") as f:
                for chunk in r.iter_bytes(1 << 20):
                    f.write(chunk)
        tmp.replace(self.model)

    def start(self) -> None:
        if self.thread and self.thread.is_alive():
            return
        self._stop.clear()
        self.thread = threading.Thread(target=self._run, name="click-wakeword", daemon=True)
        self.thread.start()

    def stop(self) -> None:
        self._stop.set()

    # ---- listening -------------------------------------------------------------------------------------------------
    def _busy(self) -> bool:
        from .voice import speaking

        v = getattr(self.app, "voice", None)
        return bool((v is not None and v.recording) or speaking() or getattr(self.app, "paused", False))

    def _run(self) -> None:
        try:
            if not self.ready():
                self.download()
        except Exception as exc:  # noqa: BLE001
            log.warning("couldn't get the wake word model: %s", exc)
            return
        import numpy as np
        import sounddevice as sd

        rate = 16000  # what the wake word check gets (each mic's own rate is converted)
        while not self._stop.is_set():
            if self._busy():
                time.sleep(0.3)
                continue
            try:
                from . import mic

                dev, mrate, using = mic.pick()  # the mic macOS is set to now (AirPods too)
                with sd.InputStream(device=dev, samplerate=mrate, channels=1, dtype="int16", blocksize=mrate // 10) as stream:
                    speech, quiet, n = [], 0, 0
                    while not self._stop.is_set() and not self._busy():
                        data, _ = stream.read(mrate // 10)
                        data = mic.to_16k(data, mrate)
                        n += 1
                        if n % 50 == 0 and not speech and not mic._same(mic.macos_input_name() or using, using):
                            break  # another mic was picked in macOS (AirPods connected): open that one
                        rms = float(np.sqrt(np.mean(data.astype(np.float32) ** 2))) / 32768.0
                        loud = 20 * np.log10(max(rms, 1e-6)) > -38
                        if loud:
                            speech.append(data.copy())
                            quiet = 0
                        elif speech:
                            quiet += 1
                            speech.append(data.copy())
                            if quiet >= 5:  # half a second of quiet: the phrase is over
                                seconds = len(speech) / 10
                                if 0.4 <= seconds <= 4.0:
                                    self._check(np.concatenate(speech), rate)
                                speech, quiet = [], 0
                        if len(speech) > 50:  # someone's talking at length: not a wake phrase
                            speech, quiet = [], 0
            except Exception as exc:  # noqa: BLE001 - no microphone access yet, device changed...
                log.info("wake word listening paused: %s", exc)
                time.sleep(5)

    def _check(self, audio, rate: int) -> None:
        from .voice import clean_transcript, engine_path

        exe = engine_path()
        if not exe:
            return
        wav = Path(tempfile.mkstemp(suffix=".wav")[1])
        try:
            with wave.open(str(wav), "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(rate)
                w.writeframes(audio.tobytes())
            r = subprocess.run([str(exe), "-m", str(self.model), "-f", str(wav), "-nt", "-np", "-l", "en", "-t", "2"],
                               capture_output=True, text=True, timeout=20)
            text = clean_transcript(r.stdout)
        except Exception:  # noqa: BLE001
            return
        finally:
            wav.unlink(missing_ok=True)  # the sound is never kept
        woke, rest = heard_wake(text)
        if not woke:
            return
        log.info("wake word heard")
        if len(rest.split()) >= 2:
            self.app.bridge.heard.emit(rest, "")  # "Hey Roxxe, open Safari": do it
        else:
            self.app.bridge.wake.emit()  # "Hey Roxxe": listen for the question
