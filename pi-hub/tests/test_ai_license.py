"""AI License course: the words that start it, the checks, and a whole run from start to license (no Mac needed)."""
import asyncio
import time

from app import ailicense as al


class FakeDB:
    def __init__(self):
        self.s = {}

    def get_setting(self, k, d=None):
        return self.s.get(k, d)

    def set_setting(self, k, v):
        self.s[k] = v


class FakeLink:
    connected = False
    capabilities = {}

    def __init__(self):
        self.files = []

    async def request(self, service, action, payload, timeout=0):
        self.files += payload["plan"]
        return {"steps": [{"ok": True}]}


class FakeDeps:
    def __init__(self):
        self.db, self.link = FakeDB(), FakeLink()


class FakeOrch:
    def __init__(self):
        self.deps = FakeDeps()


async def _noop(ev):
    pass


def say(orch, text):
    r = asyncio.run(al.handle(orch, text, _noop, 1))
    return None if r is None else str(r)


def test_start_words():
    for t in ["start my AI license", "I want to get my AI license", "AI license", "begin the ai driver's license course",
              "continue my AI license", "let's start the AI license training", "start my learner's permit"]:
        assert al.START_RE.search(t), t
    for t in ["start a timer", "what is a license", "open the license file", "teach me excel"]:
        assert not al.START_RE.search(t), t
    for t in ["my AI license", "show my AI license", "when does my AI license expire", "ai license status"]:
        assert al.STATUS_RE.search(t), t


def test_not_ours_when_idle():
    orch = FakeOrch()
    for t in ["next", "play drake", "what's the weather", "ok", "repeat"]:
        assert say(orch, t) is None, t


def test_car_and_safety_checks():
    assert al.car_parts("Write a post.") == {"context": False, "ask": True, "rules": False}
    assert al.car_parts("Write a post about our sale") == {"context": False, "ask": True, "rules": False}
    strong = "I run a small gym. Write an Instagram post about our 20% off spring sale. Upbeat, under 60 words, 3 hashtags."
    assert all(al.car_parts(strong).values())
    assert al.has_secret("card 4111 1111 1111 1111") and al.has_secret("my password is hunter2")
    assert not al.has_secret("Write a post about our sale for 20% off")
    assert al.safety_pick("2, 4 and 5") == {2, 4, 5}
    assert al.steer_count("Make it shorter and friendlier.\nAdd the time: 3pm") >= 2


def test_quiz_answers_read_right():
    opts = ["A customer's credit card number", "A draft email with no personal details", "An employee's salary", "x"]
    assert al.quiz_pick("b", opts) == 1
    assert al.quiz_pick("B)", opts) == 1
    assert al.quiz_pick("I think it's c", opts) == 2
    assert al.quiz_pick("a draft email with no personal details", opts) == 1  # option words, not the letter "a"
    assert al.quiz_pick("false", ["True", "False"]) == 1
    assert al.quiz_pick("banana", opts) is None


def _right(i):
    L = al.LESSONS[i]
    return "abcd"[L["answer"]] if L["check"] == "choice" else ""


def test_whole_course_to_license():
    orch = FakeOrch()
    r = say(orch, "start my AI license")
    assert "what name" in r.lower()
    r = say(orch, "jordan smith")
    assert "Lesson 1 of 6" in r and "Meet Roxxe" in r
    assert orch.deps.db.s["ai_license"]["name"] == "Jordan Smith"
    assert al.active(orch.deps.db)
    assert "Tap one of" in say(orch, "hmm")  # not an answer
    assert "Not quite" in say(orch, "b")  # wrong answers teach, and move on
    assert say(orch, "what's the capital of france") is None  # between lessons: normal questions still work
    assert "Ask Roxxe like a pro" in say(orch, "next lesson")
    assert "Right" in say(orch, "c) A client missed their 3pm appointment")
    say(orch, "next")
    assert "Right" in say(orch, _right(2))
    say(orch, "next")
    assert "Perfect" in say(orch, "2, 3, 5")
    say(orch, "next")
    assert "Right" in say(orch, _right(4))
    say(orch, "next")
    r = say(orch, "I run a cleaning business. Write a friendly follow-up text to a client after a job, under 40 words.")
    assert "All three" in r and "Prompt Library" in r and "test" in r
    assert any(f["name"] == "My Prompt Library.txt" for f in orch.deps.link.files)

    r = say(orch, "take the test")
    assert "Question 1 of 10" in r
    for q, opts, ans in al.QUIZ:
        r = say(orch, f"{'abcd'[ans]}) {opts[ans]}")  # the tap buttons' words
    assert "passed the test" in r and "Practical test" in r

    # the practical: their request goes to Roxxe as normal (the course waits), then "Grade my reply" grades it
    req = ("I own a bakery. A customer left a 2-star review because we got the cupcake flavor wrong and missed her "
           "call. Write a warm, short public reply that apologizes and offers a free replacement dozen. Under 80 words.")
    assert say(orch, req) is None
    assert orch.deps.db.s["ai_license"]["practical_prompt"] == req
    assert say(orch, "make it warmer") is None  # steering: Roxxe answers, the request stays the same
    r = say(orch, "Final: Hi there, I'm so sorry we got the flavor wrong for your daughter's party, and that nobody "
                  "picked up when you called. That's not okay. We'd love to make it right with a free dozen in the "
                  "flavor you wanted. Please call or message us and ask for Sam. Thank you for telling us.")
    assert "You passed" in r and "AIL-" in r
    lic = orch.deps.db.s["ai_license"]["license"]
    assert lic["name"] == "Jordan Smith" and lic["quiz"] == 10 and lic["practical"] >= 8
    assert 364 < (lic["expires"] - time.time()) / 86400 <= 365
    card = [f for f in orch.deps.link.files if f["name"].startswith("AI License - ")][0]
    assert "Jordan Smith" in card["text"] and lic["number"] in card["text"]
    assert not al.active(orch.deps.db)
    assert "Valid until" in say(orch, "my AI license")
    assert "already licensed" in say(orch, "start my AI license")


def test_buttons_come_with_each_step():
    orch = FakeOrch()
    orch.deps.db.s["team"] = {}
    events = []

    async def send(ev):
        events.append(ev)
    asyncio.run(al.handle(orch, "start my AI license", send, 1))
    asyncio.run(al.handle(orch, "Sam Fox", send, 1))
    assert events[-1]["type"] == "choices" and events[-1]["options"][0].startswith("a) ")
    asyncio.run(al.handle(orch, "a", send, 1))
    assert events[-1]["options"][0] == "Next lesson"


def test_grade_my_reply_uses_roxxes_last_answer():
    class DB(FakeDB):
        def query(self, sql, params=()):
            return [{"role": "assistant", "content": "Hi Jess, I'm so sorry we mixed up the flavor for your "
                     "daughter's party and that nobody answered your call. We'd love to make it right with a fresh "
                     "dozen on us. Thank you for telling us."}, {"role": "user", "content": "x"}]
    orch = FakeOrch()
    orch.deps.db = DB()
    orch.deps.db.s["ai_license"] = {"stage": "practical", "name": "A B", "quiz_score": 9}
    assert say(orch, "I own a bakery. Write a warm, short reply to this review that apologizes and offers a free "
                     "dozen. Under 80 words.") is None
    r = say(orch, "Grade my reply")
    assert "/12" in r and "You passed" in r


def test_every_check_is_instant():
    """No AI model is ever asked: the grading can't keep anyone waiting."""
    class Boom(FakeOrch):
        async def _small_model(self, *a, **k):
            raise AssertionError("the course asked the AI model")
    orch = Boom()
    orch.deps.link.connected = True
    orch.deps.db.s["ai_license"] = {"stage": "drill", "lesson": 5, "name": "A B"}
    t0 = time.time()
    r = say(orch, "Write a fun Instagram post about the big spring sale at our pet store this weekend")
    assert "Context" in r and time.time() - t0 < 1


def test_pause_resume_and_fail_retry():
    orch = FakeOrch()
    say(orch, "start my AI license")
    say(orch, "Pat Lee")
    assert "Paused" in say(orch, "pause")
    assert not al.active(orch.deps.db)
    assert say(orch, "repeat") is None  # paused: Roxxe's normal "repeat" works again
    assert "paused at **Lesson 1" in say(orch, "my AI license")
    assert "Lesson 1 of 6" in say(orch, "continue my AI license")
    s = orch.deps.db.s["ai_license"]
    s.update({"stage": "quiz", "quiz_i": 0, "quiz_right": 0})
    for q, opts, ans in al.QUIZ:
        r = say(orch, "abcd"[(ans + 1) % len(opts)])  # every answer wrong
    assert "0/10" in r and "try again" in r
    assert "Question 1 of 10" in say(orch, "take the test")


def test_safety_rule_fails_practical():
    orch = FakeOrch()
    orch.deps.db.s["ai_license"] = {"stage": "practical", "name": "A B", "quiz_score": 9}
    r = say(orch, "I own a bakery, customer card 4111 1111 1111 1111. Write a short friendly reply under 60 words.\n---\n"
                  "Hi, so sorry about the wrong flavor and the missed call. We'd love to replace your dozen for free. "
                  "Thank you for telling us.")
    assert "| Followed the safety rules | 0/3 |" in r


def test_expired_license_renews():
    orch = FakeOrch()
    now = time.time()
    orch.deps.db.s["ai_license"] = {"license": {"name": "Pat Lee", "issued": now - 400 * 86400, "expires": now - 35 * 86400,
                                                "number": "AIL-2025-000001", "quiz": 9, "practical": 10}}
    assert "Expired" in say(orch, "my ai license")
    assert "Renewing" in say(orch, "renew my AI license")
    assert al.active(orch.deps.db)


def test_certificate_escapes_name():
    lic = {"name": "<script>x</script>", "issued": 0, "expires": 86400, "number": "AIL-1970-000001", "quiz": 8,
           "practical": 9}
    assert "<script>x" not in al.certificate_html(lic)


def test_through_the_real_chat_pipeline(services):
    """The course works inside Roxxe's real message handler: answers aren't split into steps, 'ok' isn't small talk,
    and 'under 25 words' in a drill answer doesn't squeeze Roxxe's own reply."""
    from hub_fakes import FakeBackend
    from app.orchestrator import TurnState

    services.pi_backend = FakeBackend([[{"type": "token", "text": "Paris."}]])
    services.pi_backend.source = "pi"
    o = services.orchestrator

    def chat(text, conv=None):
        events = []

        async def send(ev):
            events.append(ev)
        out = asyncio.run(o.handle(send=send, text=text, conversation_id=conv, upload_ids=[], incognito_key=None,
                                   state=TurnState()))
        return out, "".join(e.get("text", "") for e in events if e["type"] == "token")

    out, said = chat("start my AI license")
    conv = out.get("conversation_id") or services.db.query("SELECT id FROM conversations")[-1]["id"]
    assert "what name" in said.lower()
    out, said = chat("Jordan Smith", conv)
    assert "Lesson 1 of 6" in said
    _, said = chat("a) They stay on this computer", conv)  # a tap answer: not small talk, not split into steps
    assert "Right" in said
    _, said = chat("next lesson", conv)
    assert "Ask Roxxe like a pro" in said
    out, said = chat("what is the capital of france", conv)  # mid-lesson: Roxxe answers it, the lesson waits
    assert services.db.get_setting("ai_license")["stage"] == "drill"
    chat("c", conv)
    out, said = chat("what is the capital of france", conv)  # between lessons: Roxxe answers it as normal
    assert "Lesson" not in said
    assert services.db.get_setting("ai_license")["stage"] == "between"  # and the course waits
    msgs = services.db.query("SELECT role FROM messages WHERE conversation_id = ?", (conv,))
    assert len(msgs) >= 10  # the course's messages are saved in the chat like any other


def test_reset_asks_first():
    orch = FakeOrch()
    orch.deps.db.s["ai_license"] = {"name": "Test Driver", "license": {"name": "Test Driver", "issued": 0,
                                                                        "expires": time.time() + 9e6, "number": "x",
                                                                        "quiz": 9, "practical": 9}}
    assert "Reset it?" in say(orch, "reset my AI license")
    assert say(orch, "no thanks") is None  # not a yes: nothing deleted, and the message is Roxxe's as normal
    assert orch.deps.db.s["ai_license"]["license"]
    say(orch, "reset my AI license")
    assert "cleared" in say(orch, "yes")
    assert orch.deps.db.s["ai_license"] == {}
    assert "don't have an AI License" in say(orch, "my AI license")
    assert "no AI License progress" in say(orch, "reset my AI license")


def test_an_unfinished_course_pauses_after_two_hours(tmp_path):
    from app import ailicense as al
    from app.db import Database

    db = Database(tmp_path / "x.db", "ab" * 32)
    al._save(db, {"stage": "drill", "lesson": 2})
    assert al.active(db)
    s = al._state(db)
    s["at"] = 0  # days ago (also states saved before this rule)
    db.set_setting(al.KEY, s)
    assert not al.active(db)
    assert al._state(db)["stage"] == "paused" and al._state(db)["resume"] == "drill" and al._state(db)["lesson"] == 2
