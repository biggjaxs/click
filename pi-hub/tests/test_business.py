"""Roxxe for Business: business mode hides personal features (never deletes them), company setup, signed licenses,
the Control Center, and an owner and an employee really talking over the network."""
import asyncio
import json
import time

import pytest

from app import ailicense, business, team


def _db(tmp_path, name):
    from app.db import Database

    return Database(tmp_path / f"{name}.db", "ab" * 32)


# ------------------------------------------------------------------------------------------------ business mode
def test_hidden_features_are_caught_and_work_ones_are_not(db):
    for text, key in {"play drake": "music", "play some music for focusing": "music", "next song": "music",
                      "help me with my homework": "homework", "find a coupon code for this": "shopping",
                      "apply to 5 marketing jobs": "jobs", "open my fortune cookie": "fortune",
                      "draw a cat in space": "images", "make an image of a sunset": "images",
                      "find 20 youtubers who make fitness videos": "youtubers",
                      "what was the link i copied": "history"}.items():
        assert business.which(text) == key, text
        assert business.gate(db, text) is None, text  # every feature is on by default
        business.set_extra(db, key, False)  # the owner can switch one off
        assert "turned off in Roxxe for Business" in business.gate(db, text)[0], text
        business.set_extra(db, key, True)
    for text in ["play the training video", "write an email to my team about friday", "summarize this pdf",
                 "remind me to call the supplier at 3", "make a spreadsheet of my invoices", "what's on my screen",
                 "start my AI license", "turn off the music", "open safari"]:
        assert business.gate(db, text) is None, text


def test_switches_bring_features_back(db):
    assert business.hidden(db) == []  # all on by default
    business.gate(db, "turn off the music feature")
    assert business.hidden(db) == ["music"] and business.gate(db, "play drake")
    msg, changed = business.gate(db, "turn on the music feature")
    assert changed and "Music is on" in msg
    assert business.gate(db, "play drake") is None
    assert "music" not in business.hidden(db)
    business.gate(db, "disable music")
    assert business.gate(db, "play drake")
    business.gate(db, "turn off business mode")
    assert business.hidden(db) == [] and business.gate(db, "draw a cat") is None
    assert business.patterns(db) == []
    business.gate(db, "turn on business mode")
    assert business.patterns(db) == [business.HIDDEN["music"][2]]


# ------------------------------------------------------------------------------------------- company and licenses
def test_join_codes():
    code = team.make_code("Sweet Crumbs Bakery!")
    assert code.startswith("SWEETCRU-") and len(code) == 18
    assert team.normalize(" sweetcru-abcd efgh ") == "SWEETCRUABCDEFGH"
    assert team.code_id(code) == team.code_id(code.lower().replace("-", " "))


def test_owner_sees_team_and_checks_license_files(tmp_path):
    owner, emp = _db(tmp_path, "owner"), _db(tmp_path, "emp")
    c = team.setup_owner(owner, "Sweet Crumbs", "Maya Lopez")
    assert "secret" not in team.public(owner) and team.public(owner)["join_code"] == c["join_code"]
    assert team.owner_join(owner, "1.2.3.4", {"code": "WRONG-CODE", "name": "X"})[0] == 403
    code, joined = team.owner_join(owner, "1.2.3.4", {"code": c["join_code"].lower(), "name": "Sam Lee",
                                                      "job_role": "Sales"})
    assert code == 200 and joined["company_name"] == "Sweet Crumbs"

    # the employee's Roxxe stores what it got back, then earns a license
    team.setup_employee(emp, c["join_code"], "Sam Lee", "Sales")
    e = team.info(emp)
    e.update({"joined": True, "device_id": joined["device_id"], "token": joined["token"],
              "company_id": joined["company_id"], "owner_address": "x"})
    emp.set_setting(team.KEY, e)
    now = time.time()
    emp.set_setting(ailicense.KEY, {"license": {"name": "Sam Lee", "number": "AIL-2026-000123", "issued": now,
                                                "expires": now + 365 * 86400, "quiz": 9, "practical": 10}})
    f = team.license_file(emp)
    ok, msg = team.verify_file(owner, json.loads(json.dumps(f)))
    assert ok and "Sam Lee" in msg
    view = team.team_view(owner)
    sam = [p for p in view["people"] if p["name"] == "Sam Lee"][0]
    assert sam["status"] == "licensed" and sam["verified"]

    forged = json.loads(json.dumps(f))
    forged["payload"]["quiz"] = 10
    assert team.verify_file(owner, forged) == (False, "This license file has been changed since it was made, so it "
                                                      "can't be trusted.")
    other = team.setup_owner(_db(tmp_path, "other"), "Other Co", "Bo")
    assert other  # a license from another company isn't accepted
    f2 = json.loads(json.dumps(f))
    f2["payload"]["company_id"] = "nope"
    assert not team.verify_file(owner, f2)[0]

    assert team.owner_report(owner, "Bearer wrong", {"device_id": joined["device_id"]})[0] == 403
    assert team.remove_member(owner, joined["device_id"])
    assert len(team.team_view(owner)["people"]) == 1  # just the owner


def test_wrong_codes_are_slowed_down(tmp_path):
    owner = _db(tmp_path, "o")
    team.setup_owner(owner, "Acme", "Al")
    for _ in range(10):
        team.owner_join(owner, "9.9.9.9", {"code": "NOPE-NOPE-NOPE", "name": "x"})
    assert team.owner_join(owner, "9.9.9.9", {"code": team.info(owner)["join_code"], "name": "x"})[0] == 429


def test_status_words():
    now = time.time()
    lic = {"number": "n", "issued": now, "quiz": 9, "practical": 9}
    assert team.status_of({}, now)[0] == "not_started"
    assert team.status_of({"stage": "between", "lesson": 3, "lessons_total": 6}, now)[1] == "Lesson 3 of 6"
    assert team.status_of({"stage": "quiz"}, now)[0] == "test"
    assert team.status_of({"license": {**lic, "expires": now + 10 * 86400}}, now) == ("expiring", "Expires in 10 days")
    assert team.status_of({"license": {**lic, "expires": now - 86400}}, now)[0] == "expired"


def test_renewal_reminder_once_a_day(db):
    now = time.time()
    db.set_setting(ailicense.KEY, {"license": {"name": "A", "number": "n", "issued": now, "expires": now + 20 * 86400,
                                               "quiz": 9, "practical": 9}})
    card = team.reminder(db, now)
    assert card and "20 days" in card["say"] and card["question"] == "renew my AI license"
    assert team.reminder(db, now) is None  # not again today
    db.set_setting(ailicense.KEY, {"license": {"name": "A", "number": "n", "issued": now, "expires": now + 90 * 86400,
                                               "quiz": 9, "practical": 9}})
    db.set_setting("license_reminded", "")
    assert team.reminder(db, now) is None


def test_course_skips_the_name_for_a_company_member(db):
    team.setup_employee(db, "ACME-ABCD-EFGH", "Sam Lee", "Sales")

    class O:
        class deps:
            pass
    O.deps.db = db

    async def send(ev):
        pass
    r = asyncio.run(ailicense.handle(O(), "start my AI license", send, 1))
    assert "Welcome to your AI License, Sam" in r and "Lesson 1 of 6" in r


# ------------------------------------------------------------------------------- the real office-network link
def test_employee_joins_owner_over_the_network(tmp_path, monkeypatch):
    monkeypatch.setattr(team, "TEAM_PORT", 47498)  # not the real one: a Roxxe on this Mac may already have it open
    owner, emp = _db(tmp_path, "owner2"), _db(tmp_path, "emp2")
    c = team.setup_owner(owner, "Sweet Crumbs", "Maya Lopez")
    team.setup_employee(emp, c["join_code"], "Sam Lee", "Customer service")
    server = team.TeamServer(owner)
    server._announce = _no_announce  # the Wi-Fi announcement has its own test below

    async def go():
        await server.start()
        try:
            await asyncio.sleep(0.6)
            ok, msg = await team.join(emp, f"127.0.0.1:{team.TEAM_PORT}")
            assert ok, msg
            emp.set_setting(ailicense.KEY, {"stage": "between", "lesson": 2, "done": [0, 1, 2]})
            assert await team.report(emp)
            now = time.time()
            emp.set_setting(ailicense.KEY, {"license": {"name": "Sam Lee", "number": "AIL-2026-000777", "issued": now,
                                                        "expires": now + 365 * 86400, "quiz": 10, "practical": 11}})
            assert await team.report(emp)
        finally:
            await server.stop()
    asyncio.run(go())
    sam = [p for p in team.team_view(owner)["people"] if p["name"] == "Sam Lee"][0]
    assert sam["status"] == "licensed" and sam["verified"] and sam["job_role"] == "Customer service"
    assert sam["progress"]["license"]["number"] == "AIL-2026-000777"
    assert "token" not in json.dumps(team.public(emp))


async def _no_announce():
    return None


@pytest.mark.skipif(True, reason="needs the Mac's network (mDNS); run by hand: pytest -k wifi --runxfail")
def test_wifi_finds_the_owner(tmp_path):
    owner = _db(tmp_path, "o3")
    c = team.setup_owner(owner, "Acme", "Al")
    server = team.TeamServer(owner)

    async def go():
        await server.start()
        try:
            return await team.find_owner(c["join_code"], 6)
        finally:
            await server.stop()
    assert asyncio.run(go()).endswith(f":{team.TEAM_PORT}")


# ------------------------------------------------------------------- the owner's journey and the kickoff call
def test_call_code_matches_the_founders_tool(tmp_path):
    import importlib.util
    from pathlib import Path

    spec = importlib.util.spec_from_file_location("cc", Path(__file__).resolve().parents[2] / "tools" / "call_code.py")
    cc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cc)
    owner = _db(tmp_path, "cc")
    c = team.setup_owner(owner, "Sweet Crumbs", "Maya")
    assert cc.call_code(c["join_code"]) == team.call_code(c["join_code"]) and len(team.call_code("X")) == 6
    assert not team.confirm_call(owner, "WRONG1")[0]
    assert team.confirm_call(owner, cc.call_code(c["join_code"]).lower())[0]
    assert team.call_state(owner)["done"]


def test_journey_to_ai_certified_business(tmp_path):
    owner = _db(tmp_path, "j")
    c = team.setup_owner(owner, "Sweet Crumbs", "Maya")
    j = team.journey(owner)
    assert [s["key"] for s in j["steps"]] == ["setup", "call", "invite", "team"] and not j["certified"]
    team.confirm_call(owner, team.call_code(c["join_code"]))
    now = time.time()
    lic = {"number": "n", "issued": now, "expires": now + 300 * 86400, "quiz": 9, "practical": 10}
    owner.set_setting(ailicense.KEY, {"license": {"name": "Maya", **lic}})
    assert not team.journey(owner)["certified"]  # nobody invited yet
    _, joined = team.owner_join(owner, "1.1.1.1", {"code": c["join_code"], "name": "Sam"})
    assert team.journey(owner)["steps"][-1]["note"] == "0 of 1 licensed"  # managers don't take the course
    team.owner_report(owner, "Bearer " + joined["token"], {"device_id": joined["device_id"], "progress": {"license": lic}})
    j = team.journey(owner)
    assert j["certified"] and j["certified_number"].startswith("RXB-")
    assert "Sweet Crumbs" in team.company_certificate_html(owner) and "Sam" in team.company_certificate_html(owner)
    team.owner_join(owner, "1.1.1.1", {"code": c["join_code"], "name": "New Hire"})
    assert not team.journey(owner)["certified"]  # a new person: certified again once they're licensed


def test_booking_link_only_https(db, monkeypatch):
    monkeypatch.delenv("ROXXE_BOOKING_URL", raising=False)
    assert team.booking_url(db) == ""
    db.set_setting("booking_url", "javascript:alert(1)")
    assert team.booking_url(db) == ""
    db.set_setting("booking_url", "https://cal.example.com/roxxe-kickoff")
    assert team.booking_url(db) == "https://cal.example.com/roxxe-kickoff"
