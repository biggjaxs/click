"""Roxxe's full-screen see-through layer is only on screen while it has something to draw (a full-screen window left
on top of everything made the pointer flicker between arrow and hand over buttons)."""
import time

from companion import gui


class FakePlatform:
    def __init__(self):
        self.calls = []

    def raise_overlay(self, w):
        self.calls.append("up")

    def lower_overlay(self, w):
        self.calls.append("down")


class Ghost:
    _has_something_to_show = gui.GhostController._has_something_to_show
    _show_layer = gui.GhostController._show_layer
    active_pills = gui.GhostController.active_pills

    def __init__(self):
        self.visible = False
        self._anim = None
        self.highlights = []
        self.flags = {"capture": 0.0, "watch": False, "control": False, "paused": False}
        self.platform = FakePlatform()
        self.overlays = [type("O", (), {"update": lambda self: None})()]
        self.style = {"color": "#6d5dfc"}


def test_nothing_to_draw_means_no_layer():
    g = Ghost()
    assert not g._has_something_to_show()
    g._show_layer(g._has_something_to_show())
    assert g.platform.calls == ["down"]
    g._show_layer(False)
    assert g.platform.calls == ["down"]  # (no asking again and again)


def test_pointer_highlight_or_pill_brings_it_back():
    for setup in (lambda g: setattr(g, "visible", True),
                  lambda g: g.highlights.append({"until": time.time() + 5}),
                  lambda g: g.flags.__setitem__("paused", True)):
        g = Ghost()
        g._show_layer(False)
        setup(g)
        g._show_layer(g._has_something_to_show())
        assert g.platform.calls == ["down", "up"]


def test_old_highlight_does_not_keep_it():
    g = Ghost()
    g.highlights.append({"until": time.time() - 1})
    assert not g._has_something_to_show()
