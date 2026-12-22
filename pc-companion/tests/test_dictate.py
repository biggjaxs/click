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


def test_shortcut_toggles_and_shows_the_bar_only_while_dictating(qapp):
    p = dictate.DictationPill(_Voice(), lambda: None, {})
    p.rec.start = lambda: None                            # no real microphone in tests
    assert not p.isVisible()
    p.toggle()
    assert p.state == "listening" and p.isVisible() and p._temp
    p.cancel()
    p._back_to_idle()
    assert p.state == "idle" and not p.isVisible()        # hidden again: the bar was switched off


def test_which_keys_start_dictation():
    from types import SimpleNamespace

    from companion.app import App as ClickApp

    ctrl, opt, cmd = 1 << 18, 1 << 19, 1 << 20
    fake = SimpleNamespace(dictation=object(), settings={"dictation_shortcut": "ctrl_opt_space"})
    key = lambda code, flags: ClickApp._dictation_key(fake, code, flags, ctrl, opt, cmd)  # noqa: E731
    assert key(49, ctrl | opt) and not key(49, ctrl) and not key(49, ctrl | opt | cmd) and not key(2, ctrl | opt)
    fake.settings["dictation_shortcut"] = "ctrl_opt_d"
    assert key(2, ctrl | opt) and not key(49, ctrl | opt)
    fake.settings["dictation_shortcut"] = "off"
    assert not key(49, ctrl | opt) and not key(2, ctrl | opt)
