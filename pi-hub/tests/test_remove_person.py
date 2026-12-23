"""A manager removes someone who left: their Roxxe locks, the company's knowledge comes off it, and the seat is closed."""
import asyncio

import pytest

from app import companybrain, team


def _db(tmp_path, name):
    from app.db import Database

    d = Database(tmp_path / f"{name}.db", "ab" * 32)
    d.set_setting("business_mode", True)
    return d


@pytest.fixture
def pair(tmp_path, monkeypatch):
    boss, emp = _db(tmp_path, "boss"), _db(tmp_path, "emp")
    team.setup_owner(boss, "Sweet Crumbs", "Maya")
    b = team.info(boss); b["seat_code"] = "RXM-AAAA-BBBB-CCCC"; team._save(boss, b)
    team.setup_employee(emp, b["join_code"], "Sam Lee", "Other")
    e = team.info(emp); e["seat_code"] = "RXE-AAAA-DDDD-EEEE"; team._save(emp, e)
    code, got = team.owner_join(boss, "ip", {"code": b["join_code"], "name": "Sam Lee", "seat_code": e["seat_code"]})
    assert code == 200
    e.update({"joined": True, "device_id": got["device_id"], "token": got["token"]}); team._save(emp, e)
    emp.set_setting(companybrain.CACHE, {"facts": [{"text": "secret recipe"}]})

    async def post(db, path, body, **k):
        return team.owner_report(boss, "Bearer " + team.info(db)["token"], body)
    monkeypatch.setattr(team, "owner_post", post)
    asked = []

    async def site(body):
        asked.append(body)
        return 200, {"ok": True, "billed": body["action"] == "delete", "new_code": "RXE-AAAA-NEWW-NEWW" if body["action"] == "replace" else ""}
    monkeypatch.setattr(team, "SEAT_WEBSITE", site)
    return boss, emp, got["device_id"], asked


def test_remove_and_delete_the_seat(pair):
    boss, emp, did, asked = pair
    assert asyncio.run(team.report(emp, force=True))
    out = asyncio.run(team.close_seat(boss, did))
    assert "seat is deleted" in out["message"] and "smaller" in out["message"]
    assert asked[0] == {"action": "delete", "code": "RXE-AAAA-DDDD-EEEE", "manager_code": "RXM-AAAA-BBBB-CCCC", "device": team.device_id(boss)}
    assert [p["name"] for p in team.team_view(boss)["people"]] == ["Maya"]
    assert not asyncio.run(team.report(emp, force=True))
    assert team.needs_seat(emp) and not team.info(emp) and emp.get_setting(companybrain.CACHE, None) is None
    assert team.public(emp)["seat_closed"]
    join = team.info(boss)["join_code"]
    for body in ({"seat_code": "RXE-AAAA-DDDD-EEEE"}, {}):  # the team code alone doesn't let them back in
        assert team.owner_join(boss, "ip", {"code": join, "name": "Sam", **body})[0] == 403
    assert team.owner_join(boss, "ip", {"code": join, "name": "New", "seat_code": "RXE-AAAA-NEWW-NEWW"})[0] == 200


def test_keep_the_seat_for_the_next_person(pair):
    boss, _, did, asked = pair
    out = asyncio.run(team.close_seat(boss, did, keep=True))
    assert out["new_code"] == "RXE-AAAA-NEWW-NEWW" and asked[0]["action"] == "replace"


def test_no_internet_closes_it_later(pair, monkeypatch):
    boss, _, did, asked = pair
    ok = team.SEAT_WEBSITE

    async def down(body): raise OSError("offline")
    monkeypatch.setattr(team, "SEAT_WEBSITE", down)
    assert "as soon as I can" in asyncio.run(team.close_seat(boss, did))["message"]
    assert team.team_view(boss)["closing"] == ["Sam Lee"] and len(team.team_view(boss)["people"]) == 1
    monkeypatch.setattr(team, "SEAT_WEBSITE", ok)
    asyncio.run(team.finish_closing(boss))
    assert len(asked) == 1 and team.team_view(boss)["closing"] == []


def test_nobody_else_can_lock_an_employee(pair, monkeypatch):
    _, emp, _, _ = pair

    async def liar(db, path, body, **k): return 410, {"removed": True, "sig": "0" * 64}
    monkeypatch.setattr(team, "owner_post", liar)
    asyncio.run(team.report(emp, force=True))
    assert team.info(emp)["role"] == "employee" and not team.needs_seat(emp)


def test_a_seat_is_asked_about_only_after_a_week_alone(pair, monkeypatch):
    _, emp, _, _ = pair
    asked = []

    async def closed(body):
        asked.append(body)
        return 200, {"ok": True, "open": False}
    monkeypatch.setattr(team, "SEAT_WEBSITE", closed)
    e = team.info(emp); e["last_report"] = team.time.time() - 86400; team._save(emp, e)
    assert asyncio.run(team.seat_still_open(emp)) and not asked
    e = team.info(emp); e["last_report"] = team.time.time() - 8 * 86400; team._save(emp, e)
    assert not asyncio.run(team.seat_still_open(emp)) and asked[0]["action"] == "check"
    assert asyncio.run(team.seat_still_open(emp)) and len(asked) == 1  # at most once a day
