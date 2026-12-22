"""Seat codes: every Roxxe needs one before it works. The code decides manager or employee; Roxxe checks it on the
Mac itself (no internet). A Roxxe that was set up before codes existed keeps everything and only needs the code."""
import asyncio

import pytest

from app import team


def _db(tmp_path, name="s"):
    from app.db import Database

    d = Database(tmp_path / f"{name}.db", "ab" * 32)
    d.set_setting("business_mode", True)
    return d


def _check(db, code):
    return asyncio.run(team.check_seat(db, code))


def test_real_codes_pass_and_made_up_ones_dont():
    m = team.make_seat("manager", "K7QX")
    e = team.make_seat("employee", "K7QX")
    assert m.startswith("RXM-K7QX-") and e.startswith("RXE-K7QX-") and len(m) == 18
    assert team.verify_seat(m.lower().replace("-", ""))["seat"] == "manager"
    assert team.verify_seat(e)["seat"] == "employee"
    assert team.verify_seat(m)["team_code"] == team.verify_seat(e)["team_code"]  # same batch, same company
    assert team.verify_seat(team.make_seat("employee"))["team_code"] != team.verify_seat(e)["team_code"]
    fake = m[:-1] + ("A" if m[-1] != "A" else "B")
    assert team.verify_seat(fake) is None and team.verify_seat("RXE-K7QX-AAAA-BBBB") is None
    assert team.verify_seat("RXX" + e[3:]) is None  # turning an employee code into a manager one doesn't work


def test_nothing_works_until_a_code_is_in(tmp_path):
    db = _db(tmp_path)
    assert team.needs_seat(db)
    db.set_setting("business_mode", False)
    assert not team.needs_seat(db)  # business features off: no codes


def test_a_new_manager_sets_up_the_company(tmp_path):
    db = _db(tmp_path)
    code = team.make_seat("manager", "K7QX")
    seat = _check(db, code)
    assert seat["seat"] == "manager" and not seat["known_name"]
    with pytest.raises(ValueError, match="company's name"):
        team.activate_seat(db, code, seat, "Maya Lopez")
    c = team.activate_seat(db, code, seat, "Maya Lopez", company="Sweet Crumbs")
    assert c["role"] == "owner" and c["seat"] == "manager" and c["company_name"] == "Sweet Crumbs"
    assert c["join_code"] == seat["team_code"] and not team.needs_seat(db)
    assert "seat code" in next(s for s in team.journey(db)["steps"] if s["key"] == "invite")["note"]


def test_a_new_employee_joins_the_managers_company(tmp_path):
    db = _db(tmp_path)
    seat = _check(db, team.make_seat("employee", "K7QX"))
    c = team.activate_seat(db, team.make_seat("employee", "K7QX"), seat, "Sam", "Sales")
    assert c["role"] == "employee" and c["join_code"] == team.verify_seat(team.make_seat("manager", "K7QX"))["team_code"]
    assert not team.needs_seat(db)


def test_a_roxxe_set_up_before_keeps_everything(tmp_path):
    db = _db(tmp_path)
    team.setup_owner(db, "greenconnect", "Jaxon")
    before = team.info(db)
    before["members"] = {"dev1": {"name": "Sam"}}
    team._save(db, before)
    db.set_setting("company_brain", {"facts": [{"id": 1, "text": "We sell SEO."}]})
    assert team.needs_seat(db)  # set up, but no code yet
    with pytest.raises(ValueError, match="manager"):
        _check(db, team.make_seat("employee"))  # the code must match what this Roxxe is
    code = team.make_seat("manager", "GC22")
    seat = _check(db, code)
    assert seat["known_name"] == "Jaxon" and seat["company"] == "greenconnect"
    c = team.activate_seat(db, code, seat)
    assert c["company_name"] == "greenconnect" and c["your_name"] == "Jaxon" and c["members"] == {"dev1": {"name": "Sam"}}
    assert c["secret"] == before["secret"] and c["join_code"] == seat["team_code"]
    assert db.get_setting("company_brain", None)["facts"][0]["text"] == "We sell SEO."
    assert not team.needs_seat(db)


def test_bad_codes_say_why(tmp_path):
    db = _db(tmp_path)
    with pytest.raises(ValueError, match="RXM or RXE"):
        _check(db, "hello")
    with pytest.raises(ValueError, match="isn't right"):
        _check(db, "RXE-ZZZZ-ZZZZ-ZZZZ")


def test_managers_skip_the_ai_license_course(tmp_path):
    from types import SimpleNamespace

    from app import ailicense

    db = _db(tmp_path)
    team.setup_owner(db, "Sweet Crumbs", "Maya")
    r = asyncio.run(ailicense.handle(SimpleNamespace(deps=SimpleNamespace(db=db)), "start my AI license", None, 1))
    assert "managers don't take it" in str(r) and not db.get_setting(ailicense.KEY, None)
