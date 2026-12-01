"""v1.35: flashcards/practice tests from the screen, and the exact math engine."""
import pytest

from app import mathsolve, study


@pytest.mark.parametrize("text,kind", [("make flashcards from this", "flashcards"), ("make 6 flashcards from this page",
                                       "flashcards"), ("quiz me on this", "quiz"), ("make a practice test", "quiz"),
                                      ("test me on chapter 3", "quiz"), ("what is a flashlight", None)])
def test_study_requests(text, kind):
    assert study.wants(text) == kind


def test_cards_and_grading():
    cards = study.parse_cards('{"cards": [{"q": "Main gas plants take in?", "a": "Carbon dioxide"}, '
                              '{"q": "main gas plants take in?", "a": "dup"}]}')
    assert len(cards) == 1
    assert study.tsv(cards) == "Main gas plants take in?\tCarbon dioxide\n"
    assert study.quick_grade("carbon dioxide", "Carbon dioxide") is True
    assert study.quick_grade("", "Carbon dioxide") is False
    assert study.quick_grade("42", "42") is True and study.quick_grade("41", "42") is False
    assert study.how_many("make 6 flashcards") == 6


@pytest.mark.parametrize("problem,answer", [
    ("solve 3x + 5 = 20", "x = 5"), ("solve x^2 - 5x + 6 = 0", "x = 2 or x = 3"),
    ("solve 2x + y = 7 and x - y = 2", "x = 3, y = 1"), ("what is the derivative of 3x^2 + 4x - 7", "f'(x) = 6x + 4"),
    ("d/dx e^(2x)", "f'(x) = 2e^(2x)"), ("integrate x^2 from 0 to 3", "9"), ("integral of 1/x dx", "ln(x) + C"),
    ("limit of sin(x)/x as x approaches 0", "1"), ("factor x^2 - 9", "(x - 3)·(x + 3)"),
    ("simplify (x^2-1)/(x-1)", "x + 1"), ("what is sqrt(50)", "5√(2) ≈ 7.07107"), ("2/3 + 5/6", "3/2 ≈ 1.5"),
    ("solve x^2 + 2x + 5 = 0", "x = -1 - 2i or x = -1 + 2i"),
])
def test_math_engine_is_exact(problem, answer):
    assert mathsolve.solve(problem)["answer"] == answer


@pytest.mark.parametrize("text", ["what is the capital of france", "hi", "tell me a joke", "play drake"])
def test_math_engine_leaves_other_things_alone(text):
    assert mathsolve.solve(text) is None


def test_teaching_shows_the_steps():
    out = mathsolve.format_answer(mathsolve.solve("teach me how to solve x^2 - 5x + 6 = 0"), teach=True)
    assert "Step by step" in out and "Factor it" in out and "x = 2 or x = 3" in out


@pytest.mark.parametrize("text,kind", [
    ("write a python program that counts vowels in a word", "write"), ("make me a simple calculator website", "web"),
    ("make a game where you click a moving circle", "web"), ("fix this code", "fix"), ("explain this code", "explain"),
    ("make a note", None), ("make a quiz", None), ("write a poem about dogs", None)])
def test_coding_requests(text, kind):
    from app import coding

    assert coding.wants(text) == kind


def test_python_is_checked_not_run():
    from app import coding

    assert coding.python_error("print('hi')") == ""
    assert "line 1" in coding.python_error("print('hi'")
    assert coding.code_block("Here:\n```python\nx = 1\n```\nDone") == ("python", "x = 1")


@pytest.mark.parametrize("text,tool", [("build me a website for my bakery", "Wix"), ("set up highlevel for me", "HighLevel"),
                                       ("make me a logo for my lawn care business", "Canva"),
                                       ("create an online store to sell candles", "Shopify"),
                                       ("build a website on squarespace", "Squarespace"), ("help me make a resume", "Google Docs"),
                                       ("make me a calculator website", None), ("make a note", None), ("make a playlist", None)])
def test_build_requests_pick_the_right_tool(text, tool):
    from app import webhelp

    info = webhelp.wants(text)
    assert (info or {}).get("tool") == tool
