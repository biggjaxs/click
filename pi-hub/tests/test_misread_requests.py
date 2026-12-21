"""Requests that were misread: the message ended up in the To box, the request itself was saved as the note, and a page
with a working button became a made-up business's website."""
import asyncio

import pytest

from app import coding, language, sitebuilder, steps, think, webhelp


def one(text):
    got = language.plan(text)
    assert got and len(got["plan"]) == 1, (text, got)
    return got["plan"][0]


@pytest.mark.parametrize("text,to,about", [
    ("email my teacher Mr Lee that I will be late tomorrow and send it", "Mr Lee", "I will be late tomorrow"),
    ("email Sarah that the meeting moved to 3", "Sarah", "the meeting moved to 3"),
    ("send an email to my boss to let him know I'm sick", "my boss", "I'm sick"),
    ("write an email to coach to say practice was great, then send it now", "coach", "practice was great"),
    ("email my mom letting her know that I got home", "my mom", "I got home"),
])
def test_email_says_who_and_what(text, to, about):
    s = one(text)
    assert s["skill"] == "email_draft" and s["to"] == to
    body = s["text"].split("\n\n")  # their exact words, nothing made up, no AI needed
    assert body[0].startswith("Hi") and body[1].lower() == about.lower() + "." and body[2] == "Thank you,\n[Your name]"
    assert "compose" not in s and s["subject"].lower() == about.lower()
    assert "send it" not in str(s)


@pytest.mark.parametrize("text,to,key,value", [
    ("email bob about the meeting", "bob", "subject", "the meeting"),
    ("email sara@x.com saying thanks for lunch", "sara@x.com", "text", "thanks for lunch"),
    ("email Will about lunch", "Will", "subject", "lunch"),
    ("email IT about the printer", "IT", "subject", "the printer"),
    ("email bob about the meeting and send it", "bob", "subject", "the meeting"),
])
def test_emails_that_worked_still_do(text, to, key, value):
    s = one(text)
    assert s["to"] == to and s[key] == value


def test_a_message_never_ends_up_in_the_to_box():
    got = language.plan("email my teacher because I will be late")
    assert got is None  # (the AI planner works it out)


@pytest.mark.parametrize("text", ["write a short note in Notes about my dog Max who loves swimming",
                                  "make a note in my notes app about my dog Max who loves swimming",
                                  "write a short note about my dog Max who loves swimming"])
def test_note_is_written_not_copied(text):
    s = one(text)
    assert s["skill"] == "new_note" and "text" not in s
    assert s["compose"] == "a short note about my dog Max who loves swimming"


def test_exact_words_stay_exact():
    assert one("make a note in Notes saying buy milk")["text"] == "buy milk"
    s = one("make a note in Notes called groceries with eggs and bread")
    assert s["title"] == "groceries" and s["text"] == "eggs and bread"


@pytest.mark.parametrize("text", [
    "make me a simple web page with a button that counts clicks", "make a website that converts miles to km",
    "build me a web page with a countdown timer", "create a website where I can draw", "make me a site with a dice roller",
    "make a web page for my class with a quiz", "make me a webpage that changes color when I click it"])
def test_a_page_that_does_something_is_coded(text):
    assert sitebuilder.wants(text) is None and webhelp.wants(text) is None and coding.wants(text) == "web"


@pytest.mark.parametrize("text", [
    "make me a website", "make me a website for my bakery", "build a website for my clock repair shop",
    "make a website for my bakery with a button to call us", "make a website for my gym that tracks classes",
    "create a landing page for my game", "make me a portfolio site", "make me a web page about my dog"])
def test_business_sites_stay_sites(text):
    assert (sitebuilder.wants(text) or {}).get("kind") == "site"


def test_and_send_it_is_not_a_separate_job():
    t = steps.drop_send_it("email my teacher Mr Lee that I will be late tomorrow and send it")
    assert t == "email my teacher Mr Lee that I will be late tomorrow" and think.split_steps(t) is None
    for same in ["email bob about the bill and send it to accounting", "open Mail and send it", "send it"]:
        assert steps.drop_send_it(same) == same


def test_the_wix_helper_still_works_when_asked():
    assert webhelp.wants("build me a website with a timer on wix")["tool"] == "Wix"


def test_an_email_is_written_carefully_and_without_a_subject_line(services):
    asked = {}

    async def stream(msgs, tools, **k):
        asked.update(k)
        yield {"type": "token", "text": "Subject: Late\n\nDear Mr Lee,\nI will be late."}

    services.pc_backend.chat_stream = stream
    assert asyncio.run(services.orchestrator._compose("an email", email=True)) == "Dear Mr Lee,\nI will be late."
    assert asked["role"] == "medium"


def test_letterhead_above_the_greeting_is_dropped(services):
    async def stream(msgs, tools, **k):
        yield {"type": "token", "text": "[Your Name]\n[Your Address]\n\nSubject: Injury\n\nDear Coach,\n\nI hurt my ankle."}

    services.pc_backend.chat_stream = stream
    assert asyncio.run(services.orchestrator._compose("an email", email=True)) == "Dear Coach,\n\nI hurt my ankle."


def test_a_page_whose_script_is_missing_is_not_called_checked():
    assert not coding.has_script('<html><body><script src="app.js"></script></body></html>')
    assert not coding.has_script('<script id="roxxe-theme">var a=1</script><script> </script>')
    assert coding.has_script("<script>let n = 0</script>")


@pytest.mark.parametrize("to,hello", [("Mr Lee", "Hi Mr Lee,"), ("my coach", "Hi Coach,"), ("sarah", "Hi Sarah,"),
                                      ("my boss", "Hi,"), ("bob@x.com", "Hi,")])
def test_greeting(to, hello):
    assert language._greeting(to) == hello


def test_tell_her_she_becomes_you():
    assert "\n\nYou're hired.\n\n" in one("write an email to Sarah to tell her she's hired")["text"]


def test_a_question_in_an_email_keeps_its_question_mark():
    s = one("email my mom letting her know that i'm at school. can you pick me up at 4?")
    assert "\n\nI'm at school. Can you pick me up at 4?\n\n" in s["text"]


@pytest.mark.parametrize("change", ["n++;", "n += 2;", "n = n + 1;", "++n;"])
def test_a_number_that_changes_is_not_locked(change):
    assert "let n = 0" in coding.fix_consts(f"<script>const n = 0; function f() {{ {change} }}</script>")


@pytest.mark.parametrize("js", ["const n = 0; show(n === 1, n);", "const n = {}; n.count = 1; n.x++;", "const n = []; n[0] = 1;",
                                "const n = 0; // n = 1", "const n = 'n = 1';", "const n = 0; let m = 0; m.n = 2; const f = n => n;"])
def test_fixed_values_are_left_alone(js):
    assert coding.fix_consts(f"<script>{js}</script>") == f"<script>{js}</script>"


def test_only_little_pages_get_the_short_instructions():
    assert coding.is_tiny_page("make me a simple web page with a button that counts clicks")
    assert coding.is_tiny_page("build me a website with a countdown timer for my class")
    for big in ["make me a budget tracker", "make a web page with a to do list app that saves my tasks", "make me a game"]:
        assert not coding.is_tiny_page(big)
    assert "${" not in coding.TINY_WEB_PROMPT.format(task="x") and "=> {" in coding.TINY_WEB_PROMPT.format(task="x")
