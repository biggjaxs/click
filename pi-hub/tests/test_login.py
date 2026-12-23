"""Email and password sign-in on this Mac: only a hash is kept, and a signed-out Roxxe hands nothing over."""
import asyncio

import pytest
from fastapi.testclient import TestClient

from app import login, main, team


@pytest.fixture
def db(tmp_path):
    from app.db import Database

    d = Database(tmp_path / "l.db", "ab" * 32)
    d.set_setting("business_mode", True)
    code = team.make_seat("manager", "K7QX")
    team.activate_seat(d, code, asyncio.run(team.check_seat(d, code)), "Maya Lopez", company="Sweet Crumbs")
    d.code = code
    login._misses.clear()
    return d


def test_create_sign_out_and_back_in(db):
    assert login.wanted(db) and not login.locked(db)
    for bad in ("short", "aaaaaaaaaa", "password"):
        with pytest.raises(ValueError):
            login.create(db, "maya@example.com", bad)
    with pytest.raises(ValueError):
        login.create(db, "", "blue oven door")
    login.create(db, "maya@example.com", "blue oven door")
    assert "blue oven" not in str(db.get_setting(login.KEY)) and not login.wanted(db) and not login.locked(db)
    login.sign_out(db)
    assert login.locked(db) and not team.needs_seat(db)  # the seat stays
    for e, p in (("maya@example.com", "wrong one"), ("sam@example.com", "blue oven door")):
        with pytest.raises(ValueError, match="isn't right"):
            login.sign_in(db, e, p)
    login.sign_in(db, " Maya@Example.com", "blue oven door")
    assert not login.locked(db)


def test_ask_every_time_and_forgotten_password(db):
    login.create(db, "maya@example.com", "blue oven door")
    login.ask_every_time(db, True)
    assert not login.locked(db)
    db.signed_in = False  # Roxxe was closed and opened again
    assert login.locked(db)
    with pytest.raises(ValueError):
        login.reset(db, "RXM-K7QX-AAAA-BBBB", "green oven door")
    login.reset(db, db.code.lower(), "green oven door")
    assert not login.locked(db)
    login.sign_out(db)
    login.sign_in(db, "maya@example.com", "green oven door")


def test_guessing_is_slowed_down(db):
    login.create(db, "maya@example.com", "blue oven door")
    login.sign_out(db)
    for _ in range(8):
        with pytest.raises(ValueError):
            login.sign_in(db, "maya@example.com", "nope nope")
    with pytest.raises(ValueError, match="Too many"):
        login.sign_in(db, "maya@example.com", "blue oven door")


def test_nothing_is_handed_over_while_signed_out(db, monkeypatch):
    class Fake:
        pass
    s = Fake()
    s.db = db
    monkeypatch.setattr(main, "services", s)
    login.create(db, "maya@example.com", "blue oven door")
    login.sign_out(db)
    c = TestClient(main.app)  # (no start-up: only the doors are tested)
    for path in ("/api/conversations", "/api/brain", "/api/account", "/api/rulebook", "/api/memory"):
        assert c.get(path).status_code == 423, path
    assert c.put("/api/settings", json={"tone": "casual"}).status_code == 423
    v = c.get("/api/company").json()
    assert v["locked"] and "company_name" not in v and "seat_code" not in v
    assert c.post("/api/signin", json={"action": "later"}).status_code == 423
    assert c.post("/api/signin", json={"action": "signin", "email": "maya@example.com", "password": "x"}).status_code == 400
    assert c.post("/api/signin", json={"action": "signin", "email": "maya@example.com", "password": "blue oven door"}).json()["locked"] is False
    assert c.get("/api/account").json()["login"]["login"]


def test_the_opening_screen_asks_every_time_and_takes_just_the_password(db):
    login.create(db, "maya@example.com", "three small words")
    assert not login.locked(db)
    db.signed_in = False  # Roxxe closed and opened again
    assert login.locked(db)
    with pytest.raises(ValueError):
        login.unlock(db, "not this one")
    assert login.locked(db)
    login.unlock(db, "three small words")
    assert not login.locked(db)
    login.ask_every_time(db, False)
    db.signed_in = False
    assert not login.locked(db)
