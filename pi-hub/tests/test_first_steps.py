"""The getting-started card on the chat's start screen: managers set Roxxe up, employees get a short first day."""
import asyncio

from app import companybrain, rulebook, team
from test_rulebook import _Orch, _owner


def _employee(tmp_path):
    from app.db import Database

    d = Database(tmp_path / "e.db", "cd" * 32)
    d.set_setting("business_mode", True)
    code = team.make_seat("employee", "RBQ7")
    team.activate_seat(d, code, asyncio.run(team.check_seat(d, code)), "Sam Park", job_role="Front counter")
    return d


def test_a_manager_checklist_ticks_itself_off(tmp_path):
    db = _owner(tmp_path)
    d = team.first_steps(db)
    assert d["role"] == "owner" and [s["key"] for s in d["steps"]] == ["setup", "website", "rules", "training", "invite"]
    assert d["done"] == 0 and not d["hidden"]
    # pressing a button isn't doing the step: the website step waits for real facts from the website
    team.mark_step(db, "website")
    assert not team.first_steps(db)["steps"][1]["done"]
    companybrain.add_fact(db, "overview", "We open at 7am.", src="website: /hours")
    rulebook.add_rules(db, "Never promise delivery times.")
    asyncio.run(rulebook.build(_Orch(db), "Safety:\nWash hands before baking.", use_brain=False))
    d = team.first_steps(db)
    assert [s["done"] for s in d["steps"]] == [False, True, True, True, False] and d["done"] == 3
    assert d["steps"][1]["note"] == "1 fact from your website"
    from app import industries
    industries.mark(db, "done")  # finishing the setup screens ticks the first step
    assert team.first_steps(db)["steps"][0]["done"]


def test_an_employee_gets_a_short_first_day(tmp_path):
    db = _employee(tmp_path)
    d = team.first_steps(db)
    assert d["role"] == "employee"
    keys = [s["key"] for s in d["steps"]]
    assert keys == ["hello", "training", "ask"]  # no rules from the manager yet: no rules step
    for k in ("hello", "ask"):
        team.mark_step(db, k)
    d = team.first_steps(db)
    assert d["done"] == 2 and not d["hidden"]


def test_the_card_can_be_hidden_and_unknown_keys_are_ignored(tmp_path):
    db = _owner(tmp_path)
    team.mark_step(db, "anything else")
    assert "anything else" not in (db.get_setting(team.FIRST_STEPS, None) or {})
    assert team.mark_step(db, "hidden")["hidden"]


def test_no_company_no_card(tmp_path):
    from app.db import Database

    db = Database(tmp_path / "n.db", "ef" * 32)
    assert team.first_steps(db) == {"steps": [], "hidden": True}


def test_a_hidden_card_can_come_back(tmp_path):
    db = _owner(tmp_path)
    assert team.mark_step(db, "hidden")["hidden"]
    assert not team.mark_step(db, "show")["hidden"]
