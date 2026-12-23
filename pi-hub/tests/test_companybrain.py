"""The Company Brain (Roxxe's own memory of how a company runs) and team coaching: the owner's talk, research,
answers with sources, gaps, disagreements, the team teaching Roxxe, the handbook, practice, records and insights."""
import asyncio
import json
from types import SimpleNamespace

import pytest

from app import companybrain as cb, hub, team, teamcoach as tc
from app.orchestrator import Reply


def _db(tmp_path, name="o"):
    from app.db import Database

    return Database(tmp_path / f"{name}.db", "ab" * 32)


class FakeOrch:
    def __init__(self, db, reply=""):
        self.deps = SimpleNamespace(db=db)
        self.reply, self.prompts, self.spawned = reply, [], []

    async def _small_model(self, prompt, n=300, role="medium", fmt=None, show=None):
        self.prompts.append(prompt)
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply(prompt) if callable(self.reply) else self.reply

    async def _wait_model(self, coro, seconds):
        return await coro

    def _spawn(self, coro):
        self.spawned.append(coro)


@pytest.fixture(autouse=True)
def _fresh():
    cb._sessions.clear()
    tc._practice.clear()
    yield
    cb._sessions.clear()
    tc._practice.clear()


def _owner(tmp_path):
    db = _db(tmp_path)
    db.set_setting("business_mode", True)
    c = team.setup_owner(db, "Sweet Crumbs", "Maya Lopez")
    return db, c


def _say(orch, text, conv=1):
    return asyncio.run(cb.handle(orch, text, conv, _noop))


async def _noop(ev):
    pass


def test_facts_keep_sources_confirm_and_flag_disagreements(tmp_path):
    db, _ = _owner(tmp_path)
    a = cb.add_fact(db, "overview", "We are open Tuesday to Saturday, 7am to 6pm.", src="interview")
    again = cb.add_fact(db, "overview", "We're open Tuesday to Saturday 7am to 6pm", src="handbook: Hours")
    assert again["id"] == a["id"] and again["seen"] == 2  # the same fact again: a confirmation, not a copy
    b = cb.add_fact(db, "overview", "We are open Tuesday to Saturday, 7am to 7pm.", src="employee", by="Sam", conf=2)
    assert b["status"] == "conflict" and b["conflict_with"] == a["id"]
    v = cb.view(db)
    assert len(v["conflicts"]) == 1 and v["conflicts"][0]["old"]["id"] == a["id"]
    assert cb.resolve(db, b["id"])
    assert not cb.view(db)["conflicts"] and [f["id"] for f in cb.facts(db) if f["sec"] == "overview"] == [b["id"]]
    assert cb.add_fact(db, "tools", "The Square login password is hunter22") is None  # never secrets
    assert cb.source_words(a).startswith("Owner interview \u00b7 ")


def test_the_owners_talk_saves_every_answer_at_once(tmp_path):
    db, _ = _owner(tmp_path)
    orch = FakeOrch(db)
    r = _say(orch, "interview me about my company")
    assert isinstance(r, Reply) and "what does Sweet Crumbs do" in r
    r = _say(orch, "We're a neighborhood bakery making custom cakes and pastries for families and offices.")
    assert r.startswith("Got it.") and "opening hours" in r.lower()
    assert any("What the business does: We're a neighborhood bakery" in f["text"] for f in cb.facts(db))
    assert len(orch.spawned) == 1  # the AI tidies it into clean facts in the background
    r = _say(orch, "skip")
    assert r.startswith("Skipped.")
    r = _say(orch, "stop")
    assert "Great talk" in r and "% complete" in r
    assert _say(orch, "We're open late on Fridays") is None  # the talk is over: not an answer any more
    for c in orch.spawned:
        c.close()


def test_background_tidying_replaces_the_raw_answer(tmp_path):
    db, _ = _owner(tmp_path)
    raw = cb.add_answer(db, "hours", "tue-sat 7 to 6, sundays 8 to 2")
    orch = FakeOrch(db, json.dumps({"facts": [{"section": "overview", "fact": "Sweet Crumbs is open Tuesday to Saturday, 7am to 6pm."},
                                              {"section": "overview", "fact": "Sweet Crumbs is open Sundays, 8am to 2pm."}]}))
    got = asyncio.run(cb.refine(orch, "tue-sat 7 to 6, sundays 8 to 2", label="What are your opening hours?",
                                replace=[f["id"] for f in raw]))
    texts = [f["text"] for f in cb.facts(db)]
    assert len(got) == 2 and "Sweet Crumbs is open Sundays, 8am to 2pm." in texts
    assert not any(t.startswith("Opening hours:") for t in texts)
    orch.reply = RuntimeError("no AI")  # no AI: the raw answer simply stays
    raw2 = cb.add_answer(db, "refunds", "full refund within 7 days with the receipt")
    assert asyncio.run(cb.refine(orch, "x", replace=[raw2[0]["id"]])) == []
    assert any(t.startswith("Refunds and returns:") for t in [f["text"] for f in cb.facts(db)])


def test_anyone_can_ask_and_answers_cite_sources(tmp_path):
    db, _ = _owner(tmp_path)
    cb.add_fact(db, "policies", "Refunds: a full refund within 7 days with the receipt; after that, store credit.", src="interview")
    cb.add_fact(db, "offer", "Custom cakes need 5 days' notice and a 50% deposit.", src="handbook: Custom orders")
    orch = FakeOrch(db, "A full refund within 7 days with the receipt, then store credit [1].")
    r = asyncio.run(cb.ask(orch, "what's our refund policy?", 1))
    assert "full refund within 7 days" in r and "Sources: [1] Owner interview" in r
    assert not orch.prompts  # the company's own words: the AI isn't asked, so it can't make anything up
    r = asyncio.run(cb.ask(orch, "what's our wifi password policy for staff phones?", 1))
    assert "I don't know that" in r
    assert cb.view(db)["gaps"][0]["q"].startswith("what's our wifi")
    assert asyncio.run(cb.ask(orch, "how should we price our cakes for weddings?", 1)) is None  # advice: the AI answers
    assert asyncio.run(cb.ask(orch, "what is the capital of france?", 1)) is None
    r = asyncio.run(cb.ask(orch, "do custom cakes need a deposit?", 1))
    assert "50% deposit" in r
    r = asyncio.run(cb.ask(orch, "how much is a birthday clown?", 1))
    assert "don't have a price" in r and "$" not in r  # never an invented price
    assert "Custom cakes need 5 days" in cb.context_note(db, "write an email to a customer about a custom cake order")


def test_the_team_teaches_roxxe_and_the_owner_reviews(tmp_path):
    db, c = _owner(tmp_path)
    _, sam = team.owner_join(db, "1.1.1.1", {"code": c["join_code"], "name": "Sam Lee", "job_role": "Sales"})
    cb.add_fact(db, "money", "Our cake margin is about 60%.")
    cb.add_fact(db, "overview", "Sweet Crumbs opened in 2015.")
    auth = "Bearer " + sam["token"]
    code, out = cb.door(db, auth, {"device_id": sam["device_id"], "action": "view"})
    assert code == 200 and [f["text"] for f in out["facts"]] == ["Sweet Crumbs opened in 2015."]  # never the owner-only part
    assert cb.door(db, "Bearer nope", {"device_id": sam["device_id"], "action": "view"})[0] == 403
    code, out = cb.door(db, auth, {"device_id": sam["device_id"], "action": "teach",
                                   "facts": [{"sec": "process", "text": "Orders over 3 cakes go on the Friday van."}]})
    assert out["added"] == 1
    rev = cb.view(db)["review"]
    assert rev[0]["by"] == "Sam Lee" and "not yet confirmed" in rev[0]["source"]
    assert cb.confirm_fact(db, rev[0]["id"]) and not cb.view(db)["review"]
    cb.door(db, auth, {"device_id": sam["device_id"], "action": "asked", "q": "do we deliver on Sundays?"})
    cb.door(db, auth, {"device_id": sam["device_id"], "action": "asked", "q": "Do we deliver on Sundays"})
    g = cb.view(db)["gaps"][0]
    assert g["n"] == 2 and g["who"] == ["Sam Lee"]
    f = cb.answer_gap(db, g["id"], "No, Monday to Saturday only.")
    assert f and "Monday to Saturday" in f["text"] and not cb.view(db)["gaps"]


def test_teaching_a_topic_and_capturing_know_how(tmp_path):
    db, c = _owner(tmp_path)
    _, sam = team.owner_join(db, "1.1.1.1", {"code": c["join_code"], "name": "Sam Lee", "job_role": "Sales"})
    orch = FakeOrch(db)
    r = _say(orch, "sam is leaving")
    assert "3 tasks" in r and "finding and closing new customers" in r
    tasks = hub._store(db)["tasks"]
    assert all(t["to"] == sam["device_id"] and t["ask"].startswith("teach Roxxe about") for t in tasks)
    r = _say(orch, "teach Roxxe about closing the shop", 2)
    assert "Teach me about **closing the shop**" in r
    for ans in ["Count the till, then lock the back door, then set the alarm.", "skip",
                "The alarm code card is in the office drawer.", "Never leave cash in the till."]:
        r = _say(orch, ans, 2)
    assert "Thank you" in r
    assert sum(1 for f in cb.facts(db) if f["text"].startswith("Closing the shop")) == 3


def test_remember_for_the_company_tour_and_examples(services):
    db, orch = services.db, services.orchestrator
    db.set_setting("business_mode", True)
    team.setup_owner(db, "Sweet Crumbs", "Maya Lopez")
    r = asyncio.run(cb.handle(orch, "remember for the company: we close at 3pm on Christmas Eve", 1, _noop))
    assert "Saved to the Company Brain" in r
    assert "don't save passwords" in asyncio.run(cb.handle(orch, "company fact: the alarm password is 1234", 1, _noop))
    assert not any("1234" in f["text"] for f in cb.facts(db))
    cb.add_fact(db, "policies", "Always wash hands before handling food.")
    tour = asyncio.run(cb.handle(orch, "show me around", 1, _noop))
    assert "Welcome to **Sweet Crumbs**" in tour and "wash hands" in tour
    assert "I know **2 things**" in asyncio.run(cb.handle(orch, "what do you know about our company", 1, _noop))


def test_the_handbook_is_part_of_the_brain(tmp_path):
    db, _ = _owner(tmp_path)
    hub.act(db, "owner", {"action": "handbook", "title": "Refunds", "text": "Full refund within 7 days with a receipt."})
    assert any(f["src"] == "handbook: Refunds" and "7 days" in f["text"] for f in cb.facts(db))
    pid = hub._store(db)["handbook"][0]["id"]
    import time as _t
    _t.sleep(0.01)
    hub.act(db, "owner", {"action": "handbook", "id": pid, "title": "Refunds", "text": "Full refund within 14 days."})
    texts = [f["text"] for f in cb.facts(db) if f["src"] == "handbook: Refunds"]
    assert texts == ["Refunds: Full refund within 14 days."]
    hub.act(db, "owner", {"action": "handbook_delete", "id": pid})
    assert not [f for f in cb.facts(db) if f["src"] == "handbook: Refunds"]


def test_research_reads_only_public_sites_and_files_what_it_finds(tmp_path, monkeypatch):
    db, _ = _owner(tmp_path)
    orch = FakeOrch(db, RuntimeError("no AI"))
    out = asyncio.run(cb.research(orch, "http://127.0.0.1:9"))
    assert out["state"] == "failed"
    text = "Welcome! We bake fresh bread every morning. Our custom cakes start at $45. Open Tuesday to Saturday."
    assert any("$45" in s for s in cb._fact_sentences(text))


def test_ideas_come_from_what_roxxe_knows(tmp_path):
    db, _ = _owner(tmp_path)
    for t in ["We sell custom cakes.", "Most customers are offices ordering birthday cakes.", "We're open Tue-Sat."]:
        cb.add_fact(db, cb.guess_section(t), t)
    orch = FakeOrch(db, "\n".join(f"{i}. Idea {i} - fits because" for i in range(1, 11)))
    new = asyncio.run(cb.ideas(orch))
    assert len(new) == 10 and [i["kind"] for i in new][:5] == ["customers"] * 4 + ["time"]
    assert "offices ordering birthday cakes" in orch.prompts[-1]
    assert len(cb.view(db)["ideas"]) == 10


def test_practice_partner_scores_you(tmp_path):
    db, _ = _owner(tmp_path)
    c = team.info(db)
    c["job_role"] = "Customer service"
    team._save(db, c)
    orch = FakeOrch(db, "Fine. But I need it by 5pm today.")
    r = asyncio.run(tc.handle(orch, "practice with an angry customer", 1))
    assert "Practice: An upset customer" in r and "**Dana:**" in r
    r = asyncio.run(tc.handle(orch, "I'm so sorry about that. Let me fix it right now.", 1))
    assert r == "**Dana:** Fine. But I need it by 5pm today."
    assert "Dana, a customer" in orch.prompts[-1]
    orch.reply = json.dumps({"score": 8, "did_well": ["Apologised fast"], "try_next": ["Offer a time"], "better_line": "I'll have it ready by 4."})
    r = asyncio.run(tc.handle(orch, "end practice", 1))
    assert "8/10" in r and "Apologised fast" in r and "ready by 4" in r
    assert db.get_setting(tc.LOG)[-1]["score"] == 8
    assert "Practice**: 1 session" in tc.record(db)
    assert asyncio.run(tc.handle(orch, "practice my spanish flashcards", 2)) is None  # not a work practice


def test_owner_insights_weekly_report_and_cards(tmp_path):
    db, c = _owner(tmp_path)
    _, sam = team.owner_join(db, "1.1.1.1", {"code": c["join_code"], "name": "Sam Lee", "job_role": "Sales"})
    cb.log_gap(db, "do we deliver on sundays?", "Sam Lee")
    ins = tc.insights(db)
    kinds = [i["kind"] for i in ins]
    assert "brain" in kinds and "training" in kinds
    assert any("couldn't answer" in i["text"] for i in ins)
    rep = tc.weekly_report(db)
    assert "Sweet Crumbs: your week with Roxxe" in rep and "Needs you" in rep
    import time as _t
    monday = _t.mktime((2026, 12, 21, 9, 0, 0, 0, 0, -1))
    card = tc.cards(db, monday)
    assert card["question"] == "weekly report" and tc.cards(db, monday) is None  # once a day
    emp = _db(tmp_path, "e")
    team._save(emp, {"role": "employee", "joined": True, "company_name": "Sweet Crumbs"})
    assert tc.cards(emp)["question"] == "show me around" and tc.cards(emp) is None


def test_the_talk_runs_through_the_real_chat(services):
    from hub_fakes import FakeBackend
    from app.orchestrator import TurnState

    services.db.set_setting("business_mode", True)
    team.setup_owner(services.db, "Sweet Crumbs", "Maya Lopez")
    services.pi_backend = services.pc_backend = FakeBackend([[{"type": "token", "text": "{}"}]] * 6)
    o = services.orchestrator

    def chat(text, conv=None):
        events = []

        async def send(ev):
            events.append(ev)
        out = asyncio.run(o.handle(send=send, text=text, conversation_id=conv, upload_ids=[], incognito_key=None,
                                   state=TurnState()))
        return out, "".join(e.get("text", "") for e in events if e["type"] == "token")

    out, said = chat("interview me about my company")
    conv = out.get("conversation_id") or services.db.query("SELECT id FROM conversations")[-1]["id"]
    assert "what does Sweet Crumbs do" in said
    _, said = chat("We make custom cakes for offices and families.", conv)
    assert "Got it." in said and any("custom cakes" in f["text"] for f in cb.facts(services.db))
    _, said = chat("stop", conv)
    assert "Great talk" in said


def test_start_over_erases_company_memory_but_keeps_the_company(tmp_path):
    from app import companystudy

    db, _ = _owner(tmp_path)
    cb.add_fact(db, "overview", "We are open Tuesday to Saturday, 7am to 6pm.", src="interview")
    cb.log_gap(db, "Do we take checks?", by="Sam")
    companystudy.enqueue(db, "website: https://example.com", "Some page text about the bakery. " * 20)
    s = cb._store(db)
    s["research"] = {"state": "done", "url": "https://example.com"}
    s["asked_q"].append("what")
    cb._save(db, s)
    cb._sessions[1] = {"kind": "interview"}
    assert not cb.busy(db)
    cb.reset(db)
    v = cb.view(db)
    assert v["coverage"]["facts"] == 0 and not v["gaps"] and not v["facts"]
    assert not cb._store(db)["research"] and not cb._store(db)["asked_q"]
    assert companystudy.status(db)["queue"] == 0 and not cb._sessions
    assert team.info(db)["role"] == "owner" and team.info(db)["company_name"] == "Sweet Crumbs"  # the company stays
    s = cb._store(db)
    s["research"] = {"state": "running"}
    cb._save(db, s)
    assert cb.busy(db)  # never while reading: the reading would bring facts back
