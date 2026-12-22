"""Which microphone to record from, the same one macOS is set to right now (AirPods and other Bluetooth mics too).

The microphone library (PortAudio) reads the list of microphones once, when Roxxe starts. Connect AirPods later and
it keeps recording from the old one, which gives pure silence. So before each recording this asks macOS (CoreAudio)
for its current input, refreshes the library's list if it's out of date, and finds a sample rate the mic accepts
(AirPods' mic runs at 16 or 24 kHz, the built-in one at 48 kHz); recordings are converted to 16 kHz for the speech
engine.
"""

from __future__ import annotations

import ctypes
import logging
import sys
import threading

log = logging.getLogger("click.mic")
RATE = 16000
_lock = threading.Lock()


LID_CLOSED = "Lid closed, so the Mac's mic is off. Put in AirPods."


def lid_closed() -> bool:
    """True when the MacBook's lid is shut (an outside screen in use): its built-in mic is then switched off."""
    if sys.platform != "darwin":
        return False
    try:
        import subprocess

        out = subprocess.run(["ioreg", "-r", "-k", "AppleClamshellState", "-d", "4"], capture_output=True, text=True,
                             timeout=3).stdout
        return '"AppleClamshellState" = Yes' in out
    except Exception:  # noqa: BLE001
        return False


def built_in(name: str) -> bool:
    return "macbook" in (name or "").lower() and "microphone" in (name or "").lower()


def macos_input_name() -> str:
    """The name of the microphone selected in System Settings > Sound > Input ("" if unknown)."""
    if sys.platform != "darwin":
        return ""
    try:
        from .callmode import _Addr, _code, _load

        ca, cf = _load()
        dev, n = ctypes.c_uint32(0), ctypes.c_uint32(4)
        a = _Addr(_code("dIn "), _code("glob"), 0)
        if ca.AudioObjectGetPropertyData(1, ctypes.byref(a), 0, None, ctypes.byref(n), ctypes.byref(dev)) != 0 or not dev.value:
            return ""
        name, n = ctypes.c_void_p(), ctypes.c_uint32(ctypes.sizeof(ctypes.c_void_p))
        b = _Addr(_code("lnam"), _code("glob"), 0)
        if ca.AudioObjectGetPropertyData(dev.value, ctypes.byref(b), 0, None, ctypes.byref(n), ctypes.byref(name)) != 0 or not name:
            return ""
        buf = ctypes.create_string_buffer(512)
        ok = cf.CFStringGetCString(name, buf, 512, 0x08000100)
        cf.CFRelease(name)
        return buf.value.decode(errors="replace") if ok else ""
    except Exception:  # noqa: BLE001
        log.debug("couldn't ask macOS for its microphone", exc_info=True)
        return ""


def _same(a: str, b: str) -> bool:
    norm = lambda s: s.replace("\u2019", "'").strip().lower()  # noqa: E731
    return bool(a) and norm(a) == norm(b)


def refresh() -> None:
    """Make the microphone library read the list of microphones again. Other open recordings (the wake word)
    stop with an error and reopen by themselves."""
    import sounddevice as sd

    with _lock:
        try:
            sd._terminate()
        except Exception:  # noqa: BLE001
            pass
        sd._initialize()


def pick(force: bool = False) -> tuple[int | None, int, str]:
    """(device index, sample rate, name) for the microphone macOS is using now. If anything goes wrong it falls back
    to the default microphone at 16 kHz (what Roxxe did before)."""
    try:
        return _pick(force)
    except Exception:  # noqa: BLE001
        log.info("couldn't pick the microphone; using the default", exc_info=True)
        return None, RATE, macos_input_name()


def _pick(force: bool) -> tuple[int | None, int, str]:
    import sounddevice as sd

    want = macos_input_name()
    try:
        names = [(i, d) for i, d in enumerate(sd.query_devices()) if d.get("max_input_channels", 0) > 0]
    except Exception:  # noqa: BLE001
        names = []
    found = next((i for i, d in names if _same(want, d["name"])), None)
    if force or (want and found is None):
        log.info("microphone list refreshed (macOS uses %r)", want)
        refresh()
        names = [(i, d) for i, d in enumerate(sd.query_devices()) if d.get("max_input_channels", 0) > 0]
        found = next((i for i, d in names if _same(want, d["name"])), None)
    dev = found
    if dev is not None and built_in(want) and lid_closed():
        other = next((i for i, d in names if not built_in(d["name"]) and "iphone" not in d["name"].lower()),
                     None)  # AirPods, a USB or webcam mic (not an iPhone: it may be in a pocket)
        if other is not None:
            log.info("the lid is closed: using %s instead of the built-in mic", names_by(names, other))
            dev = other
    if dev is None:
        try:
            dev = sd.default.device[0] if sd.default.device[0] >= 0 else None
        except Exception:  # noqa: BLE001
            dev = None
    info = sd.query_devices(dev, "input") if dev is not None else sd.query_devices(kind="input")
    for rate in (RATE, int(info.get("default_samplerate") or 0), 24000, 48000, 44100):
        if not rate:
            continue
        try:
            sd.check_input_settings(device=dev, samplerate=rate, channels=1, dtype="int16")
            return dev, rate, str(info.get("name") or want)
        except Exception:  # noqa: BLE001
            continue
    return dev, int(info.get("default_samplerate") or 48000), str(info.get("name") or want)


def to_16k(chunk, rate: int):
    """int16 mono audio at any rate, as 16 kHz int16."""
    import numpy as np

    a = chunk.reshape(-1)
    if rate == RATE or not len(a):
        return a.reshape(-1, 1).copy()  # a copy: the mic library reuses its buffer for the next piece of sound
    n = max(1, int(round(len(a) * RATE / rate)))
    out = np.interp(np.linspace(0, len(a) - 1, n), np.arange(len(a)), a.astype(np.float32))
    return out.astype(np.int16).reshape(-1, 1)


def names_by(names, i) -> str:
    return next((d["name"] for j, d in names if j == i), "")
