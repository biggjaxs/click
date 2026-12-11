"""When macOS has switched off Roxxe's screen access, screen requests say exactly what to turn on (and open that
settings page) instead of reading an empty screen."""
import pytest

from companion import server


class Plat:
    def __init__(self, screen, read):
        self.access = {"screen": screen, "read": read}
        self.opened = []

    def screen_access(self):
        return self.access

    def request_permissions(self):
        pass

    def open_privacy_settings(self, which):
        self.opened.append(which)


def make(screen, read):
    s = server.CompanionServer.__new__(server.CompanionServer)
    s.app = type("A", (), {"platform": Plat(screen, read)})()
    return s


def test_all_allowed_passes():
    s = make(True, True)
    for key in server.SCREEN_READERS:
        s._check_screen_access(key)


def test_document_manages_with_either():
    make(False, True)._check_screen_access(("screen", "document"))
    make(True, False)._check_screen_access(("screen", "document"))


def test_both_off_says_what_to_turn_on_and_opens_settings():
    s = make(False, False)
    with pytest.raises(PermissionError) as e:
        s._check_screen_access(("screen", "document"))
    assert "Screen Recording and Accessibility" in str(e.value) and "Privacy & Security" in str(e.value)
    assert s.app.platform.opened == ["screen"]
    with pytest.raises(PermissionError):
        s._check_screen_access(("screen", "context"))
    assert s.app.platform.opened == ["screen"]  # (not opened again and again)


def test_screenshot_needs_screen_recording():
    with pytest.raises(PermissionError) as e:
        make(False, True)._check_screen_access(("screen", "context"))
    assert "Screen Recording" in str(e.value)
