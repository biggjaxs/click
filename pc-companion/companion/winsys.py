"""The Windows ways of doing what Roxxe does on a Mac: open things, the clipboard, sound, media keys, dark mode, talking.

Nothing here runs a command line made from someone's words: files, apps and links are handed to Windows directly
(ShellExecute through os.startfile), so an "&" in a web address can never start a program. Importing this file is safe
on any computer; the Windows parts are only touched when they're used.
"""
from __future__ import annotations

import logging
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

log = logging.getLogger("click.winsys")
NAME = "Windows"
NO_WINDOW = 0x08000000  # CREATE_NO_WINDOW: helper programs don't flash a black window

# opening one of these would run it (on top of skills.RUNS_CODE)
RUNS_CODE = (".com", ".cmd", ".msi", ".msp", ".msix", ".msixbundle", ".appx", ".appxbundle", ".appinstaller", ".ps1", ".psm1",
             ".ps1xml", ".vbs", ".vbe", ".js", ".jse", ".wsf", ".wsh", ".ws", ".scr", ".pif", ".lnk", ".url", ".reg", ".hta",
             ".cpl", ".chm", ".msc", ".gadget", ".application", ".appref-ms", ".iso", ".img", ".vhd", ".vhdx", ".settingcontent-ms",
             ".library-ms", ".search-ms", ".diagcab", ".pyw", ".pyz", ".sct", ".inf", ".xll", ".wll")

SETTINGS = {
    "Wi-Fi": "network-wifi", "Bluetooth": "bluetooth", "Network": "network-status", "Displays": "display", "Sound": "sound",
    "Battery": "powersleep", "Wallpaper": "personalization-background", "Privacy & Security": "privacy",
    "Screen Recording": "privacy", "Accessibility": "easeofaccess", "Notifications": "notifications",
    "Software Update": "windowsupdate", "Keyboard": "easeofaccess-keyboard", "Trackpad": "devices-touchpad",
    "Mouse": "mousetouchpad", "Appearance": "personalization-colors", "Desktop & Dock": "taskbar",
    "Users & Groups": "otherusers", "Lock Screen": "lockscreen", "Touch ID & Password": "signinoptions",
    "Storage": "storagesense", "Date & Time": "dateandtime", "Focus": "quiethours", "Screen Time": "family-group",
    "Printers & Scanners": "printers", "General": "about", "Control Center": "taskbar", "Apple Account": "yourinfo",
    "Microphone": "privacy-microphone", "Default Apps": "defaultapps", "Installed Apps": "appsfeatures", "Startup Apps": "startupapps",
    "Personalization": "personalization", "Night Light": "nightlight", "Language & Region": "regionlanguage", "Recovery": "recovery",
    "Clipboard": "clipboard", "Multitasking": "multitasking", "Themes": "themes", "Taskbar": "taskbar", "Start": "personalization-start",
}

# Mac names people (and Roxxe's own planner) use -> the Windows app
ALIASES = {"system settings": "Settings", "settings": "Settings", "control panel": "Control Panel", "finder": "File Explorer",
           "explorer": "File Explorer", "files": "File Explorer", "notes": "Notepad", "textedit": "Notepad", "safari": "Microsoft Edge",
           "browser": "Microsoft Edge", "edge": "Microsoft Edge", "chrome": "Google Chrome", "mail": "Outlook",
           "calendar": "Outlook", "music": "Spotify", "photos": "Photos", "preview": "Photos", "activity monitor": "Task Manager",
           "terminal": "Terminal", "app store": "Microsoft Store", "system preferences": "Settings", "word": "Word",
           "pages": "Word", "numbers": "Excel", "keynote": "PowerPoint"}


def is_windows() -> bool:
    return sys.platform == "win32"


# ---- opening things ---------------------------------------------------------------------------------------------------
def runs_code(path: str) -> bool:
    """Would opening this run a program? (Windows ignores dots and spaces at the end of a name, so they're cut off first;
    the part after a colon is a hidden "stream" of the file.)"""
    from .skills import RUNS_CODE as BASE

    name = re.split(r"[\\/]", str(path).rstrip("\\/"))[-1].split(":")[0].rstrip(". ").lower()
    return name.endswith(tuple(BASE) + RUNS_CODE)


def open_path(path: str) -> None:
    """Open a document or folder in its usual app. Never a program, and never a file on someone else's server."""
    p = str(path)
    if p.startswith(("\\\\", "//")):
        raise ValueError("that file is on another computer")
    if runs_code(p) and not Path(p).is_dir():
        raise ValueError("that's a program, not a document")
    if not Path(p).exists():
        raise FileNotFoundError(p)
    os.startfile(p)  # type: ignore[attr-defined]  # noqa: S606


def open_url(url: str) -> None:
    if not re.match(r"https?://[^\s\"<>]+$", url or "", re.I):
        raise ValueError("that isn't a web address")
    os.startfile(url)  # type: ignore[attr-defined]  # noqa: S606


def search_store(q: str) -> bool:
    from urllib.parse import quote

    try:
        import winreg

        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, "ms-windows-store"))
    except OSError:  # no Store on this computer (some work computers): asking for it opens a box that waits for an answer
        open_url("https://apps.microsoft.com/search?query=" + quote(q))
        return True
    os.startfile("ms-windows-store://search/?query=" + quote(q))  # type: ignore[attr-defined]  # noqa: S606
    return True


def open_mail(url: str) -> None:
    if not url.startswith("mailto:"):
        raise ValueError("not an email")
    os.startfile(url)  # type: ignore[attr-defined]  # noqa: S606


def can_see_screen() -> bool:
    return True


def open_settings(pane: str) -> bool:
    """Open a page of Windows Settings. False if there's no page for it (then Settings' front page opens)."""
    page = SETTINGS.get(pane or "")
    os.startfile("ms-settings:" + (page or ""))  # type: ignore[attr-defined]  # noqa: S606
    return bool(page)


def reveal(path: str) -> None:
    """Show a file in File Explorer without opening it."""
    # Explorer wants /select,"path" as one piece; Windows file names can't contain a double quote
    subprocess.Popen(f'explorer.exe /select,"{os.path.normpath(str(path))}"')


def installed_apps() -> dict[str, str]:
    """Every app in the Start menu: lower-case name -> its shortcut."""
    out: dict[str, str] = {}
    roots = [Path(os.environ.get(v, "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs"
             for v in ("APPDATA", "ProgramData") if os.environ.get(v)]
    for root in roots:
        try:
            for p in root.rglob("*.lnk"):
                n = p.stem.lower()
                if not re.search(r"\buninstall|\bhelp\b|\breadme|\bwebsite\b|release notes", n):
                    out.setdefault(n, str(p))
        except OSError:
            continue
    out.update(store_apps())
    return out


_store: tuple[float, dict] = (0.0, {})


def store_apps() -> dict[str, str]:
    """Apps without a Start menu shortcut file (Calculator, Photos, Store apps): name -> shell:AppsFolder address."""
    global _store
    if not is_windows():
        return {}
    if time.time() - _store[0] < 600:
        return _store[1]
    try:
        import json

        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command",
                            "[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-StartApps | ConvertTo-Json -Compress"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20,
                           creationflags=NO_WINDOW)
        rows = json.loads(r.stdout or "[]")
        rows = [rows] if isinstance(rows, dict) else rows
        apps = {str(a["Name"]).lower(): "shell:AppsFolder\\" + str(a["AppID"]) for a in rows if a.get("Name") and a.get("AppID")}
    except Exception:  # noqa: BLE001
        log.info("couldn't list the Start menu apps", exc_info=True)
        apps = {}
    _store = (time.time(), apps)
    return apps


def app_name(name: str) -> str:
    n = (name or "").strip().strip(".").lower()
    return ALIASES.get(n, " ".join(w.capitalize() if w.islower() else w for w in (name or "").strip().split()))


def open_app(name: str) -> str | None:
    """Start an app by its Start menu name (close matches count). Returns the name it opened, or None."""
    from .skills import best_app

    if app_name(name) == "Settings":
        os.startfile("ms-settings:")  # type: ignore[attr-defined]  # noqa: S606
        return "Settings"
    apps = installed_apps()
    for want in (name, app_name(name)):
        path = best_app(want, apps)
        if path:
            os.startfile(path)  # type: ignore[attr-defined]  # noqa: S606
            return next((k for k, v in apps.items() if v == path), want).title()
    return None


# programs never closed for someone (Windows itself, security, calls, Roxxe)
NEVER_CLOSE = {"explorer", "roxxe", "python", "pythonw", "taskmgr", "systemsettings", "applicationframehost", "lockapp",
               "securityhealthsystray", "searchhost", "startmenuexperiencehost", "shellexperiencehost", "textinputhost", "ollama"}


def close_windows(windows: list) -> int:
    """Ask windows to close, the same as pressing their X (the app can still ask about unsaved work)."""
    import ctypes

    user32 = ctypes.windll.user32
    user32.PostMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_void_p]
    for w in windows:
        user32.PostMessageW(w.handle, 0x0010, None, None)  # WM_CLOSE
    return len(windows)


def windows_of(name: str, windows: list) -> list:
    """The open windows that belong to an app someone named ("chrome", "Word", "Spotify")."""
    want = {re.sub(r"[^a-z0-9]", "", x.lower()) for x in (name, app_name(name))} - {""}
    prog = {"microsoftedge": "msedge", "googlechrome": "chrome", "word": "winword", "powerpoint": "powerpnt", "fileexplorer": "explorer",
            "visualstudiocode": "code", "vscode": "code", "calculator": "calculatorapp", "terminal": "windowsterminal"}
    want |= {prog[w] for w in want if w in prog}
    out = []
    for w in windows:
        app = re.sub(r"[^a-z0-9]", "", (w.app or "").lower())
        tail = re.sub(r"[^a-z0-9]", "", re.split(r"\s[-\u2013\u2014]\s", w.title or "")[-1].lower())
        if app and app not in NEVER_CLOSE and (app in want or tail in want):
            out.append(w)
    return out


# ---- the clipboard ----------------------------------------------------------------------------------------------------
# what password managers put next to a password, and what Roxxe puts next to dictated text: "don't keep this"
SKIP_FORMATS = ("ExcludeClipboardContentFromMonitorProcessing", "Clipboard Viewer Ignore")
ZERO_FORMATS = ("CanIncludeInClipboardHistory", "CanUploadToCloudClipboard")
_clip_lock = threading.Lock()


def _clip():
    import ctypes
    import ctypes.wintypes as wt

    u, k = ctypes.windll.user32, ctypes.windll.kernel32
    u.OpenClipboard.argtypes = [wt.HWND]
    u.GetClipboardData.argtypes, u.GetClipboardData.restype = [wt.UINT], wt.HANDLE
    u.SetClipboardData.argtypes, u.SetClipboardData.restype = [wt.UINT, wt.HANDLE], wt.HANDLE
    u.RegisterClipboardFormatW.argtypes, u.RegisterClipboardFormatW.restype = [wt.LPCWSTR], wt.UINT
    u.IsClipboardFormatAvailable.argtypes = [wt.UINT]
    k.GlobalAlloc.argtypes, k.GlobalAlloc.restype = [wt.UINT, ctypes.c_size_t], wt.HANDLE
    k.GlobalLock.argtypes, k.GlobalLock.restype = [wt.HANDLE], ctypes.c_void_p
    k.GlobalUnlock.argtypes = [wt.HANDLE]
    k.GlobalSize.argtypes, k.GlobalSize.restype = [wt.HANDLE], ctypes.c_size_t
    k.GlobalFree.argtypes = [wt.HANDLE]
    return u, k


class _Open:
    """The clipboard, opened (another program may be holding it for a moment: try for up to half a second)."""

    def __enter__(self):
        self.u, self.k = _clip()
        _clip_lock.acquire()
        for _ in range(25):
            if self.u.OpenClipboard(None):
                return self.u, self.k
            time.sleep(0.02)
        _clip_lock.release()
        raise OSError("the clipboard is busy")

    def __exit__(self, *a):
        self.u.CloseClipboard()
        _clip_lock.release()


def clipboard_count() -> int:
    import ctypes

    return int(ctypes.windll.user32.GetClipboardSequenceNumber())


def _dword(u, k, fmt: int):
    import ctypes

    h = u.GetClipboardData(fmt)
    p = k.GlobalLock(h) if h else None
    if not p:
        return None
    try:
        return ctypes.c_uint32.from_address(p).value if k.GlobalSize(h) >= 4 else None
    finally:
        k.GlobalUnlock(h)


def clipboard_is_secret() -> bool:
    with _Open() as (u, k):
        if any(u.IsClipboardFormatAvailable(u.RegisterClipboardFormatW(f)) for f in SKIP_FORMATS):
            return True
        for f in ZERO_FORMATS:
            n = u.RegisterClipboardFormatW(f)
            if u.IsClipboardFormatAvailable(n) and _dword(u, k, n) == 0:
                return True
    return False


def clipboard_text() -> str | None:
    import ctypes

    with _Open() as (u, k):
        h = u.GetClipboardData(13)  # CF_UNICODETEXT
        p = k.GlobalLock(h) if h else None
        if not p:
            return None
        try:
            raw = ctypes.string_at(p, k.GlobalSize(h))
        finally:
            k.GlobalUnlock(h)
    return raw.decode("utf-16-le", "replace").split("\0")[0].replace("\r\n", "\n")


def clipboard_has_image() -> bool:
    u, _ = _clip()
    return bool(u.IsClipboardFormatAvailable(8) or u.IsClipboardFormatAvailable(2))  # CF_DIB, CF_BITMAP


def set_clipboard(text: str, private: bool = False) -> None:
    """Put text on the clipboard. private: Windows' clipboard history, the cloud clipboard and Roxxe's own skip it."""
    import ctypes

    def put(u, k, fmt: int, data: bytes) -> None:
        h = k.GlobalAlloc(0x0002, len(data))  # GMEM_MOVEABLE
        p = k.GlobalLock(h) if h else None
        if not p:
            raise MemoryError("the clipboard is full")
        ctypes.memmove(p, data, len(data))
        k.GlobalUnlock(h)
        if not u.SetClipboardData(fmt, h):  # on success the clipboard owns the memory
            k.GlobalFree(h)
            raise OSError("the clipboard didn't take the text")

    with _Open() as (u, k):
        u.EmptyClipboard()
        put(u, k, 13, (text or "").replace("\r\n", "\n").replace("\n", "\r\n").encode("utf-16-le") + b"\0\0")
        if private:
            for f in (SKIP_FORMATS[0], *ZERO_FORMATS):
                put(u, k, u.RegisterClipboardFormatW(f), b"\0\0\0\0")


# ---- keys, sound, looks -----------------------------------------------------------------------------------------------
MEDIA = {"play": 0xB3, "pause": 0xB3, "next": 0xB0, "previous": 0xB1}


def tap(*vks: int) -> None:
    """Press keys together, then let go (virtual key codes)."""
    import ctypes

    kb = ctypes.windll.user32.keybd_event
    kb.argtypes = [ctypes.c_ubyte, ctypes.c_ubyte, ctypes.c_uint, ctypes.c_size_t]
    ext = {0xB0, 0xB1, 0xB3, 0x5B}
    for v in vks:
        kb(v, 0, 1 if v in ext else 0, 0)
    for v in reversed(vks):
        kb(v, 0, (1 if v in ext else 0) | 2, 0)


def _com() -> None:
    """Windows' helper objects need this once per thread; doing it twice is harmless."""
    import ctypes

    ctypes.windll.ole32.CoInitializeEx(None, 0)


def _endpoint():
    _com()
    from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume

    dev = AudioUtilities.GetSpeakers()
    if hasattr(dev, "EndpointVolume"):  # newer pycaw
        return dev.EndpointVolume
    from ctypes import POINTER, cast

    from comtypes import CLSCTX_ALL

    return cast(dev.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None), POINTER(IAudioEndpointVolume))


def get_volume() -> tuple[int, bool]:
    e = _endpoint()
    return round(e.GetMasterVolumeLevelScalar() * 100), bool(e.GetMute())


def set_volume(level: int | None = None, mute: bool | None = None) -> None:
    e = _endpoint()
    if level is not None:
        e.SetMasterVolumeLevelScalar(max(0, min(100, int(level))) / 100, None)
    if mute is not None:
        e.SetMute(1 if mute else 0, None)


_THEME = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"


def dark_mode_on() -> bool:
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _THEME) as k:
            return winreg.QueryValueEx(k, "AppsUseLightTheme")[0] == 0
    except OSError:
        return False


def set_dark_mode(on: bool) -> None:
    import ctypes
    import winreg

    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, _THEME) as k:
        for name in ("AppsUseLightTheme", "SystemUsesLightTheme"):
            winreg.SetValueEx(k, name, 0, winreg.REG_DWORD, 0 if on else 1)
    out = ctypes.c_size_t()  # tell open windows to redraw in the new colours
    ctypes.windll.user32.SendMessageTimeoutW(ctypes.c_void_p(0xFFFF), 0x001A, None, ctypes.c_wchar_p("ImmersiveColorSet"), 2, 1000,
                                             ctypes.byref(out))


def lock() -> None:
    import ctypes

    ctypes.windll.user32.LockWorkStation()


def sleep() -> None:
    import ctypes

    ctypes.windll.powrprof.SetSuspendState(0, 0, 0)


def empty_bin() -> None:
    """Empty the Recycle Bin. (Roxxe has already asked: this is on the always-ask list.)"""
    import ctypes

    r = ctypes.windll.shell32.SHEmptyRecycleBinW(None, None, 0x1 | 0x2 | 0x4) & 0xFFFFFFFF
    if r not in (0, 0x8000FFFF):  # 0x8000FFFF: it was already empty
        raise OSError("Windows couldn't empty the Recycle Bin")


# ---- talking ----------------------------------------------------------------------------------------------------------
def say(text: str, rate: int = 190) -> subprocess.Popen:
    """Windows' own offline voice. The words go in as data, never as part of the command."""
    speed = max(-5, min(5, round((rate - 175) / 25)))
    p = subprocess.Popen(["powershell", "-NoProfile", "-NonInteractive", "-Command",
                          "[Console]::InputEncoding=[Text.Encoding]::UTF8; Add-Type -AssemblyName System.Speech; "
                          "$s=New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                          f"$s.Rate={speed}; $s.Speak([Console]::In.ReadToEnd())"],
                         stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=NO_WINDOW)
    try:
        p.stdin.write(text.encode("utf-8"))
        p.stdin.close()
    except OSError:
        pass
    return p


# ---- where the typing goes --------------------------------------------------------------------------------------------
TEXT_TYPES = {50004, 50030, 50003}  # Edit, Document (web pages, Word), ComboBox
NOT_TEXT_TYPES = {50000, 50002, 50005, 50006, 50007, 50008, 50009, 50010, 50011, 50013, 50014, 50015, 50017, 50018, 50019, 50020,
                  50021, 50023, 50024, 50029, 50031, 50034, 50035, 50036}  # buttons, lists, menus, pictures, plain text...


def text_box_focused() -> bool | None:
    """Is the cursor somewhere you can type? True, False, or None when Windows doesn't say."""
    try:
        _com()
        from pywinauto.uia_defines import IUIA

        el = IUIA().iuia.GetFocusedElement()
        if el is None:
            return None
        kind = int(el.CurrentControlType)
        return True if kind in TEXT_TYPES else False if kind in NOT_TEXT_TYPES else None
    except Exception:  # noqa: BLE001
        log.debug("couldn't check the focused text box", exc_info=True)
        return None


# ---- starting up ------------------------------------------------------------------------------------------------------
def other_copies() -> list[int]:
    """Other running Roxxe programs (not this one, its parent, or its helpers)."""
    import psutil

    me, out = os.getpid(), []
    mine = {me, os.getppid()}
    for p in psutil.process_iter(["pid", "name", "cmdline"]):
        try:
            if (p.info["name"] or "").lower() == "roxxe.exe" and p.info["pid"] not in mine \
                    and "--selftest" not in (p.info["cmdline"] or []) and p.username() == psutil.Process(me).username():
                out.append(p.info["pid"])
        except (psutil.Error, OSError):
            continue
    return out


def reopen_after_quit() -> None:
    """Open Roxxe again once this one has fully closed."""
    subprocess.Popen(["powershell", "-NoProfile", "-NonInteractive", "-Command",
                      "Wait-Process -Id $env:ROXXE_PID -Timeout 30 -ErrorAction SilentlyContinue; Start-Process -FilePath $env:ROXXE_EXE"],
                     env={**os.environ, "ROXXE_PID": str(os.getpid()), "ROXXE_EXE": sys.executable}, creationflags=NO_WINDOW)


def quiet_helpers() -> None:
    """Roxxe has no black window of its own, so Windows would flash one for every helper it starts: ask it not to."""
    if getattr(subprocess.Popen, "_roxxe_quiet", False):
        return
    first = subprocess.Popen.__init__

    def init(self, *a, **kw):
        if not kw.get("creationflags"):
            kw["creationflags"] = NO_WINDOW
        first(self, *a, **kw)

    subprocess.Popen.__init__ = init  # type: ignore[method-assign]
    subprocess.Popen._roxxe_quiet = True  # type: ignore[attr-defined]


def fix_output() -> None:
    """A windowed program has nowhere to print on Windows. Checks can name a file (ROXXE_OUTPUT); otherwise it's dropped."""
    if sys.stdout is None or sys.stderr is None:
        path = os.environ.get("ROXXE_OUTPUT") or os.devnull
        f = open(path, "a", encoding="utf-8", buffering=1)  # noqa: SIM115 - open for the life of the app
        sys.stdout = sys.stdout or f
        sys.stderr = sys.stderr or f


def idle_seconds() -> float:
    """How long since the last mouse or keyboard input."""
    import ctypes

    class Info(ctypes.Structure):
        _fields_ = [("size", ctypes.c_uint), ("time", ctypes.c_uint)]

    i = Info(ctypes.sizeof(Info), 0)
    if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(i)):
        return 0.0
    return ((ctypes.windll.kernel32.GetTickCount() - i.time) & 0xFFFFFFFF) / 1000


def title_bar(hwnd: int, color: str) -> None:
    """The window's top strip in Roxxe's own colour, so it looks like one piece (like on a Mac)."""
    import ctypes

    r, g, b = (int(color.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4))
    dark = ctypes.c_int(int(r * 0.3 + g * 0.59 + b * 0.11 < 128))
    strip = ctypes.c_int(r | g << 8 | b << 16)
    dwm = ctypes.windll.dwmapi.DwmSetWindowAttribute
    dwm(ctypes.c_void_p(hwnd), 20, ctypes.byref(dark), 4)   # light or dark buttons (Windows 10 and 11)
    for what in (34, 35):                                   # edge and strip (Windows 11; older ones ignore it)
        dwm(ctypes.c_void_p(hwnd), what, ctypes.byref(strip), 4)


def chime() -> None:
    import winsound

    for name in ("Notification.Reminder", "SystemExclamation"):
        try:
            return winsound.PlaySound(name, winsound.SND_ALIAS | winsound.SND_NODEFAULT)
        except RuntimeError:
            continue
