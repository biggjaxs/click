"""The Linux version's own logic. What needs a real Linux desktop runs only there (GitHub's Linux build does, on a pretend screen)."""
import hashlib
import os
import subprocess
import sys
import threading
import time
from types import SimpleNamespace as NS

import pytest

from click_protocol import winfix
from companion import linsys, winkeys

lin = pytest.mark.skipif(not sys.platform.startswith("linux") or not os.environ.get("DISPLAY"), reason="needs a Linux desktop")


@pytest.fixture
def started(monkeypatch):
    got = []
    monkeypatch.setattr(linsys, "_start", got.append)
    return got


def test_programs_are_never_opened(started, tmp_path):
    for n in ("a.desktop", "b.sh", "c.AppImage", "d.deb", "e.py", "f.pdf.run", "g.exe", "h.jar"):
        assert linsys.runs_code(n), n
    prog, script, doc = tmp_path / "invoice", tmp_path / "letter.txt", tmp_path / "plan.pdf"
    prog.write_bytes(b"\x7fELF....")
    script.write_text("#!/bin/sh\nrm -rf x")
    script.chmod(0o755)
    doc.write_text("hi")
    for bad in (prog, script):
        with pytest.raises(ValueError):
            linsys.open_path(str(bad))
    link = tmp_path / "nice.pdf"
    link.symlink_to(prog)  # a link that looks like a document
    with pytest.raises(ValueError):
        linsys.open_path(str(link))
    assert started == []
    linsys.open_path(str(doc))
    assert started == [["xdg-open", str(doc.resolve())]]


def test_links_are_one_piece(started):
    linsys.open_url("https://x.com/?a=$(reboot)&b=`id`;ls")
    assert started == [["xdg-open", "https://x.com/?a=$(reboot)&b=`id`;ls"]]
    for bad in ("file:///etc/passwd", "--help", "javascript:1", "https://x.com/ a", ""):
        with pytest.raises(ValueError):
            linsys.open_url(bad)


def test_apps_come_from_the_menu(started, tmp_path, monkeypatch):
    d = tmp_path / "applications"
    d.mkdir()
    (d / "ff.desktop").write_text("[Desktop Entry]\nType=Application\nName=Firefox Web Browser\nName[de]=X\nExec=firefox %u\n[Desktop Action new]\nExec=no\n")
    (d / "te.desktop").write_text("[Desktop Entry]\nType=Application\nName=Text Editor\nExec=env A=1 \"/opt/my editor/run\" %U\n")
    (d / "hid.desktop").write_text("[Desktop Entry]\nType=Application\nName=Secret\nExec=x\nNoDisplay=true\n")
    monkeypatch.setattr(linsys, "_app_dirs", lambda: [d])
    assert set(linsys.installed_apps()) == {"firefox web browser", "text editor"}
    assert linsys.open_app("Safari") and started[-1] == ["firefox"]
    assert linsys.open_app("notepad") == "Text Editor" and started[-1] == ["env", "A=1", "/opt/my editor/run"]
    assert linsys.open_app("nonsense thing") is None


def test_only_that_apps_windows_close():
    ws = [NS(app="firefox", title="a", handle=1), NS(app="gnome-shell", title="b", handle=2), NS(app="Gedit", title="firefox", handle=3)]
    assert [w.handle for w in linsys.windows_of("firefox", ws)] == [1] and [w.handle for w in linsys.windows_of("text editor", ws)] == [3]
    assert linsys.windows_of("gnome shell", ws) == []


def test_other_programs_get_their_own_libraries(monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    e = linsys.clean_env({"LD_LIBRARY_PATH": "/opt/roxxe", "LD_LIBRARY_PATH_ORIG": "/usr/mine", "QT_QPA_PLATFORM": "xcb", "HOME": "/h"})
    assert e == {"LD_LIBRARY_PATH": "/usr/mine", "HOME": "/h"}


def test_ollama_download_is_checked(tmp_path):
    f = tmp_path / "o"
    f.write_bytes(b"good")
    good = hashlib.sha256(b"good").hexdigest()
    linsys.check_sum(f, f"aaa  other\n{good}  ./ollama.tar", "ollama.tar")
    for sums in ("", f"{'0' * 64}  ollama.tar", f"{good}  something-else"):
        with pytest.raises(RuntimeError):
            linsys.check_sum(f, sums, "ollama.tar")


def test_keyboard_numbers():
    k = lambda vk=None, char=None: NS(vk=vk, char=char)  # noqa: E731
    assert winkeys.x11_vk(NS(value=k(0xFFE3))) == 0xA2 and winkeys.x11_vk(k(0x20, " ")) == winkeys.SPACE
    assert winkeys.x11_vk(k(char="e")) == ord("E") and winkeys.x11_vk(k(char="\u00e9")) == -1 and winkeys.x11_vk(NS(value=k(0xFF1B))) == winkeys.ESC


def test_words():
    t = winfix.to_linux("It stays on this Mac, in your Mac's Keychain. Show in Finder. Works on Windows and Mac.")
    assert "this computer" in t and "password keyring" in t and "in Files" in t and "PC" not in t and "Windows and Mac" in t


def test_clipboard_from_another_thread():
    """Dictation pastes from a background thread; the clipboard belongs to Qt's own."""
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    got = {}

    def work():
        linsys.set_clipboard("caf\u00e9", private=True)
        got.update(text=linsys.clipboard_text(), secret=linsys.clipboard_is_secret(), n=linsys.clipboard_count())
        linsys.set_clipboard("open")
        got["after"] = linsys.clipboard_is_secret()
    t = threading.Thread(target=work)
    t.start()
    end = time.time() + 10
    while t.is_alive() and time.time() < end:
        app.processEvents()
        time.sleep(0.01)
    assert got.get("text") == "caf\u00e9" and got["secret"] is True and got["after"] is False


def test_closing_with_private_words_on_the_clipboard_doesnt_crash():
    code = ("import sys; sys.path[:0] = ['.', '../shared']\nfrom PySide6.QtWidgets import QApplication\nfrom companion import linsys\n"
            "app = QApplication([])\nlinsys.clipboard_count()\nlinsys.set_clipboard('x', private=True)\nassert linsys.clipboard_is_secret()\n")
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    r = subprocess.run([sys.executable, "-X", "faulthandler", "-c", code], cwd=here, capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, (r.returncode, r.stderr[-600:])


# ---- on a real Linux screen
def _what_x_says(p) -> str:
    from companion.platforms import linux as L

    d = L._display()
    root = d.screen().root
    out = [f"xterm running: {p.poll() is None}"]
    for n in ("_NET_SUPPORTING_WM_CHECK", "_NET_CLIENT_LIST", "_NET_CLIENT_LIST_STACKING"):
        try:
            v = root.get_full_property(d.intern_atom(n), 0)
            out.append(f"{n}={list(v.value) if v else v}")
        except Exception as e:  # noqa: BLE001
            out.append(f"{n} {e!r}")
    for c in root.query_tree().children[:12]:
        try:
            out.append(f"{c.id}:{c.get_wm_name()!r}/{c.get_wm_class()}")
        except Exception as e:  # noqa: BLE001
            out.append(repr(e))
    return " ; ".join(out).replace("\n", " ")


@lin
def test_linux_windows_and_closing():
    from companion.platforms.linux import LinuxPlatform

    p = subprocess.Popen(["xterm", "-T", "Roxxe test window", "-e", "sleep", "60"])
    try:
        pf, w = LinuxPlatform(), None
        for _ in range(40):
            w = next((x for x in pf.list_windows() if x.title == "Roxxe test window"), None)
            if w:
                break
            time.sleep(0.25)
        assert w, _what_x_says(p)
        assert w.app.lower() == "xterm" and w.rect.w > 100
        assert linsys.close_windows(linsys.windows_of("xterm", pf.list_windows())) == 1
        p.wait(timeout=10)
    finally:
        p.kill()


@lin
def test_linux_shortcuts_really_arrive():
    got = []
    s = lambda n: NS(emit=lambda: got.append(n))  # noqa: E731
    app = NS(settings={}, kill=lambda: got.append("kill"), talk=lambda: got.append("talk"),
             bridge=NS(toggleTile=s("tile"), dictationDown=s("down"), dictationUp=s("up"), dictationQuiet=s("quiet"), dictationCancel=s("cancel")))
    ln = winkeys.start(app)
    time.sleep(1)
    for combo in ("ctrl+alt+Escape", "ctrl+shift+space", "ctrl+space", "ctrl+alt+space"):
        subprocess.run(["xdotool", "key", combo], check=True)
        time.sleep(0.4)
    ln.stop()
    assert got == ["kill", "tile", "talk", "down", "up"]
