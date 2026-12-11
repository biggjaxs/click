"""Pointing and screen questions asked the way people really talk (live-test failures, fixed as categories)."""
import pytest

from app import language
from app.intents import point_target
from app.orchestrator import SCREEN_INTENT, not_found_reply, screen_facts

POINT = {
    "point at the wifi thing at the top": "wifi",
    "wheres the trash can": "trash",
    "which one is the notes app at the bottom": "notes",
    "can u point to the submit button": "submit",
    "where is the search bar in this window": "search bar",
    "can you point to the downloads folder on the side": "downloads",
    "wheres the battery": "battery",
    "help me find the apple menu": "apple menu",
    "i cant find the back button": "back",
    # new ones, not used while fixing
    "yo where tf is the bluetooth symbol": "bluetooth",
    "um where's the close button on the top left": "close",
    "could u show me the volume thing up top": "volume",
    "where r the settings at": "settings",
    "i don't see the save button": "save",
    "pls point out the print button": "print",
    "where is the little clock in the corner": "clock",
    "which one is spotify in the dock": "spotify",
    "where's the next button down at the bottom of the page": "next",
    "help me find the share icon": "share",
}


@pytest.mark.parametrize("q,want", POINT.items())
def test_casual_where_questions_point_at_the_thing(q, want):
    assert point_target(q) == want


@pytest.mark.parametrize("q", ["where do i type my answer for number 2", "where should i put my name",
                               "find part time jobs for teens in st paul", "find cheap flights to denver"])
def test_not_a_thing_to_point_at(q):
    assert point_target(q) is None


@pytest.mark.parametrize("q", ["show me the square root key", "show me the volume", "show me the battery",
                               "show me the submit button", "pull up the search bar", "show me the wifi",
                               "show me the plus key", "bring up the clock", "show me the menu bar"])
def test_show_me_a_screen_thing_never_opens_an_app(q):
    assert language.plan(q, language.DialogState()) is None


@pytest.mark.parametrize("q,app", [("show me spotify", "Spotify"), ("open safari", "Safari"),
                                   ("bring up notes", "Notes"), ("show me calculator", "Calculator")])
def test_real_apps_still_open(q, app):
    assert language.plan(q, language.DialogState())["plan"] == [{"skill": "open_app", "app": app}]


@pytest.mark.parametrize("q", ["yo what am i looking at rn", "where do i type my answer for number 2", "whats number 5",
                               "can u see this", "explain this question", "help with #3", "where do i click"])
def test_screen_questions_look_at_the_screen(q):
    assert SCREEN_INTENT.search(q)


PAGE = """Algebra 1 HW 4.3
1) Solve by substitution: y = 2x + 1 and 3x + y = 16
2) Solve by elimination: 2x + 3y = 12 and 4x - 3y = 6
3) Solve 5(x - 2) = 3x + 4
4) What is 18% of $64.50?"""


def test_facts_quote_the_real_question_and_count():
    facts = " ".join(screen_facts("where do i type my answer for number 2", PAGE,
                                  "Boxes to type in (text fields) in Safari: 0"))
    assert "4 numbered questions" in facts
    assert "2x + 3y = 12" in facts
    assert "no boxes to type in" in facts


def test_facts_with_answer_boxes_dont_say_none():
    facts = " ".join(screen_facts("where do i type my answer for number 2", PAGE,
                                  "Boxes to type in (text fields) in Safari: 4"))
    assert "no boxes" not in facts


def test_facts_missing_question():
    assert any("no question 9" in f for f in screen_facts("explain question 9", PAGE))


def test_not_found_is_helpful():
    assert "scroll" in not_found_reply("submit")
    assert "try" not in not_found_reply("submit").split("open")[0] or "open submit" not in not_found_reply("submit")


# ---- one question, not the whole sheet --------------------------------------------------------------------------
from app.imagine import parse_homework, which_items  # noqa: E402
from app.orchestrator import WHOLE_SCREEN, ground_on_screen, where_to_type_reply  # noqa: E402


@pytest.mark.parametrize("q,nums,explain", [
    ("whats number 5 asking", ["5"], True), ("how do i do number 2", ["2"], True),
    ("idk how to do #7", ["7"], True), ("what does question 4 mean", ["4"], True),
    ("can u help me with problem 3 pls", ["3"], True), ("im stuck on q6", ["6"], True),
    ("answer number 5", ["5"], False), ("do questions 2 and 3", ["2", "3"], False),
    ("solve #2-4", ["2", "3", "4"], False), ("fill in number 8 for me", ["8"], False),
])
def test_one_question_is_just_that_question(q, nums, explain):
    hw = parse_homework(q)
    assert hw and hw["only"] == nums and hw["explain"] is explain


@pytest.mark.parametrize("q", ["what time does bus number 5 come", "play track number 3", "call number 2",
                               "whats on channel 4", "i have 2 dogs", "what is 5 times 3", "number 7"])
def test_numbers_that_arent_homework(q):
    hw = parse_homework(q)
    assert not (hw and hw.get("only"))


def test_whole_sheet_still_whole():
    assert "only" not in parse_homework("do my homework")
    assert which_items("questions 1 through 3") == ["1", "2", "3"]


def test_where_to_type_no_boxes_is_straight():
    facts = screen_facts("where do i type my answer for number 2", PAGE, "Boxes to type in (text fields) in Safari: 0")
    out = where_to_type_reply("where do i type my answer for number 2", facts)
    assert "isn't a box" in out and "2x + 3y = 12" in out
    assert where_to_type_reply("where do i type my answer", screen_facts(
        "where do i type my answer", PAGE, "Boxes to type in (text fields) in Safari: 3")) == ""


SCREEN = "Algebra 1 HW 4.3 1) Solve by substitution 2) Solve by elimination Show all work for full credit. Next Page"


@pytest.mark.parametrize("answer,keeps", [
    ("Click the “Submit” button at the bottom.", False),
    ("Type it in the Answer box next to it.", False),
    ("Look for the Show Work button, which reveals the answer field.", False),
    ("Press the “Next Page” button to keep going.", True),
    ("Number 2 is solved by elimination. Add the equations so y cancels.", True),
])
def test_made_up_buttons_are_taken_out(answer, keeps):
    out = ground_on_screen(answer, SCREEN)
    assert (out == answer) is keeps


@pytest.mark.parametrize("q,whole", [("what's on my whole screen", True), ("what apps do i have open", True),
                                     ("yo what am i looking at rn", False), ("whats number 5 asking", False)])
def test_front_window_unless_whole_screen(q, whole):
    assert bool(WHOLE_SCREEN.search(q)) is whole


# ---- memory never keeps one-off requests; the Trash; side answers --------------------------------------------------
from app.memory import is_one_off  # noqa: E402


@pytest.mark.parametrize("fact,one_off", [
    ("The user wants to understand black holes in a way that a 10-year-old can.", True),
    ("User asked for a poem about cats", True), ("The user is looking for a new laptop", True),
    ("User wants help with algebra homework", True), ("The user is trying to fix their wifi", True),
    ("The user requested a story about dragons", True),
    ("The user wants answers to be short", False), ("The user prefers simple explanations", False),
    ("The user's name is Jaxon", False), ("User is 15 years old", False), ("User plays basketball", False),
    ("The user wants to be called Jax", False), ("The user needs reminders in the morning", False),
    ("User likes dark mode", False),
])
def test_memory_one_off_requests(fact, one_off):
    assert is_one_off(fact) is one_off


@pytest.mark.parametrize("q", ["open the trash", "take me to my bin", "open up the trash can", "go to the recycle bin"])
def test_open_the_trash_opens_the_folder(q):
    assert language.plan(q, language.DialogState())["plan"] == [{"skill": "open_file", "query": "~/.Trash"}]


def test_empty_trash_still_empties():
    assert language.plan("empty the trash", language.DialogState())["plan"] == [{"skill": "empty_trash"}]


@pytest.mark.parametrize("q,want", [("is there a submit button somewhere", "submit"), ("do u see a save button", "save"),
                                    ("is there any next button on this page", "next"), ("is there a way to fix this", None),
                                    ("is there a better way to study", None)])
def test_is_there_a_button(q, want):
    assert point_target(q) == want


@pytest.mark.parametrize("q", ["where do i type my answer for number 2", "where should i write number 3"])
def test_where_to_type_is_not_solving(q):
    assert parse_homework(q) is None


from app.orchestrator import SCREEN_WHAT_RE  # noqa: E402


@pytest.mark.parametrize("q,yes", [("yo what am i looking at rn", True), ("can u summarize whats on my screen", True),
                                   ("whats this website", True), ("what do you see", True), ("describe my screen", True),
                                   ("what is 5 plus 5", False), ("what time is it", False), ("what is this song", False),
                                   ("can you help me", False)])
def test_whats_on_my_screen_however_said(q, yes):
    assert bool(SCREEN_WHAT_RE.match(q)) is yes


@pytest.mark.parametrize("q", ["where do i put my answer for number 4", "where should i fill in number 2", "where would i type this"])
def test_where_to_put_answer_on_worksheet(q):
    facts = screen_facts(q, "1. Solve 2x = 4\n2. Solve x + 1 = 3\n3. Solve 3x = 9\n4. Graph y = x",
                         "Boxes to type in (text fields) in Safari: 0")
    assert where_to_type_reply(q, facts).startswith("There isn't a box to type in")
