"""Homework on a web page: each box gets its own answer, double-checked; typed only when they said "do it"."""
import pytest

from app import homework_boxes as hb
from app import imagine
from test_orchestrator import FakeBackend, Recorder, _state, _wire, run


@pytest.mark.parametrize("q,want", [
    ("1) 3x + 7 = 22 x = ____", "5"), ("3) 2(x + 3) = 18 x = ____", "6"), ("Simplify: 3(x + 4) - 2x", "x + 12"),
    ("What is the powerhouse of the cell?", ""), ("8) A pizza is cut in 8 slices. Sam eats 3. What fraction is left?", ""),
    ("Signed in the year ____.", ""),
])
def test_the_calculator_gives_just_what_goes_in_the_box(q, want):
    assert hb.calculator(q) == want


@pytest.mark.parametrize("raw,q,want", [
    ("The answer is: Paris.", "What is the capital of France?", "Paris"), ("x = 5", "x = ____", "5"),
    (r"$\frac{3}{4}$", "0.75 as a fraction", "3/4"), ("$20", "What is the sale price?", "$20"),
    ("The Declaration was signed in the year 1776.", "The Declaration was signed in the year ____.", "1776"),
    ("U.S.", "Which country?", "U.S."), ("tea; Boston", "Colonists dumped ____ into the harbor of ... in 1773.", "tea"),
])
def test_tidy(raw, q, want):
    assert hb.tidy(raw, q, False) == want


def test_two_blanks_in_one_sentence():
    first = ("The president was ____ and the general was (blank).", "George Washington")
    assert hb.in_sentence("The president was (blank) and the general was ____.", [first]) == \
        "The president was George Washington and the general was ____."
    assert hb.in_sentence(first[0], []) == "The president was ____ and the general was ...."


def test_same_answer_in_other_words():
    assert hb.same("46", "46 chromosomes") and hb.same("1,200", "1200") and hb.same("Mitochondria", "mitochondrion")
    assert not hb.same("18 m", "22 m") and not hb.same("France", "Britain") and not hb.same("4,500", "3500")


def test_when_to_just_do_it():
    assert hb.fill_now("do my homework") and hb.fill_now("fill in the answers")
    assert not hb.fill_now("help me do my homework") and not hb.fill_now("look at my homework")
    assert hb.THEM_IN.match("ok fill them in the boxes please") and not hb.THEM_IN.match("put the milk in the fridge")
    assert imagine.parse_homework("type the right answer in each box") and imagine.parse_homework("fill in the text boxes")
    assert not imagine.parse_homework("type hello world in notes")


PAGE = {"title": "Geography", "pid": 7, "passage": "", "loose": 0, "questions": [
    {"n": 1, "kind": "field", "question": "What is the capital of France?", "ask": True, "filled": False, "options": [], "big": False},
    {"n": 2, "kind": "field", "question": "What is the capital of Spain?", "ask": True, "filled": True, "options": [], "big": False}]}


def go(services, text, replies, smart=True):
    calls = _wire(services, {("mac", "read_quiz"): lambda p: PAGE, ("mac", "answer_quiz"): lambda p: {"answered": len(p["answers"])}})
    services.link.capabilities = {"cpu_only": True, "models": {"smart": "qwen3.5:9b" if smart else ""}}
    services.pc_backend = FakeBackend([[{"type": "token", "text": r}] for r in replies])
    services.broker.timeout_s = 0.05
    out = Recorder()
    run(services.orchestrator.handle(send=out, text=text, conversation_id=None, upload_ids=[], incognito_key=None, state=_state()))
    typed = [c for c in calls if c[1] == "answer_quiz"]
    return typed, "".join(e.get("text", "") for e in out.events if e["type"] == "token"), services.pc_backend.calls


def test_do_my_homework_types_it_and_leaves_their_own_answer_alone(services):
    typed, said, calls = go(services, "do my homework", ["Paris", "Paris"])
    assert [a["text"] for a in typed[0][2]["answers"]] == ["Paris"] and "filled in 1 of 1" in said
    assert [c["role"] for c in calls[:2]] == ["big", "smart"] and "wasn't sure" not in said


def test_when_the_two_brains_differ_it_is_worked_out_and_it_says_so(services):
    typed, said, _ = go(services, "do my homework", ["Lyon", "Paris", "The capital is Paris.\nAnswer: Paris"])
    assert typed[0][2]["answers"][0]["text"] == "Paris" and "wasn't sure about number 1" in said


def test_help_me_asks_first_and_fill_them_in_works_after(services):
    typed, said, _ = go(services, "help me with my homework", ["Paris", "Paris"])
    assert not typed and "fill them in" in said
    typed, said, _ = go(services, "fill them in", [])
    assert typed and "filled in 1" in said
