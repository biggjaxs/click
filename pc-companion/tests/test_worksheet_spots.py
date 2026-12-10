"""Reading tables in pictures and finding where answers go on a PDF worksheet."""
import numpy as np

from companion import docs
from companion import placeanswers as P


def test_table_cells_stay_under_their_columns_when_one_is_missed():
    res = [{"text": t, "x": x, "y": y, "w": 40, "h": 20} for t, x, y in [
        ("#", 0, 0), ("Planet", 50, 0), ("Moons", 200, 0), ("1", 0, 40), ("Mercury", 50, 40),  # Mercury's "0" missed
        ("3", 0, 80), ("Earth", 50, 80), ("1", 200, 80), ("4", 0, 120), ("Mars", 50, 120), ("2", 200, 120)]]
    rows = docs._ocr_rows(res)
    assert rows[1] == ["1", "Mercury", ""]  # not ["1", "Mercury"] shifted, not dropped


def test_learnt_characters_read_a_skipped_zero():
    img = np.full((20, 60), 255, np.uint8)
    zero = np.full((12, 8), 255, np.uint8)
    zero[0, 1:7] = zero[-1, 1:7] = 0
    zero[1:-1, 0] = zero[1:-1, 7] = 0
    img[4:16, 5:13] = zero  # a "0" the reader saw (in "0")
    img[4:16, 40:48] = zero  # the same mark in a cell it skipped
    lib = docs._glyphs(img, [{"text": "0", "x": 3, "y": 2, "w": 12, "h": 16}])
    assert docs._match_glyphs(img, lib, 35, 2, 55, 18) == "0"


def test_blank_words_ignore_a_parts_label():
    assert P.blank_words("a. # of stratovolcanoes ____________", "# of stratovolcanoes 12") == ["12"]


def test_yellow_answer_boxes_are_found():
    arr = np.full((400, 400, 3), 255, np.uint8)
    arr[100:160, 200:320] = (255, 255, 0)  # a yellow answer cell (60x30 points at scale 2)
    arr[300:310, 20:40] = (255, 140, 0)  # a small orange dot on a map: not an answer box

    class Box:
        class size:
            width, height = 200, 200

        class origin:
            x = y = 0

    boxes = P.highlight_boxes(arr, Box)
    assert len(boxes) == 1 and round(boxes[0]["x"]) == 100 and round(boxes[0]["w"]) == 60
