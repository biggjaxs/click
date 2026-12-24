"""v1.38: company rules win however they're worded, nothing made up about the person, requests in two halves."""
import pytest

from app import inapp, language, rulesense, truth

RULES = [{"id": i, "text": t} for i, t in enumerate([
    "no cold call", "No going out to eat during break", "phones away on the shop floor", "Always wear a name tag", "We don't take cash",
    "No personal use of the company van unless a manager approves", "Smoking is not allowed near the entrance", "never share client addresses"])]


@pytest.mark.parametrize("q,want", [
    ("can i cold call people?", "no cold call"), ("is it ok to cold call a lead today", "no cold call"), ("are we allowed to make cold calls", "no cold call"),
    ("should I cold-call some new customers", "no cold call"), ("I'm gonna cold call 20 businesses this afternoon", "no cold call"),
    ("write me a cold call script", "no cold call"), ("is cold calling allowed", "no cold call"), ("would it be ok if I did some cold calling", "no cold call"),
    ("can i go out to eat on my break", "No going out to eat during break"), ("can we go out for lunch during our break", "No going out to eat during break"),
    ("can customers pay cash", "We don't take cash"), ("do we take cash", "We don't take cash"),
    ("can i share a client's address with a friend", "never share client addresses"), ("can i smoke near the entrance", "Smoking is not allowed near the entrance"),
])
def test_forbidden_however_its_asked(q, want):
    got = rulesense.verdict(RULES, q)
    assert (got and got[0] in ("no", "ask") and got[1]["text"]) == want if want else got is None


@pytest.mark.parametrize("q", [
    "can i call a customer back who left a voicemail", "can i email a lead", "is it cold outside today", "what is a cold call", "remind the team about the no cold call rule",
    "write an email telling the team we don't cold call", "can i take my break now", "how do i answer the phone", "can i eat lunch at my desk", "thanks", "why can't we cold call",
])
def test_not_forbidden(q):
    assert rulesense.verdict(RULES, q) is None


def test_must():
    assert rulesense.verdict(RULES, "do i have to wear my name tag")[0] == "must"
    assert rulesense.verdict(RULES, "do we really need to wear name badges")[0] == "must"


def test_rules_become_clear_sentences():
    assert rulesense.tidy("no going out to eat during break") == "No one can go out to eat during break"
    assert rulesense.tidy("no using phones at the counter") == "No one can use phones at the counter"
    assert rulesense.tidy("Always wear a name tag") == "Always wear a name tag"
    assert rulesense.verdict([{"id": 1, "text": rulesense.tidy("no going out to eat during break")}], "can i go out to eat on break")[0] == "no"
    assert rulesense.verdict([{"id": 1, "text": rulesense.tidy("no cold call")}], "can i cold call people")[0] == "no"


@pytest.mark.parametrize("t,sure", [
    ("no going out to eat during break", False), ("from now on nobody can use their phone at the counter", True), ("new rule: always greet customers", True),
    ("our policy is no refunds after 30 days", True), ("employees can't wear hats", False), ("make it a rule that everyone clocks out by 6", True),
    ("no thanks", None), ("no problem at all", None), ("no way that worked", None), ("can we make a rule?", None), ("from now on call me Al", None), ("no phone", None),
])
def test_rules_said_in_the_chat(t, sure):
    got = rulesense.looks_like_rule(t)
    assert (got[1] if got else None) == sure


@pytest.mark.parametrize("t,q,new", [
    ("open youtube and play the first mrbeast video", "mrbeast", False), ("play the latest mrbeast video", "mrbeast", True), ("can you go to youtube and watch the newest video by Mark Rober", "Mark Rober", True),
    ("play the first video of mrbeast on youtube", "mrbeast", False), ("put on a lofi video", "lofi", False), ("pull up youtube and play lofi beats", "lofi beats", False),
    ("open youtube, then play thriller", "thriller", False),
])
def test_videos(t, q, new):
    p = language.plan(t)["plan"]
    assert len(p) == 1 and p[0]["video"]["q"] == q and p[0]["video"]["new"] is new and "youtube.com/results" in p[0]["url"]


def test_not_videos():
    for t in ("play Drake", "play some music", "play this video", "open youtube", "open youtube.com", "go to youtube.com", "open youtube in chrome", "show me youtube", "open up youtube please",
              "open netflix.com and youtube.com", "play my video", "watch tv", "play the training video", "watch our safety video"):
        assert inapp.steps(t) is None, t


@pytest.mark.parametrize("t,q", [
    ("open the app store and search youtube", "youtube"), ("open the app store and search for youtube", "youtube"), ("go to the app store and find the spotify app", "spotify"),
    ("search the app store for photo editors", "photo editors"), ("look for duolingo in the app store", "duolingo"), ("can you open up the app store, then look up notion please", "notion"),
    ("open app store and download slack", "slack"),
])
def test_app_store(t, q):
    p = language.plan(t)
    assert p["plan"] == [{"skill": "app_search", "app": "App Store", "query": q}]


def test_which_app():
    apps = ["Photo Booth", "Calculator", "Google Chrome", "App Store"]
    for t in ("where is photo booth", "where's photobooth?", "Where can I find the Photo Booth app", "find photo booth", "i can't find photo booth on my mac", "show me where photo booth is"):
        assert inapp.app_named(t, apps) == "Photo Booth", t
    assert inapp.app_named("show me calculator", apps) is None and inapp.app_named("can you show me the calculator", apps) is None  # that opens it
    assert inapp.app_named("where is my budget", apps) is None and inapp.app_named("where is paris", apps) is None


def test_parse_videos():
    page = '"videoRenderer":{"videoId":"abcdefghijk","title":{"runs":[{"text":"Fan \\"edit\\""}]},"ownerText":{"runs":[{"text":"Someone"}]}}' \
           '"videoRenderer":{"videoId":"bbbbbbbbbbb","title":{"runs":[{"text":"Real one"}]},"ownerText":{"runs":[{"text":"MrBeast"}]}}'
    v = inapp.parse_videos(page)
    assert v[0]["title"] == 'Fan "edit"' and inapp.pick(v, {"q": "mrbeast", "new": True})["id"] == "bbbbbbbbbbb"
    assert inapp.pick(v, {"q": "mrbeast", "n": 0})["id"] == "abcdefghijk" and inapp.pick([], {"q": "x"}) is None


def run(answer, asked, known="My name is Alex"):
    g, out = truth.Guard(known, asked), ""
    for i in range(0, len(answer), 3):
        out += g.feed(answer[i:i + 3])
    return out + g.end()


def test_nothing_made_up_about_the_person():
    assert "Jordan" not in run("Hi Jordan! Since you're 10 years old, try chess. Pick a set you like.", "what should i do this weekend")
    assert run("Hi Alex! Try a walk.", "what should i do") == "Hi Alex! Try a walk."
    out = run("I'm Jordan, a 10-year-old from Texas. I love cleaning.", "write a short bio about me")
    assert "Jordan" not in out and "I love cleaning." in out
    assert run("You're 36 years old.", "I was born in 1990, how old am I in 2026") == "You're 36 years old."
    assert run("You live in Denver, so pack a coat.", "what should I pack") == ""
    same = "You're welcome! You are right, and you're 10 minutes early. Here are 3 tips:\n- Do it\n- You're done."
    assert run(same, "thanks") == same
    letter = "Hi Jordan,\n\nYour order is late."
    assert run(letter, "write an email to a customer that their order is late") == letter


def test_guard_doesnt_hold_plain_text():
    g = truth.Guard("", "why is the sky blue")
    shown = g.feed("The sky is blue because ")
    assert len(shown) > 15


def test_memories_need_the_persons_own_words():
    assert not truth.said_it("My name is Jordan", "write a bio about me") and not truth.said_it("I'm 10 years old", "what should i do today")
    assert truth.said_it("My name is Jordan", "hey im jordan") and truth.said_it("I'm 10 years old", "i am ten") and truth.said_it("Prefers short answers", "keep it short")
    assert truth.said_it("Runs a bakery in Duluth", "i run a bakery in duluth")


@pytest.mark.parametrize("rule,q,no", [
    ("phones away on the shop floor", "can i use my phone on the shop floor", True), ("phones must be kept away at the register", "is it ok to have my phone at the register", True),
    ("cell phones off during meetings", "can i use my phone during meetings", True), ("phones away on the shop floor", "can i check my phone at lunch in the break room", False),
    ("Turn off the lights at night", "can i turn on the lights at night", False), ("Clean off the tables", "can i clean the tables", False),
])
def test_away_rules(rule, q, no):
    got = rulesense.verdict([{"id": 1, "text": rule}], q)
    assert bool(got and got[0] == "no") is no


def test_a_rule_said_in_the_chat_needs_a_yes(tmp_path):
    import asyncio
    from types import SimpleNamespace as N

    from app import rulebook, team
    from app.db import Database

    db = Database(tmp_path / "r.db", "ab" * 32)
    team.setup_owner(db, "Bright Path", "Alex")
    orch = N(deps=N(db=db, link=N(connected=False)))
    say = lambda t: asyncio.run(rulebook.handle(orch, t, 5))  # noqa: E731
    assert "Should I make this" in str(say("no going out to eat during break")) and not rulebook.rules(db)
    assert "Added" in str(say("yes")) and rulebook.rules(db)[0]["text"] == "No one can go out to eat during break"
    assert say("yes") is None
    assert "**No.**" in rulebook.may_i(db, "can i go out to eat on my break")
    assert "Added" in str(say("new rule: no discounts over 10%")) and "past your own rule" in rulebook.may_i(db, "can i give 20% off")
    assert rulebook.may_i(db, "can i give 5% off").startswith("Yes")
    db.close()
