"""Grabbing the orb makes Roxxe the active app; that must not open the chat (only a Dock/Spotlight open does)."""
import time
from types import SimpleNamespace

from companion.app import App


def fake(last_press):
    opened = []
    ask = SimpleNamespace(isVisible=lambda: False, toggle=lambda b: opened.append(1))
    app = SimpleNamespace(settings={"onboarded": True}, ask=ask, tile=None, _started=0, _self_shown=0,
                          _card_showing=lambda: False, bubble=SimpleNamespace(last_press=last_press))
    app._clicked_own_window = lambda: App._clicked_own_window(app)
    return app, opened


def test_grabbing_the_orb_does_not_open_the_chat():
    app, opened = fake(time.time())
    App._activated_open(app)
    assert opened == []


def test_opening_roxxe_from_the_dock_still_opens_the_chat():
    app, opened = fake(0)
    App._activated_open(app)
    assert opened == [1]
