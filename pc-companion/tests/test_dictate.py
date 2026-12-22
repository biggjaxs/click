"""The dictation pill: its sizes per state, cancel, and that a too-short recording types nothing."""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")
from PySide6.QtWidgets import QApplication  # noqa: E402

from companion import dictate  # noqa: E402


class _Voice:
    def available(self):
        return True, ""

    def model_ready(self):
        return True


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def test_pill_sizes_and_cancel(qapp):
    p = dictate.DictationPill(_Voice(), lambda: None, {})
    assert p._goal() == (46.0, 8.0)                      # a slim bar when idle
    p.hover = True
    assert p._goal() == (118.0, 32.0)                    # "Dictate" on hover
    p.state = "listening"
    assert p._goal() == (196.0, 40.0)
    p.cancel()                                           # cancel types nothing
    assert p.state == "done" and p.message == "Cancelled"


def test_short_recording_is_ignored():
    import numpy as np

    r = dictate.Recorder()
    r.chunks = [np.zeros((800, 1), dtype="int16")]       # 0.05 seconds
    assert r.stop() is None
