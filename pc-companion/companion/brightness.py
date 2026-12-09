"""Screen brightness without pressing keys (keys sent by a helper script need their own permission and fail with
'not allowed to send keystrokes (1002)'; brightness keys also do nothing on an HDMI monitor).

- The Mac's own screen: set directly (DisplayServices), exact level, no permission needed.
- Any other monitor: the picture itself is dimmed (its colour curve), like monitor apps do. It can't go brighter
  than the monitor's own setting; 100% puts the picture back to normal.
"""
from __future__ import annotations

import ctypes
import logging

log = logging.getLogger("click.brightness")

_soft: dict[int, float] = {}  # monitors Roxxe dimmed: their level (0.1..1.0)
_MIN_SOFT = 0.15  # never fully black: you could lose the screen


def _ds():
    try:
        lib = ctypes.CDLL("/System/Library/PrivateFrameworks/DisplayServices.framework/DisplayServices")
        lib.DisplayServicesGetBrightness.argtypes = [ctypes.c_uint32, ctypes.POINTER(ctypes.c_float)]
        lib.DisplayServicesSetBrightness.argtypes = [ctypes.c_uint32, ctypes.c_float]
        return lib
    except OSError:
        return None


def displays() -> list[int]:
    import Quartz

    err, ids, n = Quartz.CGGetActiveDisplayList(16, None, None)
    return list(ids or [])[: n or 0] if not err else []


def _direct(d: int) -> float | None:
    """The screen's real brightness when macOS can control it (the Mac's own screen, Apple displays), else None.
    (On an HDMI monitor 'set' claims success but does nothing, so only screens that answer 'get' are direct.)"""
    lib = _ds()
    if lib is None:
        return None
    v = ctypes.c_float()
    return float(v.value) if lib.DisplayServicesGetBrightness(d, ctypes.byref(v)) == 0 else None


def get(d: int) -> float:
    """0..1."""
    v = _direct(d)
    return v if v is not None else _soft.get(d, 1.0)


def _set_soft(d: int, level: float) -> None:
    import Quartz

    level = max(_MIN_SOFT, min(1.0, level))
    _soft[d] = level
    if level >= 0.999:
        Quartz.CGDisplayRestoreColorSyncSettings()
        for k, v in _soft.items():  # the restore resets every screen: put the others back
            if k != d and v < 0.999:
                Quartz.CGSetDisplayTransferByFormula(k, 0, v, 1, 0, v, 1, 0, v, 1)
        return
    Quartz.CGSetDisplayTransferByFormula(d, 0, level, 1, 0, level, 1, 0, level, 1)


def set_level(level: float) -> list[str]:
    """Every screen to this level (0..1). Returns how each was done ('direct' or 'dimmed')."""
    level = max(0.0, min(1.0, level))
    lib, done = _ds(), []
    for d in displays():
        if _direct(d) is not None and lib.DisplayServicesSetBrightness(d, ctypes.c_float(level)) == 0:
            _soft.pop(d, None)
            done.append("direct")
        else:
            _set_soft(d, level)
            done.append("dimmed")
    return done


def change(delta: float) -> float:
    """Brighter (+) or dimmer (-) from where the main screen is now. Returns the new level."""
    ds = displays()  # the main screen comes first
    cur = get(ds[0]) if ds else 1.0
    new = max(0.0, min(1.0, cur + delta))
    set_level(new)
    return new
