"""Dictation, voice, calls and the wake word record from the mic macOS is set to, even one connected after Roxxe
started (AirPods), at a rate that mic accepts."""
import sys
import types

import numpy as np

from companion import mic


class _FakeSD(types.SimpleNamespace):
    def __init__(self, lists, rates):
        super().__init__()
        self.lists, self.rates, self.inits = lists, rates, 0
        self.current = lists[0]
        self.default = types.SimpleNamespace(device=[0, 1])

    def _terminate(self):
        pass

    def _initialize(self):
        self.inits += 1
        self.current = self.lists[min(self.inits, len(self.lists) - 1)]

    def query_devices(self, dev=None, kind=None):
        if dev is None and kind is None:
            return self.current
        return self.current[dev if dev is not None else 0]

    def check_input_settings(self, device=None, samplerate=None, **kw):
        if samplerate not in self.rates.get(self.current[device]["name"], ()):
            raise ValueError("bad rate")


BUILT_IN = {"name": "MacBook Pro Microphone", "max_input_channels": 1, "default_samplerate": 48000.0}
AIRPODS = {"name": "Jaxon\u2019s AirPods", "max_input_channels": 1, "default_samplerate": 24000.0}
SPEAKERS = {"name": "MacBook Pro Speakers", "max_input_channels": 0, "default_samplerate": 48000.0}


def _use(monkeypatch, sd, macos):
    monkeypatch.setitem(sys.modules, "sounddevice", sd)
    monkeypatch.setattr(mic, "macos_input_name", lambda: macos)


def test_airpods_connected_after_roxxe_started(monkeypatch):
    sd = _FakeSD([[BUILT_IN, SPEAKERS], [BUILT_IN, SPEAKERS, AIRPODS]],
                 {"Jaxon\u2019s AirPods": (24000,), "MacBook Pro Microphone": (16000, 48000)})
    _use(monkeypatch, sd, "Jaxon's AirPods")  # macOS may write a plain apostrophe
    dev, rate, name = mic.pick()
    assert sd.inits == 1 and dev == 2 and rate == 24000 and name == "Jaxon\u2019s AirPods"


def test_no_refresh_when_the_list_is_current(monkeypatch):
    sd = _FakeSD([[BUILT_IN, SPEAKERS]], {"MacBook Pro Microphone": (16000, 48000)})
    _use(monkeypatch, sd, "MacBook Pro Microphone")
    assert mic.pick() == (0, 16000, "MacBook Pro Microphone") and sd.inits == 0
    assert mic.pick(force=True)[0] == 0 and sd.inits == 1  # a forced look (after pure silence) refreshes


def test_unknown_macos_mic_falls_back_to_the_default(monkeypatch):
    sd = _FakeSD([[BUILT_IN, SPEAKERS]], {"MacBook Pro Microphone": (48000,)})
    _use(monkeypatch, sd, "")
    assert mic.pick() == (0, 48000, "MacBook Pro Microphone")


def test_any_rate_becomes_16k():
    tone = (np.sin(np.arange(2400) / 10) * 8000).astype(np.int16).reshape(-1, 1)  # 0.05 s at 48 kHz
    out = mic.to_16k(tone, 48000)
    assert out.shape == (800, 1) and out.dtype == np.int16 and np.abs(out).max() > 7000
    assert mic.to_16k(tone[:800], 16000).shape == (800, 1)


def test_each_piece_of_sound_is_its_own_copy():
    """The mic library hands over the same buffer every time: keeping it without a copy turns a recording into one
    tiny slice repeated (loud, but no words)."""
    buf = np.zeros((800, 1), dtype=np.int16)
    kept = []
    for v in (1, 2, 3):
        buf[:] = v
        kept.append(mic.to_16k(buf, 16000))
    assert [int(k[0, 0]) for k in kept] == [1, 2, 3]


def test_lid_closed_uses_another_mic(monkeypatch):
    sd = _FakeSD([[BUILT_IN, SPEAKERS, AIRPODS]], {"Jaxon\u2019s AirPods": (16000,), "MacBook Pro Microphone": (16000,)})
    _use(monkeypatch, sd, "MacBook Pro Microphone")
    monkeypatch.setattr(mic, "lid_closed", lambda: True)
    assert mic.pick()[2] == "Jaxon\u2019s AirPods"
    monkeypatch.setattr(mic, "lid_closed", lambda: False)
    assert mic.pick()[2] == "MacBook Pro Microphone"


def test_lid_closed_and_no_other_mic_says_so(monkeypatch):
    import time

    from companion import dictate

    sd = _FakeSD([[BUILT_IN, SPEAKERS]], {"MacBook Pro Microphone": (16000,)})
    _use(monkeypatch, sd, "MacBook Pro Microphone")
    monkeypatch.setattr(mic, "lid_closed", lambda: True)
    r = dictate.Recorder()
    r.start()
    for _ in range(100):
        if not r.on:
            break
        time.sleep(0.02)
    assert r.error == mic.LID_CLOSED and not r.on
