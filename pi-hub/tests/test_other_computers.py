"""Lessons in Windows' and Linux's own words, a remembered name, and no stray Chinese letters."""
import re

import pytest

from app import guides, guides_pc, llm, think

MAC = re.compile(r"\b(?:Mac|Command|Dock|Finder|Safari|menu bar|Apple|Option \+|iMessage|System Settings|top-right of your screen)\b")


@pytest.mark.parametrize("linux", [False, True])
def test_every_lesson_has_its_own_words(linux):
    out = guides_pc.swap(guides.MAC_LESSONS, linux)
    assert len(out) == len(guides.MAC_LESSONS) == 13
    for _, title, steps in out:
        assert steps and not any(MAC.search(s["say"]) for s in steps), title
    assert "Mac" not in guides_pc.prompt(guides.LESSON_PROMPT, linux)


@pytest.mark.parametrize("fact", ["my dog is called Biscuit", "my dog is named Biscuit", "my dog's name is Biscuit",
                                  "The user's dog is called Biscuit"])
@pytest.mark.parametrize("ask", ["what is my dog's name?", "what's my dog's name", "whats my dogs name", "what is my dog called?"])
def test_a_name_told_any_way_is_known(fact, ask):
    assert "Biscuit" in (think.fact_answer(ask, ["my favorite color is green", fact]) or "")


def test_a_name_is_only_the_one_that_was_asked():
    assert not think.fact_answer("what is my cat's name?", ["my dog is called Biscuit"])


def test_stray_letters():
    u = lambda t: [{"role": "user", "content": t}]  # noqa: E731
    assert llm.strays(u("give me three ideas for a team lunch"))
    assert not llm.strays(u("how do you say hello in Japanese")) and not llm.strays(u("你好"))
    assert llm._ASIAN.sub("", "a backyard烧烤 party, café, naïve €5 👍") == "a backyard party, café, naïve €5 👍"


def test_a_timer_isnt_early(monkeypatch):
    import datetime as dt

    from app import language

    now = dt.datetime(2026, 12, 24, 9, 0, 50)
    monkeypatch.setattr(language.sys, "platform", "darwin")
    assert language._goes_off(now, 1) == "2026-12-24T09:02" and language._goes_off(now.replace(second=5), 5) == "2026-12-24T09:05"
    monkeypatch.setattr(language.sys, "platform", "win32")
    assert language._goes_off(now, 1) == "2026-12-24T09:01:50"
