"""Older laptops: one small brain, downloads that step aside, Roxxe's own small engine, and a card that never vanishes early."""
import sys
import time

from companion import aiengine, callmode, inference, rest


class Settings(dict):
    def __init__(self, **k):
        super().__init__(ollama_url=aiengine.DEFAULT_URL, **k)
        self.data = self

    def set(self, k, v):
        self[k] = v


MODELS = {"chat": "qwen2.5:1.5b", "medium": "qwen2.5:3b", "vision": "qwen3-vl:2b-instruct", "smart": "qwen2.5:1.5b", "image_device": "cpu"}


def _inf(speed=None):
    s = Settings()
    if speed:
        s["read_speed"] = {"model": "qwen2.5:1.5b", "per_s": speed}
    i = inference.Inference(s, dict(MODELS))
    i._installed = {"qwen2.5:1.5b", "qwen2.5:3b"}
    return i


def test_a_slow_computer_uses_one_small_brain():
    assert _inf(120).medium_model() == "qwen2.5:3b" and _inf().medium_model() == "qwen2.5:3b"
    assert _inf(35).medium_model() is None and _inf(35).slow_pc()
    fast = _inf(35)
    fast.models["image_device"] = "cuda"
    assert not fast.slow_pc()


def test_the_speed_is_the_best_of_three(monkeypatch):
    i, n, seen = _inf(), iter([20, 30, 25]), []
    monkeypatch.setattr(inference.httpx, "post", lambda url, json, timeout: seen.append(json["prompt"]) or type(
        "R", (), {"json": lambda self: {"prompt_eval_count": 200, "prompt_eval_duration": 200 / next(n) * 1e9}})())
    i.measure_speed()
    assert i.speed() == 30 and i.slow_pc() and callmode.slow() and len(set(seen)) == 3  # fresh words each time
    callmode.set_slow_pc(False)


def test_background_downloads_step_aside(monkeypatch):
    i, calls = _inf(), []
    monkeypatch.setattr(rest, "idle_s", lambda: 999)

    def fake(progress, which, busy):
        calls.append(which)
        return None if len(calls) < 3 else True  # twice somebody started chatting

    monkeypatch.setattr(i, "_download", fake)
    assert i.download_smart(which="vision", polite=True) and len(calls) == 3


def test_roxxes_own_engine_is_used_only_when_it_fits(monkeypatch, tmp_path):
    s = Settings()
    monkeypatch.setattr(aiengine, "bundled", lambda: tmp_path)
    aiengine.pick_url(s, {"device": "cuda"})
    assert s["ollama_url"] == aiengine.DEFAULT_URL
    aiengine.pick_url(s, {"device": "cpu"})
    assert s["ollama_url"] == aiengine.OWN_URL
    monkeypatch.setattr(aiengine, "bundled", lambda: None)  # a later version without it
    aiengine.pick_url(s, {"device": "cpu"})
    assert s["ollama_url"] == aiengine.DEFAULT_URL
    s["ollama_url"] = "http://10.0.0.5:11434"
    monkeypatch.setattr(aiengine, "bundled", lambda: tmp_path)
    aiengine.pick_url(s, {"device": "cpu"})
    assert s["ollama_url"] == "http://10.0.0.5:11434"


def test_macs_never_look_for_a_bundled_engine(monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    assert aiengine.bundled() is None


def test_a_new_card_isnt_hidden_by_the_one_leaving():
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    from companion.cards import SuggestionCard

    c = SuggestionCard()
    c.show_offer({"say": "one", "label": "Do it"}, None)
    c._close(False)
    c.show_offer({"say": "two", "label": "Do it"}, None)
    end = time.time() + 0.7
    while time.time() < end:
        app.processEvents()
        time.sleep(0.01)
    assert c.isVisible() and c.offer["say"] == "two"
    c.hide()


def test_the_chat_window_opens_with_room_for_the_side_menu():
    from pathlib import Path

    css = (Path(__file__).resolve().parents[2] / "pi-hub/app/static/style.css").read_text()
    assert "(min-width: 700px)" in css and "(min-width: 860px)" not in css
