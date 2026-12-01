"""v1.35 memory: instant answers from saved facts (typos ok), honest "I don't know", learning without the AI."""
import pytest

from app import think

FACTS = ["my favorite color is green", "My name is Jaxon", "I'm 14 years old", "I live in Duluth", "I like basketball",
         "I like pizza", "I'm in 8th grade", "I go to Lincoln Middle School", "My dog's name is Biscuit",
         "the school wifi password is taped to the fridge"]


@pytest.mark.parametrize("q,expect", [
    ("what's my favorite color", "Your favorite color is green."),
    ("whats my favrite colr?", "Your favorite color is green."),
    ("wat is my favorite colour", "Your favorite color is green."),
    ("tell me whats my fav color again", "Your favorite color is green."),
    ("do you know what my name is", "Your name is Jaxon."),
    ("whats my name", "Your name is Jaxon."),
    ("who am i", "Your name is Jaxon."),
    ("how old am i", "You're 14 years old."),
    ("where do i live?", "You live in Duluth."),
    ("what do i like", "You like basketball and pizza."),
    ("what grade am i in", "You're in 8th grade."),
    ("what school do i go to", "You go to Lincoln Middle School."),
    ("what is my dogs name", "Your dog's name is Biscuit."),
    ("whats my dog name", "Your dog's name is Biscuit."),
    ("what's my dog called?", "Your dog's name is Biscuit."),
])
def test_answers_from_saved_facts(q, expect):
    assert think.fact_answer(q, FACTS) == expect


@pytest.mark.parametrize("q", ["what is my favorite food", "where do i work", "what is the capital of france",
                               "what is 2+2"])
def test_no_made_up_answers(q):
    assert think.fact_answer(q, FACTS) is None


def test_saved_note_answers_where_questions():
    assert "taped to the fridge" in think.note_answer("where is the wifi password for school?", FACTS)
    assert think.note_answer("where is my charger", FACTS) is None


@pytest.mark.parametrize("q,label", [("whats my favorite food", "your favorite food"), ("how old am i", "how old you are"),
                                     ("where do i work", "where you work"), ("where is my budget folder", None),
                                     ("what is the capital of france", None)])
def test_knows_when_a_question_is_about_them(q, label):
    assert think.asks_about_me(q) == label


@pytest.mark.parametrize("text,facts", [
    ("yo my dog's name is Biscuit lol", ["My dog's name is Biscuit"]),
    ("I live in Duluth and I love pizza", ["I live in Duluth", "I like pizza"]),
    ("im 14", ["I'm 14 years old"]),
    ("my favourite colour is purple, remember it", ["My favourite colour is purple"]),
    ("my computer is slow", []),
    ("my wifi password is hunter2", []),
    ("what is my name?", []),
    ("i think my teacher is mad", []),
])
def test_learns_clear_statements_only(text, facts):
    assert [f for f, _ in think.quick_facts(text)] == facts


def test_new_fact_replaces_old_one_about_the_same_thing():
    assert think.fact_key("my favorite color is green") == think.fact_key("My favorite color is blue")
    assert think.fact_value("User's favourite colour is purple") == think.fact_value("My favourite colour is purple")


def test_telling_roxxe_something_gets_a_right_reply():
    assert think.statement_ack("yo my dog's name is Biscuit lol") == "Got it: your dog's name is Biscuit. I'll remember that."
    assert think.statement_ack("i'm in 8th grade") == "Got it: you're in 8th grade. I'll remember that."
    assert think.statement_ack("my name is jaxon and can you help me write an essay about dogs") is None


def test_a_new_value_replaces_the_old_fact(services):
    import asyncio

    mem = services.memory
    orch = services.orchestrator
    asyncio.run(orch._quick_learn("my favorite snack is hot cheetos", 1))
    asyncio.run(orch._quick_learn("my favorite snack is takis now", 2))
    texts = [f["text"] for f in mem.active_facts()]
    assert "My favorite snack is takis" in texts and "My favorite snack is hot cheetos" not in texts
    assert think.fact_answer("whats my favorite snack", texts) == "Your favorite snack is takis."
