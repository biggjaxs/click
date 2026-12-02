"""v1.35 homework: every question on the page answered, numbers worked out by the calculator."""
import json

from app import imagine

PAGE = """Science and Math Homework

1. What is 125 divided by 5?
2. How many legs does a spider have?
3. A train goes 60 miles per hour for 2.5 hours. How far does it go?
4. What planet is closest to the sun?
5. What is 15% of 80?

Answers:
"""


def test_finds_every_question_on_the_page():
    qs = imagine.page_questions(PAGE)
    assert [n for n, _ in qs] == ["1", "2", "3", "4", "5"]
    assert qs[3][1] == "What planet is closest to the sun?"


def test_the_calculator_does_the_math():
    raw = json.dumps({"answers": [
        {"n": "1", "question": "q", "working": "48 * 7", "expression": "48 * 7", "answer": "{result}"},
        {"n": "2", "question": "q", "working": "25 off 20%", "expression": "25 * (1 - 0.20)", "answer": "$ {result}"},
        {"n": "3", "question": "q", "working": "3x = 15", "expression": "(20 - 5) / 3", "answer": "x = {result}"},
        {"n": "4", "question": "What is the capital of Canada?", "working": "Canada", "expression": "Canada",
         "answer": "Canada"},
    ]})
    lines = imagine.homework_lines(raw)
    assert [x["answer"] for x in lines[:3]] == ["336", "$20", "x = 5"]
    assert lines[3]["words"]  # not arithmetic: asked again on its own (and checked on the web)


def test_working_that_only_repeats_the_answer_is_dropped():
    raw = json.dumps({"answers": [{"n": "2", "question": "legs?", "working": "8", "expression": "",
                                   "answer": "8 legs"}]})
    assert imagine.homework_lines(raw)[0]["working"] == ""


def test_questions_on_one_line_are_found():
    qs = imagine.page_questions("Science Worksheet\n1. What is 9 squared? 2. What planet is known as the Red Planet? "
                                "3. Solve for x: 2x + 3 = 11")
    assert [n for n, _ in qs] == ["1", "2", "3"] and qs[2][1] == "Solve for x: 2x + 3 = 11"
