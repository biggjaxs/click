import datetime as dt

from app import imagine, language


def test_fortune_same_all_day_and_changes():
    a = imagine.fortune(dt.date(2026, 12, 1))
    assert a == imagine.fortune(dt.date(2026, 12, 1))
    assert "Lucky numbers" in a
    days = {imagine.fortune(dt.date(2026, 12, d)) for d in range(1, 15)}
    assert len(days) > 5
    for q in ("open my fortune cookie", "crack my fortune cookie", "what's my fortune", "fortune cookie"):
        assert imagine.FORTUNE_RE.search(q), q


def test_call_alerts_parse():
    a = imagine.parse_alert("ding me when someone says my name")
    assert a["op"] == "add" and a["name"] and a["words"] == []
    a = imagine.parse_alert("alert me when anyone mentions budget or the launch party in calls")
    assert a["words"] == ["budget", "the launch party"]
    a = imagine.parse_alert("notify me if someone talks about about the deadline")
    assert "the deadline" in a["words"]
    assert imagine.parse_alert("stop my call alerts")["op"] == "clear"
    assert imagine.parse_alert("what words are you listening for")["op"] == "list"
    assert imagine.parse_alert("tell me a joke") is None
    assert imagine.name_from_facts(["likes tea", "My name is Jackson Hovland"]) == "Jackson Hovland"


def test_goals_and_video():
    for g in ("help me start a dropshipping business", "make me a profitable dropshipping business",
              "i want to start a youtube channel about cooking", "help me plan a trip to japan",
              "help me do what this video shows: “How to grow tomatoes” https://youtu.be/abcdefghijk"):
        assert imagine.is_goal(g), g
    for n in ("open notes", "what's the weather", "help me write an email to sam", "play some music"):
        assert not imagine.is_goal(n), n
    v = imagine.parse_video("help me do what this video shows: “How to grow tomatoes” https://youtu.be/abcdefghijk")
    assert v == {"title": "How to grow tomatoes", "url": "https://youtu.be/abcdefghijk"}


def test_plan_keeps_only_real_roxxe_steps():
    raw = ('{"title": "Dropshipping store", "intro": "Let\'s go!", "steps": ['
           '{"who": "roxxe", "do": "research trending products and put it in a spreadsheet"},'
           '{"who": "roxxe", "do": "Sign up for Shopify"},'
           '{"who": "you", "do": "Pick a product"},'
           '{"who": "roxxe", "do": "remind me to check sales friday at 5pm"}]}')
    p = imagine.parse_plan(raw)
    whos = [s["who"] for s in p["steps"]]
    assert whos == ["roxxe", "you", "you", "roxxe"]
    shown = imagine.show_plan(p)
    assert "Want me to start?" in shown and "my 2 steps" in shown
    assert imagine.parse_plan("not json") is None


def test_homework_parse():
    assert imagine.parse_homework("do my math homework in GoodNotes with the pen") == {"mode": "pen", "app": "GoodNotes"}
    assert imagine.parse_homework("answer the questions on my screen in pages") == {"mode": "type", "app": "pages"}
    assert imagine.parse_homework("finish this worksheet") == {"mode": "type", "app": ""}
    assert imagine.parse_homework("what is homework") is None


def test_new_skills_allowed():
    assert {"handwrite", "call_alerts"} <= language.ALLOWED


def _run(c):
    import asyncio
    return asyncio.run(c)


def _st():
    from app.orchestrator import TurnState
    return TurnState()


def test_fortune_and_plan_flow(services):
    from hub_fakes import FakeBackend

    sent = []

    async def send(ev):
        sent.append(ev)

    o = services.orchestrator
    out = _run(o.handle(send=send, text="open my fortune cookie", conversation_id=None, upload_ids=[],
                        incognito_key=None, state=_st()))
    assert "Lucky numbers" in out["answer"]

    services.link.connected = True
    ran = []

    async def fake_request(service, action, payload, **kw):
        ran.append((service, action, payload))
        return {"steps": [{"result": "ok"}]}

    services.link.request = fake_request
    plan_json = ('{"title": "Tomato garden", "intro": "Fun!", "steps": ['
                 '{"who": "roxxe", "do": "search the web for when to plant tomatoes"},'
                 '{"who": "you", "do": "Buy seedlings"}]}')
    services.pc_backend = FakeBackend([[{"type": "token", "text": plan_json}]])
    out = _run(o.handle(send=send, text="help me start a tomato garden this spring", conversation_id=None,
                        upload_ids=[], incognito_key=None, state=_st()))
    assert "Want me to start?" in out["answer"]
    conv = next(e["id"] for e in sent if e.get("type") == "conversation" and e.get("id"))
    conv = [e["id"] for e in sent if e.get("type") == "conversation"][-1]
    services.pc_backend = FakeBackend([[{"type": "token", "text": "Plant after the last frost."}]] * 5)
    out = _run(o.handle(send=send, text="yes", conversation_id=conv, upload_ids=[], incognito_key=None, state=_st()))
    assert out["model"] == "steps"
    tasks = services.db.query("SELECT text FROM tasks WHERE source = 'plan'")
    assert [t["text"] for t in tasks] == ["Buy seedlings"]
