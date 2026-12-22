"""Roxxe rests when nobody uses it (frees memory, background extras stop) and wakes when you come back."""
import time

from companion import callmode, rest


class FakeInf:
    def __init__(self):
        self.unloaded, self.warmed = [], 0

    def smart_model(self):
        return "qwen3.5:9b"

    def unload(self, models=None):
        self.unloaded.append(models)

    async def warm_up(self):
        self.warmed += 1


def _fresh(inf):
    rest.attach(inf)
    rest._resting, rest._smart_out, rest._smart_at = False, False, 0.0
    rest.last_used = time.time()


def _wait(pred):
    for _ in range(100):
        if pred():
            return True
        time.sleep(0.02)
    return False


def test_smart_model_leaves_after_10_minutes_and_everything_after_30():
    inf = FakeInf()
    _fresh(inf)
    now = time.time()
    rest.note_used("smart")
    assert rest.check(0, now + 5 * 60) is None  # in use: nothing leaves
    assert rest.check(0, now + 11 * 60) == "smart"
    assert _wait(lambda: inf.unloaded == [["qwen3.5:9b"]])
    assert rest.check(0, now + 12 * 60) is None  # only once
    assert rest.check(0, now + 31 * 60) == "all" and rest.resting()
    assert _wait(lambda: inf.unloaded[-1] is None)
    assert rest.check(0, now + 40 * 60) is None


def test_away_from_the_mac_rests_sooner_and_coming_back_wakes_it():
    inf = FakeInf()
    _fresh(inf)
    now = time.time()
    assert rest.check(6 * 60, now + 9 * 60) in (None, "smart")  # away, but used 9 minutes ago: not yet
    assert rest.check(6 * 60, now + 11 * 60) == "all"
    rest.wake("test")
    assert _wait(lambda: inf.warmed == 1) and not rest.resting()
    rest.note_used("chat")
    assert not rest.resting()


def test_away_makes_background_extras_calm():
    callmode.set_away(True)
    try:
        assert callmode.calm()
    finally:
        callmode.set_away(False)
    assert callmode.calm() == (callmode._on or callmode._hot)


def test_dictation_apps_are_not_calls():
    for app in ["com.electron.wispr-flow.helper", "com.superduper.superwhisper", "com.goodsnooze.MacWhisper"]:
        assert callmode.on_call([(1, app)]) is None, app
    assert callmode.on_call([(1, "us.zoom.xos")]) == "us.zoom.xos"


def test_waking_rereads_the_instructions_and_a_very_hot_mac_is_slow(monkeypatch):
    inf, calls = FakeInf(), []
    _fresh(inf)
    monkeypatch.setattr(rest, "after_wake", lambda: calls.append(1))
    monkeypatch.setattr(rest.wake, "_at", 0, raising=False)
    rest._resting = True
    rest.wake("you opened Roxxe")
    assert _wait(lambda: calls == [1]) and inf.warmed == 1
    monkeypatch.setattr(callmode, "speed_limit", lambda: 25)
    assert callmode.too_hot() and callmode.slow()
    monkeypatch.setattr(callmode, "speed_limit", lambda: 64)
    assert callmode.too_hot() and not callmode.slow()
    callmode.set_speed(100)
