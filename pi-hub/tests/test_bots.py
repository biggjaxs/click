"""Bots: making, finding, scheduling, and talking to them."""
import datetime as dt

from app import bots


class FakeDB:
    def __init__(self):
        self.s = {}

    def get_setting(self, k, d=None):
        return self.s.get(k, d)

    def set_setting(self, k, v):
        self.s[k] = v


def test_guess_names_and_schedules():
    g = bots.guess("make a bot that finds the top tech news every morning at 7")
    assert g["name"] == "Tech News Scout" and g["web"] and g["schedule"]["time"] == "07:00"
    g = bots.guess("I want a bot to check the price of a ps5 every friday at 5pm")
    assert g["schedule"] == {"days": [4], "time": "17:00"} and g["web"]
    g = bots.guess("create a bot called Gym Buddy that gives me a workout")
    assert g["name"] == "Gym Buddy" and not g.get("schedule")


def test_make_edit_delete_and_limits():
    db = FakeDB()
    a = bots.make(db, {"name": "Study Buddy", "job": "quiz me"})
    b = bots.make(db, {"name": "News Scout", "job": "news", "web": True})
    assert a["color"] != b["color"] and len(bots.all_bots(db)) == 2
    # editing by id (even renaming) keeps the same bot
    a2 = bots.make(db, {"id": a["id"], "name": "Quiz Pal", "job": "quiz me harder"})
    assert a2["id"] == a["id"] and len(bots.all_bots(db)) == 2 and bots.find(db, "quiz pal")["job"] == "quiz me harder"
    assert bots.delete(db, b["id"]) and len(bots.all_bots(db)) == 1
    for i in range(bots.MAX_BOTS - 1):
        bots.make(db, {"name": f"Bot {i}", "job": "x"})
    try:
        bots.make(db, {"name": "One Too Many", "job": "x"})
        raise AssertionError("should refuse")
    except ValueError:
        pass


def test_addressing_a_bot():
    db = FakeDB()
    bots.make(db, {"name": "Study Buddy", "job": "quiz me"})
    for text in ("@Study Buddy quiz me on fractions", "ask study buddy to quiz me", "hey Study Buddy, quiz me"):
        got = bots.addressed(db, text)
        assert got and got[0]["name"] == "Study Buddy", text
    assert not bots.addressed(db, "what is a study buddy")


def test_commands_are_recognised():
    assert bots.CREATE_RE.match("make a bot that tells me a joke every day at 9am")
    assert bots.CREATE_RE.match("create a bot called Chef that suggests dinners")
    assert bots.LIST_RE.match("show me my bots")
    m = bots.DELETE_RE.match("delete the news scout bot")
    assert m and (m.group("name") or m.group("name2")).lower() == "news scout"
    assert not bots.CREATE_RE.match("what's a good robot vacuum")


def test_schedule_is_due_once_per_slot():
    now = dt.datetime.now()
    bot = {"schedule": {"days": [now.weekday()], "time": now.strftime("%H:%M")}, "last_run": 0}
    assert bots.due(bot)
    bot["last_run"] = now.timestamp()
    assert not bots.due(bot)
    assert not bots.due({"schedule": None, "last_run": 0})
    assert bots.describe_schedule({"days": [0, 1, 2, 3, 4], "time": "07:30"}) == "weekdays at 7:30 AM"
    assert bots.describe_schedule(None).lower().startswith("when you ask")


def test_half_remembered_names_and_what_to_search():
    db = FakeDB()
    for name, job in (("TechTide", "Fetches and displays the top 3 tech news stories for the morning."),
                      ("Price Watcher", "Look up the current best price for AirPods Pro and say where it is cheapest."),
                      ("Gym Buddy", "give me a workout")):
        bots.make(db, {"name": name, "job": job})
    b, asked = bots.addressed(db, "@Tech News Scout what's new today")
    assert b["name"] == "TechTide" and asked == "what's new today"
    assert "scout" not in bots.search_query(b, asked).lower()  # a vague ask searches the job, not leftover words
    b, asked = bots.addressed(db, "@price wacher how much are airpods max")
    assert b["name"] == "Price Watcher" and asked == "how much are airpods max"
    assert bots.search_query(b, "ps5") == "ps5 price"
    b, asked = bots.addressed(db, "@gym budy give me legs")
    assert b["name"] == "Gym Buddy" and asked == "give me legs"
    assert bots.addressed(db, "@Nobody hi") is None


def test_emoji_follows_the_subject_not_word_pieces():
    assert bots.pick_emoji("Fun Fact Bot tells me one fun science fact") == "🔬"
    assert bots.pick_emoji("a bot that tells jokes") == "😂"
    assert bots.pick_emoji("function benefit today already") == "🤖"
    assert bots.pick_emoji("cat facts") == "🐾"


def test_missions_and_own_chat():
    assert bots.mission_of("Find 10 local businesses that could hire my web design business in Minneapolis") == "leads"
    assert bots.mission_of("Find new customers for my bakery") == "leads"
    assert bots.mission_of("Research my competitors in lawn care in St Paul") == "research"
    assert bots.mission_of("Look up the current best price for AirPods Pro") == "watch"
    assert bots.mission_of("find fun events in duluth this weekend") == "find"
    assert bots.mission_of("Quiz me on spanish verbs") == "chat"
    db = FakeDB()
    b = bots.make(db, {"name": "Client Finder", "job": "find clients for my lawn care business in St Paul"})
    assert b["mission"] == "leads" and b["web"]  # task bots always use the web
    bots.set_field(db, b["id"], conversation_id=42)
    assert bots.by_conversation(db, 42)["id"] == b["id"] and bots.by_conversation(db, 7) is None
    assert "own chat" in bots.intro(bots.find(db, "client finder"))
    # editing keeps its chat
    again = bots.make(db, {"id": b["id"], "name": "Lead Hunter", "job": "find clients for my lawn care business"})
    assert again["conversation_id"] == 42


def test_bots_show_a_line_icon_not_an_emoji():
    assert bots.glyph_for({"emoji": "🔬", "job": "tell me a science fact"}) == "flask"
    assert bots.glyph_for({"emoji": "🔬", "mission": "research", "job": "research my competitors"}) == "radar"
    assert bots.glyph_for({"emoji": "🤖", "job": "find new clients for my bakery"}) == "target"
    assert bots.glyph_for({"emoji": "🤖", "job": "chat with me"}) == "spark"
    b = {"id": "x", "name": "Fact Bot", "emoji": "💡", "job": "a fact", "mission": "chat"}
    assert bots.public(b)["glyph"] == "bulb"
    assert not any(ord(ch) > 0x2600 for ch in bots.intro(b))  # the first message in its chat has no emoji
