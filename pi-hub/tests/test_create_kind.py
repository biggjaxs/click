"""Anything to make up (story, poem, song, jokes...) gets the whole piece, however it's asked."""
import pytest

from app import think

CREATE = ["tell me a bedtime story", "can you tell me a story about a dragon", "write a poem about my cat",
          "make up a story for my little sister", "I need a speech for my brother's wedding", "read me a fairy tale",
          "sing me a song about pizza", "tell me a joke", "got any jokes?", "give me 3 riddles", "write me a rap about school",
          "can you write a haiku about rain", "a story about a lost puppy", "once upon a time there was a robot, keep going",
          "tell me a scary story", "compose a lullaby", "make a birthday message for my mom", "write a letter to my grandma",
          "tell us a funny story", "do you know any knock knock jokes", "come up with a short poem about the ocean",
          "write a short script for a school play", "tell me another story", "story time!", "write a limerick about a frog"]
NOT = ["what is a story arc", "who wrote the story of ferdinand", "write a python script that renames files",
       "how do I write a good essay", "what's the weather", "make me a calculator", "open my story in pages",
       "what's 12 times 8", "explain how poems use rhyme"]


@pytest.mark.parametrize("text", CREATE)
def test_creative_requests_are_create(text):
    assert think.classify(text) == "create", text


@pytest.mark.parametrize("text", NOT)
def test_lookalikes_are_not(text):
    assert think.classify(text) != "create", text


def test_shapes():
    note, n = think.create_note("tell me a bedtime story")
    assert "bedtime" in note and "300 words" in note and n >= 600
    assert think.create_note("tell me a joke")[1] < 150
    assert think.create_note("write a poem about rain")[1] >= 400


@pytest.mark.parametrize("q", ["what is a platypus", "what are volcanoes", "whats photosynthesis", "what is a black hole?"])
def test_definitions_explain_with_or_without_question_mark(q):
    assert think.classify(q) == "explain"
