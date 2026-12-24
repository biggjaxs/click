"""Which computer is this? Its system, how its desktop is laid out, its web browser, and its own keyboard shortcuts.

Used by the chat (what to say) and by the app (where to point, what to press), so both always mean the same computer.
"""
from __future__ import annotations

import functools
import os
import re
import subprocess
import sys

from . import winfix

BROWSERS = {"safari": "Safari", "chrome": "Google Chrome", "edge": "Microsoft Edge", "firefox": "Firefox", "brave": "Brave"}


def system() -> str:
    return "windows" if winfix.WINDOWS else "linux" if winfix.LINUX else "mac"


def linux_look(desktop: str) -> str:
    """XDG_CURRENT_DESKTOP ("ubuntu:GNOME", "KDE", "X-Cinnamon"...) -> how that desktop is laid out."""
    d = (desktop or "").lower()
    for word, look in (("ubuntu", "ubuntu"), ("unity", "ubuntu"), ("kde", "kde"), ("plasma", "kde"), ("cinnamon", "cinnamon"),
                       ("xfce", "xfce"), ("mate", "mate"), ("gnome", "gnome")):
        if word in d:
            return look
    return "linux"


@functools.lru_cache(maxsize=1)
def look() -> str:
    """mac, win11, win10, ubuntu, gnome, kde, cinnamon, xfce, mate, or linux (any other desktop)."""
    s = system()
    if s == "mac":
        return "mac"
    if s == "windows":
        ver = getattr(sys, "getwindowsversion", lambda: None)()
        return "win10" if ver and ver.build < 22000 else "win11"
    return linux_look(os.environ.get("XDG_CURRENT_DESKTOP") or os.environ.get("DESKTOP_SESSION") or "")


NAMES = {"mac": "a Mac", "win11": "a Windows 11 PC", "win10": "a Windows 10 PC", "ubuntu": "a Linux computer (Ubuntu desktop)",
         "gnome": "a Linux computer (GNOME desktop)", "kde": "a Linux computer (KDE Plasma desktop)",
         "cinnamon": "a Linux computer (Cinnamon desktop, like Linux Mint)", "xfce": "a Linux computer (Xfce desktop)",
         "mate": "a Linux computer (MATE desktop)", "linux": "a Linux computer"}


def browser_key(name: str) -> str:
    """An app's or program's name ("msedge", "Google Chrome", "org.mozilla.firefox") -> safari/chrome/edge/firefox/brave, or ""."""
    n = (name or "").lower()
    for word, key in (("edge", "edge"), ("brave", "brave"), ("firefox", "firefox"), ("safari", "safari"), ("chromium", "chrome"),
                      ("chrome", "chrome")):
        if word in n:
            return key
    return ""


@functools.lru_cache(maxsize=1)
def default_browser() -> str:
    """The web browser links open in on this computer ("" when it's one Roxxe doesn't know)."""
    s = system()
    try:
        if s == "windows":
            import winreg

            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\https\UserChoice") as k:
                return browser_key(str(winreg.QueryValueEx(k, "ProgId")[0]))
        if s == "linux":
            r = subprocess.run(["xdg-settings", "get", "default-web-browser"], capture_output=True, text=True, timeout=4)
            return browser_key(r.stdout)
        from AppKit import NSURL, NSWorkspace

        app = NSWorkspace.sharedWorkspace().URLForApplicationToOpenURL_(NSURL.URLWithString_("https://roxxe.online"))
        return browser_key(str(app.lastPathComponent()))
    except Exception:  # noqa: BLE001 - not set, or not this system after all
        return {"windows": "edge", "linux": "firefox"}.get(s, "safari")


def about() -> str:
    """For the AI: "a Windows 11 PC, web browser Microsoft Edge"."""
    b = BROWSERS.get(default_browser(), "")
    return NAMES[look()] + (f", web browser {b}" if b else "")


# ---- shortcuts --------------------------------------------------------------------------------------------------------
# Roxxe's jobs are written with Mac shortcuts. Here they become the ones that do the same thing on this computer, in this app.
_PC = {"cmd+[": "alt+left", "cmd+]": "alt+right", "cmd+y": "ctrl+h", "cmd+alt+l": "ctrl+j", "cmd+tab": "alt+tab", "cmd+ctrl+f": "f11",
       "cmd+shift+z": "ctrl+y", "cmd+alt+f": "ctrl+f", "cmd+space": "win", "cmd+q": "alt+f4", "cmd+,": "", "cmd+delete": "delete",
       "cmd+backspace": "delete", "cmd+up": "ctrl+home", "cmd+down": "ctrl+end", "cmd+left": "home", "cmd+right": "end", "cmd+alt+esc": ""}
_TERMINAL = re.compile(r"terminal|konsole|xterm|powershell|\bcmd\b|kitty|alacritty|tilix|ghostty|wezterm", re.I)


def keys_here(combo: str, app: str = "", what: str = "", s: str | None = None) -> str:
    """'cmd+t' -> 'ctrl+t' on Windows and Linux. "" when this computer or browser has no shortcut for it.
    app: the app in front. what: what it's for, when Roxxe knows ("Close this window")."""
    s = s or system()
    k = (combo or "").lower().replace(" ", "").replace("command", "cmd").replace("option", "alt").replace("return", "enter")
    b, what = browser_key(app), (what or "").lower()
    if k == "cmd+shift+n" and b == "firefox":
        k = "cmd+shift+p"  # Firefox's private window
    if k == "cmd+shift+r" and "reader" in what:  # Reader view: that key reloads the page in other browsers
        return {"safari": "cmd+shift+r", "firefox": "cmd+alt+r" if s == "mac" else "f9" if s == "windows" else "ctrl+alt+r",
                "edge": "f9" if s != "mac" else ""}.get(b, "")
    if s == "mac":
        if b in ("chrome", "brave"):
            return {"cmd+alt+l": "cmd+shift+j"}.get(k, combo)
        if b == "firefox":
            return {"cmd+alt+l": "cmd+j", "cmd+y": "cmd+shift+h", "cmd+shift+p": k}.get(k, combo)
        return combo
    if "cmd" not in k.split("+"):
        return k
    if k == "cmd+w" and "window" in what:
        return "alt+f4"
    if k == "cmd+m":
        return "win+down" if s == "windows" else "win+h"
    if k == "cmd+alt+l" and b == "firefox" and s == "linux":
        return "ctrl+shift+y"
    if k == "cmd+shift+z" and s == "linux":
        return "ctrl+shift+z"
    if _TERMINAL.search(app or "") and not b and k in ("cmd+c", "cmd+v", "cmd+t", "cmd+w", "cmd+n", "cmd+f"):
        return "ctrl+shift+" + k[-1]  # in a terminal, Ctrl+C stops what's running instead of copying
    if k in _PC:
        return _PC[k]
    return "+".join("ctrl" if p == "cmd" else p for p in k.split("+"))
