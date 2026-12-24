"""Nearby: a new Roxxe on its setup screen shows up for the manager, who types its number, and it joins by itself."""
import asyncio
import time

import pytest

from app import nearby, team
from test_invites import _db, site  # noqa: F401


@pytest.fixture
def wifi(tmp_path, site, monkeypatch):  # noqa: F811
    boss, emp = _db(tmp_path, "boss"), _db(tmp_path, "emp")
    asyncio.run(team.start_early(boss, "pretend-code", "Sweet Crumbs", "Maya"))
    sent = []

    async def post(addr, body):
        got = nearby.door(boss, "10.0.0.5", body)
        sent.append((body, got))
        return got

    async def look():
        return [{"id": "c1", "name": "Sweet Crumbs", "by": "Maya", "addr": "10.0.0.2:1"}]

    async def join(db, addr):
        c = team.info(db)
        st, got = team.owner_join(boss, "10.0.0.5", {"code": c["join_code"], "name": c["your_name"], "job_role": c["job_role"], "seat_code": c["seat_code"]})
        assert st == 200
        c.update({"joined": True, "device_id": got["device_id"], "token": got["token"]})
        team._save(db, c)
        return True, "You're on the Sweet Crumbs team."
    for k, v in {"POST": post, "LOOK": look, "EVERY": 0.01, "_asks": {}, "_spent": {}, "_lines": {}, "_me": {"state": "none"}, "_task": None}.items():
        monkeypatch.setattr(nearby, k, v)
    monkeypatch.setattr(team, "join", join)
    return boss, emp, sent


async def _until(cond, what=""):
    for _ in range(400):
        if cond():
            return
        await asyncio.sleep(0.01)
    raise AssertionError((what, nearby.state()))


async def _shows_up(emp, name=""):
    nearby.here(emp, name)
    await _until(nearby.asking, "shows up")
    return nearby.asking()[0]


def _other(n):
    return f"{(int(n) + 1) % 10000:04d}"


def test_the_number_is_all_it_takes(wifi):
    boss, emp, sent = wifi

    async def go():
        x = await _shows_up(emp)
        n = nearby.state()["number"]
        assert len(n) == 4 and x["here"] and not x["number"]  # the manager has to read it off the other screen
        assert nearby.state()["near"] == [{"name": "Sweet Crumbs", "by": "Maya"}]
        assert "joining" in (await nearby.answer(boss, x["id"], True, number=n, name="Sam Lee"))["message"]
        await _until(lambda: nearby.state()["state"] == "joined", "joined")
        return n
    n = asyncio.run(go())
    c = team.info(emp)
    assert c["role"] == "employee" and c["joined"] and c["your_name"] == "Sam Lee" and nearby.asking() == []
    assert c["seat_code"] not in repr(sent) and n not in [v for b, g in sent for v in (*b.values(), *g[1].values())]


def test_a_wrong_number_adds_nobody_and_makes_a_new_one(wifi, site):  # noqa: F811
    boss, emp, _ = wifi

    async def go():
        x, seats = await _shows_up(emp), len(site.seats)
        n = nearby.state()["number"]
        bad = _other(n)
        with pytest.raises(ValueError, match="isn't the number"):
            await nearby.answer(boss, x["id"], True, number=bad, name="Sam")
        assert nearby._lines["c1"]["wrong"] == 1
        assert len(site.seats) == seats and not team.info(emp).get("role")
        with pytest.raises(ValueError, match="didn't work before"):
            await nearby.answer(boss, x["id"], True, number=bad, name="Sam")
        for number, name, why in (("12", "Sam", "4-digit"), ("1234", "", "name")):
            with pytest.raises(ValueError, match=why):
                await nearby.answer(boss, x["id"], True, number=number, name=name)
        nearby._spent.clear()
        await nearby.answer(boss, x["id"], True, number=nearby.state()["number"], name="Sam")
        await _until(lambda: nearby.state()["state"] == "joined", "joined")
    asyncio.run(go())


def test_a_company_that_skips_the_number_gets_nobody(wifi):
    boss, emp, _ = wifi

    async def go():
        x = nearby._asks[(await _shows_up(emp))["id"]]
        x.update(state="invited", box=nearby._lock(x["key"], '{"code": "RXE-SWET-BBBB-0001", "name": "Sam"}'))
        await asyncio.sleep(0.2)
        assert not team.info(emp).get("role") and nearby.state()["state"] == "here"
    asyncio.run(go())


def test_early_code_is_asked_after_the_number_and_only_then(wifi, site):  # noqa: F811
    boss, emp, _ = wifi
    site.older = True

    async def go():
        x = await _shows_up(emp)
        n = nearby.state()["number"]
        assert (await nearby.answer(boss, x["id"], True, number=n, name="Sam"))["need_early"]
        await nearby.answer(boss, x["id"], True, early_code="pretend-code", number=n, name="Sam")
        await _until(lambda: nearby.state()["state"] == "joined", "joined")
    asyncio.run(go())


def test_closing_the_setup_screen_takes_them_off_the_list(wifi, monkeypatch):
    boss, emp, _ = wifi

    async def go():
        await _shows_up(emp)
        monkeypatch.setitem(nearby._me, "seen", time.time() - 60)
        await _until(lambda: not nearby.asking() and nearby.state()["state"] == "none", "gone")
    asyncio.run(go())


def test_someone_who_is_set_up_is_never_shown(wifi):
    boss, _, sent = wifi

    async def go():
        nearby.here(boss)
        await asyncio.sleep(0.1)
    asyncio.run(go())
    assert not sent and nearby._task is None


def test_strangers_cant_flood_or_peek(wifi):
    boss, emp, _ = wifi
    _k, pub = nearby._pair()
    ask = {"action": "here", "computer": "X", "seal": nearby._seal(pub)}
    got = [nearby.door(boss, "10.0.0.9", ask) for _ in range(4)]
    assert [g[0] for g in got] == [200, 200, 200, 429]
    assert nearby.door(boss, "10.0.0.9", {"action": "look", "id": got[0][1]["id"], "token": "wrong"})[0] == 410
    assert nearby.door(boss, "10.0.0.8", {**ask, "seal": "junk"})[0] == 400
    one = {"id": got[1][1]["id"], "token": got[1][1]["token"]}
    assert nearby.asking() == []  # nothing shows until their half of the lock matches its seal
    assert nearby.door(boss, "10.0.0.9", {"action": "seal", "proof": "x", **one})[0] == 409  # nothing to guess at
    assert nearby.door(boss, "10.0.0.9", {"action": "show", **one, "pub": nearby._pair()[1]})[0] == 400
    assert nearby.door(emp, "10.0.0.8", ask)[0] == 404  # only a manager's Roxxe answers


def test_build_97_can_still_ask(wifi):
    boss, _, _ = wifi
    k, pub = nearby._pair()
    _, got = nearby.door(boss, "10.0.0.9", {"action": "ask", "name": "Old", "seal": nearby._seal(pub)})
    me = {"id": got["id"], "token": got["token"]}
    nearby.door(boss, "10.0.0.9", {"action": "show", "pub": pub, **me})
    [x] = nearby.asking()
    assert x["number"] == nearby._number(pub, got["pub"]) and not x["here"]
    asyncio.run(nearby.answer(boss, x["id"], True))
    _, out = nearby.door(boss, "10.0.0.9", {"action": "look", **me})
    assert out["state"] == "invited" and nearby._open(nearby._key(k, got["pub"]), out["box"]).startswith("RXE-")
