"""Company rules (and reminders), the training program, team workflows, feedback and the account."""
import asyncio
import json

from app import feedback, rulebook, team


def _owner(tmp_path, name="o"):
    from app.db import Database

    d = Database(tmp_path / f"{name}.db", "ab" * 32)
    d.set_setting("business_mode", True)
    code = team.make_seat("manager", "RBQ7")
    team.activate_seat(d, code, asyncio.run(team.check_seat(d, code)), "Maya Lopez", company="Sweet Crumbs")
    return d


class _Link:
    connected = False


class _Deps:
    def __init__(self, db):
        self.db = db
        self.link = _Link()


class _Orch:
    """Stands in for the brain: answers the AI's questions from a list (or fails, like a busy Mac)."""

    def __init__(self, db, answers=None):
        self.deps = _Deps(db)
        self.answers = list(answers or [])
        self.asked = []

    async def _small_model(self, prompt, n=300, role="medium", fmt=None, show=None):
        self.asked.append(prompt)
        if not self.answers:
            raise RuntimeError("no model")
        return self.answers.pop(0)

    async def _side_check(self, prompt, n=90, fmt=None):
        return await self._small_model(prompt, n)

    async def _wait_model(self, answer, seconds):
        return await answer


def test_rules_are_a_list_every_roxxe_follows(tmp_path):
    db = _owner(tmp_path)
    rulebook.add_rules(db, "- Never offer more than 10% off without a manager.\n2. Sign emails \u201cThe Sweet Crumbs team\u201d.")
    rulebook.add_rules(db, "Never offer more than 10% off without a manager.")  # already there
    rs = rulebook.rules(db)
    assert [r["text"] for r in rs] == ["Never offer more than 10% off without a manager.", "Sign emails \u201cThe Sweet Crumbs team\u201d."]
    from app import hub
    assert "10% off" in hub.company_rules(db)  # what every Roxxe on the team follows when it writes
    assert rulebook.edit_rule(db, rs[1]["id"], "Sign emails \u201cSweet Crumbs\u201d.")
    assert rulebook.remove_rule(db, rs[0]["id"]) and len(rulebook.rules(db)) == 1
    assert "10% off" not in hub.company_rules(db)


def test_old_free_text_rules_become_the_list(tmp_path):
    db = _owner(tmp_path)
    from app import hub
    s = hub._store(db)
    s["rules"] = "- Be kind.\n- Never promise refunds."
    hub._save(db, s)
    assert [r["text"] for r in rulebook.rules(db)] == ["Be kind.", "Never promise refunds."]


def test_a_reminder_when_something_breaks_a_rule(tmp_path):
    db = _owner(tmp_path)
    rulebook.add_rules(db, "Never offer more than 10% off without a manager.\nAlways reply to customers within one day.")
    o = _Orch(db)  # no AI needed: a number over the rule's limit is caught plainly
    found = asyncio.run(rulebook.watch(o, "write the customer an email offering 25% off", "Hi! Here's 25% off your next order."))
    assert found and "10%" in found[0]["text"] and not o.asked
    assert "Company rule" in rulebook.reminder_text(found)
    assert not asyncio.run(rulebook.watch(o, "offer them 5% off", "Here's 5% off."))  # within the rule
    assert db.get_setting(rulebook.REMINDED) == 1


def test_the_ai_judges_only_rules_that_could_apply(tmp_path):
    db = _owner(tmp_path)
    rulebook.add_rules(db, "Never promise a delivery date to a customer.\nWear the uniform on shift.")
    o = _Orch(db, [json.dumps({"broken": [1], "why": "The email promises delivery by Friday."})])
    found = asyncio.run(rulebook.watch(o, "tell the customer their delivery arrives friday", "Your delivery will arrive on Friday!"))
    assert found and found[0]["text"].startswith("Never promise") and "Friday" in found[0]["why"]
    assert "uniform" not in o.asked[0]  # only rules sharing a word with the request are checked
    o2 = _Orch(db)
    assert not asyncio.run(rulebook.watch(o2, "what's the weather", "Sunny.")) and not o2.asked  # nothing to check: no AI call


def test_training_is_built_from_the_material_only(tmp_path):
    db = _owner(tmp_path)
    material = ("Opening the shop:\nUnlock at 6:30 am. Turn on both ovens first.\nCount the till: it starts with $150.\n\n"
                "Customers:\nGreet everyone within 10 seconds. Offer a free sample of the day.")
    o = _Orch(db)
    t = asyncio.run(rulebook.build(o, material, "Welcome to Sweet Crumbs", use_brain=False))
    assert t["state"] == "ready" and [m["title"] for m in t["modules"]] == ["Opening the shop", "Customers"]
    assert not o.asked  # the AI never writes a lesson or a quiz
    for m in t["modules"]:
        assert len(m["quiz"]) == 2
        for q in m["quiz"]:
            assert len(set(q["choices"])) == len(q["choices"]) and rulebook._ok_quiz(q)
            if q["q"].startswith("Fill in the blank: "):  # the right answer put back gives the company's own sentence
                assert q["q"][19:].replace("____", q["choices"][q["answer"]]) in m["points"]


def test_old_quizzes_with_wrong_answers_are_made_again(tmp_path):
    db = _owner(tmp_path)
    bad = {"q": "How much?", "choices": ["$500", "$750", "$1000", "$10000"], "answer": 3}
    rulebook._save(db, training={"state": "ready", "built_at": 1.0, "modules": [
        {"id": 1, "title": "Money", "points": ["The deposit is $1000.", "Never take cash."], "quiz": [bad]}]})
    qs = rulebook.training(db)["modules"][0]["quiz"]
    assert qs[0]["choices"][qs[0]["answer"]] == "$1,000" and bad not in qs


def test_training_works_without_the_ai(tmp_path):
    db = _owner(tmp_path)
    t = asyncio.run(rulebook.build(_Orch(db), "Safety:\nWash hands before baking. Keep the back door closed.\n\n"
                                           "Closing:\nTurn off the ovens. Lock both doors.", use_brain=False))
    assert t["state"] == "ready" and [m["title"] for m in t["modules"]] == ["Safety", "Closing"]
    assert all(m["quiz"] for m in t["modules"])


def test_an_employee_takes_the_training_in_the_chat(tmp_path):
    db = _owner(tmp_path)
    asyncio.run(rulebook.build(_Orch(db), "Safety:\nWash hands before baking. Keep the back door closed.\n\n"
                                       "Closing:\nTurn off the ovens. Lock both doors.", use_brain=False))
    o = _Orch(db)
    sent = []

    async def send(ev):
        sent.append(ev)

    r = asyncio.run(rulebook.handle(o, "start my training", 7, send))
    assert "Module 1 of 2: Safety" in r and "Question 1" in r and sent[-1]["type"] == "choices"
    q = rulebook._sessions[7]["module"]["quiz"][0]
    right = "ABCD"[q["answer"]]
    r = asyncio.run(rulebook.handle(o, right, 7, send))
    assert r.startswith("Right!")
    q2 = rulebook._sessions[7]["module"]["quiz"][1]
    wrong = "ABCD"[(q2["answer"] + 1) % len(q2["choices"])]
    r = asyncio.run(rulebook.handle(o, wrong, 7, send))
    assert "Not quite" in r and "Module done: Safety" in r and "1 of 2" in r
    assert rulebook.progress_summary(db) == {"done": 1, "total": 2, "score": 50}
    assert team.progress(db)["training"]["done"] == 1  # goes to the owner with the AI License results


def test_managers_report_counts_only(tmp_path):
    db = _owner(tmp_path)
    c = team.info(db)
    c["members"] = {"d1": {"name": "Sam", "token": "t" * 20}}
    team._save(db, c)
    code, _ = team.owner_report(db, "Bearer " + "t" * 20, {"device_id": "d1", "progress": {
        "training": {"done": 2, "total": 3, "score": 80, "secret": "x"}, "feedback": {"up": 4, "down": 1}, "reminders": 2}})
    assert code == 200
    p = team.info(db)["members"]["d1"]["progress"]
    assert p["training"] == {"done": 2, "total": 3, "score": 80} and p["feedback"] == {"up": 4, "down": 1} and p["reminders"] == 2
    v = rulebook.view(db)
    assert v["people"][0] == {"name": "Sam", "done": 2, "total": 3, "score": 80}


def test_a_shared_workflow_reaches_employees(tmp_path):
    db = _owner(tmp_path)
    w = rulebook.share_workflow(db, {"name": "send a quote", "steps": [
        {"app": "Numbers", "target": "Quote template", "say": "Open the quote template", "evil": "rm -rf"},
        {"say": "Type the price", "type_here": True}, {"nothing": 1}]}, "Maya")
    assert w["name"] == "send a quote" and len(w["steps"]) == 2 and "evil" not in w["steps"][0]
    from app import hub
    v = hub.view(db, hub.OWNER)
    assert v["workflows"][0]["name"] == "send a quote"  # employees get it with the Hub
    assert "source" not in v["training"]

    from app.db import Database
    emp = Database(tmp_path / "e.db", "ab" * 32)
    emp.set_setting("business_mode", True)
    code = team.make_seat("employee", "RBQ7")
    team.activate_seat(emp, code, asyncio.run(team.check_seat(emp, code)), "Sam", "Sales")
    c = team.info(emp)
    c["joined"] = True
    team._save(emp, c)
    emp.set_setting(hub.CACHE, v)
    saved = []

    class Link:
        connected = True

        async def request(self, svc, act, p, timeout=0):
            saved.append((svc, act, p["op"], p["name"]))
            return {"saved": True}

    class Svc:
        pass

    s = Svc()
    s.db, s.link = emp, Link()
    assert asyncio.run(rulebook.install_workflows(s)) == 1
    assert saved == [("skills", "library", "save", "send a quote")]
    assert asyncio.run(rulebook.install_workflows(s)) == 0  # only once
    assert rulebook.unshare_workflow(db, w["id"]) and not rulebook.workflows(db)


def test_feedback_counts_and_the_problem_report(tmp_path):
    db = _owner(tmp_path)
    feedback.rate(db, True)
    feedback.rate(db, True)
    feedback.rate(db, False, "slow")
    c = feedback.counts(db)
    assert c == {"up": 2, "down": 1, "helpful": 67, "why": {"slow": 1}}
    feedback.note(db, "problem", "The orb disappeared")
    assert feedback.view(db)["notes"][0]["kind"] == "problem"
    text = feedback.report_text(db, "1.36.0", "local", {"Screen Recording": False}, "It froze")
    assert "Roxxe 1.36.0" in text and "Screen Recording: OFF" in text and "It froze" in text


def test_the_account_and_signing_out(tmp_path):
    db = _owner(tmp_path)
    a = feedback.account(db)
    assert a["name"] == "Maya Lopez" and a["seat"] == "manager" and a["initials"] == "ML" and a["seat_code"].startswith("RXM-")
    a = feedback.update_account(db, name="Maya L", email="maya@example.com")
    assert a["name"] == "Maya L" and a["email"] == "maya@example.com" and team.info(db)["your_name"] == "Maya L"
    try:
        feedback.update_account(db, email="nope")
        raise AssertionError("a bad email was accepted")
    except ValueError:
        pass
    feedback.sign_out(db)
    assert team.needs_seat(db) and team.info(db)["company_name"] == "Sweet Crumbs"  # asks for the code, keeps everything


def test_research_reads_only_the_website(tmp_path, monkeypatch):
    """No web searches by company name (other companies share names), and earlier same-name junk is taken out."""
    from app import companybrain as cb, companystudy as study, websearch

    db = _owner(tmp_path)
    cb.add_fact(db, "market", "Market (leviton.com): GreenConnect wireless lighting", src="web: leviton.com", conf=1, hold=True)
    searched = []

    async def no_search(*a, **k):
        searched.append(a)
        return []

    monkeypatch.setattr(websearch, "web_search", no_search)

    async def fake_site(orch, client, url, progress, public=None):
        cb.add_fact(db, "overview", "We bake bread every morning at 5.", src="website: home page", conf=2)
        return 1, 1, ["home page"]

    monkeypatch.setattr(study, "website", fake_site)
    monkeypatch.setattr(websearch, "_is_public_host", lambda h: True)
    r = asyncio.run(cb.research(_Orch(db), "sweetcrumbs.example", deep=False))
    assert r["state"] == "done" and not searched
    texts = [f["text"] for f in cb.facts(db) if f.get("status") != "removed"]
    assert "We bake bread every morning at 5." in texts and not any("leviton" in t for t in texts)


def test_a_javascript_site_is_read_like_a_browser(tmp_path):
    from app import companystudy as study

    db = _owner(tmp_path)
    empty = [("https://x.example/", "<html><head><title>X</title></head><body><div id=root></div></body></html>")]
    assert study.thin(empty)
    assert not study.thin([("https://x.example/", "<p>" + "We fix roofs in Minneapolis. " * 20 + "</p>")])

    class Link:
        connected = True

        async def request(self, svc, act, p, timeout=0):
            assert (svc, act) == ("mac", "read_site") and p["also"] == ["https://x.example/about"]
            return {"pages": [{"url": "https://x.example/", "html": "<p>We fix roofs.</p>"},
                              {"url": "https://x.example/login", "html": "<p>Log in</p>"}]}

    o = _Orch(db)
    o.deps.link = Link()
    got = asyncio.run(study.rendered(o, "https://x.example/", ["https://x.example/about"]))
    assert got == [("https://x.example/", "<p>We fix roofs.</p>")]  # the log-in page is skipped
