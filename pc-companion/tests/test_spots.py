"""Each answer box on a homework page gets its own whole question."""
from companion import quiz, spots


def t(text, x, y, w=200, h=20, **k):
    return {"kind": "text", "text": text, "x": x, "y": y, "w": w, "h": h, **k}


def box(x, y, w=80, h=24, label="", big=False, **k):
    return {"kind": "field", "el": None, "label": label, "big": big, "empty": True, "x": x, "y": y, "w": w, "h": h, **k}


def qs(*flat):
    return [f["q"] for f in spots.ask_each_box(list(flat)) if f["kind"] == "field"]


def test_blanks_inside_sentences():
    assert qs(t("Colonists dumped", 0, 0, block=1), box(210, 0, block=1), t("into the harbor of", 300, 0, block=1), box(0, 30, block=1),
              t("in 1773.", 90, 30, block=1), t("Who wrote it?", 0, 60, block=2), box(0, 90, block=3)) == [
        "Colonists dumped ____ into the harbor of (blank) in 1773.", "Colonists dumped (blank) into the harbor of ____ in 1773.",
        "Who wrote it?"]


def test_x_equals_keeps_its_equation_even_side_by_side():
    assert qs(t("1) 3x + 7 = 22", 0, 0, block=1), t("x =", 0, 25, 25, block=1), box(30, 25, block=1),
              t("2) 2(x + 3) = 18", 400, 0, block=2), t("x =", 400, 25, 25, block=2), box(430, 25, block=2)) == [
        "1) 3x + 7 = 22 x = ____", "2) 2(x + 3) = 18 x = ____"]


def test_everything_in_one_paragraph_with_line_breaks():
    assert qs(t("What is a noun?", 0, 0, block=1), box(0, 25, block=1), t("What is a verb?", 0, 60, block=1), box(0, 85, block=1)) == [
        "What is a noun?", "What is a verb?"]


def test_a_table():
    c = lambda r, k: {"cell": (9, r, k), "block": (9, r, k)}  # noqa: E731
    assert qs(t("Planet", 0, 0, **c(0, 0)), t("Order", 200, 0, **c(0, 1)), t("Earth", 0, 30, **c(1, 0)), box(200, 30, **c(1, 1))) == [
        "Planet: Earth. Order: ____"]
    assert qs(t("Capital of France", 0, 0, **c(0, 0)), box(200, 0, **c(0, 1))) == ["Capital of France ____"]


def test_instructions_go_with_the_boxes_under_them():
    flat = [t("Translate into Spanish:", 0, 0, block=1), t("1. the dog", 0, 30, block=2), box(0, 55, block=3)]
    spots.ask_each_box(flat)
    assert flat[-1]["q"] == "1. the dog" and flat[-1]["told"] == "Translate into Spanish:"


def test_a_settings_page_or_a_sign_up_form_is_never_homework():
    def sel(v):
        return {"kind": "select", "el": None, "label": "", "value": v}
    settings = quiz.group([t("Applies to all your projects.", 0, 0), sel("On"), t("How much detail new sessions show.", 0, 50), sel("Normal"),
                           t("Default Limited access", 0, 90), sel("Limited")])
    assert settings and not quiz.is_homework(settings)
    assert not quiz.is_homework(quiz.group([t("First name", 0, 0), box(0, 20), t("Last name", 0, 50), box(0, 70)]))
    assert quiz.group([t("The old supercontinent was", 0, 0), sel("[ Select ]")])[0]["question"].endswith("was ____")
    assert quiz.is_homework(quiz.group([t("What is a noun?", 0, 0), box(0, 25)]))


def test_homework_is_noticed_once_per_page_and_only_when_boxes_are_empty(monkeypatch):
    from companion import brain, docs

    b = brain.Brain.__new__(brain.Brain)
    looks = []
    monkeypatch.setattr(docs, "front_window_owner", lambda: (5, "Safari", "Cells"))
    monkeypatch.setattr(quiz, "homework_count", lambda pid: looks.append(pid) or 4)
    assert b._homework(0, "Safari", "Cells", 2) == 0 and not looks  # just glanced at it
    assert b._homework(0, "Safari", "Cells", 6) == 4 == b._homework(0, "Safari", "Cells", 60) and len(looks) == 1
    assert b._homework(0, "Claude", "Settings", 60) == 0 and len(looks) == 1  # other apps are never looked into
    assert b._homework(0, "Preview", "Ch 5 worksheet.pdf", 10) == 1 and b._homework(0, "Preview", "lease.pdf", 10) == 0
    flat = [t("What is a noun?", 0, 0), box(0, 25), t("What is a verb?", 0, 50), {**box(0, 75), "empty": False}]
    monkeypatch.undo()
    monkeypatch.setattr(quiz, "_flatten", lambda pid: flat)
    assert quiz.homework_count(5) == 1
