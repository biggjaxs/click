"""The better speech model: used when it's there, safe when it isn't, and never stuck in a loop."""
import wave

import pytest

from companion import voice


@pytest.fixture
def v(tmp_path, monkeypatch):
    x = voice.Voice(tmp_path)
    monkeypatch.setattr(voice, "engine_path", lambda: tmp_path / "whisper-cli")
    monkeypatch.setattr(x, "model_ready", lambda: True)
    with wave.open(str(tmp_path / "a.wav"), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(b"\0\0" * 16000 * 6)
    return x


def _engine(monkeypatch, answers):
    calls = []

    class R:
        returncode, stdout, stderr = 0, "", ""

    def run(cmd, **k):
        calls.append(cmd)
        r = R()
        a = answers[min(len(calls), len(answers)) - 1]
        r.returncode, r.stdout = (1, "") if a is None else (0, a)
        return r
    monkeypatch.setattr(voice.subprocess, "run", run)
    return calls


def test_the_small_model_until_the_better_one_is_here(v, tmp_path, monkeypatch):
    calls = _engine(monkeypatch, ["hello there"])
    assert v.transcribe(tmp_path / "a.wav") == "hello there"
    assert voice.MODEL_NAME in calls[0][2] and "-ac" not in calls[0]


def test_a_stuck_answer_is_done_again_in_full(v, tmp_path, monkeypatch):
    monkeypatch.setattr(v, "better_ready", lambda: True)
    calls = _engine(monkeypatch, ["send it to Sam today send it to Sam today", "send it to Sam today"])
    assert v.transcribe(tmp_path / "a.wav") == "send it to Sam today"
    assert calls[0][calls[0].index("-ac") + 1] == "560" and "-ac" not in calls[1]


def test_a_broken_better_model_falls_back(v, tmp_path, monkeypatch):
    monkeypatch.setattr(v, "better_ready", lambda: True)
    calls = _engine(monkeypatch, [None, "hello"])
    assert v.transcribe(tmp_path / "a.wav") == "hello" and voice.MODEL_NAME in calls[1][2]


def test_a_half_downloaded_model_is_not_used(v, tmp_path):
    (tmp_path / voice.BETTER_NAME).write_bytes(b"x" * 1000)
    assert not v.better_ready()


def test_window_and_repeats():
    assert voice.audio_window(1) == 384 and voice.audio_window(60) == 1500
    assert not voice.repeats("no no no that is very very good") and not voice.repeats("")
