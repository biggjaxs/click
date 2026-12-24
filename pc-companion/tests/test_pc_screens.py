"""Windows and Linux screens: finding Start, the bin, the clock and buttons, and the right settings page on each desktop."""
from types import SimpleNamespace as NS

import pytest

from companion import atspi, linsys, pcmap, winsys
from companion.platforms.base import Element, Rect

SCREEN = Rect(0, 0, 1920, 1080)


def el(name, x=0, role="Button", y=1040):
    return Element(name=name, role=role, rect=Rect(x, y, 40, 40))


def geo(look, bar=Rect(0, 1040, 1920, 40), **k):
    return pcmap.PcGeometry(look, SCREEN, bar, **k)


W11 = [el("Start", 700), el("Search", 750), el("Task View", 800), el("Show Hidden Icons", 1600), el("Network Internet access Volume 40% Battery 80%", 1650), el("Clock 5:30 PM 12/24/2026", 1750),
       el("Show desktop", 1910)]


@pytest.mark.parametrize("ask,x", [("start menu", 700), ("the search bar", 750), ("wifi", 1650), ("volume", 1650), ("battery", 1650), ("bluetooth", 1650), ("clock", 1750), ("my notifications", 1750),
                                   ("hidden icons", 1600), ("show desktop", 1910)])
def test_windows_11_buttons(ask, x):
    hit = pcmap.locate(ask, geo("win11"), W11, [], lambda: [])
    assert hit and hit.rect.x == x and hit.extra["note"]


def test_recycle_bin_is_the_real_icon_or_nothing():
    bin_ = el("Recycle Bin", 10, "ListItem", 10)
    assert pcmap.locate("recycle bin", geo("win11"), W11, [el("Report.docx", 300, "ListItem", 10), bin_], lambda: []).rect.x == 10
    assert pcmap.locate("trash", geo("win11"), W11, [], lambda: []) is None  # covered by a window: said, never pointed at a wrong spot


def test_start_without_its_button():
    assert pcmap.locate("start", geo("win11"), [], [], lambda: []) is None  # it could be in the middle or on the left
    assert pcmap.locate("start", geo("win10"), [], [], lambda: []).rect.x == 0 and pcmap.locate("start", geo("kde"), [], [], lambda: []).rect.x == 0


def test_linux_layouts():
    g = geo("ubuntu", Rect(0, 28, 70, 1052))
    at = lambda q: pcmap.locate(q, g, [], [], lambda: []).rect  # noqa: E731
    assert at("wifi").x > 1700 and at("wifi").y == 0
    assert 800 < at("clock").x < 1000 and at("trash").y > 900 and at("trash").x == 0
    k = geo("kde")
    assert pcmap.locate("clock", k, [], [], lambda: []).rect.x > 1700 and pcmap.locate("sound", k, [], [], lambda: []).rect.y == 1040


def test_window_buttons():
    g = geo("win11", window=Rect(100, 100, 800, 600), window_app="notepad")
    assert pcmap.locate("close button", g, [], [], lambda: []).rect.x == 854
    assert pcmap.locate("close button", g, [], [], lambda: [el("Close", 5)]).rect.x == 5
    assert pcmap.locate("close button", geo("win11"), [], [], lambda: []) is None


def test_taskbar_names():
    assert pcmap.app_label("Google Chrome - 2 running windows pinned") == "Google Chrome" and pcmap.app_label("Word pinned") == "Word"
    assert not any(pcmap.is_system_button(n) for n in ("Google Chrome", "File Explorer pinned", "Microsoft Word", "Spotify", "Settings"))
    assert all(pcmap.is_system_button(e.name) for e in W11 if e.name != "Task View")


class FakeBus:
    """A small app: a window with a button, a password box, and a closed menu."""

    TREE = {"/root": ("", "", 0, ["/app"]), "/app": ("Notes", "application", 1 << 25, ["/win"]), "/win": ("Plan", "frame", 1 << 25, ["/save", "/pw", "/menu", "/gone"]),
            "/save": ("Save", "push button", 1 << 25 | 1 << 24, []), "/pw": ("", "password text", 1 << 25 | 1 << 24 | 1 << 12, []), "/menu": ("File", "menu", 0, ["/quit"]),
            "/quit": ("Quit", "menu item", 1 << 25, [])}

    def call(self, dest, path, iface, member, sig=None, args=(), timeout=0):
        if member == "GetConnectionUnixProcessID":
            return (42,)
        if path == "/org/a11y/atspi/accessible/root":
            path = "/root"
        if path not in self.TREE:
            raise OSError("closed")
        name, role, st, kids = self.TREE[path]
        return {"GetChildren": ([(":1", k) for k in kids],), "Get": (("s", name),), "GetRoleName": (role,), "GetState": ([st, 0],), "GetExtents": ((10, 20, 80, 30),)}[member]


def test_linux_buttons(monkeypatch):
    monkeypatch.setattr(atspi, "bus", FakeBus)
    got = atspi.window_elements(NS(pid=42, title="Plan"))
    assert [(e.name, e.role, e.is_password) for e in got] == [("Save", "Button", False), ("", "TextField", True)] and got[1].extra == {"focused": True}
    assert atspi.window_elements(NS(pid=7, title="Plan")) == []
    monkeypatch.setattr(atspi, "bus", lambda: None)
    assert atspi.window_elements(NS(pid=42, title="Plan")) == []


@pytest.mark.parametrize("look,has,want", [
    ("kde", ["systemsettings", "gnome-control-center"], (["systemsettings", "kcm_kscreen"], True)), ("cinnamon", ["cinnamon-settings"], (["cinnamon-settings", "display"], True)),
    ("xfce", ["xfce4-display-settings"], (["xfce4-display-settings"], True)), ("xfce", ["xfce4-settings-manager"], (["xfce4-settings-manager"], False)),
    ("ubuntu", ["gnome-control-center"], (["gnome-control-center", "display"], True)), ("mate", ["mate-control-center"], (["mate-control-center"], False)), ("linux", [], None)])
def test_linux_settings_pages(look, has, want):
    assert linsys.settings_command("Displays", look, lambda p: p in has) == want


def test_windows_settings_pages():
    assert winsys.SETTINGS["Default Apps"] == "defaultapps" and winsys.SETTINGS["Installed Apps"] == "appsfeatures"
