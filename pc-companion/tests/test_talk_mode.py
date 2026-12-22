"""Talking with Roxxe like a phone call: it keeps listening after each answer until you end the call."""
from companion.app import App


def test_talk_starts_and_ends_with_plain_words():
    for t in ["let's talk about my company", "interview me", "teach Roxxe about our business", "start a call"]:
        assert App.TALK_START.search(t), t
    for t in ["end the call", "ok bye", "that's all for now", "stop the interview", "hang up call"]:
        assert App.TALK_END.search(t), t
    for t in ["what's our refund policy", "call mom", "write a call script"]:
        assert not App.TALK_START.search(t) and not App.TALK_END.search(t), t
