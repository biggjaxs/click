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
    d = dictate
    spec = d.key_spec({"dictation_shortcut": "ctrl_opt_space"})
    assert d.key_event(spec, d.KEY_DOWN, 49, d.CTRL | d.OPT) == "down"
    assert d.key_event(spec, d.KEY_DOWN, 49, d.CTRL | d.OPT, repeat=True) is None     # holding the key
    assert d.key_event(spec, d.KEY_DOWN, 49, d.CTRL) is None
    assert d.key_event(spec, d.KEY_DOWN, 49, d.CTRL | d.OPT | d.CMD) is None
    assert d.key_event(spec, d.KEY_UP, 49, 0) == "up"
    ro = d.key_spec({"dictation_shortcut": "right_option"})                            # one key on its own
    assert d.key_event(ro, d.FLAGS, 61, d.OPT) == "down" and d.key_event(ro, d.FLAGS, 61, 0) == "up"
    assert d.key_event(ro, d.FLAGS, 58, d.OPT) is None                                 # the left Option key
    mine = d.key_spec({"dictation_shortcut": "custom", "dictation_custom": {"mods": ["cmd", "shift"], "code": 2}})
    assert d.key_event(mine, d.KEY_DOWN, 2, d.CMD | d.SHIFT) == "down"
    assert d.key_spec({"dictation_shortcut": "off"}) is None


def test_hold_to_talk_and_double_press_for_hands_free(qapp, monkeypatch):
    p = dictate.DictationPill(_Voice(), lambda: None, {})
    p.rec.start = lambda: None
    stopped = []
    p.stop = lambda: (stopped.append(1), setattr(p, "state", "working"))
    clock = [100.0]
    monkeypatch.setattr(dictate.time, "monotonic", lambda: clock[0])
    # hold: down, talk, up -> typed
    p.key_down()
    assert p.state == "listening"
    clock[0] += 2
    p.key_up()
    assert stopped == [1]
    # double-press: hands-free until the next press
    p.state = "idle"
    p.key_down(); clock[0] += 0.1; p.key_up()
    assert p.state == "listening" and p._await_second
    p.key_down(); clock[0] += 0.1; p.key_up()
    assert p.hands_free and p.state == "listening" and stopped == [1]   # still listening, hands-free
    clock[0] += 30
    p.key_down()
    assert stopped == [1, 1]                                            # one press finishes it
    p.key_up()
    # one quick press on its own types nothing
    p.state, p.hands_free = "idle", False
    p.key_down(); clock[0] += 0.1; p.key_up()
    p._single_tap()
    assert p.state == "done" and "twice" in p.message and stopped == [1, 1]


def test_finds_pauses_to_transcribe_while_you_talk():
    r = dictate.Recorder()
    r.levels = [0.6] * 100 + [0.05] * 10                    # 5 s of talking: too soon to cut (short pieces are misheard)
    assert r.pause_at(0) is None
    r.levels = [0.6] * 170 + [0.05] * 10                    # 8.5 s of talking, then a half-second pause
    cut = r.pause_at(0)
    assert cut is not None and 170 <= cut <= 180
    r.levels = [0.6] * 170 + [0.05] * 4 + [0.6] * 6         # only a tiny gap between words
    assert r.pause_at(0) is None
    assert dictate._blank("Thank you.") and dictate._blank("[BLANK_AUDIO]") and not dictate._blank("Send it")


def test_copied_message_when_there_is_no_text_box(qapp):
    p = dictate.DictationPill(_Voice(), lambda: None, {})
    p._finish("copied", "Copied \u2014 press \u2318V to paste")
    assert p.state == "copied" and p._goal()[0] > 150
    p._back_to_idle()
    assert p.state == "idle"
