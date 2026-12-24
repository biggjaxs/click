"""An employee starts Roxxe over: it forgets everything, the manager is told and decides about the seat."""
import asyncio
import json

import pytest

from app import connectors, login, nearby, startover, team
from test_remove_person import pair  # noqa: F401

run = asyncio.run


@pytest.fixture
def keys(monkeypatch):
    kept = {"slack": "x", "google_refresh": "y", "microsoft_refresh": "z"}
    monkeypatch.setattr(connectors, "secret_get", lambda n: kept.get(n, ""))
    monkeypatch.setattr(connectors, "secret_del", lambda n: kept.pop(n, None))
    return kept


@pytest.fixture
def wifi(pair, monkeypatch, keys):  # noqa: F811
    boss, emp, did, asked = pair
    told = []
    monkeypatch.setattr(startover, "ON_LEFT", told.append)

    async def post(db, path, body, **k):
        assert path == "/team/left"
        return startover.door(boss, "Bearer " + team.info(db)["token"], body)
    monkeypatch.setattr(team, "owner_post", post)
    return boss, emp, asked, told


def test_it_needs_to_be_meant(wifi):
    boss, emp, *_ = wifi
    with pytest.raises(ValueError):
        startover.check(boss, words="START OVER")  # the manager who runs the company can't
    with pytest.raises(ValueError):
        startover.check(emp, words="yes")
    startover.check(emp, words="start over")
    login.create(emp, "sam@example.com", "three little words")
    with pytest.raises(ValueError):
        startover.check(emp, "wrong", "START OVER")
    startover.check(emp, "three little words", "START OVER")


def test_a_manager_who_is_alone_can_start_over(wifi, tmp_path):
    boss, *_ = wifi
    assert not startover.allowed(boss)
    c = team.info(boss); c["members"] = {}; team._save(boss, c)
    assert startover.allowed(boss)
    startover.check(boss, words="START OVER")
    assert run(startover.begin(boss, tmp_path)) and (tmp_path / "start-over").exists() and not (tmp_path / "goodbye.json").exists()


def test_the_manager_is_told_and_can_close_the_seat(wifi, tmp_path, keys):
    boss, emp, asked, told = wifi
    assert run(startover.begin(emp, tmp_path)) and told == ["Sam Lee"] and not keys
    assert (tmp_path / startover.MARK).exists() and not (tmp_path / startover.GOODBYE).exists()
    [x] = startover.left(boss)
    assert x["name"] == "Sam Lee" and "seat_code" not in x and not team.info(boss)["members"]
    out = run(startover.answer(boss, x["id"], True))
    assert "deleted" in out["message"] and asked[-1]["action"] == "delete" and startover.left(boss) == []


def test_keeping_the_seat_gives_the_same_seat_back(wifi, tmp_path):
    boss, emp, asked, _ = wifi
    run(startover.begin(emp, tmp_path))
    run(startover.answer(boss, startover.left(boss)[0]["id"], False))
    assert startover.left(boss) == [] and not asked
    assert run(startover.seat_again(boss, "Someone Else", "employee")) == ""
    assert run(startover.seat_again(boss, "sam lee", "employee")) == "RXE-AAAA-NEWW-NEWW" and asked[-1]["action"] == "replace"
    assert run(startover.seat_again(boss, "sam lee", "employee")) == ""  # only once


def test_a_manager_who_is_off_is_told_later(wifi, tmp_path, monkeypatch):
    boss, emp, _, told = wifi

    async def off(*a, **k):
        raise ConnectionError("off")
    monkeypatch.setattr(team, "owner_post", off)
    assert not run(startover.begin(emp, tmp_path)) and told == []
    g = json.loads((tmp_path / startover.GOODBYE).read_text())
    answers = [0, 200]

    async def send(got):
        a = answers.pop(0)
        if a == 200:
            startover.door(boss, "Bearer " + got["token"], got)
        return a
    monkeypatch.setattr(startover, "SEND", send)
    for _ in range(2):
        monkeypatch.setattr(startover, "_next_try", 0.0)
        run(startover.say_goodbye(tmp_path))
    assert told == ["Sam Lee"] and not (tmp_path / startover.GOODBYE).exists() and g["code"]


def test_a_stranger_cant_say_someone_left(wifi):
    boss, emp, _, told = wifi
    did = team.info(emp)["device_id"]
    assert startover.door(boss, "Bearer nope", {"device_id": did})[0] == 403 and not told
    assert startover.door(emp, "Bearer nope", {"device_id": did})[0] == 403
    assert nearby.asking() == []
