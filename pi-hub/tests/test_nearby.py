"""Ask to join: a new Roxxe on the Wi-Fi asks, the manager says yes, and it connects with nothing to type."""
import asyncio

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

    async def join(db, addr):
        c = team.info(db)
        st, got = team.owner_join(boss, "10.0.0.5", {"code": c["join_code"], "name": c["your_name"], "job_role": c["job_role"], "seat_code": c["seat_code"]})
        assert st == 200
        c.update({"joined": True, "device_id": got["device_id"], "token": got["token"]})
        team._save(db, c)
        return True, "You're on the Sweet Crumbs team."
    monkeypatch.setattr(nearby, "POST", post)
    monkeypatch.setattr(team, "join", join)
    monkeypatch.setattr(nearby, "_asks", {})
    monkeypatch.setattr(nearby, "_near", {"here": {"name": "Sweet Crumbs", "addr": "10.0.0.2:1"}})
    monkeypatch.setattr(nearby, "_mine", {"state": "none"})
    real = nearby._wait
    monkeypatch.setattr(nearby, "_wait", lambda db, me, after: real(db, me, after, every=0.01))
    return boss, emp, sent


async def _until(state):
    for _ in range(300):
        if nearby.state()["state"] == state:
            return
        await asyncio.sleep(0.01)
    raise AssertionError(nearby.state())


def test_ask_and_yes_connects_without_a_code(wifi):
    boss, emp, sent = wifi

    async def go():
        st = await nearby.ask(emp, "here", "Sam Lee", "Sales")
        [x] = nearby.asking()
        assert x["name"] == "Sam Lee" and x["number"] == st["number"] and len(x["number"]) == 4
        out = await nearby.answer(boss, x["id"], True)
        assert "Sam Lee" in out["message"]
        await _until("joined")
    asyncio.run(go())
    c = team.info(emp)
    assert c["role"] == "employee" and c["joined"] and nearby.asking() == []
    assert c["seat_code"] not in repr(sent)  # the code never travels in the open


def test_no_and_cancel(wifi):
    boss, emp, _ = wifi

    async def go():
        await nearby.ask(emp, "here", "Sam")
        await nearby.answer(boss, nearby.asking()[0]["id"], False)
        await _until("declined")
        assert not team.info(emp).get("role")
        await nearby.ask(emp, "here", "Sam")
        await nearby.cancel()
        assert nearby.asking() == [] and nearby.state()["state"] == "none"
    asyncio.run(go())


def test_yes_twice_makes_one_seat_and_old_requests_are_refused(wifi, site):  # noqa: F811
    boss, emp, _ = wifi

    async def go():
        await nearby.ask(emp, "here", "Sam")
        i, before = nearby.asking()[0]["id"], len(site.seats)
        got = await asyncio.gather(nearby.answer(boss, i, True), nearby.answer(boss, i, True), return_exceptions=True)
        assert sum(isinstance(g, ValueError) for g in got) == 1 and len(site.seats) == before + 1
        await _until("joined")
        with pytest.raises(ValueError):
            await nearby.answer(boss, "nope", True)
    asyncio.run(go())


def test_early_code_can_be_typed_then(wifi, site):  # noqa: F811
    boss, emp, _ = wifi
    site.older = True

    async def go():
        await nearby.ask(emp, "here", "Sam")
        i = nearby.asking()[0]["id"]
        assert (await nearby.answer(boss, i, True))["need_early"] and nearby.asking()
        await nearby.answer(boss, i, True, "employee", "pretend-code")
        await _until("joined")
    asyncio.run(go())


def test_strangers_cant_flood_or_peek(wifi):
    boss, emp, _ = wifi
    _k, pub = nearby._pair()
    ask = {"action": "ask", "name": "X", "seal": nearby._seal(pub)}
    got = [nearby.door(boss, "10.0.0.9", ask) for _ in range(4)]
    assert [g[0] for g in got] == [200, 200, 200, 429]
    assert nearby.door(boss, "10.0.0.9", {"action": "look", "id": got[0][1]["id"], "token": "wrong"})[0] == 410
    assert nearby.door(boss, "10.0.0.8", {**ask, "seal": "junk"})[0] == 400
    one = {"id": got[1][1]["id"], "token": got[1][1]["token"]}
    assert nearby.asking() == []  # nothing shows until their half of the lock matches its seal
    assert nearby.door(boss, "10.0.0.9", {"action": "show", **one, "pub": nearby._pair()[1]})[0] == 400
    assert nearby.door(emp, "10.0.0.8", ask)[0] == 404  # only a manager's Roxxe answers
