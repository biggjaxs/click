"""The helpers (bots) stay hidden, slide out when the mouse is on Roxxe's orb, and tuck away when it leaves."""
import os
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QPoint, QRect, Signal
from PySide6.QtWidgets import QApplication, QWidget

from companion import botswarm


class Orb(QWidget):
    moved = Signal()
    tucked = False


@pytest.fixture()
def swarm(monkeypatch):
    app = QApplication.instance() or QApplication([])
    orb = Orb()
    orb.setGeometry(QRect(1500, 400, 80, 80))
    orb.show()
    mouse = {"at": QPoint(200, 200)}

    class FakeCursor:
        @staticmethod
        def pos():
            return mouse["at"]

    monkeypatch.setattr(botswarm, "QCursor", FakeCursor)
    sw = botswarm.BotSwarm(orb)
    sw.set_bots([{"id": "a", "name": "Study buddy", "color": "#8b5cf6"},
                 {"id": "b", "name": "Price watcher", "color": "#06b6d4"}])
    yield sw, orb, mouse, app
    sw.close()
    orb.close()


def run_for(app, seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.processEvents()
        time.sleep(0.01)


def test_hidden_until_hover_then_out_then_away(swarm):
    sw, orb, mouse, app = swarm
    run_for(app, 0.4)
    assert not sw.isVisible(), "helpers should be hidden until you hover the orb"
    mouse["at"] = orb.geometry().center()
    run_for(app, 0.8)
    assert sw.isVisible() and sw._out > 0.95, "hovering the orb should slide the helpers out"
    # they sit beside the orb, toward the middle of the screen, never on top of it
    assert not sw.geometry().intersects(orb.geometry().adjusted(10, 10, -10, -10))
    mouse["at"] = QPoint(200, 200)
    run_for(app, botswarm.STAY + 0.8)
    assert not sw.isVisible(), "moving away should tuck the helpers back in"


def test_reaching_for_a_helper_keeps_them_out(swarm):
    sw, orb, mouse, app = swarm
    mouse["at"] = orb.geometry().center()
    run_for(app, 0.8)
    mouse["at"] = sw.geometry().center()  # moving from the orb onto the row
    run_for(app, botswarm.STAY + 0.5)
    assert sw.isVisible() and sw._out > 0.95


def test_no_helpers_means_nothing_shows(swarm):
    sw, orb, mouse, app = swarm
    sw.set_bots([])
    mouse["at"] = orb.geometry().center()
    run_for(app, 0.6)
    assert not sw.isVisible()


def test_they_never_get_stuck_out(swarm):
    """Even if their animation stops part-way (anything at all could interrupt it), they still tuck away."""
    sw, orb, mouse, app = swarm
    mouse["at"] = orb.geometry().center()
    run_for(app, 0.8)
    sw.timer.stop()  # pretend something interrupted it while they were out
    mouse["at"] = QPoint(200, 200)
    run_for(app, botswarm.STAY + 0.9)
    assert not sw.isVisible() and sw._out == 0.0
