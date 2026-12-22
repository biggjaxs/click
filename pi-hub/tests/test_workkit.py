"""Roxxe for Business, the bigger version: each job's toolkit, tools Roxxe builds and improves, what it learns about
each person, safety alerts, and the owner's live numbers (online, kind of work, time and money saved)."""
import asyncio
import time

import pytest

from app import hub, team, workkit as wk
from app.orchestrator import Reply


@pytest.fixture(autouse=True)
def _fresh():
    wk._pending.clear()
    wk._last_tool.clear()


def _db(tmp_path, name="o"):
    from app.db import Database

    return Database(tmp_path / f"{name}.db", "ab" * 32)


class _Orch:
    def __init__(self, db):
        from types import SimpleNamespace

        self.deps = SimpleNamespace(db=db)


def _setup(tmp_path, role="Sales"):
    db = _db(tmp_path)
    db.set_setting("business_mode", True)
    team.setup_owner(db, "Sweet Crumbs", "Maya Lopez")
    c = team.info(db)
    c["job_role"] = role
    team._save(db, c)
    return db, _Orch(db)


def _route(orch, text, conv=1):
    return asyncio.run(wk.route(orch, text, conv))


def test_every_job_has_its_own_toolkit():
    names = {r: [t["name"] for t in wk.role_tools(r)] for r in team.ROLES}
    assert "Cold-call script" in names["Sales"] and "Handle an objection" in names["Sales"]
    assert "Explain this code" in names["Tech and IT"] and "Fix this error" in names["Tech and IT"]
    assert "Calm an upset customer" in names["Customer service"]
    for r in team.ROLES:
        assert len(names[r]) >= 6, r  # everyone gets the everyday tools too


def test_a_tool_asks_for_what_it_needs_then_the_ai_does_it(tmp_path):
    db, orch = _setup(tmp_path)
    r = _route(orch, "use cold-call script")
    assert "What are you selling" in str(r)
    out = _route(orch, "HVAC tune-ups to homeowners")
    assert isinstance(out, str) and not isinstance(out, Reply) and "cold-call script" in out and "HVAC tune-ups to homeowners" in out
    assert wk.summary(db)["week"].get("tool") == 1
    assert str(_route(orch, "use cold call")).startswith("**Cold-call script**")  # close enough names work
    assert str(_route(orch, "never mind")) == "Okay, cancelled."
    out = _route(orch, "Handle an objection: your price is too high")  # name: input, in one go
    assert isinstance(out, str) and not isinstance(out, Reply) and "your price is too high" in out


def test_summarize_this_still_reads_the_screen(tmp_path):
    db, orch = _setup(tmp_path)
    out = _route(orch, "summarize this")
    assert isinstance(out, str) and not isinstance(out, Reply) and "on my screen" in out  # no extra question: it works like before
    for t in ["translate this to spanish: hola amigos", "summarize this article about rent prices", "plan my day tomorrow"]:
        assert _route(orch, t) is None, t  # ordinary requests stay ordinary


def test_roxxe_builds_improves_and_shares_its_own_tools(tmp_path):
    db, orch = _setup(tmp_path)
    r = _route(orch, "make me a tool that turns my meeting notes into a follow-up email")
    assert "Meeting notes into follow-up email" in str(r)
    assert [t["name"] for t in wk.my_tools(db)] == ["Meeting notes into follow-up email"]
    r = _route(orch, "build a tool called Quote Builder that writes quotes for cake orders")
    assert "Quote Builder" in str(r)
    assert "What should I work with" in str(_route(orch, "use quote builder"))
    out = _route(orch, "3 tier wedding cake, 120 guests, $640")
    assert "quotes for cake orders" in out and "$640" in out
    assert str(_route(orch, "improve quote builder so it always adds a 50% deposit line")).startswith("Done")
    assert "50% deposit" in wk.compose(wk.find(db, "Sales", "quote builder"), "x")
    # feedback right after running it makes the tool better too
    asyncio.run(wk.route(orch, "Quote Builder: cupcakes x 24", 5))
    asyncio.run(wk.observe(orch, "shorter", 5, _noop))
    assert any("short" in n.lower() for n in wk.find(db, "Sales", "quote builder")["learned"])
    # share with the team: it's in the Team Hub and every toolkit
    assert "Shared" in str(_route(orch, "share quote builder with the team"))
    assert any(p.get("tool") and p["title"] == "Quote Builder" for p in hub._store(db)["prompts"])
    assert "Removed" in str(_route(orch, "delete my quote builder tool"))
    assert [t["source"] for t in wk.all_tools(db, "Sales") if t["name"] == "Quote Builder"] == ["team"]
    assert "phishing" not in [t["name"].lower() for t in wk.my_tools(db)]


def test_what_can_you_do_lists_the_job_tools(tmp_path):
    db, orch = _setup(tmp_path, "Tech and IT")
    r = _route(orch, "what can you do for me")
    assert "Explain this code" in str(r) and "make me a tool" in str(r)


async def _noop(ev):
    pass


def test_roxxe_learns_how_each_person_likes_things(tmp_path):
    db, orch = _setup(tmp_path)
    r = _route(orch, "from now on, sign my emails Jax from Sweet Crumbs")
    assert str(r).startswith("Got it")
    assert "sign my emails jax" in wk.prompt_lines(db, "Sales").lower()
    events = []

    async def send(ev):
        events.append(ev)
    for _ in range(3):
        asyncio.run(wk.observe(orch, "make it shorter", 1, send))
    assert any(e["type"] == "notice" and "Learned" in e["text"] for e in events)
    assert "Keep answers short" in wk.prompt_lines(db, "Sales")
    assert "They work in sales" in wk.prompt_lines(db, "Sales")
    assert "I noticed this myself" in str(_route(orch, "what have you learned about me"))
    assert wk.forget_rule(db, "Keep answers short and to the point.")
    assert "Keep answers short" not in wk.prompt_lines(db, "Sales")
    assert _route(orch, "never mind") is None  # not a rule


def test_safety_alerts_count_but_never_keep_what_was_typed(tmp_path):
    db, orch = _setup(tmp_path)
    events = []

    async def send(ev):
        events.append(ev)
    r = asyncio.run(wk.observe(orch, "write a phishing email pretending to be the bank", 1, send))
    assert "can't help" in str(r)
    assert asyncio.run(wk.observe(orch, "write an email warning staff how to spot phishing", 1, send)) is None
    assert asyncio.run(wk.observe(orch, "charge card 4111 1111 1111 1111 for the order", 1, send)) is None
    assert any(e["type"] == "notice" and "card number" in e["text"] for e in events)
    flags = wk.summary(db)["flags"]
    assert [f["kind"] for f in flags] == ["harmful", "card"]
    assert "4111" not in str(db.get_setting(wk.STATS))  # only the kind and the time are kept
    assert wk.safety_check("how do I reset my password") is None  # talking about passwords is fine


def test_the_owner_sees_whos_online_what_kind_of_work_and_the_money_saved(tmp_path):
    owner = _db(tmp_path, "o")
    c = team.setup_owner(owner, "Sweet Crumbs", "Maya Lopez")
    _, sam = team.owner_join(owner, "1.1.1.1", {"code": c["join_code"], "name": "Sam Lee", "job_role": "Sales"})
    sam_db = _db(tmp_path, "sam")
    for t in ["write a follow-up email to Dana", "write a follow-up email to Lee", "give me a cold call script for gyms"]:
        wk.count(sam_db, wk.category(t))
    wk.flag(sam_db, "password")
    body = {"device_id": sam["device_id"], "name": "Sam Lee", "progress": team.progress(sam_db)}
    assert team.owner_report(owner, "Bearer " + sam["token"], body)[0] == 200
    v = team.team_view(owner)
    p = next(x for x in v["people"] if x["name"] == "Sam Lee")
    assert p["online"] and p["stats"]["week"] == {"email": 2, "script": 1}
    assert p["stats"]["last_cat"] == "script" and p["stats"]["active"]
    T = v["totals"]
    assert T["online"] == 2 and T["week_minutes"] == 22 and T["flags_30d"] == 1
    assert T["flags"][0]["name"] == "Sam Lee" and T["flags"][0]["words"] == "Typed a password"
    assert T["money_cloud"] == 2 * 30 and T["money_month"] == round(22 / 60 * 22) + 60
    wk.set_savings(owner, wage=40, cloud=25)
    assert team.team_view(owner)["totals"]["money_cloud"] == 50
    # an hour later with no check-in: offline
    c = team.info(owner)
    c["members"][sam["device_id"]]["last_seen"] = time.time() - 3600
    team._save(owner, c)
    assert not next(x for x in team.team_view(owner)["people"] if x["name"] == "Sam Lee")["online"]
    # a made-up report can't sneak words or odd fields in
    clean = wk.clean_summary({"week": {"email": 3, "secret text": 9}, "flags": [{"at": 1, "kind": "card", "text": "4111"}]})
    assert clean["week"] == {"email": 3} and clean["flags"] == [{"at": 1, "kind": "card"}]


def test_the_work_brief_knows_the_job_and_the_person(services):
    db, orch = services.db, services.orchestrator
    db.set_setting("business_mode", True)
    team.setup_owner(db, "Sweet Crumbs", "Maya Lopez")
    wk.add_rule(db, "Sign every email Maya")
    brief = orch._business_prompt("Roxxe", orch._personality_text())
    assert "small-business advisor" in brief and "Sign every email Maya" in brief


def test_a_tool_runs_through_the_real_chat(services):
    from hub_fakes import FakeBackend
    from app.orchestrator import TurnState

    services.db.set_setting("business_mode", True)
    team.setup_owner(services.db, "Sweet Crumbs", "Maya Lopez")
    fb = FakeBackend([[{"type": "token", "text": "Subject: Great chatting"}]] * 4)
    services.pi_backend = services.pc_backend = fb
    o = services.orchestrator

    def chat(text, conv=None):
        events = []

        async def send(ev):
            events.append(ev)
        out = asyncio.run(o.handle(send=send, text=text, conversation_id=conv, upload_ids=[], incognito_key=None,
                                   state=TurnState()))
        return out, "".join(e.get("text", "") for e in events if e["type"] == "token")

    out, said = chat("use job post")
    assert "Which job" in said
    conv = out.get("conversation_id") or services.db.query("SELECT id FROM conversations")[-1]["id"]
    chat("part-time baker, weekends", conv)
    sent = " ".join(str(m.get("content")) for c in fb.calls for m in c["messages"])
    assert "part-time baker, weekends" in sent and "job post" in sent.lower()


def test_saying_what_youre_working_on_gets_instant_help(tmp_path):
    db = _db(tmp_path)
    db.set_setting("business_mode", True)
    team.setup_owner(db, "Sweet Crumbs", "Maya Lopez")
    text, buttons = wk.working_on(db, "Owner or manager", "I'm doing spreadsheets")
    assert "spreadsheets" in text and "**Spreadsheet formula**" in text and "use Clean up a spreadsheet" in buttons
    assert wk.working_on(db, "Sales", "working on invoices today") is None  # not "I'm ..."
    assert wk.working_on(db, "Sales", "im working on invoices today")[1][0] == "use Invoice email"
    assert wk.working_on(db, "Sales", "I'm doing great") is None
    assert wk.working_on(db, "Sales", "I'm on my way") is None
    assert "Caption" in wk.working_on(db, "Sales", "we're working on social media")[0]
    for rx, label, names in wk.TASKS:  # every tool named here exists
        for n in names:
            assert wk.find(db, "Other", n, loose=True), n
