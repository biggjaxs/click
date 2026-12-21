"""Roxxe stays light while a call is on, so it can't bog the Mac down."""
import asyncio
import json
import os
from types import SimpleNamespace

import pytest

from companion import callmode, calls, inference


@pytest.fixture(autouse=True)
def _off():
    callmode.set_active(False); callmode.set_hot(False)
    yield
    callmode.set_active(False); callmode.set_hot(False)


def _inf(**settings):
    i = inference.Inference({"ollama_url": "http://x", "smart_mode": True, **settings},
                            {"chat": "qwen2.5:1.5b", "medium": "qwen2.5:3b", "smart": "qwen3.5:9b", "vision": "v", "image_device": "cpu"})
    i._installed = {"qwen2.5:1.5b", "qwen2.5:3b", "qwen3.5:4b", "qwen3.5:9b"}
    return i


def test_only_another_apps_microphone_counts_as_a_call():
    assert callmode.on_call([(1, "us.zoom.xos")]) == "us.zoom.xos"
    assert callmode.on_call([(2, "com.apple.WebKit.GPU")])  # Zoom or Meet in Safari
    assert callmode.on_call([(os.getpid(), "org.python.python")]) is None  # Roxxe's own listening
    assert callmode.on_call([(3, "com.apple.CoreSpeech"), (4, "app.roxxe.assistant")]) is None
    assert callmode.on_call([]) is None


def test_a_hot_mac_rests_the_extras_but_keeps_answers_fast(monkeypatch):
    told = []
    w = calls.CallWatcher(SimpleNamespace())
    monkeypatch.setattr(w, "_tell_inference", told.append)
    monkeypatch.setattr(callmode, "on_call", lambda: None)
    speed = {"v": 20}
    monkeypatch.setattr(callmode, "speed_limit", lambda: speed["v"])
    w._stay_light(100)
    assert callmode.calm() and not callmode.active() and told == []  # answers keep their cores and stay loaded
    speed["v"] = 100
    w._stay_light(131)
    assert callmode.calm()  # only just cooled down
    w._stay_light(131 + calls.COOL_S)
    assert not callmode.calm()


def test_call_mode_goes_on_with_the_call_and_off_a_little_after(monkeypatch):
    told = []
    w = calls.CallWatcher(SimpleNamespace())
    monkeypatch.setattr(w, "_tell_inference", told.append)
    monkeypatch.setattr(callmode, "speed_limit", lambda: 100)
    who = {"v": "us.zoom.xos"}
    monkeypatch.setattr(callmode, "on_call", lambda: who["v"])
    w._stay_light(100)
    w._stay_light(104)
    assert callmode.active() and told == [True]
    who["v"] = None
    w._stay_light(108)
    assert callmode.active()  # muted for a moment: still a call
    w._stay_light(108 + calls.GONE_S)
    assert not callmode.active() and told == [True, False]


@pytest.mark.parametrize("role", ["smart", "big", "code", "medium", "planner", "chat"])
def test_no_big_brain_and_few_cores_during_a_call(monkeypatch, role):
    sent = []

    class Resp:
        status_code = 200

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            pass

        async def aiter_lines(self):
            yield json.dumps({"message": {"content": "hi"}, "done": True})

    class Client(Resp):
        def __init__(self, **k):
            pass

        def stream(self, method, url, json):
            sent.append(json)
            return Resp()

    monkeypatch.setattr(inference.httpx, "AsyncClient", Client)
    monkeypatch.setattr(inference, "free_gb", lambda: 20.0)

    async def emit(_):
        pass

    callmode.set_active(True)
    asyncio.run(_inf().chat({"role": role}, emit))
    assert sent[0]["model"] in ("qwen2.5:1.5b", "qwen2.5:3b")
    assert sent[0]["options"]["num_thread"] == callmode.THREADS and sent[0]["keep_alive"] == "10m"
    callmode.set_active(False)
    asyncio.run(_inf().chat({"role": role}, emit))
    assert sent[1]["options"]["num_thread"] == inference.THREADS
    if role == "smart":
        assert sent[1]["model"] == "qwen3.5:9b"  # back to its usual self


def test_the_biggest_brain_is_skipped_when_memory_is_short(monkeypatch):
    i = _inf()
    monkeypatch.setattr(inference, "free_gb", lambda: 4.0)
    monkeypatch.setattr(i, "_loaded_now", lambda: [])
    assert i._fit("qwen3.5:9b") == "qwen2.5:3b"
    monkeypatch.setattr(i, "_loaded_now", lambda: ["qwen3.5:9b"])  # already in memory: nothing more is needed
    assert i._fit("qwen3.5:9b") == "qwen3.5:9b"


def test_screen_memory_never_looks_during_a_call():
    from companion.screenmem import ScreenMemory

    def look():
        raise AssertionError("looked at the screen during a call")

    callmode.set_active(True)
    app = SimpleNamespace(paused=False, settings={"screen_memory": True}, platform=SimpleNamespace(active_window=look))
    assert ScreenMemory(app).note() is None


def test_zoom_in_a_browser_is_a_call():
    assert calls.detect_call([SimpleNamespace(app="Safari", title="Zoom Meeting")])
    assert not calls.detect_call([SimpleNamespace(app="Safari", title="How to set up a camera")])
