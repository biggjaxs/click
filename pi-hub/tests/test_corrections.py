"""Tell Roxxe the right answer once, and it uses it the next time (it used to save it and never look again)."""
import pytest

from test_orchestrator import FakeBackend, _state, _wire, run

WRONG = "The Apollo 11 landing was in 1970."


@pytest.fixture
def say(services):
    _wire(services, {})
    chat = {"id": None}

    def _say(text, new_chat=False):
        services.pc_backend = FakeBackend([[{"type": "token", "text": WRONG}] for _ in range(4)])
        seen = []

        async def send(ev):
            seen.append(ev)

        out = run(services.orchestrator.handle(send=send, text=text, upload_ids=[], incognito_key=None, state=_state(),
                                               conversation_id=None if new_chat else chat["id"]))
        chat["id"] = next(e["conversation_id"] for e in seen if e.get("type") == "done")
        return out["answer"]
    return _say


@pytest.mark.parametrize("fix", [["that's wrong, it's 1969"], ["that's wrong", "1969"], ["no that's wrong. the answer is 1969"]])
def test_the_right_answer_is_used_next_time(say, fix):
    assert "1970" in say("what year did apollo 11 land on the moon")
    for f in fix:
        last = say(f)
    assert "saved the right answer" in last
    again = say("What year did Apollo 11 land on the moon?", new_chat=True)
    assert "1969" in again and "You told me" in again
    assert "You told me" not in say("what year did apollo 12 land on the moon", new_chat=True)


def test_changing_the_subject_isnt_saved_as_an_answer(say, services):
    say("what year did apollo 11 land on the moon")
    say("that's wrong")
    say("what is the biggest planet in the solar system?")
    assert not services.db.get_setting("corrections", [])


def test_deleting_the_memory_forgets_the_correction(say, services):
    say("what year did apollo 11 land on the moon")
    say("that's wrong, it's 1969")
    services.db.execute("DELETE FROM facts")
    assert "You told me" not in say("what year did apollo 11 land on the moon", new_chat=True)


def test_things_that_change_dont_stick(services):
    from app.extras import _can_correct

    assert _can_correct("what year did apollo 11 land on the moon")
    for q in ("how tall is it", "what's the weather in Boston", "who is the president", "open Notes", "write a poem about cats"):
        assert not _can_correct(q), q
