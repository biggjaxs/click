"""The orb follows the mouse pixel-for-pixel while dragged (no sticking), and is kept on screen when let go."""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QtWidgets = pytest.importorskip("PySide6.QtWidgets")
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QMouseEvent  # noqa: E402


def _ev(kind, glob, btn=Qt.LeftButton):
    return QMouseEvent(kind, QPointF(10, 10), QPointF(glob), btn, btn if kind != QEvent.MouseButtonRelease else Qt.NoButton,
                       Qt.NoModifier)


@pytest.fixture(scope="module")
def app():
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def test_slow_drag_follows_every_pixel(app):
    from companion.bubble import FRAME_MS, LiquidBubble

    b = LiquidBubble()
    b.move(400, 300)
    b.show()
    assert b.timer.interval() == FRAME_MS == 10  # 100 frames a second
    start = QPoint(430, 330)
    b.mousePressEvent(_ev(QEvent.MouseButtonPress, start))
    b.mouseMoveEvent(_ev(QEvent.MouseMove, start + QPoint(3, 0)))
    assert b.pos() == QPoint(400, 300)  # still could be a click
    positions = []
    for i in range(6, 60):  # a slow drag, 1 px at a time
        b.mouseMoveEvent(_ev(QEvent.MouseMove, start + QPoint(i, 1)))
        positions.append(b.pos().x())
    assert positions == list(range(406, 460))  # every single pixel, no catching then jumping
    b.mouseReleaseEvent(_ev(QEvent.MouseButtonRelease, start + QPoint(59, 1)))
    assert b._press is None


def test_let_go_off_screen_comes_back(app):
    from companion.bubble import LiquidBubble

    b = LiquidBubble()
    b.show()
    g = QtWidgets.QApplication.primaryScreen().availableGeometry()
    fixed = b._on_screen(QPoint(g.right() + 200, g.top() - 300))
    assert g.left() - 8 <= fixed.x() <= g.right() and g.top() - 8 <= fixed.y() <= g.bottom()


def test_the_orb_comes_back_when_the_screen_gets_smaller(app):
    from PySide6.QtCore import QPoint
    from PySide6.QtWidgets import QApplication

    from companion.bubble import LiquidBubble

    b = LiquidBubble()
    g = QApplication.primaryScreen().availableGeometry()
    b.move_home(QPoint(g.right() + 300, g.top() + 10))  # where the edge used to be on a wider screen
    b.back_on_screen()
    assert g.contains(b.home_geometry().center())
