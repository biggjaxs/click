"""The opening screen with Touch ID, and roxxe:// links."""
import time

import pytest

from companion import app as appmod
from companion import touchid


@pytest.fixture
def qt():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


def spin(qt, until, s=6):
    end = time.time() + s
    while time.time() < end and not until():
        qt.processEvents()
        time.sleep(0.01)
    return until()


def screen(qt, monkeypatch, ready, finger):
    from companion.intro import Intro

    class Ask:
        def __init__(self, _why):
            self.gone = False

        def wait(self, timeout=60):
            while finger is None and not self.gone:
                time.sleep(0.01)
            return bool(finger)

        def cancel(self):
            self.gone = True
    monkeypatch.setattr(touchid, "Ask", Ask)
    unlocked = []
    w = Intro("#7c3aed", locked=lambda: True, unlock=lambda p: "" if p == "right" else "no",
              touch=(lambda: ready, lambda: unlocked.append(1) or True))
    w.play()
    return w, unlocked


def test_the_finger_opens_it(qt, monkeypatch):
    w, unlocked = screen(qt, monkeypatch, True, True)
    done = []
    w.finished.connect(lambda: done.append(1))
    assert spin(qt, lambda: done, 12) and unlocked


def test_a_wrong_finger_leaves_the_password(qt, monkeypatch):
    w, unlocked = screen(qt, monkeypatch, True, False)
    assert spin(qt, lambda: w.form.isVisible() and not w.finger.isHidden() and w._finger is None)
    assert not unlocked and w._state == "locked" and w.field.isEnabled()
    w._done()


def test_not_turned_on_shows_only_the_password(qt, monkeypatch):
    w, unlocked = screen(qt, monkeypatch, False, True)
    assert spin(qt, lambda: w.form.isVisible() and w.m >= 1 and w._finger is None)
    assert w.finger.isHidden() and not unlocked and w._state == "locked"
    w._done()


def test_the_password_takes_the_touch_question_away(qt, monkeypatch):
    w, unlocked = screen(qt, monkeypatch, True, None)
    assert spin(qt, lambda: w._finger is not None and not w.finger.isHidden())
    ask = w._finger
    done = []
    w.finished.connect(lambda: done.append(1))
    w.field.setText("right")
    w._try()
    assert spin(qt, lambda: done, 12) and ask.gone and not unlocked


def test_links():
    assert appmod._link_in(["Roxxe.exe", "roxxe://seat/RXM-AAAA-BBBB-CCCC"]).endswith("CCCC")
    assert appmod._link_in(["Roxxe.exe", "--selftest"]) == ""
    assert not appmod._offer_seat("show", "link")


def test_a_link_reaches_the_app_and_web_pages_still_open():
    """In its own process, like the real app: a link event, then a web page (an app-wide event filter crashed here)."""
    import subprocess
    import sys

    pytest.importorskip("PySide6.QtWebEngineWidgets")
    code = """
import sys
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtCore import QTimer, QUrl
from PySide6.QtGui import QFileOpenEvent
from companion import app as a
q = a._qt_app(); got = []
q.on_link = lambda: got.append(a._early_link)
q.sendEvent(q, QFileOpenEvent(QUrl("roxxe://seat/RXM-AAAA-BBBB-CCCC")))
print("LINK", got, flush=True)
v = QWebEngineView(); v.loadFinished.connect(lambda ok: (print("PAGE", ok, flush=True), QTimer.singleShot(200, q.quit)))
v.resize(400, 300); v.show(); v.setHtml("<h1>hi</h1>"); QTimer.singleShot(20000, lambda: q.exit(9))
r = q.exec(); sys.stdout.flush()
import os; os._exit(r)
"""
    import os

    env = {**os.environ, "PYTHONPATH": os.pathsep.join(p for p in sys.path if p)}
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60, env=env)
    assert "RXM-AAAA-BBBB-CCCC" in r.stdout.upper() and "PAGE True" in r.stdout and r.returncode == 0, r.stdout + r.stderr[-800:]
