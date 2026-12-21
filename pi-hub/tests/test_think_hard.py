""""Think hard": the smart brain works a question out step by step and checks itself, only when asked to."""
import pytest

from app import think
from test_orchestrator import FakeBackend, Recorder, _state, _wire, run

Q = "If x + 1/x = 3, what is x^3 + 1/x^3?"


@pytest.mark.parametrize("text,q", [
    ("think hard: " + Q, Q), ("Think harder about this, " + Q, Q), (Q + " Think hard.", Q), (Q + " think really hard please", Q),
    ("think harder", ""), ("no, think harder about that", ""), ("please think carefully about it.", ""),
    ("I think hard work pays off", None), ("is it bad to think hard before bed", None), ("think hard drives are slow?", None),
    ("think of a name for my cat", None), ("why do people think hard things are good", None), (Q, None),
])
def test_when_its_asked_for(text, q):
    assert think.think_hard(text) == q


def go(services, *texts, reply="Step 1. 27 - 9 = 18.\nAnswer: It is 18."):
    _wire(services, {})
    services.link.capabilities = {"cpu_only": True, "models": {"smart": "qwen3.5:9b"}}
    services.pc_backend = FakeBackend([[{"type": "token", "text": reply}] for _ in range(6)])
    conv, out = None, None
    for t in texts:
        out = Recorder()
        run(services.orchestrator.handle(send=out, text=t, conversation_id=conv, upload_ids=[], incognito_key=None, state=_state()))
        conv = next(e["conversation_id"] for e in out.events if e["type"] == "done")
    return services.pc_backend.calls, "".join(e.get("text", "") for e in out.events if e["type"] == "token")


def test_it_gets_room_to_work_and_shows_only_the_answer(services):
    calls, said = go(services, "think hard: " + Q)
    assert calls[0]["role"] == "smart" and calls[0]["options"]["num_predict"] == 900
    assert calls[0]["messages"][-1]["content"] == Q and said == "It is 18."


def test_think_harder_means_the_last_question(services):
    calls, _ = go(services, "what's the capital of Australia", "think harder")
    assert any(c["messages"][0]["content"] == think.HARD_PROMPT and c["messages"][-1]["content"] ==
               "what's the capital of Australia" for c in calls)


def test_nothing_to_think_about_or_unfinished_says_so(services):
    assert "What should I think about" in go(services, "think harder")[1]
    assert "couldn't work that one out" in go(services, "think hard: " + Q, reply="Step 1. Let y be")[1]
