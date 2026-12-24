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
    i, n, seen = _inf(), iter([50, 70, 55]), []
    monkeypatch.setattr(inference.httpx, "post", lambda url, json, timeout: seen.append(json["prompt"]) or type(
        "R", (), {"json": lambda self: {"prompt_eval_count": 200, "prompt_eval_duration": 200 / next(n) * 1e9}})())
    i.measure_speed()
    assert i.speed() == 70 and i.slow_pc() and callmode.slow() and len(set(seen)) == 3  # fresh words each time
    callmode.set_slow_pc(False)


def test_a_clear_answer_needs_one_try(monkeypatch):
    for per_s, slow in ((20, True), (300, False)):
        i, n = _inf(), []
        monkeypatch.setattr(inference.httpx, "post", lambda url, json, timeout: n.append(1) or type(
            "R", (), {"json": lambda self: {"prompt_eval_count": 90, "prompt_eval_duration": 90 / per_s * 1e9}})())
        i.measure_speed()
        assert len(n) == 1 and i.slow_pc() is slow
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


def test_a_heads_up_has_one_button():
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    from companion.cards import SuggestionCard

    for label, one in (("Thanks", "go"), ("ok", "later")):
        c = SuggestionCard()
        c.show_offer({"say": "Your fortune", "label": label, "info": True}, None)
        assert [n for n in ("go", "later") if not getattr(c, n).isHidden()] == [one]
        c.hide()


def test_the_orb_never_covers_the_windows_buttons(tmp_path):
    from PySide6.QtCore import QRect
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    from companion.tile import Tile

    screen = type("S", (), {"availableGeometry": lambda self: QRect(0, 0, 1366, 728)})()
    orb = type("O", (), {"screen": lambda self: screen, "home_geometry": lambda self: QRect(1272, 18, 76, 76)})()
    spot = []
    me = type("T", (), {"width": lambda self: 1080, "height": lambda self: 680, "move": lambda self, x, y: spot.append(QRect(x, y, 1080, 680))})()
    Tile.place_under(me, orb)
    assert not spot[0].intersects(orb.home_geometry()) and QRect(0, 0, 1366, 728).contains(spot[0])


def test_a_timer_shows_over_another_card_which_comes_back():
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    from companion.cards import SuggestionCard

    c = SuggestionCard()
    c.show_offer({"kind": "fortune", "say": "Lucky", "label": "Thanks", "info": True}, None)
    c.show_offer({"kind": "reminder", "say": "Your timer is done.", "label": "ok", "info": True}, None)
    assert c.offer["say"] == "Your timer is done."
    c._close(False)
    end = time.time() + 1.5
    while time.time() < end and (c.offer or {}).get("say") != "Lucky":
        app.processEvents()
        time.sleep(0.01)
    assert c.offer["say"] == "Lucky" and c.isVisible()
    c.hide()
