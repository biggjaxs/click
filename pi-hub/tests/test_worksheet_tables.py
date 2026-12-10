"""Worksheets like 'TASK Ch 10 Mapping Volcanoes': '1.)' numbering, a fill-in table, a table pasted in as a picture,
counting / percent questions worked out by the computer, colouring tasks."""
import asyncio
import json

from app import homework as H
from app import worktables as W

SHEET = """+Name __________ Block _____ Unit 5 Ch 10
TASK Ch 10 Mapping Volcanoes
1.) Using the map below, make predictions about which type of volcano exists at each of the numbered
locations. Types of volcanoes: Composite/Stratovolcano, Shield, and Cinder Cone.
Map Location # Type of Volcano
(Strato, Shield, Cinder)
3
Cerro Negro
8
Krakatoa
22
Surtsey
2.) Using the volcano number in the table, locate each of the types of volcanoes on the blank map.
a.) Composite / Stratovolcanoes = RED Highlight or Marker
b.) Shield Volcanoes = GREEN Highlight or Marker
c.) Cinder Cone Volcanoes = BLUE Highlight or Marker
3.) Are most volcanoes located on the Ring of Fire? _______
4.) Only count volcanoes in the Ring of Fire Types of Volcanoes:
a.) # of stratovolcanoes ____________
b.) # of shield volcanoes ____________
i.) Total # of Volcanoes in the Ring of Fire (on this map): ____________
5.) What percentage are located in the Ring of Fire?
a.)  x 100 = _____% Volcanoes in Ring of Fire 𝑁𝑢𝑚𝑏𝑒𝑟 𝑖𝑛 𝑆ℎ𝑎𝑑𝑒𝑑 𝐴𝑟𝑒𝑎
6.) (a) How many erupted since 1975? ______
(b) Which volcano erupted most recently? ______"""

FIG = [{"page": 2, "rows": [["1", "Azul", "Stratovolcano", "1967"], ["3", "Cerro Negro", "Cinder cone", "1971"],
                            ["7", "Kilauea", "Shield", "1995"], ["8", "Krakatau", "Stratovolcano", "1894"],
                            ["13", "Mt. Fuji", "Stratovolcano", "1709"], ["22", "Surtsey", "Shield", "1967"]]}]


def test_every_numbering_style_and_the_fill_in_table():
    s = H.split_items(SHEET)
    it = {i["n"]: i for i in s["items"]}
    assert list(it) == ["1", "2", "3", "4", "5", "6"]
    assert it["1"]["kind"] == "rows" and [p["label"] for p in it["1"]["parts"]] == ["3 Cerro Negro", "8 Krakatoa", "22 Surtsey"]
    assert it["2"]["kind"] == "draw"  # colouring on the map: the student does it
    assert [p["label"] for p in it["4"]["parts"]] == ["a.", "b.", "i."]
    assert "Number in Shaded Area" in it["5"]["parts"][0]["text"]  # maths letters read as plain words
    assert [p["label"] for p in it["6"]["parts"]] == ["a.", "b."]  # "(a)" on the question's own line


def test_answers_from_the_sheets_own_table():
    t = W.tables_from(FIG)
    assert W.choices_in("Type of Volcano (Strato, Shield, Cinder)") == ["Strato", "Shield", "Cinder"]
    assert W.row_answer("8 Krakatoa", "Type of Volcano (Strato, Shield, Cinder)", t) == "Stratovolcano"  # Krakatau
    assert W.row_answer("3 Cerro Negro", "(Strato, Shield, Cinder)", t) == "Cinder cone"
    g = W.colour_guide("", [{"text": "Composite / Stratovolcanoes = RED Highlight"},
                            {"text": "Shield Volcanoes = GREEN Highlight"}], t)
    assert g.startswith("RED (Composite / Stratovolcanoes): 1, 8, 13") and "GREEN (Shield Volcanoes): 7, 22" in g


def test_the_computer_counts_and_fixes_forgotten_conditions():
    rows = W.tables_from(FIG)[0]["rows"]
    facts = {W.fact_key("Is it on the Pacific Ring of Fire?"): {1: True, 3: True, 7: False, 8: True, 13: True, 22: False}}
    words = ["Is it on the Pacific Ring of Fire?"]
    # the model forgot "shield": the question names it, so it's added
    plan = W.complete({"what": "count", "rows": [{"fact": words[0], "want": True}]}, "b. # of shield volcanoes", rows, words)
    assert W.work_out(plan, rows, facts) == 0
    plan = W.complete({"what": "percent", "rows": []}, "What percentage are located in the Ring of Fire?", rows, words)
    assert W.work_out(plan, rows, facts) == round(100 * 4 / 6, 1)
    plan = W.complete({"what": "percent", "rows": []}, "What percentage are located outside the Ring of Fire?", rows, words)
    assert W.work_out(plan, rows, facts) == round(100 * 2 / 6, 1)
    plan = W.complete({"what": "list", "rows": [{"column": "c3", "op": ">=", "value": 1975}]},
                      "How many erupted since 1975?", rows, words)
    assert plan["what"] == "count" and W.work_out(plan, rows, facts) == 1
    plan = W.complete({"what": "max", "rows": [], "column": "c3"}, "(b) Which volcano erupted most recently?", rows, words)
    assert W.work_out(plan, rows, facts) == "Kilauea"  # the name, not 1995
    plan = W.complete({"what": "sum", "rows": [{"column": "c1", "op": "==", "value": "Azul"}], "column": "c3"},
                      "Total of the years", rows, words)
    assert plan["rows"] == []  # a name the question never said is dropped
    assert W.show(62.5, "x 100 = _____%") == "62.5"


def test_headings_name_columns_and_a_whole_answer_round_trip():
    t = W.tables_from([{"rows": [["#", "Planet", "Type", "Moons"], ["1", "Mercury", "Rocky", "0"], ["2", "Venus", "Rocky", "0"],
                                 ["3", "Earth", "Rocky", "1"], ["5", "Jupiter", "Gas giant", "95"],
                                 ["6", "Saturn", "Gas giant", "146"]]}])
    rows = t[0]["rows"]
    assert rows[0] == {"n": 1, "planet": "Mercury", "type": "Rocky", "moons": 0}
    answers = iter([json.dumps({"what": "sum", "rows": [{"column": "type", "op": "==", "value": "Gas giant"}],
                                "column": "moons"})])

    async def ask(prompt, n, fmt):
        return next(answers)

    got = asyncio.run(W.TableAnswers(t, "Planets", "", ask).answer("Total moons of the gas giants = ____"))
    assert got == "241"


def test_a_blank_keeps_its_decimal():
    assert H.fill_blanks("x 100 = _____% in the Ring", "70.8") == "x 100 = 70.8% in the Ring"
