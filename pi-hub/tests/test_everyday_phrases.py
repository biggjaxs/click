"""Hundreds of everyday, messy and misspelled ways to ask for things (and look-alikes that must do nothing)."""
import json
from pathlib import Path

import pytest

from app import language
from app.plainly import plainly

APPS = ["Safari", "Notes", "Mail", "Messages", "Music", "Spotify", "Calendar", "Slack", "Google Chrome", "Calculator", "Finder", "Photos", "Reminders",
        "Microsoft Excel", "Microsoft Word", "zoom.us"]
CASES = json.loads((Path(__file__).parent / "everyday_phrases.json").read_text())


@pytest.mark.parametrize("said,want", CASES)
def test_understood(said, want):
    plan = language.plan(plainly(said, APPS))
    did = {s["skill"] for s in plan["plan"]} if plan else set()
    assert not did if want == "none" else did & set(want.split("|"))


def test_on_monday_is_one_time():
    p = language.plan("remind me about the dentist on monday at 10")
    assert p["plan"][0]["skill"] == "reminder"
    assert language.plan("remind me every monday to do payroll")["plan"][0]["skill"] == "routine"


def test_the_ai_planner_must_be_asked_for_it():
    v = language.validate_llm_plan
    assert v({"steps": [{"skill": "empty_trash"}]}, "skip this trash") is None
    assert v({"steps": [{"skill": "sleep"}]}, "i need sleep") is None
    assert v({"steps": [{"skill": "empty_trash"}]}, "take out the trash")


def test_their_own_words_are_changed_not_answered():
    from app.plainly import own_text

    assert "add nothing new" in own_text("make this sound nicer: your order is late deal with it")
    assert "Change nothing else" in own_text("fix the spelling: teh cakes are redy tomorow")
    assert own_text("summarize this: we sold 40 cakes this week up from 25 last week").startswith("Summarize")
    assert own_text("translate thank you to spanish").startswith('Translate "thank you" into Spanish')
    for t in ("make a note: buy eggs", "text sam: running late", "write an email to john", "say hi", "summarize this page", "how do i say no to a customer"):
        assert own_text(t) is None, t


def test_words_are_not_built_as_programs():
    from app import coding

    for t in ("make a training quiz about our refund policy", "make a quiz for new hires about cake allergies", "write a script for a phone call with a customer",
              "write a video script for our bakery", "create a training guide for new cashiers"):
        assert coding.wants(t) is None, t
    for t in ("build a quiz app about space", "make a quiz website for my kids", "make a calculator app", "write a python script that renames files", "make a tool that adds up tips"):
        assert coding.wants(t), t


def test_a_work_schedule_is_instant_and_fair():
    from app.plainly import rota

    said = rota("plan a schedule for 3 employees this week")
    rows = [r for r in said.splitlines() if r.startswith("| Employee")]
    assert len(rows) == 3 and all(r.count("work") == 5 and r.count("off") == 2 for r in rows)
    for day in range(2, 9):  # somebody works every day
        assert any(r.split("|")[day].strip() == "work" for r in rows)
    assert "| Sam |" in rota("make a work schedule for sam, lee and ana this week")
    for t in ("plan a schedule for my study week", "make a schedule for work and school", "schedule a meeting with sam and lee", "whats my schedule this week"):
        assert rota(t) is None, t
