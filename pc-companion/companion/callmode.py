"""Call mode: while another app is using the microphone (Zoom, FaceTime, Meet in a browser...), Roxxe stays light so the
Mac has its power free for the call.

How it knows: macOS says which programs are using the microphone right now (Core Audio's process list). Roxxe only
asks "is it in use, and by which app"; it never hears anything this way. Roxxe's own listening doesn't count.

What changes while it's on: smaller brains on fewer processor cores (inference.py), the big brains leave memory, the
orb barely moves (bubble.py) and nothing looks at the screen by itself (screenmem.py, brain.py).
"""
from __future__ import annotations

import ctypes
import logging
import os
import re
import struct
import sys

log = logging.getLogger("click.callmode")

THREADS = 2          # processor cores the AI may use during a call (of 6 on this Mac)
HOT_LIMIT = 70       # macOS runs the processor below this % of its speed: it's too hot, so Roxxe goes light too
# listening that isn't a call: Siri, dictation, the Mac's own speech service
# (and dictation apps people speak into all day: Wispr Flow, Superwhisper, MacWhisper, Aqua Voice, Dragon, Talon...)
_NOT_CALLS = re.compile(r"corespeech|siri|dictation|speechrecognition|assistant|audiomxd|roxxe|wispr|whisper|aqua\.?voice|"
                        r"voiceink|dragon|talon|willow|voicetype|letterly|spokenly|typeless", re.I)

_on = False


def active() -> bool:
    return _on


_hot = False  # the Mac is too hot: background extras rest, but answers keep their speed (see calls._stay_light)


_speed = 100   # how fast macOS lets the processor run right now, in % (checked every half minute)
SLOW_LIMIT = 45  # below this the bigger everyday model writes 2-3 words a second: the small one answers instead


def set_speed(pct: int) -> None:
    global _speed
    _speed = int(pct)


_slow_pc = False  # an older computer: always like this (inference.measure_speed)


def set_slow_pc(on: bool) -> None:
    global _slow_pc
    _slow_pc = bool(on)


def slow() -> bool:
    return _slow_pc or _speed < SLOW_LIMIT


def set_hot(on: bool) -> None:
    global _hot
    _hot = bool(on)


_away = False


def set_away(on: bool) -> None:
    """No mouse or keyboard for a few minutes (rest.py): background extras rest and the orb barely draws."""
    global _away
    _away = bool(on)


def away() -> bool:
    return _away


def calm() -> bool:
    """True when Roxxe should do nothing extra in the background: a call is on, the Mac is too hot, or you're away."""
    return _on or _hot or _away


def set_active(on: bool) -> None:
    global _on
    _on = bool(on)


def _code(s: str) -> int:
    return struct.unpack(">I", s.encode())[0]


class _Addr(ctypes.Structure):
    _fields_ = [("sel", ctypes.c_uint32), ("scope", ctypes.c_uint32), ("elem", ctypes.c_uint32)]


_libs = None


def _load():
    global _libs
    if _libs is None:
        ca = ctypes.CDLL("/System/Library/Frameworks/CoreAudio.framework/CoreAudio")
        cf = ctypes.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
        ca.AudioObjectGetPropertyDataSize.argtypes = [ctypes.c_uint32, ctypes.POINTER(_Addr), ctypes.c_uint32,
                                                      ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)]
        ca.AudioObjectGetPropertyData.argtypes = [ctypes.c_uint32, ctypes.POINTER(_Addr), ctypes.c_uint32,
                                                  ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32), ctypes.c_void_p]
        cf.CFStringGetCString.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_long, ctypes.c_uint32]
        cf.CFStringGetCString.restype = ctypes.c_bool
        cf.CFRelease.argtypes = [ctypes.c_void_p]
        _libs = ca, cf
    return _libs


def _number(ca, obj: int, sel: str) -> int:
    v, n = ctypes.c_uint32(0), ctypes.c_uint32(4)
    a = _Addr(_code(sel), _code("glob"), 0)
    return v.value if ca.AudioObjectGetPropertyData(obj, ctypes.byref(a), 0, None, ctypes.byref(n), ctypes.byref(v)) == 0 else 0


def mic_users() -> list[tuple[int, str]]:
    """(process id, app id) of every program using the microphone right now (needs macOS 14.2 or newer, else [])."""
    if sys.platform != "darwin":
        return []
    try:
        ca, cf = _load()
        a, size = _Addr(_code("prs#"), _code("glob"), 0), ctypes.c_uint32(0)
        if ca.AudioObjectGetPropertyDataSize(1, ctypes.byref(a), 0, None, ctypes.byref(size)) != 0 or not size.value:
            return []
        ids = (ctypes.c_uint32 * (size.value // 4))()
        if ca.AudioObjectGetPropertyData(1, ctypes.byref(a), 0, None, ctypes.byref(size), ids) != 0:
            return []
        out = []
        for obj in ids[:size.value // 4]:
            if not _number(ca, obj, "piri"):  # is running input
                continue
            name, n = ctypes.c_void_p(), ctypes.c_uint32(ctypes.sizeof(ctypes.c_void_p))
            b, text = _Addr(_code("pbid"), _code("glob"), 0), ""
            if ca.AudioObjectGetPropertyData(obj, ctypes.byref(b), 0, None, ctypes.byref(n), ctypes.byref(name)) == 0 and name:
                buf = ctypes.create_string_buffer(512)
                if cf.CFStringGetCString(name, buf, 512, 0x08000100):
                    text = buf.value.decode(errors="replace")
                cf.CFRelease(name)
            out.append((_number(ca, obj, "ppid"), text))
        return out
    except Exception:  # noqa: BLE001
        log.debug("couldn't ask who uses the microphone", exc_info=True)
        return []


def on_call(users: list[tuple[int, str]] | None = None) -> str | None:
    """The app id of another program using the microphone, else None."""
    pretend = os.environ.get("ROXXE_PRETEND_CALL")  # tests only: a file that, while it exists, stands for a call
    if pretend and os.path.exists(pretend):
        return "pretend call"
    for pid, app in mic_users() if users is None else users:
        if pid != os.getpid() and not _NOT_CALLS.search(app):
            return app or f"program {pid}"
    return None


def speed_limit() -> int:
    """How fast macOS lets the processor run, in % (100 = full speed; less = it's hot or short of power)."""
    import subprocess

    if sys.platform != "darwin":
        return 100
    try:
        out = subprocess.run(["pmset", "-g", "therm"], capture_output=True, text=True, timeout=5).stdout
        m = re.search(r"CPU_Speed_Limit\s*=\s*(\d+)", out)
        return int(m[1]) if m else 100
    except Exception:  # noqa: BLE001 - so busy that even asking took too long: don't call that cool
        return 100 if not _on else HOT_LIMIT - 1


def too_hot() -> str | None:
    n = speed_limit()
    set_speed(n)
    return f"the Mac is too hot: it runs at {n}% speed" if n < HOT_LIMIT else None
