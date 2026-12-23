"""The Windows version's own logic. What needs a real Windows computer runs only there (GitHub's Windows build does)."""
import asyncio
import sys
import time
from types import SimpleNamespace as NS

import pytest

from click_protocol import winfix
from companion import dictate as dk
from companion import winkeys, winskills, winsys

win = pytest.mark.skipif(sys.platform != "win32", reason="needs Windows")


# ---- never running programs by accident
@pytest.mark.parametrize("name", ["invoice.pdf.exe", "a.LNK", "b.url", "c.js", "d.vbs", "e.ps1", "f.msi", "g.scr", "h.hta", "i.iso", "j.bat",
                                  "k.cmd", "l.reg", "m.exe.", "n.exe ", r"C:\x\o.com", "p.exe::$DATA", "q.appref-ms", "r.jar", "s.search-ms"])
def test_programs_are_never_opened(name):
    assert winsys.runs_code(name)


@pytest.mark.parametrize("name", ["resume.docx", "notes.txt", "plan.pdf", "photo.jpg", "site.html", "sheet.xlsx", r"C:\Users\me\exe notes.txt"])
def test_documents_open(name):
    assert not winsys.runs_code(name)


@pytest.fixture
def opened(monkeypatch):
    got = []
    monkeypatch.setattr(winsys.os, "startfile", lambda p: got.append(p), raising=False)
    return got


def test_links_and_files_go_straight_to_windows(opened, tmp_path):
    winsys.open_url("https://example.com/?a=1&b=2|calc")  # never seen by a command line
    assert opened == ["https://example.com/?a=1&b=2|calc"]
    for bad in ("file:///C:/Windows/System32/calc.exe", "ms-settings:", "javascript:alert(1)", "https://x.com/ & calc", "", r"\\evil\share"):
        with pytest.raises(ValueError):
            winsys.open_url(bad)
    f = tmp_path / "bill.pdf"
    f.write_text("x")
    winsys.open_path(str(f))
    assert opened[-1] == str(f)
    for bad in (r"\\evil\share\bill.pdf", "//evil/share/bill.pdf"):  # another computer's file would hand over your sign-in
        with pytest.raises(ValueError):
            winsys.open_path(bad)
    prog = tmp_path / "bill.pdf.exe"
    prog.write_text("x")
    with pytest.raises(ValueError):
        winsys.open_path(str(prog))
    assert len(opened) == 2


def test_apps_are_matched_by_name(opened, monkeypatch):
    monkeypatch.setattr(winsys, "installed_apps", lambda: {"google chrome": "c.lnk", "word": "w.lnk", "notepad": "n.lnk", "spotify": "s.lnk"})
    assert winsys.open_app("chrome") == "Google Chrome" and opened[-1] == "c.lnk"
    assert winsys.open_app("Notes") == "Notepad" and winsys.open_app("spotify") == "Spotify"
    n = len(opened)
    assert winsys.open_app("calc & del *") is None and len(opened) == n


def test_only_that_apps_windows_close():
    ws = [NS(app="chrome", title="Mail - Google Chrome", handle=1), NS(app="WINWORD", title="Plan - Word", handle=2),
          NS(app="explorer", title="Downloads", handle=3), NS(app="notepad", title="chrome - Notepad", handle=4)]
    assert [w.handle for w in winsys.windows_of("chrome", ws)] == [1]
    assert [w.handle for w in winsys.windows_of("Word", ws)] == [2]
    assert winsys.windows_of("explorer", ws) == [] and winsys.windows_of("roxxe", [NS(app="Roxxe", title="Roxxe", handle=9)]) == []


# ---- shortcuts
def keys(shortcut="ctrl_opt_space", listening=False, hands=False, custom=None):
    got = []
    k = winkeys.Keys({"dictation_shortcut": shortcut, "dictation_custom": custom or {}}, got.append, lambda: listening, lambda: hands)
    return k, got


CTRL, ALT, SHIFT, SPACE, ESC, RALT = 0xA2, 0xA4, 0xA0, 0x20, 0x1B, 0xA5


def press(k, *vks):
    for v in vks:
        k.feed(v, True)
    for v in reversed(vks):
        k.feed(v, False)


def test_hold_to_talk():
    k, got = keys()
    for v in (CTRL, ALT, SPACE):
        k.feed(v, True)
    k.feed(SPACE, True)  # held keys repeat: still one start
    assert got == ["down"]
    k.feed(SPACE, False)
    assert got == ["down", "up"]


def test_right_alt_alone_and_typing_with_it():
    k, got = keys("right_option", listening=True)
    k.feed(RALT, True)
    k.feed(RALT, False)
    assert got == ["down", "up"]
    got.clear()
    k.feed(RALT, True)
    k.feed(ord("E"), True)  # Right Alt + E types a letter in many languages: that's typing, not talking
    assert got == ["down", "quiet"]


def test_stop_show_talk_and_cancel():
    k, got = keys()
    press(k, CTRL, ALT, ESC)
    press(k, CTRL, SHIFT, SPACE)
    press(k, CTRL, SPACE)
    press(k, ESC)
    assert got == ["kill", "tile", "talk"]
    k, got = keys(listening=True)
    press(k, ESC)
    assert got == ["cancel"]
    k, got = keys("off")
    for c in "HELLO":
        press(k, ord(c))
    assert got == []


# ---- words and dates
def test_words():
    t = winfix.to_windows("It stays on this Mac, in your Mac's Keychain. Show in Finder. Open System Settings > Privacy & Security.")
    assert "Mac" not in t and "PC" in t and "File Explorer" in t and "Settings > Privacy & security" in t and "System" not in t
    assert winfix.to_windows("a Mac mini and Macy's") == "a Mac mini and Macy's"
    js = 'const KEYS = { ctrl_opt_space: "\\u2303 \\u2325 Space", right_option: "Right \\u2325 Option" }; const MAC = {};'
    out = winfix.page_to_windows(js, "settings.js")
    assert "Ctrl + Alt + Space" in out and "Right Alt" in out and "const MAC = {}" in out


def test_someones_own_words_are_kept(monkeypatch):
    monkeypatch.setattr(winfix, "WINDOWS", True)
    monkeypatch.setattr(winfix, "LINUX", False)
    assert winfix.say("Saved on this Mac: \u201cfix your Mac\u201d") == "Saved on this PC: \u201cfix your Mac\u201d"


def test_dates():
    assert winfix.win_format("%B %-d at %-I:%M %p") == "%B %#d at %#I:%M %p" and winfix.win_format("100%%-d") == "100%%-d"


def test_email_draft_link():
    u = winskills.mailto("a@b.com", "Hi & bye", "one\ntwo?&cc=x@y.com")
    assert u == "mailto:a@b.com?subject=Hi%20%26%20bye&body=one%0D%0Atwo%3F%26cc%3Dx%40y.com"  # words can't add another person


# ---- on a real Windows computer
@win
def test_windows_dates_and_zone():
    import datetime as dt

    assert f"{dt.date(2026, 12, 3):%B %-d}" == "December 3" and winfix.zone()


@win
def test_windows_clipboard():
    winsys.set_clipboard("h\u00e9llo\nline two \U0001f600")
    assert winsys.clipboard_text() == "h\u00e9llo\nline two \U0001f600" and not winsys.clipboard_is_secret()
    winsys.set_clipboard("a password", private=True)
    assert winsys.clipboard_is_secret()
    winsys.set_clipboard("")


@win
def test_windows_apps_and_screenshot(tmp_path):
    assert len(winsys.installed_apps()) > 3 and winsys.other_copies() == []


@win
def test_windows_note_opens(monkeypatch, tmp_path):
    got = []
    monkeypatch.setattr(winsys.os, "startfile", got.append)
    monkeypatch.setattr(winskills.Path, "home", classmethod(lambda c: tmp_path))
    app = NS(bridge=NS(narrate=NS(emit=lambda t: None)), settings={}, platform=None)
    said = asyncio.run(winskills.WinSkills(app).new_note({"title": "Milk", "text": "2 litres"}))
    assert "Milk" in said and got and got[0].endswith("Milk.txt")


@win
def test_windows_shortcuts_listen():
    s = NS(emit=lambda: None)
    app = NS(settings={}, kill=lambda: None, talk=lambda: None,
             bridge=NS(toggleTile=s, dictationDown=s, dictationUp=s, dictationQuiet=s, dictationCancel=s))
    ln = winkeys.start(app)
    time.sleep(0.5)
    assert ln.running
    ln.stop()
