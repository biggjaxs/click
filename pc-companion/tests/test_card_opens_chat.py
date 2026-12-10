"""Saying yes to a suggestion card opens the chat so you see the answer (it used to run hidden)."""
from types import SimpleNamespace

from companion.app import App
from companion.quickask import QuickAsk


class FakeAsk:
    def __init__(self, busy_for=0):
        self.visible, self.sent, self.busy_for, self.status = False, [], busy_for, ""

    def isVisible(self):
        return self.visible

    def toggle(self, bubble):
        self.visible = not self.visible

    def setWindowOpacity(self, v): pass
    def raise_(self): pass
    def activateWindow(self): pass

    def send_text(self, text):
        if self.busy_for > 0:
            self.busy_for -= 1
            return False
        self.sent.append(text)
        return True

    def set_status(self, s):
        self.status = s


def test_accepting_a_card_opens_the_chat_and_asks():
    ask = FakeAsk()
    ask.ask_shown = lambda bubble, text: QuickAsk.ask_shown(ask, bubble, text)
    ask.reveal = lambda bubble: QuickAsk.reveal(ask, bubble)
    app = SimpleNamespace(ask=ask, bubble=object(), tile=None, brain=SimpleNamespace(accepted=lambda o: None))
    App._card_accepted(app, {"kind": "weather", "label": "Sure", "question": "what's the weather"})
    assert ask.visible and ask.sent == ["what's the weather"]
    App._card_accepted(app, {"kind": "auto", "undo": True})
    assert ask.visible and ask.sent[-1] == "undo that"  # already open: stays open


def test_an_info_card_does_not_open_the_chat():
    ask = FakeAsk()
    app = SimpleNamespace(ask=ask, bubble=object(), tile=None, brain=SimpleNamespace(accepted=lambda o: None))
    App._card_accepted(app, {"kind": "eyes", "label": "OK", "question": "ok"})
    assert not ask.visible and ask.sent == []


def test_a_busy_chat_waits_instead_of_dropping_the_question(monkeypatch):
    import PySide6.QtCore as qc

    later = []
    monkeypatch.setattr(qc.QTimer, "singleShot", staticmethod(lambda ms, fn: later.append(fn)))
    ask = FakeAsk(busy_for=2)
    ask.ask_shown = lambda bubble, text, tries=90: QuickAsk.ask_shown(ask, bubble, text, tries)
    ask.reveal = lambda bubble: QuickAsk.reveal(ask, bubble)
    ask.ask_shown(None, "help me study")
    assert ask.visible and ask.sent == [] and "as soon as" in ask.status
    while later:
        later.pop(0)()
    assert ask.sent == ["help me study"]
