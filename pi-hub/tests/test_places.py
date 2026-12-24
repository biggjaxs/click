"""Each computer's own places: said in many ways, right on Windows, Linux and a Mac, and never answering about something else."""
import re

import pytest

from app import whereis
from click_protocol import computer, places, winfix

LOOKS = {"win11": (True, False), "win10": (True, False), "ubuntu": (False, True), "gnome": (False, True), "kde": (False, True), "cinnamon": (False, True),
         "xfce": (False, True), "mate": (False, True), "linux": (False, True), "mac": (False, False)}


@pytest.fixture
def on(monkeypatch):
    def set_(look, browser="chrome"):
        w, l = LOOKS[look]
        monkeypatch.setattr(winfix, "WINDOWS", w)
        monkeypatch.setattr(winfix, "LINUX", l)
        monkeypatch.setattr(computer, "look", lambda: look)
        monkeypatch.setattr(computer, "default_browser", lambda: browser)
    return set_


PCS = [k for k in LOOKS if k != "mac"]
MAC_ONLY = re.compile(r"\b(?:Dock|Finder|Safari|Command|Apple menu|Control Center|System Settings > General|menu bar|Launchpad)\b|⌘")
ASKS = {
    "trash": ["where's the recycle bin", "wheres my trash", "where is the trash can?", "i can't find my recycle bin", "show me the trash", "can you show me where the recycle bin is", "hey roxxe where are my deleted files"],
    "start": ["where is the start menu", "where's the start button on this computer", "how do i find all my apps", "point to the start button", "I can't find the start menu"],
    "wi-fi": ["where's the wifi", "where is wi-fi on my laptop", "can you show me where the wifi is", "i cant find the wifi"],
    "clock": ["where is the clock", "point to the clock", "where's the date and time"],
    "files": ["where are my files", "how do i find my downloads", "where is my documents folder", "where's file explorer"],
    "taskbar": ["where's my taskbar", "i can't find my taskbar", "what happened to my taskbar"],
    "shut down": ["how do i shut down", "how do i turn off my computer", "how do I restart my laptop?", "where is the power button"],
    "settings": ["where are the settings", "how do i open settings", "where do i find system settings"],
    "task manager": ["how do i open task manager", "how do i close a frozen app"]}


@pytest.mark.parametrize("look", PCS)
def test_places_said_many_ways(on, look):
    on(look)
    for key, asks in ASKS.items():
        for q in asks:
            a = whereis.answer(q)
            assert a and a["point"] == key, (look, q, a)
            assert not MAC_ONLY.search(a["say"].replace("dock", "")), (look, a["say"])


@pytest.mark.parametrize("look,way", [("win11", "Settings > System > Display"), ("win10", "Settings > System > Display"), ("ubuntu", "Settings > Displays"),
                                      ("kde", "System Settings > Display & Monitor"), ("cinnamon", "System Settings > Display"), ("mac", "System Settings > Displays")])
def test_settings_pages(on, look, way):
    on(look)
    for q in ("how do I change the screen resolution", "where are the display settings", "where do i change my screen size"):
        assert way in whereis.answer(q)["say"], q


def test_updates_and_uninstalling(on):
    on("win11")
    assert "Windows Update" in whereis.answer("how do i check for updates")["say"] and "Installed apps" in whereis.answer("how do i uninstall a program")["say"]
    on("kde")
    assert "Discover" in whereis.answer("how do i update my computer")["say"]


def test_the_browser_in_front_decides(on):
    on("win11", "edge")
    q = "how do i open a private window"
    assert "InPrivate" in whereis.answer(q)["say"] and "Ctrl + Shift + P" in whereis.answer(q, "firefox")["say"] and "Incognito" in whereis.answer(q, "chrome")["say"]
    assert "In Firefox" in whereis.answer("where are my downloads in firefox", "msedge")["say"]
    assert "only runs on Apple" in whereis.answer("where are my bookmarks in safari")["say"]
    on("mac", "safari")
    assert "menu bar" in whereis.answer(q)["say"] and "\u2318" in whereis.answer(q, "Google Chrome")["say"] and "Ctrl" not in whereis.answer(q, "Google Chrome")["say"]


@pytest.mark.parametrize("look", ["win11", "kde", "mac"])
@pytest.mark.parametrize("q", [
    "where is the eiffel tower", "find me a good restaurant", "where is my budget file", "how do i change a tire", "how do i open a bank account", "how do i find the area of a circle",
    "show me how to send an email", "how do I delete a file", "find a time to meet with sam", "how do i change my password for netflix", "how do i change my password", "how do i check my tire pressure",
    "where is the power in this circuit", "how do i change my name", "where is the sound coming from", "how do i find x", "where is the wifi on my iphone", "how do i delete my account", "how do i clear a drain",
    "how do I open a restaurant", "where are the settings on my android phone", "how do i restart my career", "delete my history homework", "how do i set the table", "how do i change the world"])
def test_other_questions_are_left_alone(on, look, q):
    on(look)
    assert whereis.answer(q) is None


def test_every_desktop_knows_every_place():
    for look in PCS:
        assert all(places.for_look(t, look) for _, _, t in places.SPOTS.values()), look
        for key, (_, _, t) in places.SPOTS.items():
            say = places.for_look(t, look)[1]
            assert not re.search(r"\bWindows key|Recycle Bin|File Explorer|Start menu", say) if not look.startswith("win") else not re.search(r"Super|Dolphin|panel\b", say), (look, key)


@pytest.mark.parametrize("name,look", [("ubuntu:GNOME", "ubuntu"), ("GNOME", "gnome"), ("KDE", "kde"), ("X-Cinnamon", "cinnamon"), ("XFCE", "xfce"), ("MATE", "mate"), ("sway", "linux"), ("", "linux")])
def test_desktops(name, look):
    assert computer.linux_look(name) == look


def test_keys():
    k = computer.keys_here
    for s in ("windows", "linux"):
        assert [k(x, "chrome", s=s) for x in ("cmd+t", "cmd+[", "cmd+y", "cmd+alt+l", "cmd+shift+n", "cmd+0", "cmd+tab")] == ["ctrl+t", "alt+left", "ctrl+h", "ctrl+j", "ctrl+shift+n", "ctrl+0", "alt+tab"]
        assert k("cmd+shift+n", "firefox", s=s) == "ctrl+shift+p" and k("cmd+w", "x", "Close this window", s) == "alt+f4" and k("cmd+w", "x", "Close this tab", s) == "ctrl+w"
        assert k("return", s=s) == "enter" and k("ctrl+s", s=s) == "ctrl+s"
    assert k("cmd+c", "konsole", s="linux") == "ctrl+shift+c"  # Ctrl+C there would stop what's running
    for same in ("cmd+t", "cmd+[", "cmd+alt+l", "cmd+shift+n", "return", "ctrl+cmd+f"):
        assert k(same, "Safari", s="mac") == same and k(same, "Notes", s="mac") == same
    assert k("cmd+shift+n", "Google Chrome", s="mac") == "cmd+shift+n" and k("cmd+alt+l", "Google Chrome", s="mac") == "cmd+shift+j"
