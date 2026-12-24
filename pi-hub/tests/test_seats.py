"""Seat codes: every Roxxe needs one before it works. The code decides manager or employee; Roxxe checks it with the
Roxxe website once (tests use a pretend website, conftest.py). A Roxxe that was set up before keeps everything."""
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


def test_codes_are_checked_with_the_website_once(tmp_path, pretend_seat_website):
    db = _db(tmp_path)
    m = team.make_seat("manager", "K7QX")
    assert m.startswith("RXM-K7QX-") and len(m) == 18 and team.seat_kind(m) == "manager"
    seat = _check(db, m.lower().replace("-", ""))
    assert seat["seat"] == "manager" and seat["team_code"] == "ROXXE-K7QX-TEAM"
    _check(db, m)                                         # setup checks, then activates: still one question
    assert len(pretend_seat_website) == 1
    code, device = pretend_seat_website[0]
    assert code == team.normalize_seat(m) and device == team.device_id(db) and len(device) == 32
    with pytest.raises(ValueError, match="isn't right"):
        _check(db, "RXE-K7QX-AAAA-ZZZZ")                  # a code that was never sold
    with pytest.raises(ValueError, match="look like"):
        _check(db, "RXX-K7QX-AAAA-BBBB")
    assert not hasattr(team, "_SEAT_KEY") and not hasattr(team, "verify_seat")   # no secret inside the app


def test_no_internet_says_so(tmp_path, monkeypatch):
    import httpx

    class Down:
        def __init__(self, *a, **k): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False
        async def post(self, *a, **k): raise httpx.ConnectError("offline")
    monkeypatch.setattr(httpx, "AsyncClient", Down)
    with pytest.raises(ValueError, match="internet once"):
        asyncio.run(team._ask_website("RXMK7QXAAAABBBB", "ab12"))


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
    assert "Invite people" in next(s for s in team.journey(db)["steps"] if s["key"] == "invite")["note"]


def test_a_new_employee_joins_the_managers_company(tmp_path):
    db = _db(tmp_path)
    seat = _check(db, team.make_seat("employee", "K7QX"))
    c = team.activate_seat(db, team.make_seat("employee", "K7QX"), seat, "Sam", "Sales")
    assert c["role"] == "employee" and c["join_code"] == _check(_db(tmp_path, "m"), team.make_seat("manager", "K7QX"))["team_code"]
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
