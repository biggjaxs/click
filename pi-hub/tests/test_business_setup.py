"""Ready-made setups by industry, the manager's company setup, business plugins, the Monday report and the locked
mailbox for remote employees."""
import asyncio
import datetime as dt

import pytest

from app import bizconnect, companybrain, connectors, industries, rulebook, team, teamrelay, weekly
from test_rulebook import _owner


class _Orch:
    def __init__(self, db, out="Hi! A deep clean of a 3 bedroom home starts at $180."):
        self.deps = type("D", (), {"db": db})()
        self.out = out

    async def _small_model(self, prompt, n=300, role="medium", fmt=None, show=None):
        return self.out


def test_every_industry_kit_is_complete():
    for key, k in industries.INDUSTRIES.items():
        assert k["name"] and k["icon"] and len(k["ask"]) >= 1 and k["quote"]
        if key != "other":
            assert len(k["rules"]) >= 3 and len(k["questions"]) >= 3
            m = k["module"]
            assert len(m["points"]) >= 3
            for q in m["quiz"]:
                assert 0 <= q["answer"] < len(q["choices"])


def test_a_starter_kit_adds_rules_training_and_questions_once(tmp_path):
    db = _owner(tmp_path)
    added = industries.apply(db, "cleaning")
    assert added["rules"] == len(industries.COMMON_RULES) + 4 and added["modules"] == 2 and added["questions"] == 4
    t = rulebook.training(db)
    assert t["state"] == "ready" and t["title"] == "Welcome to Sweet Crumbs" and t["modules"][0]["title"].startswith("A great clean")
    assert industries.current(db) == "cleaning"
    again = industries.apply(db, "cleaning")  # picking it again doesn't double anything
    assert again == {"rules": 0, "modules": 0, "questions": 0}
    with pytest.raises(ValueError):
        industries.apply(db, "spaceships")


def test_a_kit_keeps_the_managers_own_training(tmp_path):
    db = _owner(tmp_path)
    rulebook._save(db, training={"title": "Ours", "state": "ready", "modules": [{"id": 1, "title": "Mine", "points": [], "quiz": []}]})
    assert industries.apply(db, "salon")["modules"] == 0
    assert rulebook.training(db)["modules"][0]["title"] == "Mine"


def test_company_details_become_facts_and_tick_the_step(tmp_path):
    db = _owner(tmp_path)
    assert not industries.setup_state(db)["steps"]["details"]
    p = industries.save_profile(db, {"company_name": "Sweet Crumbs Bakery", "email": "hello@sweetcrumbs.test",
                                     "phone": "555-0100", "hours": "Tue-Sun 7am-3pm", "website": "sweetcrumbs.test"})
    assert p["website"] == "https://sweetcrumbs.test" and team.info(db)["company_name"] == "Sweet Crumbs Bakery"
    texts = [f["text"] for f in companybrain.facts(db, "owner")]
    assert "Customers can email us at hello@sweetcrumbs.test." in texts and "Our opening hours are Tue-Sun 7am-3pm." in texts
    assert industries.setup_state(db)["steps"]["details"]
    with pytest.raises(ValueError):
        industries.save_profile(db, {"email": "not an email"})


def test_only_the_manager_changes_company_details(tmp_path):
    from test_first_steps import _employee

    with pytest.raises(ValueError):
        industries.save_profile(_employee(tmp_path), {"phone": "555"})


def test_the_first_examples_use_the_business(tmp_path, monkeypatch):
    db = _owner(tmp_path)
    industries.apply(db, "cleaning")
    companybrain.add_fact(db, "offer", "A deep clean of a 3 bedroom home starts at $180.", src="website: /prices")
    w = asyncio.run(industries.wow(_Orch(db), db))
    assert w["question"] == industries.INDUSTRIES["cleaning"]["ask"][0]
    assert "$180" in w["reply"] and "Quote SAMPLE" in w["quote"] and w["quiz"]["choices"]
    assert int(db.get_setting("aitools_quote_n", 0) or 0) == 0  # the sample doesn't use up a quote number
    assert industries.setup_state(db)["steps"]["wow"]


def test_business_plugins_are_listed_and_checked():
    for cid in ("outlook", "outlook_cal", "quickbooks", "square", "shopify", "greviews"):
        assert cid in connectors.CONNECTORS
    assert connectors.check_token("shopify", "Shop-1.myshopify.com  shpat_" + "a1" * 16) == "shop-1.myshopify.com shpat_" + "a1" * 16
    with pytest.raises(connectors.ConnectError):
        connectors.check_token("square", "nope")
    assert connectors.check_token("square", "EAAA" + "x" * 50).startswith("EAAA")


def test_plugin_status_includes_sign_in_details(tmp_path):
    db = _owner(tmp_path)
    st = {c["id"]: c for c in connectors.status(db)}
    assert st["outlook"]["provider_name"] == "Microsoft" and not st["outlook"]["connected"]
    assert st["quickbooks"]["needs_secret"] and st["outlook"]["how"]
    assert not connectors.is_on(db, "outlook") and not connectors.is_on(db, "greviews")


def test_sign_in_links_use_the_providers_page():
    connectors.secret_set("microsoft_client_id", "11111111-2222-3333-4444-555555555555")
    try:
        url = bizconnect.auth_url("microsoft", "http://localhost:47390/oauth")
        assert url.startswith("https://login.microsoftonline.com/") and "code_challenge=" in url and "Mail.ReadWrite" in url
    finally:
        connectors.secret_del("microsoft_client_id")
    with pytest.raises(connectors.ConnectError):
        bizconnect.auth_url("quickbooks", "http://localhost/oauth")  # no app saved yet


def test_quickbooks_profit_and_loss_totals():
    rep = {"Rows": {"Row": [
        {"group": "Income", "Summary": {"ColData": [{"value": "Total Income"}, {"value": "5200.50"}]}},
        {"group": "Expenses", "Rows": {"Row": []}, "Summary": {"ColData": [{"value": "Total"}, {"value": "3100"}]}},
        {"group": "NetIncome", "Summary": {"ColData": [{"value": "Net"}, {"value": "2100.50"}]}}]}}
    assert bizconnect._pl_totals(rep) == {"income": 5200.5, "expenses": 3100.0, "net": 2100.5}


def test_the_monday_report(tmp_path):
    db = _owner(tmp_path)
    monday = dt.datetime(2026, 12, 21, 6, 0)
    assert not weekly.due(db, monday)  # not before 7am
    assert weekly.due(db, monday.replace(hour=9))
    r = weekly.report(db, {"square": {"week": 1234.5, "week_count": 40, "today": 0, "today_count": 0}})
    lines = weekly.lines(r)
    assert any("Square: $1,234 in sales" in ln or "Square: $1,235 in sales" in ln for ln in lines)
    assert any("employee codes" in ln for ln in lines)  # nobody on the team yet
    r["hours"], r["money"] = 9, 270
    assert weekly.headline(r) == "Roxxe saved your team 9 hours last week (about $270)."
    weekly.seen(db)
    assert not weekly.due(db)


def test_the_report_page_is_saved(tmp_path, monkeypatch):
    db = _owner(tmp_path)
    monkeypatch.setattr(weekly, "FOLDER", tmp_path / "Reports")
    path = weekly.save_page(weekly.report(db))
    assert "hours saved" in open(path).read()


def test_the_mailbox_is_locked_with_the_team_code():
    k = teamrelay.keys("SWEET-AB12-CD34")
    sealed = teamrelay.seal(k["enc"], {"name": "Sam", "said": "hello"})
    assert "Sam" not in sealed and teamrelay.unseal(k["enc"], sealed)["said"] == "hello"
    other = teamrelay.keys("OTHER-AB12-CD34")
    assert other["box"] != k["box"]
    with pytest.raises(Exception):
        teamrelay.unseal(other["enc"], sealed)
    assert "SWEET" not in k["box"] + k["auth"]


def test_a_remote_employee_reaches_the_manager_through_the_mailbox(tmp_path, monkeypatch):
    """An employee's request goes into the pretend mailbox; the manager's Roxxe answers it with its own team door."""
    import httpx

    owner = _owner(tmp_path)
    owner.set_setting(teamrelay.SETTING, True)
    join_code = team.info(owner)["join_code"]
    boxes: dict = {}

    async def site(k, op, **x):
        b = boxes.setdefault(k["box"], {"auth": k["auth"], "q": {}, "a": {}})
        assert b["auth"] == k["auth"]
        if op == "put":
            b["q" if x["kind"] == "req" else "a"][x["id"]] = x["data"]
            return {"ok": True}
        if op == "take_reqs":
            items = [{"id": i, "data": d} for i, d in b["q"].items()]
            b["q"].clear()
            return {"ok": True, "items": items}
        if op == "take_resp":
            return {"ok": True, "data": b["a"].pop(x["id"], None)}

    monkeypatch.setattr(teamrelay, "CALL", site)
    door = team.team_app(lambda: owner)
    real = httpx.AsyncClient

    def local_client(*a, **kw):  # the manager's Roxxe talking to its own door
        kw.pop("timeout", None)
        return real(transport=httpx.ASGITransport(app=door), base_url="http://127.0.0.1")
    monkeypatch.setattr(httpx, "AsyncClient", local_client)

    async def run():
        ask = asyncio.create_task(teamrelay.ask(join_code, "/team/join", {"code": join_code, "name": "Sam Park"}, timeout=10))
        for _ in range(40):
            await asyncio.sleep(0.25)
            if await teamrelay.serve_once(owner, 47400):
                break
        return await ask

    status, data = asyncio.run(run())
    assert status == 200 and data["company_name"] == "Sweet Crumbs" and data["token"]
    assert any(m["name"] == "Sam Park" for m in team.info(owner)["members"].values())


def test_the_manager_must_turn_remote_on(tmp_path, monkeypatch):
    owner = _owner(tmp_path)
    calls = []

    async def site(k, op, **x):
        calls.append(op)
        return {"ok": True, "items": []}
    monkeypatch.setattr(teamrelay, "CALL", site)
    assert asyncio.run(teamrelay.serve_once(owner, 47400)) == 0 and calls == []
