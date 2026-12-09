"""Homework answers go next to their own question (v1.40)."""
import subprocess
import sys

import pytest

from companion import placeanswers as P


def test_answers_go_under_their_questions_in_a_document():
    doc = ("Worksheet\n\n1. What is the largest planet\nin our solar system?\n\n2. Explain why the sky looks blue.\n"
           "Answer:\n\n3. Water boils at ____ degrees.\n")
    items = [{"key": "1", "anchor": "1. What is the largest planet in our solar system?", "answer": "Jupiter"},
             {"key": "2", "anchor": "2. Explain why the sky looks blue.", "answer": "Blue light scatters most."},
             {"key": "3", "anchor": "3. Water boils at ____ degrees.", "answer": "100"}]
    out = doc
    for pos, add in reversed(P.insert_points(doc, items)):
        out = out[:pos] + add + out[pos:]
    assert "in our solar system?\nAnswer: Jupiter\n" in out
    assert "Answer: Blue light scatters most.\n" in out and out.count("Answer:") == 3  # their own line was used
    assert out.rstrip().endswith("3. Water boils at ____ degrees.\nAnswer: 100")


def test_each_question_gets_the_box_below_it():
    texts = [{"text": "1. Name a planet", "x": 10, "y": 100, "w": 200, "h": 14},
             {"text": "2. Name a moon", "x": 10, "y": 200, "w": 200, "h": 14}]
    boxes = [{"x": 10, "y": 220, "w": 300, "h": 20}, {"x": 10, "y": 120, "w": 300, "h": 20}]
    q1 = P.best_text("1. Name a planet", texts)
    assert P.nearest_box(q1, boxes, set(), 200)["index"] == 1
    q2 = P.best_text("Name a moon", texts)
    assert P.nearest_box(q2, boxes, {1}, None)["index"] == 0


def test_long_answers_wrap_and_shrink_to_fit():
    lines = P.wrap("word " * 60, 200, 10)
    assert len(lines) > 3 and all(len(x) <= 40 for x in lines)
    assert P._fit("word " * 60, 200, 30, 12) < 12


@pytest.mark.skipif(sys.platform != "darwin", reason="makes a PDF with macOS's cupsfilter")
def test_pdf_answers_land_under_each_question(tmp_path):
    src = tmp_path / "hw.txt"
    src.write_text("Quiz\n\n1. What is the largest planet?\n\n\n\n2. Name the process plants use to make food.\n\n\n")
    pdf = tmp_path / "hw.pdf"
    with open(pdf, "wb") as f:
        subprocess.run(["cupsfilter", str(src)], stdout=f, stderr=subprocess.DEVNULL, check=True)
    res = P.place_in_pdf(str(pdf), [{"key": "1", "anchor": "1. What is the largest planet?", "answer": "Jupiter"},
                                    {"key": "2", "anchor": "2. Name the process plants use to make food.",
                                     "answer": "Photosynthesis"}])
    assert res["placed"] == 2 and res["path"].endswith("hw (answers).pdf")
    from pypdf import PdfReader

    page = PdfReader(res["path"]).pages[0]
    notes = [a.get_object() for a in page["/Annots"]]
    assert [n["/Contents"] for n in notes] == ["Jupiter", "Photosynthesis"]
    lines = P.pdf_lines(PdfReader(str(pdf)))[0]
    q1 = next(ln for ln in lines if ln["text"].startswith("1."))
    top = float(notes[0]["/Rect"][3])
    assert q1["y"] > top - 2 and "/AP" in notes[0]  # just under its question, and drawn (shows in every viewer)


def test_answers_fit_their_box_and_the_question():
    from companion.placeanswers import fit_answer as f

    sky = ("The sky appears blue because air scatters short wavelengths of light more. This is called Rayleigh "
           "scattering. For example, on a clear day you see blue.")
    assert f("x = 7  (Get the x terms on one side: 3x = 21; Divide both sides by 3)", "Solve 3x = 21", 650, 30, True) == "x = 7"
    assert f("x = 3 or x = -2 (factor: (x-3)(x+2) = 0)", "Solve", 300, 28, True) == "x = 3 or x = -2"
    assert f(sky, "Explain in one sentence why the sky looks blue.", 650, 66) == sentences_first(sky)
    assert f(sky, "Why is the sky blue?", 650, 66).count(".") >= 2  # a big box keeps whole sentences that fit
    assert f(sky, "Why is the sky blue?") == sky                      # under a question in a document: all of it
    assert f("Photosynthesis. Plants use light.", "In one word, what process makes food?", 200, 30, True) == "Photosynthesis"
    assert f("The answer is mitochondria, the powerhouse.", "Answer in one word: what makes energy?") == "mitochondria"
    assert len(f("George Washington was the first president, serving from 1789 to 1797.", "Answer in 5 words.").split()) <= 7


def sentences_first(t):
    from companion.placeanswers import sentences

    return sentences(t)[0]


def test_answers_are_written_on_the_blank_line_like_a_student():
    doc = ("Chapter 5 Review\n1. In what year was it signed?\n______________________\n\n"
           "2. Who wrote it?\nAnswer: ____________\n\n3. Name one ally.\n")
    items = [{"key": "1", "anchor": "1. In what year was it signed?", "answer": "1776"},
             {"key": "2", "anchor": "2. Who wrote it?", "answer": "Thomas Jefferson"},
             {"key": "3", "anchor": "3. Name one ally.", "answer": "France"}]
    for pos, add, n in reversed(P.write_spots(doc, items)):
        doc = doc[:pos] + add + doc[pos + n:]
    assert "signed?\n1776\n" in doc and "Answer: Thomas Jefferson\n" in doc and "ally.\nAnswer: France" in doc
    assert "____" not in doc


def test_fill_in_words_go_in_the_blank():
    assert P.blank_words("3. Fought at Lexington and ________.", "Fought at Lexington and Concord. In 1775.") == ["Concord"]
    assert P.blank_words("The ____ is the powerhouse of the ____.", "The mitochondria is the powerhouse of the cell.") == \
        ["mitochondria", "cell"]
    doc = "3. Fought at Lexington and ________.\n__________\n"
    for pos, add, n in reversed(P.write_spots(doc, [{"key": "3", "anchor": "3. Fought at Lexington and ________.",
                                                      "answer": "Fought at Lexington and Concord."}])):
        doc = doc[:pos] + add + doc[pos + n:]
    assert doc.startswith("3. Fought at Lexington and Concord.\n")


def test_scanned_page_writing_lines_are_found(tmp_path):
    from PIL import Image, ImageDraw

    im = Image.new("RGB", (1000, 400), "white")
    d = ImageDraw.Draw(im)
    d.line([(100, 120), (900, 126)], fill=(40, 40, 40), width=3)  # a tilted writing line
    d.line([(100, 220), (900, 220)], fill=(40, 40, 40), width=2)
    d.text((100, 50), "1. A question?", fill="black")
    rows = P._drawn_lines(im, 2.5, 160)
    assert len(rows) == 2 and all(P._WRITING_LINE.fullmatch(r["text"]) for r in rows)
