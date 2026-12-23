"""The five smartness fixes: questions never act on the screen, follow-ups keep the conversation, exact word/date
answers, answer-format rules, and Mac knowledge / trick questions. Each checks a whole kind of question, with
examples that are not in the live smartness test."""
import sys
import pytest
import datetime as dt

from app import exact, followup, formatrules, intent, macfacts, think

TODAY = dt.date(2026, 12, 7)  # a Monday


# ---- 1. asking vs doing ------------------------------------------------------------------------------------------

def test_questions_and_writing_requests_are_answers_not_screen_actions():
    for t in ["What is the capital of Peru?", "Write the number twelve using digits only.", "List 3 fruits.",
              "Give me 3 tips for studying as a numbered list.", "Explain gravity", "can you explain tides?",
              "How do I copy on a Mac? Just tell me, don't do it.", "do dogs dream", "help me learn about volcanoes"]:
        assert intent.kind(t) == "ask", t


def test_real_tasks_and_lessons_still_work():
    for t in ["open Safari", "can you open notes", "type hello in the box", "do my homework", "show me how to send a text",
              "teach me how to make a folder"]:
        assert intent.kind(t) == "do", t
    for t in ["how do I open Notes", "help me learn how to use mail", "export report", "do export report"]:
        assert intent.kind(t) == "unsure", t


# ---- 2. follow-ups -----------------------------------------------------------------------------------------------

def test_follow_ups_are_spotted():
    for t in ["When was he born?", "How many moons does it have?", "What about Canada?", "And for silver?",
              "Now double it.", "Which of those is cheapest?", "Name their members."]:
        assert followup.needs_context(t), t
    for t in ["What is the capital of Japan?", "open it", "I love it", "is it going to rain today", "what time is it",
              "hello again", "thanks"]:
        assert not followup.needs_context(t), t


def test_rewrite_is_checked_before_use():
    q = "How tall is it?"
    assert followup.clean("How tall is the Eiffel Tower?", q) == "How tall is the Eiffel Tower?"
    assert followup.clean("It is 330 meters tall.", q) is None  # it answered instead of rewriting
    assert followup.clean("How tall is it?", q) is None  # nothing filled in
    hist = [{"role": "user", "content": "Tell me about the Eiffel Tower."}, {"role": "assistant", "content": "A tower."}]
    assert "Eiffel" in followup.build_prompt(hist, q)


# ---- 3. exact words, patterns and dates ---------------------------------------------------------------------------

def test_letters_and_words_are_exact():
    assert "olleh" in exact.answer("reverse the word hello")
    assert "azzip" in exact.answer("what is pizza spelled backwards")
    assert "**4**" in exact.answer("how many s's are in mississippi")
    assert "**8**" in exact.answer("how many letters are in elephant")
    assert exact.answer("What is the last letter of zebra? Just the letter.") == "A"
    assert "R-H-Y-T-H-M" in exact.answer("how do you spell rhythm")
    assert exact.answer("put these words in alphabetical order: pear, apple, mango") == "apple, mango, pear"
    assert exact.answer("what is the capital of France") is None


def test_patterns_are_exact():
    assert "13" in exact.answer("what comes next 1, 1, 2, 3, 5, 8")
    assert "25" in exact.answer("next in the sequence 1, 4, 9, 16")
    assert "**w**" in exact.answer("next letter z, y, x")
    assert exact.answer("what is the next step") is None


def test_dates_are_exact():
    assert "December 11, 2026" in exact.dates("What is the date this coming Friday?", TODAY)
    assert "December 14, 2026" in exact.dates("what day is next monday", TODAY)
    assert "December 6, 2026" in exact.dates("what was the date last sunday", TODAY)
    assert "December 28, 2026" in exact.dates("what is the date 3 weeks from today", TODAY)
    assert "November 23, 2026" in exact.dates("what date was 2 weeks ago", TODAY)
    assert "March 17, 2027" in exact.dates("what day will it be in 100 days", TODAY)
    assert "Sunday" in exact.dates("what day of the week is july 4 2027", TODAY)
    assert exact.dates("I was born 15 years ago", TODAY) is None


def test_trick_questions_are_exact():
    assert "west" in exact.answer("facing south, turn around, then turn left. which way am I facing?")
    assert "south" in exact.answer("I am facing west and turn right three times. what direction am I facing now?")
    assert "**3**" in exact.answer("A girl has 10 dolls and gives away all but 3. how many does she have?")
    assert think.classify("Sally is older than Jim. Jim is older than Kim. Is Kim older than Sally?") == "reasoning"


# ---- 4. answer rules -----------------------------------------------------------------------------------------------

def _fixed(q, a):
    r = formatrules.parse(q)
    f = formatrules.fix(a, r)
    return f, formatrules.check(f, r)


def test_format_rules_are_obeyed():
    assert _fixed("Give me four animals, one per line", "Here you go:\n- dog\n- cat\n- cow\n- pig\n- hen") == \
        ("dog\ncat\ncow\npig", [])
    assert _fixed("Answer with only yes or no: is fire hot?", "Yes, fire is hot.") == ("Yes.", [])
    assert _fixed("Reply in all caps: good morning", "Good morning!") == ("GOOD MORNING!", [])
    assert _fixed("Write the number seven using digits only.", "The number is 7.") == ("7", [])
    assert _fixed("Write exactly 2 bullet points about trees.", "Trees grow.\nTrees give shade.\nTrees are tall.")[0] == \
        "- Trees grow.\n- Trees give shade."
    assert _fixed("Name three planets as a numbered list.", "Mars, Venus and Earth")[0] == "1. Mars\n2. Venus\n3. Earth"
    assert _fixed("Name a fruit. One word only.", "**Mango**")[0] == "Mango"
    assert _fixed("Say the word pickle and nothing else.", "Sure! Pickle.")[0] == "pickle"
    assert formatrules.parse("What is the capital of France?") == {}


def test_rules_that_cant_be_fixed_are_reported_for_a_retry():
    r = formatrules.parse("Answer in exactly 4 words: why is the sky blue?")
    probs = formatrules.check("Because sunlight scatters off air molecules.", r)
    assert probs and "at most 4" in probs[0]
    assert "at most 4" in formatrules.reask_prompt("q", "a", probs)


# ---- 5. Mac knowledge ----------------------------------------------------------------------------------------------

@pytest.mark.skipif(sys.platform != "darwin", reason="Windows and Linux give their own keys (test_windows.py)")
def test_mac_shortcuts_are_mac_keys():
    assert "⌘ Command + V" in macfacts.shortcut_answer("whats the shortcut to paste on a mac")
    assert "Control + ⌘ Command + Q" in macfacts.shortcut_answer("how do i lock my macbook")
    assert "⇧ Shift + ⌘ Command + 4" in macfacts.shortcut_answer("how do I screenshot part of the screen on mac")
    assert "⌘ Command + Q" in macfacts.shortcut_answer("how do I close an app on mac")
    assert macfacts.shortcut_answer("how do I bake bread") is None
    assert macfacts.shortcut_answer("what is the shortcut to copy on windows") is None
    assert "Ctrl" not in macfacts.SYSTEM_NOTE.split("like")[0]


def test_definitions_get_room_to_explain():
    assert think.classify("What is osmosis?") == "explain"
    assert think.classify("What is the capital of Chile?") == "fact"


# ---- 6. several steps in one request ---------------------------------------------------------------------------------

def test_steps_split_on_and_and_commas_only_before_an_action():
    from app import steps
    assert steps.split("go to amazon.com, search for headphones and click the first result") == \
        ["go to amazon.com", "search for headphones", "click the first result"]
    assert steps.split("search youtube for dogs and play the first one") == ["search youtube for dogs", "play the first one"]
    for one in ("search youtube for cats and dogs", "write a poem about cats and dogs", "copy and paste this",
                "explain why the sky is blue and the sea is green"):
        assert steps.split(one) is None, one


def test_later_steps_know_what_earlier_steps_did():
    from app import steps
    said, needed = steps.contextualize_info(["make a folder called Trip on the desktop", "open it"])
    assert said[1] == "open ~/Desktop/Trip" and needed
    assert steps.contextualize(["go to reddit.com", "search for lego"])[1] == "search reddit for lego"
    assert steps.contextualize(["open System Settings", "go to Bluetooth"])[1] == "open Bluetooth settings"
    assert steps.contextualize(["open calculator", "work out 9 plus 10"])[1] == "calculate 9+10 in calculator"
    assert steps.contextualize(["open TextEdit", "type hi there"])[1] == "type hi there"  # into the app in front


def test_site_searches_use_the_site_itself():
    from app import language
    p = language.plan("search wikipedia for black holes", language.DialogState())["plan"]
    assert p[0]["url"] == "https://en.wikipedia.org/w/index.php?search=black+holes"
    p = language.plan("look up lego sets on amazon", language.DialogState())["plan"]
    assert p[0]["url"].startswith("https://www.amazon.com/s?k=lego")


def test_point_target_keeps_the_whole_name():
    from app.intents import point_target
    assert point_target("where's the new tab button?") == "new tab"
    assert point_target("show me the Random article link") == "Random article"
