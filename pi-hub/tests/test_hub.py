"""The Team Hub: every Roxxe in a company connected (chat, announcements with read receipts, polls, shout-outs, tasks,
nudges, shared prompts, the handbook, the owner's phone) and an employee really talking to the owner's Roxxe."""
import asyncio
import time

from app import ailicense, hub, team


def _db(tmp_path, name):
    from app.db import Database

    return Database(tmp_path / f"{name}.db", "ab" * 32)


def _company(tmp_path):
    owner = _db(tmp_path, "o")
    c = team.setup_owner(owner, "Sweet Crumbs", "Maya Lopez")
    _, sam = team.owner_join(owner, "1.1.1.1", {"code": c["join_code"], "name": "Sam Lee", "job_role": "Sales"})
    _, pri = team.owner_join(owner, "1.1.1.1", {"code": c["join_code"], "name": "Priya Shah"})
    return owner, sam, pri


def test_announcements_have_read_receipts(tmp_path):
    owner, sam, pri = _company(tmp_path)
    assert hub.act(owner, sam["device_id"], {"action": "announce", "text": "x"})[0] == 403  # owner only
    assert hub.act(owner, "owner", {"action": "announce", "text": "We close at 3pm Friday", "important": True})[0] == 200
    a = [m for m in hub.view(owner, "owner")["msgs"] if m["kind"] == "announce"][0]
    assert a["important"] and a["read_by"] == [] and sorted(a["not_read"]) == ["Priya Shah", "Sam Lee"]
    s_view = hub.view(owner, sam["device_id"])
    assert not s_view["msgs"][0]["read_by_me"] and "not_read" not in s_view["msgs"][0]  # receipts are the owner's
    hub.act(owner, sam["device_id"], {"action": "read", "ids": [a["id"]]})
    a = [m for m in hub.view(owner, "owner")["msgs"] if m["kind"] == "announce"][0]
    assert a["read_by"] == ["Sam Lee"] and a["not_read"] == ["Priya Shah"]


def test_channels_and_private_messages(tmp_path):
    owner, sam, pri = _company(tmp_path)
    s, p = sam["device_id"], pri["device_id"]
    assert hub.act(owner, s, {"action": "post", "ch": "general", "text": "Morning all"})[0] == 200
    assert hub.act(owner, s, {"action": "post", "ch": "nope", "text": "x"})[0] == 400
    assert hub.act(owner, s, {"action": "post", "to": p, "text": "Can you cover Saturday?"})[0] == 200
    assert hub.act(owner, s, {"action": "channel", "name": "sales"})[0] == 403
    assert hub.act(owner, "owner", {"action": "channel", "name": "Front Desk"})[0] == 200
    assert "front-desk" in hub.view(owner, s)["channels"]
    see = lambda who: [m["text"] for m in hub.view(owner, who)["msgs"]]  # noqa: E731
    assert "Can you cover Saturday?" in see(p) and "Can you cover Saturday?" in see(s)
    assert "Can you cover Saturday?" not in see("owner")  # a private message is private, even from the owner
    assert "Morning all" in see("owner")


def test_polls_shoutouts_tasks_and_nudges(tmp_path):
    owner, sam, pri = _company(tmp_path)
    s, p = sam["device_id"], pri["device_id"]
    hub.act(owner, s, {"action": "poll", "text": "Pizza or tacos?", "options": ["Pizza", "Tacos"]})
    poll = [m for m in hub.view(owner, s)["msgs"] if m["kind"] == "poll"][0]
    hub.act(owner, s, {"action": "vote", "id": poll["id"], "choice": 1})
    hub.act(owner, p, {"action": "vote", "id": poll["id"], "choice": 1})
    hub.act(owner, p, {"action": "vote", "id": poll["id"], "choice": 0})  # changing your vote
    poll = [m for m in hub.view(owner, s)["msgs"] if m["kind"] == "poll"][0]
    assert poll["counts"] == [1, 1] and poll["my_vote"] == 1
    assert hub.act(owner, s, {"action": "shoutout", "to": p, "text": "Saved the big order"})[0] == 200
    assert hub.act(owner, s, {"action": "shoutout", "to": s, "text": "me"})[0] == 400
    hub.act(owner, "owner", {"action": "task", "to": "all", "text": "Read the new returns policy", "due": "Friday"})
    t = hub.view(owner, s)["tasks"][0]
    hub.act(owner, s, {"action": "task_done", "id": t["id"]})
    assert hub.view(owner, s)["tasks"][0]["done_by_me"] and not hub.view(owner, p)["tasks"][0]["done_by_me"]
    prog = hub.view(owner, "owner")["tasks"][0]["progress"]
    assert {x["name"]: x["done"] for x in prog} == {"Sam Lee": True, "Priya Shah": False}
    # Sam is licensed, Priya isn't: only Priya is nudged (a training task and a private message)
    c = team.info(owner)
    now = time.time()
    c["members"][s]["progress"] = {"license": {"number": "n", "issued": now, "expires": now + 9e6, "quiz": 9, "practical": 10}}
    team._save(owner, c)
    code, out = hub.act(owner, "owner", {"action": "nudge"})
    assert code == 200 and out["nudged"] == 1
    pv = hub.view(owner, p)
    assert any(t["kind"] == "training" and t["ask"] == "continue my AI license" for t in pv["tasks"])
    assert any(m.get("nudge") for m in pv["msgs"])
    hub.act(owner, "owner", {"action": "nudge"})  # nudging twice doesn't pile up training tasks
    assert len([t for t in hub.view(owner, p)["tasks"] if t["kind"] == "training"]) == 1


def test_prompts_and_handbook(tmp_path):
    owner, sam, pri = _company(tmp_path)
    s = sam["device_id"]
    hub.act(owner, s, {"action": "prompt", "title": "Payment reminder", "text": "Write a polite payment reminder..."})
    pr = hub.view(owner, s)["prompts"][0]
    assert pr["name"] == "Sam Lee" and pr["role"] == "Sales"
    hub.act(owner, pri["device_id"], {"action": "star", "id": pr["id"]})
    assert hub.view(owner, s)["prompts"][0]["stars"] == 1
    assert hub.act(owner, pri["device_id"], {"action": "delete_prompt", "id": pr["id"]})[0] == 403
    assert hub.act(owner, s, {"action": "handbook", "title": "Refunds", "text": "x"})[0] == 403
    hub.act(owner, "owner", {"action": "handbook", "title": "Refunds and returns", "text": "Full refund within 30 days with a receipt."})
    hub.act(owner, "owner", {"action": "handbook", "title": "Opening hours", "text": "Mon-Sat 8am to 6pm. Closed Sundays."})
    pages = hub.view(owner, s)["handbook"]
    assert hub.best_page(pages, "what's our refund policy?")["title"] == "Refunds and returns"
    assert hub.best_page(pages, "what are our opening hours on sunday?")["title"] == "Opening hours"
    assert hub.best_page(pages, "what should we eat for lunch?") is None


def test_only_team_members_get_in(tmp_path):
    owner, sam, _ = _company(tmp_path)
    assert hub.door(owner, "Bearer wrong", {"device_id": sam["device_id"], "action": "view"})[0] == 403
    code, v = hub.door(owner, "Bearer " + sam["token"], {"device_id": sam["device_id"], "action": "view"})
    assert code == 200 and v["me"] == sam["device_id"] and not v["owner"]


def test_pop_up_cards_for_new_things_only(tmp_path):
    owner, sam, _ = _company(tmp_path)
    s = sam["device_id"]
    emp = _db(tmp_path, "e")
    hub.act(owner, "owner", {"action": "announce", "text": "Old news"})
    assert hub.cards_for(emp, hub.view(owner, s)) == []  # the first look doesn't pop up the history
    hub.act(owner, "owner", {"action": "announce", "text": "Team lunch Friday!"})
    hub.act(owner, "owner", {"action": "task", "to": s, "text": "Finish your AI License", "kind": "training", "ask": "continue my AI license"})
    hub.act(owner, "owner", {"action": "post", "to": s, "text": "Got a minute?"})
    cards = hub.cards_for(emp, hub.view(owner, s))
    says = " | ".join(c["say"] for c in cards)
    assert "Team lunch Friday!" in says and "Finish your AI License" in says and "Got a minute?" in says and "Old news" not in says
    assert any(c["question"] == "continue my AI license" for c in cards)
    assert hub.cards_for(emp, hub.view(owner, s)) == []  # each thing once


def test_owner_phone_pairing(tmp_path):
    owner, _, _ = _company(tmp_path)
    assert hub.phone_pair(owner, "7.7.7.31", "123456")[0] == 403  # no code made yet
    pin = hub.phone_pin(owner)["pin"]
    assert hub.phone_pair(owner, "7.7.7.31", "000000" if pin != "000000" else "111111")[0] == 403
    code, out = hub.phone_pair(owner, "7.7.7.31", pin)
    assert code == 200 and hub.phone_ok(owner, "Bearer " + out["token"]) and not hub.phone_ok(owner, "Bearer nope")
    assert hub.phone_pair(owner, "7.7.7.31", pin)[0] == 403  # a code works once
    v = hub.phone_view(owner)
    assert {p["name"] for p in v["team"]} == {"Maya Lopez", "Sam Lee", "Priya Shah"} and "journey" in v
    hub.phone_forget(owner)
    assert not hub.phone_ok(owner, "Bearer " + out["token"])


def test_leaving_the_company_clears_the_hub(tmp_path):
    owner, _, _ = _company(tmp_path)
    hub.act(owner, "owner", {"action": "announce", "text": "hi"})
    team.leave(owner)
    assert owner.get_setting(hub.KEY, None) is None


def test_chat_commands(tmp_path):
    owner, sam, _ = _company(tmp_path)

    class O:
        class deps:
            db = owner

        async def _small_model(self, prompt, n, role, fmt=None):
            return "The shop closes at 3pm this Friday." if "announcement" in prompt else "Full refund within 30 days with a receipt."

        async def _wait_model(self, coro, secs):
            return await coro

    o = O()
    r = asyncio.run(hub.chat(o, "tell everyone we close at 3 on friday"))
    assert "closes at 3pm" in r and "post it" in r
    assert not [m for m in hub.view(owner, "owner")["msgs"] if m["kind"] == "announce"]  # asks first
    assert "Posted to everyone" in asyncio.run(hub.chat(o, "post it"))
    assert [m["text"] for m in hub.view(owner, "owner")["msgs"] if m["kind"] == "announce"] == ["The shop closes at 3pm this Friday."]
    assert asyncio.run(hub.chat(o, "post it")) is None  # nothing waiting
    hub.act(owner, "owner", {"action": "handbook", "title": "Refunds and returns", "text": "Full refund within 30 days with a receipt."})
    r = asyncio.run(hub.chat(o, "what's our refund policy?"))
    assert "30 days" in r and "company handbook" in r
    assert asyncio.run(hub.chat(o, "what's the capital of France?")) is None
    hub.act(owner, sam["device_id"], {"action": "post", "ch": "general", "text": "Supplier is late today"})
    r = asyncio.run(hub.chat(o, "what did I miss"))
    assert "Team chat" in r


def test_employee_uses_the_hub_over_the_network(tmp_path, monkeypatch):
    monkeypatch.setattr(team, "TEAM_PORT", 47497)
    owner, emp = _db(tmp_path, "owner3"), _db(tmp_path, "emp3")
    c = team.setup_owner(owner, "Sweet Crumbs", "Maya Lopez")
    team.setup_employee(emp, c["join_code"], "Sam Lee", "Sales")
    server = team.TeamServer(owner)

    async def _none():
        return None
    server._announce = _none

    async def go():
        await server.start()
        try:
            await asyncio.sleep(0.6)
            assert (await team.join(emp, f"127.0.0.1:{team.TEAM_PORT}"))[0]
            hub.act(owner, "owner", {"action": "announce", "text": "Welcome, Sam!"})
            code, v = await hub.local(emp, {"action": "view"})
            assert code == 200 and v["msgs"][0]["text"] == "Welcome, Sam!" and not v["owner"]
            code, _ = await hub.local(emp, {"action": "post", "ch": "help", "text": "Where are the spare receipts?"})
            assert code == 200
            code, out = await hub.local(emp, {"action": "announce", "text": "I'm the boss now"})
            assert code == 403
            await hub.local(emp, {"action": "read", "ids": [v["msgs"][0]["id"]]})
        finally:
            await server.stop()
        code, v = await hub.local(emp, {"action": "view"})  # the owner's Roxxe is closed: the last copy
        assert code == 200 and v.get("offline")
    asyncio.run(go())
    ov = hub.view(owner, "owner")
    assert any(m["text"] == "Where are the spare receipts?" and m["name"] == "Sam Lee" for m in ov["msgs"])
    assert [m for m in ov["msgs"] if m["kind"] == "announce"][0]["read_by"] == ["Sam Lee"]


def test_unread_counts_and_seen(tmp_path):
    owner, sam, pri = _company(tmp_path)
    s, p = sam["device_id"], pri["device_id"]
    hub.act(owner, s, {"action": "post", "to": "owner", "text": "Question about Saturday"})
    hub.act(owner, s, {"action": "post", "ch": "help", "text": "Where's the price list?"})
    v = hub.view(owner, "owner")
    assert v["unread"][hub.dm_channel("owner", s)] == 1 and v["unread"]["help"] == 1
    assert hub.dm_channel("owner", s) not in hub.view(owner, p)["unread"]  # private: Priya never sees it
    hub.act(owner, "owner", {"action": "seen", "ch": hub.dm_channel("owner", s)})
    assert hub.dm_channel("owner", s) not in hub.view(owner, "owner")["unread"]
    assert hub.view(owner, s)["unread"] == {}  # your own messages are never unread


def test_company_ai_rules_and_channel_removal(tmp_path):
    owner, sam, pri = _company(tmp_path)
    assert hub.act(owner, sam["device_id"], {"action": "rules", "text": "x"})[0] == 403  # owner only
    hub.act(owner, "owner", {"action": "rules", "text": "Never promise refunds. Sign emails: The Sweet Crumbs team."})
    assert "Never promise refunds" in hub.company_rules(owner)
    assert "Never promise refunds" in hub.view(owner, sam["device_id"])["rules"]  # employees get them (and cache them)
    hub.act(owner, "owner", {"action": "channel", "name": "sales"})
    hub.act(owner, "owner", {"action": "post", "ch": "sales", "text": "hi"})
    assert hub.act(owner, "owner", {"action": "channel_delete", "ch": "general"})[0] == 400
    assert hub.act(owner, "owner", {"action": "channel_delete", "ch": "sales"})[0] == 200
    v = hub.view(owner, "owner")
    assert "sales" not in v["channels"] and not any(m["ch"] == "sales" for m in v["msgs"])


def test_owner_sees_how_often_roxxe_is_used_not_what(tmp_path):
    owner, sam, pri = _company(tmp_path)
    p = team.progress(owner)
    assert p["week_asks"] == 0 and len(p["lesson_titles"]) == len(ailicense.LESSONS)
    team.owner_report(owner, f"Bearer {sam['token']}", {"device_id": sam["device_id"], "progress": {"week_asks": 7, "secret": "x"}})
    m = team.info(owner)["members"][sam["device_id"]]["progress"]
    assert m["week_asks"] == 7 and "secret" not in m
