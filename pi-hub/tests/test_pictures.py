"""When does an answer get a picture? Asking for one always; jobs a picture can't help never; the rest the AI decides."""
import json

import pytest

from app import pictures as p

ALWAYS = ["show me the periodic table", "show me a picture of a platypus", "what does a narwhal look like",
          "can you show me a map of peru", "diagram of a plant cell", "show me what the eiffel tower looks like",
          "photo of saturn", "where is madagascar on the map"]
NEVER = ["tell me a bedtime story", "write a poem about the sea", "make me a calculator", "email my teacher",
         "what's 12 times 8", "hi", "thanks", "remind me at 5", "tell me a joke", "translate hello to spanish",
         "open safari", "I feel sad today", "fix my code"]
ASK_AI = ["what are the parts of a cell", "tell me about the great wall of china", "how do volcanoes work",
          "who was abraham lincoln", "what is photosynthesis"]


@pytest.mark.parametrize("q", ALWAYS)
def test_asking_for_a_picture_gets_one(q):
    assert p.quick(q) is True


@pytest.mark.parametrize("q", NEVER)
def test_no_picture_for_jobs_it_cant_help(q):
    assert p.quick(q) is False


@pytest.mark.parametrize("q", ASK_AI)
def test_the_ai_decides_the_rest(q):
    assert p.quick(q) is None


@pytest.mark.parametrize("q,subject", [("show me a picture of the eiffel tower", "eiffel tower"),
                                       ("what does a narwhal look like", "narwhal"),
                                       ("show me the periodic table", "periodic table"),
                                       ("diagram of a plant cell?", "plant cell")])
def test_subject(q, subject):
    assert p.subject_from_ask(q).lower() == subject


def test_parse_judge():
    assert p.parse_judge(json.dumps({"picture": True, "of": "Periodic table"})) == "Periodic table"
    assert p.parse_judge(json.dumps({"picture": False, "of": "x"})) == ""
    assert p.parse_judge("nonsense") == ""
    assert p.SAFE_NAME.match("0123456789abcdef01234567.png") and not p.SAFE_NAME.match("../x.png")


@pytest.mark.parametrize("q", ["where is clicky?", "show me how to send an email", "why do i keep getting distracted",
                               "how do I change my wallpaper", "show me the settings button", "what does my dog look like",
                               "teach me how to draw a cat", "show me a picture of my screen"])
def test_never_for_their_mac_steps_or_themselves(q):
    assert p.quick(q) is False


@pytest.mark.parametrize("q", ["show me the periodic table", "show me a multiplication table", "what is the periodic table",
                               "explain the table of contents", "how do you play table tennis"])
def test_a_thing_named_table_is_not_a_spreadsheet_job(q):
    from app import agent
    assert not agent.rule_plan(q), q


def test_real_table_requests_still_work():
    from app import agent
    assert [x["tool"] for x in agent.rule_plan("find 10 cafes and put them in a table")] == ["find_items", "spreadsheet"]
