"""Talking with Roxxe, all on this computer.

- Roxxe speaks with the Mac's own offline voice (`say`).
- You speak: the microphone is recorded to a short file (sounddevice), and whisper.cpp (an offline speech-to-text engine
  bundled inside Roxxe) turns it into text. Nothing is sent anywhere. The speech model (about 140 MB) is
  downloaded once, the first time you use voice.
Recording stops by itself when you stop talking (or after 20 seconds).
"""
from __future__ import annotations

import logging
import os
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

log = logging.getLogger("click.voice")

MODEL_URL = "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-base.en.bin"
MODEL_NAME = "ggml-base.en.bin"
MODEL_MIN_BYTES = 100_000_000

# The better model for dictation and talking to Roxxe (190 MB). Measured on this Mac with real people's recordings and
# a poor mic: about half as many wrong words as the base model, at about the same speed (see TODO.md). It downloads by
# itself in the background; until it's here, the base model is used. Calls and the wake word keep the lighter one.
BETTER_NAME = "ggml-small.en-q5_1.bin"
BETTER_URL = "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/" + BETTER_NAME
BETTER_BYTES = 190_098_681
BETTER_SHA = "bfdff4894dcb76bbf647d56263ea2a96645423f1669176f4844a1bf8e478ad30"

_say: subprocess.Popen | None = None
_say_lock = threading.Lock()


# ---- Roxxe speaking --------------------------------------------------------------------------------------------
def speak(text: str, wait: bool = False, rate: int = 190) -> None:
    """Say something out loud (replacing whatever Roxxe was saying)."""
    global _say
    import re

    plain = re.sub(r"[*_`#>\[\]()]", "", text or "").strip()[:900]
    if not plain or sys.platform not in ("darwin", "win32", "linux"):
        return
    with _say_lock:
        stop_speaking()
        try:
            if sys.platform in ("win32", "linux"):
                from .pcsys import system

                _say = system.say(plain, rate)
            else:
                _say = subprocess.Popen(["say", "-r", str(rate), plain], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:  # noqa: BLE001
            return
    if wait:
        try:
            _say.wait(timeout=60)
        except Exception:  # noqa: BLE001
            pass


def stop_speaking() -> None:
    global _say
    if _say and _say.poll() is None:
        try:
            _say.terminate()
        except Exception:  # noqa: BLE001
            pass
    _say = None


def speaking() -> bool:
    return bool(_say and _say.poll() is None)


# ---- the speech engine ----------------------------------------------------------------------------------------
def engine_path() -> Path | None:
    """whisper-cli bundled inside Roxxe.app (or on PATH while developing)."""
    cands = []
    if getattr(sys, "frozen", False):
        base = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
        cands += [base / "bin" / "whisper-cli.exe", base / "bin" / "whisper-cli", Path(sys.executable).parent.parent / "Resources" / "bin" / "whisper-cli"]
    cands += [Path(p) / ("whisper-cli.exe" if sys.platform == "win32" else "whisper-cli") for p in os.environ.get("PATH", "").split(os.pathsep) if p]
    for c in cands:
        if c.exists() and os.access(c, os.X_OK):
            return c
    return None


class Voice:
    def __init__(self, folder: Path):
        self.folder = Path(folder)
        self.model = self.folder / MODEL_NAME
        self.better = self.folder / BETTER_NAME
        self._better_lock = threading.Lock()
        self.recording = False
        self._recorder = None

    def model_ready(self) -> bool:
        return self.model.exists() and self.model.stat().st_size > MODEL_MIN_BYTES

    def available(self) -> tuple[bool, str]:
        if sys.platform not in ("darwin", "win32", "linux"):
            return False, "Voice works on Mac, Windows and Linux."
        if not engine_path():
            return False, "The speech engine isn't included in this build."
        return True, ""

    def download_model(self, progress=lambda pct: None) -> None:
        """Get the speech model once (about 140 MB)."""
        import httpx

        tmp = self.model.with_suffix(".part")
        with httpx.stream("GET", MODEL_URL, follow_redirects=True, timeout=60) as r:
            r.raise_for_status()
            total = int(r.headers.get("content-length") or 0)
            got = 0
            with open(tmp, "wb") as f:
                for chunk in r.iter_bytes(1 << 20):
                    f.write(chunk)
                    got += len(chunk)
                    if total:
                        progress(int(got * 100 / total))
        if tmp.stat().st_size < MODEL_MIN_BYTES:
            tmp.unlink(missing_ok=True)
            raise RuntimeError("the speech model download was incomplete")
        tmp.replace(self.model)

    def better_ready(self) -> bool:
        try:
            return self.better.stat().st_size == BETTER_BYTES
        except OSError:
            return False

    def get_better(self) -> None:
        """Fetch the better model quietly, once, in the background. Nothing waits for it and nothing breaks without it."""
        if self.better_ready() or not self._better_lock.acquire(blocking=False):
            return

        def work():
            import hashlib

            import httpx

            tmp = self.better.with_suffix(".part")
            try:
                sha = hashlib.sha256()
                with httpx.stream("GET", BETTER_URL, follow_redirects=True, timeout=60) as r:
                    r.raise_for_status()
                    with open(tmp, "wb") as f:
                        for chunk in r.iter_bytes(1 << 20):
                            f.write(chunk)
                            sha.update(chunk)
                if sha.hexdigest() != BETTER_SHA:
                    raise RuntimeError("the download was damaged")
                tmp.replace(self.better)
                log.info("better speech model ready")
            except Exception as exc:  # noqa: BLE001  (offline: tries again next time you dictate)
                log.info("better speech model not downloaded: %s", exc)
                tmp.unlink(missing_ok=True)
            finally:
                self._better_lock.release()

        threading.Thread(target=work, daemon=True, name="roxxe-better-voice").start()

    # ---- listening -----------------------------------------------------------------------------------------
    def listen(self, max_seconds: float = 20.0, silence: float = 1.5, on_level=lambda lvl: None) -> str:
        """Record from the microphone until the user stops talking, then turn it into text (all local)."""
        wav = Path(tempfile.mkstemp(suffix=".wav")[1])
        try:
            self._record(wav, max_seconds, silence, on_level)
            return self.transcribe(wav)
        finally:
            wav.unlink(missing_ok=True)

    def stop(self) -> None:
        self.recording = False

    def _record(self, wav: Path, max_seconds: float, silence: float, on_level) -> None:
        """Record 16 kHz mono from the microphone until they stop talking (sounddevice / PortAudio, local)."""
        import queue
        import wave

        import numpy as np
        import sounddevice as sd

        rate, chunks, q = 16000, [], queue.Queue()

        from . import mic

        dev, mrate, _ = mic.pick()  # the mic macOS is set to now (AirPods too), at a rate it accepts

        def callback(indata, frames, t, status):
            q.put(mic.to_16k(indata, mrate))

        self.recording = True
        start = last_voice = time.time()
        heard = False
        floor: list[float] = []  # how loud the room is (the first moments, before you talk)
        gate = -38.0
        try:
            with sd.InputStream(device=dev, samplerate=mrate, channels=1, dtype="int16", blocksize=mrate // 10,
                                callback=callback):
                while self.recording and time.time() - start < max_seconds:
                    try:
                        block = q.get(timeout=0.5)
                    except queue.Empty:
                        continue
                    chunks.append(block)
                    rms = float(np.sqrt(np.mean(block.astype(np.float32) ** 2))) / 32768.0
                    db = 20 * np.log10(max(rms, 1e-6))  # about -60 (quiet) .. 0 (loud)
                    on_level(max(0.0, min(1.0, (db + 55) / 45)))
                    if not heard and len(floor) < 4:  # 0.4 s of the room: speech must stand out from it
                        floor.append(db)
                        gate = voice_gate(floor)
                    if db > gate:
                        heard, last_voice = True, time.time()
                    elif heard and time.time() - last_voice > silence:
                        break  # they stopped talking
                    elif not heard and time.time() - start > 7:
                        break  # nothing said
        except sd.PortAudioError as exc:
            raise RuntimeError("couldn't use the microphone (is Roxxe allowed? System Settings > Privacy & Security "
                               f"> Microphone): {exc}") from exc
        finally:
            self.recording = False
        audio = np.concatenate(chunks) if chunks else np.zeros((0, 1), dtype="int16")
        with wave.open(str(wav), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(rate)
            w.writeframes(audio.tobytes())

    def transcribe(self, wav: Path, hint: str | None = None) -> str:
        exe = engine_path()
        if not exe:
            raise RuntimeError("the speech engine isn't included in this build")
        if not self.model_ready():
            raise RuntimeError("the speech model isn't downloaded yet")
        cpus = os.cpu_count() or 4
        busy = hasattr(os, "getloadavg") and os.getloadavg()[0] > cpus * 0.75  # another program is working hard: fewer threads finish sooner
        threads = str(4 if busy else max(2, cpus // 2))
        better = self.better_ready()

        def run(model: Path, extra: list[str]) -> str:
            r = subprocess.run([str(exe), "-m", str(model), "-f", str(wav), "-nt", "-np", "-l", "en", "-t", threads,
                                "--prompt", hint or HINT, *extra], capture_output=True, text=True, encoding="utf-8", errors="replace",
                               timeout=600)
            if r.returncode != 0:
                raise RuntimeError(f"speech engine error: {r.stderr.strip()[-200:]}")
            return r.stdout

        if not better:
            return clean_transcript(run(self.model, []))
        try:
            out = run(self.better, ["-ac", str(audio_window(wav_seconds(wav)))])
            if repeats(out):  # a too-short window can make it say the same words over and over: do that one in full
                log.info("speech engine repeated itself; doing that piece again in full")
                out = run(self.better, [])
        except RuntimeError:
            log.warning("better speech model failed; using the smaller one", exc_info=True)
            out = run(self.model, [])
        return clean_transcript(out)


def wav_seconds(wav: Path) -> float:
    import wave

    try:
        with wave.open(str(wav)) as w:
            return w.getnframes() / float(w.getframerate() or 16000)
    except Exception:  # noqa: BLE001
        return 30.0


def audio_window(seconds: float) -> int:
    """How much sound the engine looks at (50 per second; it normally always does 30 s = 1500, even for a 5 s clip).
    About 5 s of headroom: with less (1 s was tried) it starts repeating itself."""
    return min(1500, max(384, (int(seconds * 50) + 256 + 7) // 8 * 8))


def repeats(text: str) -> bool:
    """The same run of words (four or more) twice in a row: the engine got stuck, people don't talk like that."""
    import re

    w = re.findall(r"[a-z0-9']+", (text or "").lower())
    return any(w[i:i + n] == w[i + n:i + 2 * n] for n in range(4, len(w) // 2 + 1) for i in range(len(w) - 2 * n + 1))


# words Roxxe expects to hear: the speech engine gets these as a hint, so it picks "Wi-Fi" over "why fight" and
# "turn off the Wi-Fi" over "turn up the Wi-Fi" (measured: fewer mistakes on spoken commands)
HINT = ("Hey Roxxe. Safari, YouTube, Canvas, Google Docs, Wi-Fi, Bluetooth, Spotify, brightness, volume, screenshot, "
        "dark mode, timer, remind me, homework, quiz.")


def voice_gate(room_db: list[float]) -> float:
    """How loud counts as talking: a bit above the room's own noise, within sensible limits (a quiet voice in a
    quiet room still counts; a noisy room doesn't count as talking)."""
    import statistics

    base = statistics.median(room_db) if room_db else -60.0
    return max(-50.0, min(-28.0, base + 10.0))


def clean_transcript(out: str) -> str:
    """whisper prints lines like '[BLANK_AUDIO]' or ' Hello there.'; keep just the words. Also fixes the ways
    "Roxxe" gets heard ("Rocks", "Roxy", "Roxxes", "Roxx") so the name never ends up in a command."""
    import re

    text = " ".join(line.strip() for line in out.splitlines() if line.strip())
    text = re.sub(r"\[[^\]]*\]|\([^)]*\)", " ", text)  # [BLANK_AUDIO], (music), ...
    text = " ".join(text.split()).strip()
    name = r"(?:roxx+e*s?|roxy|roxie|roxi|rocksy|roxanne|rock\s*see|rocks|rox)"
    # only when you're calling it: "Hey Rocks, …" or "Rocks, …" (a pause after it), never "Rocks are cool"
    text = re.sub(rf"^(?:hey|hay|hi|okay|ok)[,\s]+{name}\b[,.!:]?\s*", "Hey Roxxe, ", text, flags=re.I)
    text = re.sub(rf"^{name}(?:[,.!:]\s*|\s*$)", "Roxxe, ", text, flags=re.I)
    text = re.sub(rf"\b(?:hey|hay)\s+{name}\b", "Hey Roxxe", text, flags=re.I)
    return re.sub(r"^(Hey Roxxe|Roxxe),\s*$", r"\1", text).strip()


def lesson_command(text: str) -> str | None:
    """'next' / 'repeat' / 'back' / 'stop' if that's what they said during a lesson, else None (a question)."""
    import re

    t = re.sub(r"[^a-z ]", "", text.lower()).strip()
    t = re.sub(r"^(?:ok(?:ay)?|alright|um+|uh+|clicky|hey clicky|roxxe|roxy|roxie|roxi|rocksy|hey (?:roxxe|roxy|roxie|roxi|rocksy))\s+", "", t).strip()
    if re.fullmatch(r"(?:next|next step|skip|skip it|done|got it|i did it|continue|go on|keep going|move on|"
                    r"ok next|whats next|im done|finished)(?: please)?", t):
        return "next"
    if re.fullmatch(r"(?:repeat|repeat that|again|say that again|say it again|what|come again|one more time|"
                    r"show me again|what did you say)(?: please)?", t):
        return "repeat"
    if re.fullmatch(r"(?:back|go back|previous|previous step|last step|undo)(?: please)?", t):
        return "back"
    if re.fullmatch(r"(?:stop|cancel|quit|end|stop the lesson|thats enough|never mind|nevermind|exit)(?: please)?", t):
        return "stop"
    return None
