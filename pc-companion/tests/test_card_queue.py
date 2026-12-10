"""Two cards at once (two news stories): the second waits its turn instead of replacing the first."""
from PySide6.QtWidgets import QApplication


def test_second_card_waits_then_shows(qtbot=None):
    app = QApplication.instance() or QApplication([])
    from companion.cards import SuggestionCard

    c = SuggestionCard("#6d5dfc")
    a = {"kind": "", "say": "Breaking: first story", "label": "Read it", "info": False}
    b = {"kind": "", "say": "Breaking: second story", "label": "Read it", "info": False}
    c.show_offer(a, None)
    c.show_offer(b, None)
    c.show_offer(b, None)  # the same story twice is kept once
    assert c.offer is a and len(c.queue) == 1
    c._close(False)
    c._next()
    assert c.offer is b and not c.queue
    c.hide()
