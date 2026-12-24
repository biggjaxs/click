"""Small differences between Mac and Windows that would otherwise crash or read wrong. Does nothing on a Mac.

- Dates: "%-d" (day without a zero) is a crash on Windows, where it's written "%#d".
- Words: Roxxe says "this PC", "File Explorer" and "Alt" there, not "this Mac", "Finder" and "Option".
- The time zone's name, and opening or showing a file or web page from the chat.
"""
from __future__ import annotations

import re
import sys
import time

WINDOWS = sys.platform == "win32"
LINUX = sys.platform.startswith("linux")


def win_format(fmt: str) -> str:
    """'%B %-d' -> '%B %#d' ('%%-d' is a percent sign followed by '-d': left alone)."""
    return re.sub(r"%(%|-)", lambda m: "%%" if m[1] == "%" else "%#", fmt)


def fix_dates() -> None:
    """datetime's own formatting goes through time.strftime too, so this one change covers every date in Roxxe."""
    if getattr(time.strftime, "_roxxe", False):
        return
    first = time.strftime

    def strftime(fmt, *a):
        return first(win_format(fmt), *a)

    strftime._roxxe = True  # type: ignore[attr-defined]
    time.strftime = strftime  # type: ignore[assignment]


# ---- words ------------------------------------------------------------------------------------------------------------
_WORDS = [(re.compile(a), b) for a, b in (
    (r"System Settings > Privacy & Security(?: > [A-Z]\w+(?: [A-Z]\w+)*)?", "Settings > Privacy & security"),
    (r"System Settings", "Settings"),
    (r"\b([Tt]his|[Yy]our|[Tt]he|[Aa]|[Oo]ne|[Uu]ser's|[Ee]ach|[Ee]very|[Mm]y) Mac's\b", r"\1 PC's"),
    (r"\b([Tt]his|[Yy]our|[Tt]he|[Aa]|[Oo]ne|[Uu]ser's|[Ee]ach|[Ee]very|[Mm]y|that|on|a) Mac\b(?! (?:mini|Pro|Studio|OS))", r"\1 PC"),
    (r"\b([Yy]our|[Tt]he) Macs\b", r"\1 PCs"),
    (r"\bPC's Keychain\b", "PC's Credential Manager"), (r"\bthe Keychain\b", "Credential Manager"),
    (r"\bopen in Mail\b", "open in your email app"), (r"\b(in|In) Finder\b", r"\1 File Explorer"), (r"\b(in|In) Safari\b", r"\1 your browser"),
    (r"\bmenu bar menu\b", "taskbar menu"), (r"\bmenu bar\b", "taskbar"), (r"\babove the Dock\b", "above the taskbar"),
    (r"\bin the Trash\b", "in the Recycle Bin"), (r"\bmacOS\b", "Windows"), (r"\bOn-Mac\b", "On-PC"), (r"\bon-Mac\b", "on-PC"),
)]
# the settings page writes keys as symbols
_KEYS = (('fn: "fn / \\ud83c\\udf10 Globe", ', ""), ("Right \\u2325 Option", "Right Alt"), ("Left \\u2325 Option", "Left Alt"),
         ("Right \\u2318 Command", "Right Windows"), ("Right \\u2303 Control", "Right Ctrl"), ("Left \\u2303 Control", "Left Ctrl"),
         ("\\u2318 Return", "Ctrl + Enter"), ("\\u2303 \\u2325 ", "Ctrl + Alt + "), ('"\\u2303"', '"Ctrl"'), ('"\\u2325"', '"Alt"'),
         ('"\\u2318"', '"Win"'), ('"\\u21e7"', '"Shift"'), ("Control, Option or Command", "Ctrl, Alt or Windows"))
_QUOTED = re.compile(r"(\u201c[^\u201d]*\u201d|```.*?```)", re.S)


def to_windows(text: str) -> str:
    for rx, new in _WORDS:
        text = rx.sub(new, text)
    return text


_LINUX = [(re.compile(a), b) for a, b in (
    (r"\b([Tt]his|[Yy]our|[Tt]he|[Aa]|[Oo]ne|[Uu]ser's|[Ee]ach|[Ee]very|[Mm]y|that|on) PC(s|'s)?\b", r"\1 computer\2"), (r"\bFile Explorer\b", "Files"),
    (r"\bthe Recycle Bin\b", "the Trash"), (r"\bCredential Manager\b", "password keyring"), (r"\bWindows\b(?! or| and|,)", "Linux"),
    (r"\bSettings > Privacy & security\b", "Settings > Privacy"), (r"\babove the taskbar\b", "at the bottom of the screen"),
    (r"\btaskbar\b", "top bar"), (r"\bOn-PC\b", "On-computer"), (r"\bon-PC\b", "on-computer"))]


def to_linux(text: str) -> str:
    text = to_windows(text)
    for rx, new in _LINUX:
        text = rx.sub(new, text)
    return text


def here(text: str) -> str:
    """Mac words in this computer's words."""
    return to_linux(text) if LINUX else to_windows(text) if WINDOWS else text


def page_to_windows(text: str, name: str = "") -> str:
    """A page or script of Roxxe's own chat window."""
    if name.endswith("settings.js"):
        for a, b in _KEYS:
            text = text.replace(a, b)
    return to_linux(text) if LINUX else to_windows(text)


def say(text: str) -> str:
    """One of Roxxe's own sentences, in this computer's words. What's in quotes is someone's own wording: kept as it is."""
    if not (WINDOWS or LINUX):
        return text
    return "".join(p if i % 2 else (to_linux if LINUX else to_windows)(p) for i, p in enumerate(_QUOTED.split(text)))


# ---- the computer -----------------------------------------------------------------------------------------------------
def zone() -> str:
    """'America/Chicago', or '' if unknown."""
    if WINDOWS or LINUX:
        try:
            from tzlocal import get_localzone_name

            return get_localzone_name() or ""
        except Exception:  # noqa: BLE001
            return ""
    import os

    return os.path.realpath("/etc/localtime").split("zoneinfo/")[-1]


def _open(what: str, mac: list[str]) -> bool:
    import subprocess

    if sys.platform == "darwin":
        subprocess.run(["open", *mac], capture_output=True)
        return True
    if WINDOWS or LINUX:
        from companion.pcsys import system as winsys

        try:
            {"url": winsys.open_url, "path": winsys.open_path, "reveal": winsys.reveal}[what](mac[-1])
            return True
        except (OSError, ValueError):
            return False
    return False


def open_url(url: str) -> bool:
    return _open("url", [str(url)])


def open_path(path) -> bool:
    return _open("path", [str(path)])


def reveal(path) -> bool:
    return _open("reveal", ["-R", str(path)])


if WINDOWS:
    fix_dates()
