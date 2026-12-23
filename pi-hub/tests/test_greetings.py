"""Hello, thanks and how-are-you never wait for the AI (one took 40 seconds on an old laptop)."""
import pytest

from app.orchestrator import small_talk


@pytest.mark.parametrize("said", ["hi", "Hi!", "hi roxxe", "hey, how are you?", "hi, how are you?", "hello Roxxe how are you", "thanks roxxe",
                                  "how are you roxxe?"])
def test_greetings_are_instant(said):
    assert small_talk(said)


@pytest.mark.parametrize("said", ["hey roxxe", "ok roxxe", "good morning", "hey roxxe open notes", "hello there, play music", "hi, can you help me write an email"])
def test_real_requests_still_get_through(said):
    assert small_talk(said) is None
