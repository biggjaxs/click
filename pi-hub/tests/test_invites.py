"""A manager starts with an early access code and invites people from inside Roxxe; the invite connects them."""
import asyncio

import pytest

from app import team

run = asyncio.run


def _db(tmp_path, name):
    from app.db import Database

    d = Database(tmp_path / f"{name}.db", "ab" * 32)
    d.set_setting("business_mode", True)
    return d


@pytest.fixture
def site(monkeypatch):
    """A pretend website that keeps seats like the real one."""
    seats, asked = {}, []

    async def invites(b):
        asked.append(b)
        if b["action"] == "start":
            if b["early_code"] != "pretend-code":
                return 403, {"ok": False, "error": "That early access code isn't right. Check it and try again."}
            seats["RXM-SWET-AAAA-AAAA"] = {"seat": "manager", "member": False, "name": ""}
            return 200, {"ok": True, "code": "RXM-SWET-AAAA-AAAA", "seat": "manager", "team_code": "SWEET-AAAA-BBBB"}
        if b["action"] == "cancel":
            return (409, {"error": "They've already joined."}) if seats[b["code"]].get("used") else (200, {"ok": True})
        if site.older and not b["early_code"]:
            return 403, {"ok": False, "need_early": True, "error": "Type your early access code."}
        code = f"RX{'M' if b['seat'] == 'manager' else 'E'}-SWET-BBBB-{len(seats):04d}"
        seats[code] = {"seat": b["seat"], "member": True, "name": b["name"]}
        return 200, {"ok": True, "code": code, "seat": b["seat"], "link": f"https://roxxe.online/join/#{code}"}

    async def activate(code, device):
        x = seats[team.pretty_seat(code)]
        x["used"] = True
        return {"ok": True, **x, "company": "Sweet Crumbs", "team_code": "SWEET-AAAA-BBBB"}
    site.older, site.asked, site.seats = False, asked, seats
    monkeypatch.setattr(team, "INVITE_WEBSITE", invites)
    monkeypatch.setattr(team, "ASK_WEBSITE", activate)
    monkeypatch.setattr(team, "_checked", {})
    return site


def _join(boss, db, code, name="Sam Lee", role="Other"):
    team.activate_seat(db, code, run(team.check_seat(db, code)), name, role)
    c = team.info(db)
    st, got = team.owner_join(boss, "ip", {"code": c["join_code"], "name": name, "job_role": c["job_role"], "seat_code": c["seat_code"]})
    assert st == 200
    c.update({"joined": True, "device_id": got["device_id"], "token": got["token"]})
    team._save(db, c)
    return got["device_id"]


def test_the_early_access_code_starts_a_company(tmp_path, site):
    db = _db(tmp_path, "boss")
    with pytest.raises(ValueError, match="early access code first"):
        run(team.start_early(db, " ", "Sweet Crumbs", "Maya"))
    with pytest.raises(ValueError, match="company's name"):
        run(team.start_early(db, "pretend-code", "", "Maya"))
    with pytest.raises(ValueError, match="isn't right"):
        run(team.start_early(db, "nope", "Sweet Crumbs", "Maya"))
    assert team.needs_seat(db) and not team.info(db).get("role")
    run(team.start_early(db, "pretend-code", "Sweet Crumbs", "Maya"))
    c = team.info(db)
    assert c["role"] == "owner" and c["join_code"] == "SWEET-AAAA-BBBB" and not team.needs_seat(db) and team.can_invite(db)
    with pytest.raises(ValueError, match="already"):
        run(team.start_early(db, "pretend-code", "Other", "Maya"))


def test_an_invited_employee_joins_the_team(tmp_path, site):
    boss, emp = _db(tmp_path, "boss"), _db(tmp_path, "emp")
    run(team.start_early(boss, "pretend-code", "Sweet Crumbs", "Maya"))
    with pytest.raises(ValueError, match="name"):
        run(team.invite(boss, "employee", " "))
    x = run(team.invite(boss, "employee", "Sam Lee"))["invite"]
    assert site.asked[-1]["manager_code"] == "RXM-SWET-AAAA-AAAA" and [i["name"] for i in team.team_view(boss)["invites"]] == ["Sam Lee"]
    seat = run(team.check_seat(emp, team.seat_in(x["link"])))
    assert seat["name"] == "Sam Lee" and seat["company"] == "Sweet Crumbs" and seat["member"]
    _join(boss, emp, x["code"])
    assert team.info(emp)["role"] == "employee" and not team.can_invite(emp) and team.invites(boss) == []  # joined: off the list
    with pytest.raises(ValueError, match="Only managers"):
        run(team.invite(emp, "employee", "Pal"))


def test_an_invited_manager_is_on_the_team_and_can_invite(tmp_path, site):
    boss, lead = _db(tmp_path, "boss"), _db(tmp_path, "lead")
    run(team.start_early(boss, "pretend-code", "Sweet Crumbs", "Maya"))
    x = run(team.invite(boss, "manager", "Alex"))["invite"]
    did = _join(boss, lead, x["code"], "Alex")
    c = team.info(lead)
    assert c["role"] == "employee" and c["seat"] == "manager" and c["job_role"] == "Owner or manager" and team.public(lead)["can_invite"]
    assert run(team.invite(lead, "employee", "Kim"))["invite"]["code"].startswith("RXE")
    assert team.owner_report(boss, "Bearer " + c["token"], {"device_id": did, "name": "Alex", "seat_code": x["code"]})[0] == 200
    assert team.info(boss)["members"][did]["seat_code"] == x["code"]
    assert run(team.check_seat(lead, x["code"]))["member"]  # signing back in with the same code
    with pytest.raises(ValueError, match="already runs one"):
        run(team.check_seat(boss, x["code"]))
    with pytest.raises(ValueError, match="started a company"):
        run(team.check_seat(lead, "RXM-SWET-AAAA-AAAA"))


def test_a_company_from_before_types_the_early_code_once(tmp_path, site):
    boss = _db(tmp_path, "boss")
    run(team.start_early(boss, "pretend-code", "Sweet Crumbs", "Maya"))
    site.older = True
    assert run(team.invite(boss, "employee", "Sam")) == {"need_early": True, "message": ""} and not team.invites(boss)
    assert run(team.invite(boss, "employee", "Sam", "pretend-code"))["invite"]["name"] == "Sam"


def test_a_code_the_website_never_saw_brings_its_company(tmp_path, site):
    boss = _db(tmp_path, "boss")
    team.setup_owner(boss, "Sweet Crumbs", "Maya")  # set up before the website had a list of codes
    c = team.info(boss)
    c.update(seat="manager", seat_code="RXM-OLDD-AAAA-AAAA")
    team._save(boss, c)
    site.older = True
    assert run(team.invite(boss, "employee", "Sam"))["need_early"] and "team_code" not in site.asked[-1]
    assert run(team.invite(boss, "employee", "Sam", "pretend-code"))["invite"]
    a = site.asked[-1]
    assert (a["company"], a["team_code"], a["company_id"]) == ("Sweet Crumbs", c["join_code"], c["company_id"])
    assert team.info(boss)["seat_code"] == "RXM-OLDD-AAAA-AAAA" and team.info(boss)["join_code"] == c["join_code"]


def test_cancel_and_email(tmp_path, site):
    boss = _db(tmp_path, "boss")
    run(team.start_early(boss, "pretend-code", "Sweet Crumbs", "Maya"))
    x = run(team.invite(boss, "employee", "Sam Lee"))["invite"]
    mail = team.invite_email(boss, x)
    assert mail["skill"] == "email_draft" and x["link"] in mail["text"] and "Hi Sam" in mail["text"] and "Sweet Crumbs" in mail["subject"]
    assert "canceled" in run(team.cancel_invite(boss, x["code"])) and team.invites(boss) == []
    with pytest.raises(ValueError, match="isn't on your list"):
        run(team.cancel_invite(boss, x["code"]))


def test_links_that_are_invites():
    c = "RXE-AAAA-BBBB-CCCC"
    for t in (c, f"roxxe://seat/{c}", f"https://roxxe.online/join/#{c}", f"https://windows--roxxe-ai.netlify.app/join/#{c}"):
        assert team.seat_in(t) == c
    for t in (f"https://evil.example/join/#{c}", f"see {c}", ""):
        assert not team.seat_in(t)


def test_the_test_copy_is_only_asked_when_the_site_is_older(monkeypatch):
    import httpx

    got, answers = [], {}

    class Site:
        def __init__(self, *a, **k): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False
        async def post(self, url, json):
            got.append(url)
            return httpx.Response(*answers["preview" if url.startswith(team.PREVIEW) else "live"][:1], json=answers["preview" if url.startswith(team.PREVIEW) else "live"][1])
    monkeypatch.setattr(httpx, "AsyncClient", Site)
    monkeypatch.setattr(team, "PREVIEW", "https://copy.test")
    answers.update(live=(404, {}), preview=(200, {"ok": True}))
    assert run(team._invite_website({})) == (200, {"ok": True}) and len(got) == 2
    answers.update(live=(403, {"error": "no"}))
    got.clear()
    assert run(team._invite_website({}))[0] == 403 and len(got) == 1
    answers.update(live=(200, {"ok": True, "seat": "manager"}), preview=(200, {"ok": True, "seat": "manager", "member": True}))
    assert run(team._ask_website("RXMAAAABBBBCCCC", "d"))["member"]
