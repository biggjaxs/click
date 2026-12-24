"""Reminders, timers and alarms on Windows and Linux."""
import asyncio
import datetime as dt

import pytest
from click_protocol import pcreminders as pr


@pytest.fixture(autouse=True)
def own_folder(monkeypatch, tmp_path):
    monkeypatch.setattr(pr, "folder", lambda: tmp_path)


def at(**k):
    return (dt.datetime.now() + dt.timedelta(**k)).isoformat(timespec="seconds")


def test_each_goes_off_once_even_after_a_restart():
    pr.add("Timer done", at(minutes=5))
    pr.add("call Sam", at(days=1))
    pr.add("buy milk")
    assert pr.due() == []
    later = dt.datetime.now() + dt.timedelta(minutes=6)
    assert [r["text"] for r in pr.due(later)] == ["Timer done"] and pr.due(later) == []
    assert [r["text"] for r in pr.open_ones()] == ["call Sam", "buy milk"]
    assert pr.label(pr.open_ones()[0]).startswith("call Sam (tomorrow at ")


def test_cancelling():
    pr.add("Timer done", at(minutes=5))
    pr.add("call Sam", at(days=1))
    pr.add("wake up", dt.datetime.now().replace(hour=7, minute=0).isoformat())
    assert not pr.cancel("alarm", "8 am") and [r["text"] for r in pr.cancel("alarm", "7 am")] == ["wake up"]
    assert [r["text"] for r in pr.cancel("timer")] == ["Timer done"]
    assert [r["text"] for r in pr.cancel("reminder", "sam")] == ["call Sam"] and pr.open_ones() == []


def test_a_broken_file_is_not_the_end(tmp_path):
    (tmp_path / "reminders.json").write_text("{oops")
    assert pr.open_ones() == [] and pr.due() == []
    pr.add("still works")
    assert len(pr.open_ones()) == 1


def test_the_skills_use_it(monkeypatch):
    from types import SimpleNamespace as N

    try:
        from companion.winskills import WinSkills
    except (ImportError, AttributeError):
        pytest.skip("only on Windows and Linux")
    me = WinSkills.__new__(WinSkills)
    me.app = N(bridge=N(narrate=N(emit=lambda t: None)))
    asyncio.run(me.reminder({"do": "reminder", "text": "call Sam", "when": at(days=1), "when_text": "tomorrow at 9am"}))
    assert "call Sam" in asyncio.run(me.briefing({}))["reminders"][0]
    assert "call Sam" in asyncio.run(me.reminder_cancel({"match": "sam"}))
