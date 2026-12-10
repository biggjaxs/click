"""Hold the orb still for 3 seconds: it listens until you let go. A quick click still opens Roxxe; a drag still moves it."""
import time

from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication


def _ev(kind, pos, buttons):
    return QMouseEvent(kind, QPointF(pos), QPointF(pos), Qt.LeftButton, buttons, Qt.NoModifier)


def _wait(app, s):
    end = time.time() + s
    while time.time() < end:
        app.processEvents()
        time.sleep(0.01)


def _orb():
    app = QApplication.instance() or QApplication([])
    from companion.bubble import LiquidBubble as Bubble

    b = Bubble("#6d5dfc")
    b.show()
    got = []
    b.clicked.connect(lambda: got.append("click"))
    b.holdTalk.connect(lambda: got.append("listen"))
    b.holdRelease.connect(lambda: got.append("answer"))
    return app, b, got


def test_quick_click_opens():
    app, b, got = _orb()
    c = b.rect().center()
    b.mousePressEvent(_ev(QEvent.MouseButtonPress, c, Qt.LeftButton))
    _wait(app, 0.2)
    b.mouseReleaseEvent(_ev(QEvent.MouseButtonRelease, c, Qt.NoButton))
    assert got == ["click"] and b.hold_progress() == 0


def test_hold_three_seconds_listens_then_answers():
    app, b, got = _orb()
    c = b.rect().center()
    b.mousePressEvent(_ev(QEvent.MouseButtonPress, c, Qt.LeftButton))
    _wait(app, 1.5)
    assert got == [] and 0 < b.hold_progress() < 1  # the ring is filling
    _wait(app, 1.8)
    assert got == ["listen"] and b.hold_progress() == 1
    b.mouseReleaseEvent(_ev(QEvent.MouseButtonRelease, c, Qt.NoButton))
    assert got == ["listen", "answer"]  # and no click


def test_drag_never_listens():
    app, b, got = _orb()
    c = b.rect().center()
    b.mousePressEvent(_ev(QEvent.MouseButtonPress, c, Qt.LeftButton))
    b.mouseMoveEvent(_ev(QEvent.MouseMove, c + type(c)(30, 0), Qt.LeftButton))
    _wait(app, 3.3)
    b.mouseReleaseEvent(_ev(QEvent.MouseButtonRelease, c, Qt.NoButton))
    assert "listen" not in got and "click" not in got
