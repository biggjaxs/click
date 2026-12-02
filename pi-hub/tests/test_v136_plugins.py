"""Plugins: the built-in ones, your own from a folder, and broken files never breaking Roxxe."""
import json

from app import plugins


def test_built_in_plugins_answer():
    ps = plugins.load()
    for text, name in [("flip a coin", "Coin Flip"), ("can you roll a d20?", "Dice Roller"), ("roll 2 dice", "Dice Roller"),
                       ("pick for me: pizza or tacos", "Decision Maker"), ("motivate me", "Motivation"),
                       ("eli5 black holes", "Explain Like I'm 5"), ("count the words in: a b c", "Word Counter"),
                       ("pick a number between 1 and 10", "Random Number"), ("study break", "Study Break")]:
        assert plugins.match(text, ps, set())[0]["name"] == name, text
    for text in ["what is a coin", "play some music", "remind me to roll the trash out", "explain photosynthesis"]:
        assert plugins.match(text, ps, set()) is None, text
    assert plugins.match("flip a coin", ps, {"coin flip"}) is None  # switched off
    assert "20-sided" in plugins.roll("roll a d20")
    assert plugins.choose("pizza or tacos") in ("🤔 I pick **pizza**!", "🤔 I pick **tacos**!")
    assert plugins.count("one two three").startswith("🔢 **3** words")
    n = int(plugins.number("between 5 and 6").split("**")[1])
    assert n in (5, 6)


def test_your_own_plugins_from_the_folder(tmp_path):
    (tmp_path / "school.json").write_text(json.dumps({"name": "School Portal", "triggers": ["school portal"],
                                                      "action": {"type": "open", "url": "https://myschool.edu"}}))
    (tmp_path / "dinner.json").write_text(json.dumps({"name": "Dinner Ideas", "triggers": ["dinner ideas with"],
                                                      "action": {"type": "ask", "prompt": "3 dinners with {input}"}}))
    (tmp_path / "broken.json").write_text("{not json")
    (tmp_path / "bad.json").write_text(json.dumps({"name": "Bad", "triggers": ["bad"], "action": {"type": "shell"}}))
    ps = plugins.load(tmp_path)
    names = [p["name"] for p in ps]
    assert "School Portal" in names and "Dinner Ideas" in names and "Bad" not in names
    p, rest = plugins.match("dinner ideas with chicken", ps, set())
    assert p["name"] == "Dinner Ideas" and plugins.fill(p["action"]["prompt"], rest) == "3 dinners with chicken"
    assert "· yours" in plugins.describe(ps, set())
