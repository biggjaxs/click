"""Roxxe's keyboard shortcuts on Windows and Linux: the stop key, show/hide, talk, and the dictation key (hold to talk, double-press for
hands-free). Only these shortcuts are looked at; nothing typed is ever kept or written down.
"""
from __future__ import annotations

import logging
import sys

from . import dictate as dk

log = logging.getLogger("click.winkeys")

# which held-down keys count as which modifier (left/right versions and the plain codes)
MODS = {0xA2: dk.CTRL, 0xA3: dk.CTRL, 0x11: dk.CTRL, 0xA4: dk.OPT, 0xA5: dk.OPT, 0x12: dk.OPT, 0xA0: dk.SHIFT, 0xA1: dk.SHIFT,
        0x10: dk.SHIFT, 0x5B: dk.CMD, 0x5C: dk.CMD}
# the settings page saves keys by their Mac number: the same key's Windows number
_LETTERS = {"a": 0, "s": 1, "d": 2, "f": 3, "h": 4, "g": 5, "z": 6, "x": 7, "c": 8, "v": 9, "b": 11, "q": 12, "w": 13, "e": 14, "r": 15,
            "y": 16, "t": 17, "1": 18, "2": 19, "3": 20, "4": 21, "6": 22, "5": 23, "9": 25, "7": 26, "8": 28, "0": 29, "o": 31,
            "u": 32, "i": 34, "p": 35, "l": 37, "j": 38, "k": 40, "n": 45, "m": 46}
VK = {ord(c.upper()): n for c, n in _LETTERS.items()}
VK.update({0x20: 49, 0x1B: 53, 0x0D: 36, 0x09: 48, 0x08: 51, 0x2E: 117, 0x25: 123, 0x27: 124, 0x28: 125, 0x26: 126, 0x24: 115,
           0x23: 119, 0x21: 116, 0x22: 121, 0xBB: 24, 0xBD: 27, 0xDD: 30, 0xDB: 33, 0xDE: 39, 0xBA: 41, 0xDC: 42, 0xBC: 43,
           0xBF: 44, 0xBE: 47, 0xC0: 50})
VK.update({0x6F + i: c for i, c in enumerate((122, 120, 99, 118, 96, 97, 98, 100, 101, 109, 103, 111), 1)})  # F1-F12
SOLO = {0xA5: 61, 0xA4: 58, 0x5C: 54, 0xA3: 62, 0xA2: 59}  # a modifier on its own: Right Alt, Left Alt, Right Windows, Ctrls
SPACE, ESC = 0x20, 0x1B


class Keys:
    """Turns key presses into what Roxxe should do. `do` gets: kill, tile, talk, down, up, quiet, cancel."""

    def __init__(self, settings, do, listening=lambda: False, hands_free=lambda: False):
        self.settings, self.do, self.listening, self.hands_free = settings, do, listening, hands_free
        self.held: set[int] = set()
        self.dict_held = False

    def flags(self) -> int:
        f = 0
        for v in self.held:
            f |= MODS.get(v, 0)
        return f

    def feed(self, vk: int, down: bool) -> None:
        repeat = down and vk in self.held
        (self.held.add if down else self.held.discard)(vk)
        flags = self.flags()
        spec = dk.key_spec(self.settings)
        if vk in MODS:
            what = None if repeat else dk.key_event(spec, dk.FLAGS, SOLO.get(vk, -1), flags)
        else:
            what = dk.key_event(spec, dk.KEY_DOWN if down else dk.KEY_UP, VK.get(vk, -1), flags, repeat)
        if what == "down" and not self.dict_held:
            self.dict_held = True
            return self.do("down")
        if what == "up" and self.dict_held:
            self.dict_held = False
            return self.do("up")
        if down and self.dict_held and spec and spec[0] == "mod" and vk not in MODS and self.listening() and not self.hands_free():
            self.dict_held = False  # Alt + a letter: you were typing, not dictating
            self.do("quiet")
        if not down or repeat or what is not None:
            return None
        c, a, s, w = flags & dk.CTRL, flags & dk.OPT, flags & dk.SHIFT, flags & dk.CMD
        if vk == ESC and c and a:
            self.do("kill")
        elif vk == SPACE and c and s and not a and not w:
            self.do("tile")
        elif vk == ESC and self.listening():
            self.do("cancel")
        elif vk == SPACE and c and not a and not s and not w:
            self.do("talk")
        return None


# X11's numbers for keys -> the Windows ones above
XK = {0xFFE3: 0xA2, 0xFFE4: 0xA3, 0xFFE9: 0xA4, 0xFFEA: 0xA5, 0xFE03: 0xA5, 0xFFE1: 0xA0, 0xFFE2: 0xA1, 0xFFEB: 0x5B, 0xFFEC: 0x5C,
      0xFF1B: ESC, 0xFF0D: 0x0D, 0xFF09: 0x09, 0xFF08: 0x08, 0xFFFF: 0x2E, 0xFF51: 0x25, 0xFF53: 0x27, 0xFF54: 0x28, 0xFF52: 0x26,
      0xFF50: 0x24, 0xFF57: 0x23, 0xFF55: 0x21, 0xFF56: 0x22, **{0xFFBE + i: 0x70 + i for i in range(12)}}


def x11_vk(key) -> int:
    """A key from Linux's keyboard listener as the number Keys understands; -1 for one no shortcut uses."""
    code = getattr(key, "value", key)
    ch, vk = getattr(code, "char", None), getattr(code, "vk", None)
    if vk in XK:
        return XK[vk]
    if ch == " " or vk == 0x20:
        return SPACE
    if ch and len(ch) == 1 and ch.isascii() and ch.isalnum():
        return ord(ch.upper())
    return -1


def start(app):
    """Watch the keyboard for the shortcuts. Returns the listener."""
    from pynput import keyboard

    b = app.bridge
    acts = {"kill": app.kill, "tile": b.toggleTile.emit, "talk": app.talk, "down": b.dictationDown.emit, "up": b.dictationUp.emit,
            "quiet": b.dictationQuiet.emit, "cancel": b.dictationCancel.emit}
    pill = lambda: getattr(app, "dictation", None)  # noqa: E731
    keys = Keys(app.settings, lambda what: acts[what](),
                lambda: pill() is not None and pill().state == "listening", lambda: pill() is not None and pill().hands_free)

    if sys.platform == "linux":
        def fed(down):
            def go(key, *_):
                vk = x11_vk(key)
                if vk >= 0:
                    try:
                        keys.feed(vk, down)
                    except Exception:  # noqa: BLE001
                        log.exception("shortcut")
            return go
        ln = keyboard.Listener(on_press=fed(True), on_release=fed(False))
        ln.daemon = True
        ln.start()
        return ln

    def look(msg, data):  # (keys Roxxe itself types carry the "injected" mark: skip them)
        if not data.flags & 0x10:
            try:
                keys.feed(int(data.vkCode), msg in (0x0100, 0x0104))
            except Exception:  # noqa: BLE001
                log.exception("shortcut")
        return False  # don't hand it on to pynput: nothing else looks at what you type

    ln = keyboard.Listener(win32_event_filter=look)
    ln.daemon = True
    ln.start()
    return ln
