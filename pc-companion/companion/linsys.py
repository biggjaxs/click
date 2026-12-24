"""The Linux ways of doing what winsys.py does on Windows (same names, so the skills are shared).

Nothing goes through a shell: files, apps and links are always handed over as separate pieces. Works best on X11 ("Ubuntu on
Xorg"). On Wayland, Linux itself doesn't let apps see other windows, press keys in them or hear shortcuts: Roxxe says so.
"""
from __future__ import annotations

import atexit
import configparser
import logging
import os
import re
import shlex
import shutil
import subprocess
import sys
import threading
from pathlib import Path

from . import winsys as _win

log = logging.getLogger("click.linsys")
NAME = "Linux"
MEDIA = _win.MEDIA
fix_output = _win.fix_output  # (only does something when there's nowhere to print)

RUNS_CODE = (".desktop", ".sh", ".run", ".bash", ".zsh", ".csh", ".fish", ".py", ".pl", ".rb", ".appimage", ".deb", ".rpm", ".snap",
             ".flatpak", ".flatpakref", ".flatpakrepo", ".so", ".bin", ".out", ".ko", ".service", ".kdelnk")
ALIASES = {**{k: v for k, v in _win.ALIASES.items() if k in ("chrome", "music", "photos")},
           "file explorer": "Files", "explorer": "Files", "finder": "Files", "files": "Files", "system settings": "Settings",
           "control panel": "Settings", "notepad": "Text Editor", "notes": "Text Editor", "textedit": "Text Editor", "safari": "Firefox",
           "browser": "Firefox", "mail": "Thunderbird", "outlook": "Thunderbird", "word": "LibreOffice Writer", "pages": "LibreOffice Writer",
           "excel": "LibreOffice Calc", "numbers": "LibreOffice Calc", "powerpoint": "LibreOffice Impress", "keynote": "LibreOffice Impress",
           "task manager": "System Monitor", "activity monitor": "System Monitor", "app store": "Software", "photos": "Image Viewer",
           "preview": "Document Viewer"}
# Roxxe's names for settings pages -> GNOME's
SETTINGS = {"Wi-Fi": "wifi", "Bluetooth": "bluetooth", "Network": "network", "Displays": "display", "Sound": "sound", "Battery": "power",
            "Wallpaper": "background", "Appearance": "background", "Privacy & Security": "privacy", "Notifications": "notifications",
            "Accessibility": "universal-access", "Keyboard": "keyboard", "Mouse": "mouse", "Trackpad": "mouse", "Desktop & Dock": "ubuntu",
            "Users & Groups": "system", "Printers & Scanners": "printers", "General": "system", "Date & Time": "system",
            "Microphone": "sound", "Apple Account": "online-accounts", "Lock Screen": "privacy", "Default Apps": "applications",
            "Installed Apps": "applications", "Night Light": "display", "Language & Region": "system", "Multitasking": "multitasking",
            "Taskbar": "ubuntu", "Themes": "background", "Touch ID & Password": "system"}


# the same pages in the other desktops' own settings apps
KDE = {"Wi-Fi": "kcm_networkmanagement", "Network": "kcm_networkmanagement", "Bluetooth": "kcm_bluetooth", "Displays": "kcm_kscreen", "Sound": "kcm_pulseaudio",
       "Battery": "kcm_powerdevilprofilesconfig", "Appearance": "kcm_lookandfeel", "Themes": "kcm_lookandfeel", "Notifications": "kcm_notifications",
       "Accessibility": "kcm_access", "Keyboard": "kcm_keyboard", "Mouse": "kcm_mouse", "Trackpad": "kcm_touchpad", "Users & Groups": "kcm_users",
       "Touch ID & Password": "kcm_users", "Lock Screen": "kcm_screenlocker", "Date & Time": "kcm_clock", "Printers & Scanners": "kcm_printer_manager",
       "General": "kcm_about-distro", "Default Apps": "kcm_componentchooser", "Startup Apps": "kcm_autostart", "Night Light": "kcm_nightcolor",
       "Language & Region": "kcm_regionandlang", "Microphone": "kcm_pulseaudio"}
CINNAMON = {"Wi-Fi": "network", "Network": "network", "Displays": "display", "Sound": "sound", "Battery": "power", "Wallpaper": "backgrounds",
            "Appearance": "themes", "Themes": "themes", "Notifications": "notifications", "Accessibility": "universal-access", "Keyboard": "keyboard",
            "Mouse": "mouse", "Trackpad": "mouse", "Desktop & Dock": "panel", "Taskbar": "panel", "Users & Groups": "users", "Lock Screen": "screensaver",
            "Touch ID & Password": "user", "Date & Time": "calendar", "General": "info", "Default Apps": "default", "Startup Apps": "startup", "Microphone": "sound"}
XFCE = {"Displays": "xfce4-display-settings", "Wallpaper": "xfdesktop-settings", "Appearance": "xfce4-appearance-settings", "Themes": "xfce4-appearance-settings",
        "Keyboard": "xfce4-keyboard-settings", "Mouse": "xfce4-mouse-settings", "Trackpad": "xfce4-mouse-settings", "Battery": "xfce4-power-manager-settings",
        "Notifications": "xfce4-notifyd-config", "Accessibility": "xfce4-accessibility-settings", "Default Apps": "xfce4-mime-settings",
        "Desktop & Dock": "xfce4-panel --preferences", "Taskbar": "xfce4-panel --preferences", "Startup Apps": "xfce4-session-settings", "Sound": "pavucontrol",
        "Bluetooth": "blueman-manager", "Wi-Fi": "nm-connection-editor", "Network": "nm-connection-editor"}


def settings_command(pane: str, look: str, has=shutil.which) -> tuple[list[str], bool] | None:
    """What opens a settings page on this desktop, and whether it's the exact page (or only the settings app's front page)."""
    if look == "kde":
        app = next((p for p in ("systemsettings", "systemsettings5") if has(p)), None)
        if app:
            return ([app, KDE[pane]], True) if pane in KDE else ([app], False)
    if look == "cinnamon" and has("cinnamon-settings"):
        return (["cinnamon-settings", CINNAMON[pane]], True) if pane in CINNAMON else (["cinnamon-settings"], False)
    if look == "xfce":
        prog = XFCE.get(pane, "").split()
        if prog and has(prog[0]):
            return prog, True
        if has("xfce4-settings-manager"):
            return ["xfce4-settings-manager"], False
    if look == "mate" and has("mate-control-center"):
        return ["mate-control-center"], False
    if has("gnome-control-center"):
        page = SETTINGS.get(pane or "")
        return ["gnome-control-center", *([page] if page else [])], bool(page)
    for prog in ("systemsettings", "systemsettings5", "cinnamon-settings", "xfce4-settings-manager", "mate-control-center"):
        if has(prog):
            return [prog], False
    return None


def wayland() -> bool:
    return bool(os.environ.get("WAYLAND_DISPLAY")) or os.environ.get("XDG_SESSION_TYPE") == "wayland"


def clean_env(env=None) -> dict:
    """The packaged Roxxe brings its own libraries; other programs must get the computer's own, or they crash."""
    env = dict(os.environ if env is None else env)
    if getattr(sys, "frozen", False):
        for k in ("LD_LIBRARY_PATH", "LD_PRELOAD"):
            old = env.pop(k + "_ORIG", None)
            env.pop(k, None)
            if old:
                env[k] = old
        for k in [k for k in env if k.startswith(("QT_", "QTWEBENGINE", "PYTHON"))]:
            env.pop(k)
    return env


def _run(cmd: list[str], timeout: float = 10) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=timeout, env=clean_env())


def _start(cmd: list[str]) -> None:
    """Start a program that lives on by itself."""
    subprocess.Popen(cmd, start_new_session=True, env=clean_env(), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL)


# ---- opening things ---------------------------------------------------------------------------------------------------
def runs_code(path: str) -> bool:
    """A program, by its name or by what's inside (Linux programs often have no ending at all)."""
    if _win.runs_code(path) or str(path).rstrip("/").lower().endswith(RUNS_CODE):
        return True
    try:
        p = Path(path)
        if p.is_file():
            with p.open("rb") as f:
                head = f.read(4)
            return head == b"\x7fELF" or (head[:2] == b"#!" and os.access(p, os.X_OK))
    except OSError:
        pass
    return False


def open_path(path: str) -> None:
    p = Path(path).expanduser().resolve()
    if not p.exists():
        raise FileNotFoundError(str(path))
    if not p.is_dir() and runs_code(str(p)):
        raise ValueError("that's a program, not a document")
    _start(["xdg-open", str(p)])


def open_url(url: str) -> None:
    if not re.match(r"https?://[^\s\"<>]+$", url or "", re.I):
        raise ValueError("that isn't a web address")
    _start(["xdg-open", url])


def search_store(q: str) -> bool:
    for prog, flag in (("gnome-software", "--search="), ("plasma-discover", "--search="), ("snap-store", "--search=")):
        if shutil.which(prog):
            _start([prog, *([flag + q] if prog != "plasma-discover" else ["--search", q])])
            return True
    from urllib.parse import quote

    open_url("https://flathub.org/apps/search?q=" + quote(q))  # no software app here: the Linux app site
    return True


def open_mail(url: str) -> None:
    if not url.startswith("mailto:"):
        raise ValueError("not an email")
    _start(["xdg-open", url])


def reveal(path: str) -> None:
    """Show a file in the Files app, selected (or its folder, if that app can't)."""
    p = Path(path).resolve()
    try:
        r = _run(["gdbus", "call", "--session", "--dest", "org.freedesktop.FileManager1", "--object-path", "/org/freedesktop/FileManager1",
                  "--method", "org.freedesktop.FileManager1.ShowItems", str([p.as_uri()]), ""], 5)
        if r.returncode == 0:
            return
    except (OSError, subprocess.SubprocessError):
        pass
    _start(["xdg-open", str(p if p.is_dir() else p.parent)])


def open_settings(pane: str) -> bool:
    from click_protocol.computer import look

    cmd = settings_command(pane, look())
    if not cmd:
        raise OSError("I couldn't find this computer's settings app")
    _start(cmd[0])
    return cmd[1]


def _app_dirs() -> list[Path]:
    data = [os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local/share")]
    data += (os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":")
    data += ["/var/lib/flatpak/exports/share", str(Path.home() / ".local/share/flatpak/exports/share"), "/var/lib/snapd/desktop"]
    return [Path(d) / "applications" for d in dict.fromkeys(data) if d]


def installed_apps() -> dict[str, str]:
    """Every app in the menu: lower-case name -> its .desktop file."""
    out: dict[str, str] = {}
    for d in _app_dirs():
        try:
            files = sorted(d.rglob("*.desktop"))
        except OSError:
            continue
        for f in files:
            e = _entry(f)
            if e and e.get("Type") == "Application" and e.get("NoDisplay", "").lower() != "true" and e.get("Hidden", "").lower() != "true" \
                    and e.get("Name") and e.get("Exec"):
                out.setdefault(e["Name"].lower(), str(f))
    return out


def _entry(f: Path) -> dict:
    cp = configparser.ConfigParser(interpolation=None, strict=False, delimiters=("=",), comment_prefixes=("#",))
    cp.optionxform = str  # type: ignore[assignment]
    try:
        cp.read_string(f.read_text(encoding="utf-8", errors="replace"))
        return dict(cp["Desktop Entry"])
    except (OSError, configparser.Error, KeyError):
        return {}


def command_of(exec_line: str) -> list[str]:
    """'firefox %u' -> ['firefox'] (the %-codes stand for files to open: there are none)."""
    try:
        parts = shlex.split(exec_line)
    except ValueError:
        return []
    return [p.replace("%%", "%") for p in parts if not re.fullmatch(r"%[a-zA-Z]|@@u?", p)]


def app_name(name: str) -> str:
    n = (name or "").strip().strip(".").lower()
    return ALIASES.get(n, " ".join(w.capitalize() if w.islower() else w for w in (name or "").strip().split()))


# the same kind of app under another name, most common first
SAME = {"Text Editor": ("gedit", "kate", "mousepad", "xed", "pluma"), "Files": ("nautilus", "dolphin", "nemo", "thunar", "file manager"),
        "Google Chrome": ("chromium", "chromium web browser"), "Firefox": ("firefox web browser", "google chrome", "chromium"),
        "Thunderbird": ("thunderbird mail", "evolution", "geary"), "Terminal": ("konsole", "xfce terminal", "console"),
        "System Monitor": ("ksysguard", "task manager"), "Software": ("ubuntu software", "app center", "discover", "software manager")}


def open_app(name: str) -> str | None:
    from .skills import best_app

    want = app_name(name)
    if want == "Settings":
        open_settings("")
        return "Settings"
    apps = installed_apps()
    for w in (name, want, *SAME.get(want, ())):
        f = best_app(w, apps)
        cmd = command_of(_entry(Path(f)).get("Exec", "")) if f else []
        if not cmd:
            continue
        if _entry(Path(f)).get("Terminal", "").lower() == "true":
            if not shutil.which("gtk-launch"):
                continue
            cmd = ["gtk-launch", Path(f).name]
        _start(cmd)
        return next((k for k, v in apps.items() if v == f), w).title()
    return None


# ---- windows (X11) ----------------------------------------------------------------------------------------------------
def windows_of(name: str, windows: list) -> list:
    never = {"roxxe", "gnomeshell", "plasmashell", "nautilusdesktop", "xfdesktop", "ollama", "python3"}
    norm = lambda s: re.sub(r"[^a-z0-9]", "", (s or "").lower())  # noqa: E731
    want = {norm(x) for x in (name, app_name(name), *SAME.get(app_name(name), ()))} - {""}
    prog = {"files": "orggnomenautilus", "texteditor": "orggnometexteditor", "terminal": "gnometerminalserver", "libreofficewriter": "libreofficewriter"}
    want |= {prog[w] for w in want if w in prog}
    return [w for w in windows if norm(w.app) and norm(w.app) not in never and norm(w.app) in want]


def close_windows(windows: list) -> int:
    """Ask windows to close, like pressing their X."""
    from .platforms.linux import close_window

    for w in windows:
        close_window(w.handle)
    return len(windows)


# ---- the clipboard (Qt's, always used from Qt's own thread) ---------------------------------------------------------------
_changes = 0
_watching = False
SECRET = "x-kde-passwordManagerHint"  # what password managers (and Roxxe's dictation) put next to text nobody should keep


_caller = None
_leaving = False


def _on_main(fn, timeout: float = 3.0):
    global _caller
    from PySide6.QtCore import QCoreApplication, QObject, Qt, QThread, Signal

    app = QCoreApplication.instance()
    if app is None:
        raise OSError("the clipboard isn't ready")
    if QThread.currentThread() is app.thread() or threading.current_thread() is threading.main_thread():
        return fn()
    if _caller is None:
        class Caller(QObject):
            asked = Signal(object)

        c = Caller()
        c.moveToThread(app.thread())
        c.asked.connect(_do, Qt.QueuedConnection)
        _caller = c
    box: dict = {}
    done = threading.Event()
    _caller.asked.emit((fn, box, done))
    if not done.wait(timeout):
        raise OSError("the clipboard is busy")
    if "e" in box:
        raise OSError(str(box["e"]))
    return box.get("v")


def _do(job) -> None:
    fn, box, done = job
    try:
        box["v"] = fn()
    except Exception as exc:  # noqa: BLE001
        box["e"] = exc
    done.set()


def _cb():
    from PySide6.QtGui import QGuiApplication

    return QGuiApplication.clipboard()


def clipboard_count() -> int:
    global _watching
    if not _watching:
        def watch():
            def changed():
                global _changes
                _changes += 1
            _cb().dataChanged.connect(changed)
        _on_main(watch)
        _watching = True
    return _changes


def clipboard_is_secret() -> bool:
    def look():
        m = _cb().mimeData()
        return bool(m and m.hasFormat(SECRET) and bytes(m.data(SECRET)).strip() == b"secret")
    return _on_main(look)


def clipboard_text() -> str | None:
    def look():
        m = _cb().mimeData()
        return m.text() if m and m.hasText() else None
    return _on_main(look)


def clipboard_has_image() -> bool:
    def look():
        m = _cb().mimeData()
        return bool(m and m.hasImage())
    return _on_main(look)


def set_clipboard(text: str, private: bool = False) -> None:
    def put():
        global _leaving
        if not private:
            _cb().setText(text or "")
            return
        from PySide6.QtCore import QMimeData

        m = QMimeData()
        m.setText(text or "")
        m.setData(SECRET, b"secret")
        _cb().setMimeData(m)
        if not _leaving:
            _leaving = True
            atexit.register(_let_go)
    _on_main(put)


def _let_go() -> None:
    """Closing: Qt must not still hold something made in Python after Python is gone (Roxxe crashed while closing)."""
    try:
        if clipboard_is_secret():  # (never someone's own copied words; private ones shouldn't stay behind anyway)
            _cb().clear()
    except Exception:  # noqa: BLE001 - already closed
        pass


# ---- keys, sound, looks -----------------------------------------------------------------------------------------------
def tap(*vks: int) -> None:
    """Media keys, and Ctrl+V for dictation (X11 only: Wayland doesn't let apps press keys in others)."""
    for action, vk in MEDIA.items():
        if vks == (vk,):
            return _player({"play": "PlayPause", "pause": "PlayPause", "next": "Next", "previous": "Previous"}[action])
    if wayland():
        raise OSError("Linux doesn't let apps type into other apps here")
    from pynput.keyboard import Controller, Key, KeyCode

    names = {0x11: Key.ctrl, 0x12: Key.alt, 0x10: Key.shift, 0x5B: Key.cmd, 0x1B: Key.esc, 0x0D: Key.enter}
    keys = [names.get(v) or KeyCode.from_char(chr(v).lower()) for v in vks]
    kb = Controller()
    for k in keys:
        kb.press(k)
    for k in reversed(keys):
        kb.release(k)
    return None


def _player(method: str) -> None:
    """Tell the music or video player that's open (Spotify, Firefox, VLC... they all listen for this)."""
    r = _run(["gdbus", "call", "--session", "--dest", "org.freedesktop.DBus", "--object-path", "/org/freedesktop/DBus", "--method",
              "org.freedesktop.DBus.ListNames"], 5)
    players = re.findall(r"'(org\.mpris\.MediaPlayer2\.[\w.\-]+)'", r.stdout)
    if not players:
        raise OSError("nothing that plays music is open")

    def playing(p):
        s = _run(["gdbus", "call", "--session", "--dest", p, "--object-path", "/org/mpris/MediaPlayer2", "--method",
                  "org.freedesktop.DBus.Properties.Get", "org.mpris.MediaPlayer2.Player", "PlaybackStatus"], 5).stdout
        return "Playing" in s
    p = next((x for x in players if playing(x)), players[0])
    _run(["gdbus", "call", "--session", "--dest", p, "--object-path", "/org/mpris/MediaPlayer2", "--method",
          f"org.mpris.MediaPlayer2.Player.{method}"], 5)


def get_volume() -> tuple[int, bool]:
    if shutil.which("wpctl"):
        out = _run(["wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@"]).stdout
        m = re.search(r"([\d.]+)", out)
        if m:
            return round(float(m[1]) * 100), "MUTED" in out
    m = re.search(r"(\d+)%", _run(["pactl", "get-sink-volume", "@DEFAULT_SINK@"]).stdout)
    if not m:
        raise OSError("no sound device")
    return int(m[1]), "yes" in _run(["pactl", "get-sink-mute", "@DEFAULT_SINK@"]).stdout


def set_volume(level: int | None = None, mute: bool | None = None) -> None:
    wp = bool(shutil.which("wpctl"))
    if level is not None:
        n = max(0, min(100, int(level)))
        r = _run(["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", f"{n}%"] if wp else ["pactl", "set-sink-volume", "@DEFAULT_SINK@", f"{n}%"])
        if r.returncode:
            raise OSError("no sound device")
    if mute is not None:
        _run(["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", str(int(mute))] if wp else ["pactl", "set-sink-mute", "@DEFAULT_SINK@", str(int(mute))])


_LOOK = "org.gnome.desktop.interface"


def dark_mode_on() -> bool:
    return "dark" in _run(["gsettings", "get", _LOOK, "color-scheme"]).stdout


def set_dark_mode(on: bool) -> None:
    r = _run(["gsettings", "set", _LOOK, "color-scheme", "prefer-dark" if on else "default"])
    if r.returncode:
        raise OSError("this desktop doesn't have a dark mode switch I can use")


def lock() -> None:
    if _run(["loginctl", "lock-session"]).returncode:
        _run(["xdg-screensaver", "lock"])


def sleep() -> None:
    _run(["systemctl", "suspend"])


def empty_bin() -> None:
    if _run(["gio", "trash", "--empty"], 120).returncode:
        raise OSError("Linux couldn't empty the Trash")


def can_see_screen() -> bool:
    return not wayland()


# ---- talking ----------------------------------------------------------------------------------------------------------
def say(text: str, rate: int = 190) -> subprocess.Popen:
    if shutil.which("espeak-ng") or shutil.which("espeak"):
        cmd = [shutil.which("espeak-ng") or "espeak", "-s", str(rate), "--stdin"]
    else:
        cmd = ["spd-say", "-w", "-r", str(max(-100, min(100, (rate - 175) * 2))), "-e"]  # reads what it's given
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=clean_env())
    try:
        p.stdin.write(text.encode("utf-8"))
        p.stdin.close()
    except OSError:
        pass
    return p


def text_box_focused() -> bool | None:
    """Linux doesn't say on X11. On Wayland Roxxe can't type for you, so dictation hands the words over to paste."""
    return False if wayland() else None


# ---- starting up ------------------------------------------------------------------------------------------------------
def other_copies() -> list[int]:
    import psutil

    me = os.getpid()
    mine, out = {me, os.getppid()}, []
    for p in psutil.process_iter(["pid", "exe", "cmdline"]):
        try:
            if p.info["pid"] not in mine and getattr(sys, "frozen", False) and p.info["exe"] == sys.executable \
                    and not {"--selftest", "--pagecheck"} & set(p.info["cmdline"] or []) and p.uids().real == os.getuid():
                out.append(p.info["pid"])
        except (psutil.Error, OSError):
            continue
    return out


def quiet_helpers() -> None:
    """Programs Roxxe starts get the computer's own libraries, not Roxxe's (its own helpers know where theirs are)."""
    if not getattr(sys, "frozen", False) or getattr(subprocess.Popen, "_roxxe_clean", False):
        return
    first = subprocess.Popen.__init__

    def init(self, args, *a, **kw):
        exe = args[0] if isinstance(args, (list, tuple)) and args else ""
        if kw.get("env") is None and not str(exe).startswith(str(Path(sys.executable).parent)):
            kw["env"] = clean_env()
        first(self, args, *a, **kw)

    subprocess.Popen.__init__ = init  # type: ignore[method-assign]
    subprocess.Popen._roxxe_clean = True  # type: ignore[attr-defined]


def reopen_after_quit() -> None:
    """Open Roxxe again once this one has fully closed."""
    subprocess.Popen(["/bin/sh", "-c", 'while kill -0 "$1" 2>/dev/null; do sleep 0.3; done; exec "$2"', "roxxe", str(os.getpid()),
                      sys.executable], start_new_session=True, env=clean_env(), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


# ---- Ollama (Roxxe's AI engine), without needing an administrator password -----------------------------------------------
OLLAMA = "https://github.com/ollama/ollama/releases/latest/download/"
OLLAMA_FILE = "ollama-linux-amd64.tar.zst"


def ollama_home() -> Path:
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "Roxxe" / "ollama"


def ollama_exe() -> str | None:
    p = ollama_home() / "bin" / "ollama"
    return shutil.which("ollama") or (str(p) if p.exists() else None)


def check_sum(file: Path, sums: str, name: str) -> None:
    """The download must be exactly what Ollama published."""
    import hashlib

    want = next((ln.split()[0] for ln in sums.splitlines() if ln.split()[1:] and ln.split()[-1].lstrip("*").removeprefix("./") == name), "")
    h = hashlib.sha256()
    with file.open("rb") as f:
        for part in iter(lambda: f.read(1 << 20), b""):
            h.update(part)
    if not want or h.hexdigest() != want:
        raise RuntimeError("The AI engine's download came out damaged. Please try again.")


def install_ollama(download, note) -> None:
    import tarfile
    import tempfile

    import httpx
    import zstandard

    home = ollama_home()
    home.parent.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(home.parent).free < 8e9:
        raise RuntimeError("Roxxe needs about 8 GB of free space for its AI. Please free some up and try again.")
    with tempfile.TemporaryDirectory(dir=home.parent) as d:  # same disk: moving it into place is instant
        f = Path(d) / OLLAMA_FILE
        download(OLLAMA + OLLAMA_FILE, f, "Downloading Ollama")
        note("Checking Ollama\u2026")
        r = httpx.get(OLLAMA + "sha256sum.txt", follow_redirects=True, timeout=30)
        r.raise_for_status()
        check_sum(f, r.text, OLLAMA_FILE)
        note("Installing Ollama\u2026")
        new = Path(d) / "new"
        with f.open("rb") as raw, zstandard.ZstdDecompressor().stream_reader(raw) as z, tarfile.open(fileobj=z, mode="r|") as t:
            t.extractall(new, filter="data")  # ("data": nothing can land outside the folder)
        if home.exists():
            shutil.rmtree(home)
        new.rename(home)


_idle = None


def idle_seconds() -> float:
    """How long since the last mouse or keyboard input (0 when this desktop doesn't tell)."""
    global _idle
    import ctypes

    if wayland() or not os.environ.get("DISPLAY"):
        return 0.0

    class Info(ctypes.Structure):
        _fields_ = [("window", ctypes.c_ulong), ("state", ctypes.c_int), ("kind", ctypes.c_int), ("til", ctypes.c_ulong),
                    ("idle", ctypes.c_ulong), ("mask", ctypes.c_ulong)]

    if _idle is None:
        x, xss = ctypes.CDLL("libX11.so.6"), ctypes.CDLL("libXss.so.1")
        x.XOpenDisplay.restype = ctypes.c_void_p
        x.XDefaultRootWindow.restype = ctypes.c_ulong
        x.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
        xss.XScreenSaverQueryInfo.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(Info)]
        d = x.XOpenDisplay(None)
        if not d:
            return 0.0
        _idle = (xss, d, x.XDefaultRootWindow(d))
    i = Info()
    return i.idle / 1000 if _idle[0].XScreenSaverQueryInfo(_idle[1], _idle[2], ctypes.byref(i)) else 0.0


def chime() -> None:
    sound = "/usr/share/sounds/freedesktop/stereo/complete.oga"
    for cmd in (["canberra-gtk-play", "-i", "complete"], ["paplay", sound], ["pw-play", sound]):
        if shutil.which(cmd[0]) and not _run(cmd).returncode:
            return
