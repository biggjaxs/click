"""v1.38: numbered-list screen tasks + recipes, and homework that reads real school worksheets."""
from app import homework as hw
from app import screenops as so

PLATE = """+Name:_____________________________________ Block:_________
TASK Ch 10 Activity Plate Tectonics Connections Inquiry
Overview Famous geologist Alexander Von Humboldt once proposed the idea of the "Unity of
Nature", in which all things in nature are connected in some way.
Directions Sometimes the National Geographic MapMaker
website is glitchy, so here are some tips:
1. Following the image to the right, click "Basemaps" in the
bottom left task bar and select "Black and White Outline".
2. Only use maps that include the entire world. Stay away from
maps that only show data within the United States.
3. Following the image to the right:
a. click "Add Layer",
b. toggle to only view "Earth Science" layers
7. Click "Legend" at the bottom to help you interpret the data.
Analysis
Compare Map Layers (3 Times): Choose a pair of map layers and investigate possible connections between
them.
8. COMPARISON #1 _______________________ layer and _____________________ layer. The connection is.....
Explain the relationship:
My screenshot:
11. After exploring, Research Online to confirm or reject the connection(s) between your two map layers.
a. The first connection that I made is confirmed or rejected because....
12. Using your current understanding of Earth's features, what additional information
could you infer or predict from the connections between these map layers? Provide examples of connections.
13. Research Online How could the map layers you chose change in the future? How could they have looked
different in the past?
FUTURE:
PAST:
"""


def test_worksheet_skips_directions_and_finds_parts():
    d = hw.split_items(PLATE)
    assert d["title"].startswith("TASK Ch 10")
    kinds = {it["n"]: it["kind"] for it in d["items"]}
    assert kinds["1"] == kinds["2"] == kinds["3"] == kinds["7"] == "direction"
    assert kinds["8"] == "fill" and kinds["12"] == "explain" and kinds["13"] == "research"
    eight = next(i for i in d["items"] if i["n"] == "8")
    assert [p["kind"] for p in eight["parts"]] == ["explain", "screenshot"]
    eleven = next(i for i in d["items"] if i["n"] == "11")
    assert eleven["parts"][0]["kind"] == "research"
    thirteen = next(i for i in d["items"] if i["n"] == "13")
    assert [p["label"] for p in thirteen["parts"]] == ["FUTURE:", "PAST:"]
    assert not hw.is_drill(d["items"])
    assert "Unity" in d["intro"]


def test_drills_keep_the_fast_path():
    d = hw.split_items("Practice\n1. What is 125 divided by 5?\n2. Solve 2x + 4 = 10\n3. What is the capital of Canada?")
    assert hw.is_drill(d["items"])


def test_fill_blanks_in_place():
    q = "COMPARISON #1 _______________________ layer and _____________________ layer. The connection is….."
    out = hw.fill_blanks(q, "Tectonic Plate Boundaries | Earthquakes || most earthquakes happen along plate boundaries.")
    assert out.startswith("COMPARISON #1 Tectonic Plate Boundaries layer and Earthquakes layer. The connection is most")
    assert hw.fill_blanks("The capital of France is ____.", "Paris || it is the biggest city") == \
        "The capital of France is Paris. It is the biggest city"


def test_sheet_format_numbers_like_the_worksheet():
    s = hw.format_sheet([{"n": "13", "main": "", "parts": [{"label": "FUTURE:", "answer": "x"},
                                                            {"label": "PAST:", "answer": "y"}]}])
    assert s == "13. FUTURE: x\n    PAST: y"


def test_screen_task_routing():
    assert so.wants("click the Images tab") and so.wants("check the remember me box")
    assert not so.wants("what is a tectonic plate") and not so.wants("how do I click the send button")
    assert so.names_a_box("type plate tectonics in the search box")
    assert not so.names_a_box("type hello")


def test_recipes():
    r = so.recipe("search wikipedia for plate tectonics")
    assert r["steps"][0]["url"].startswith("https://en.wikipedia.org/w/index.php?search=plate+tectonics")
    assert so.recipe("search for lofi on youtube")["steps"][0]["url"].endswith("search_query=lofi")
    assert so.recipe("go to nasa.gov")["steps"][0]["url"] == "https://nasa.gov"
    r = so.recipe("in system settings, go to Bluetooth")
    assert r["steps"][0] == {"op": "app", "app": "System Settings"} and r["then"] == "go to Bluetooth"
    assert so.recipe("in Safari, open a new tab")["steps"][-1] == {"op": "keys", "keys": "cmd+t"}
    r = so.recipe("calculate 12*7 in calculator")
    assert [x["keys"] for x in r["steps"][-4:]] == ["2", "kpmultiply", "7", "kpequals"]
    assert so.recipe("make a new folder on the desktop called Roxxe Test")["steps"][0]["step"] == \
        {"skill": "make_folder", "name": "Roxxe Test", "where": "Desktop"}
    assert so.recipe("click the Images tab") is None


def test_numbered_list_and_step_checks():
    els = [{"id": "e1", "role": "Button", "name": "Close"}, {"id": "e2", "role": "Link", "name": "Images"},
           {"id": "e3", "role": "TextField", "name": "Search", "value": ""},
           {"id": "e4", "role": "TextField", "name": "Password", "password_field": True},
           {"id": "e5", "role": "Link", "name": "Images"}, {"id": "e6", "role": "StaticText", "name": "hello"}]
    listing, items = so.build_list(els, "click the Images tab")
    assert items[1]["id"] == "e2"  # the matching one comes first
    assert "Password" not in listing and listing.count("Images") == 1 and "hello" not in listing
    step = so.parse_step('{"do": "click", "item": 1, "text": "", "why": "x"}', items)
    assert step and step["do"] == "click"
    assert so.parse_step('{"do": "click", "item": 9, "text": "", "why": "x"}', items) is None  # not on the list
    box = next(n for n, e in items.items() if e["id"] == "e3")
    assert so.parse_step(f'{{"do": "type", "item": 1, "text": "hi", "why": ""}}', items) is None  # typing into a link
    assert so.parse_step(f'{{"do": "type", "item": {box}, "text": "hi", "why": ""}}', items)["do"] == "type"
    assert so.parse_step('{"do": "key", "item": 0, "text": "rm -rf", "why": ""}', items) is None


def test_danger():
    items = {1: {"label": "Place your order", "kind": "button"}, 2: {"label": "Send", "kind": "button"},
             3: {"label": "Images", "kind": "link"}}
    assert so.danger({"do": "click", "item": 1}, items) == "never"
    assert so.danger({"do": "click", "item": 2}, items) == "ask"
    assert so.danger({"do": "click", "item": 3}, items) == ""


def test_searches_never_type_into_a_note_body():
    items = {1: {"id": "a", "role": "TextArea", "kind": "text box", "label": ""},
             2: {"id": "b", "role": "Button", "kind": "button", "label": "Search"}}
    assert so.find_box(items, "search box") == (0, 2)  # opens search, never types in the note
    items[3] = {"id": "c", "role": "SearchField", "kind": "search box", "label": "Search"}
    assert so.find_box(items, "search box") == (3, 0)
    assert so.parse_step('{"do": "type", "item": 1, "text": "x", "why": ""}', items, allow_area=False) is None
    assert so.may_write_in_area("write hello in the note") and not so.may_write_in_area("search for roxxe bench")
    r = so.recipe("in Notes, search for roxxe bench")
    assert r["steps"][2] == {"op": "keys", "keys": "cmd+alt+f"} and r["steps"][-1]["text"] == "roxxe bench"
    assert so.recipe("in TextEdit, make a new document")["steps"][-1] == {"op": "keys", "keys": "cmd+n"}


def test_first_result_and_menu_order():
    win = {"title": "Search results for \"igneous rock types\" - Wikipedia", "rect": [0, 0, 1000, 900]}
    els = [{"id": "a", "role": "Link", "name": "create a draft and submit it for review", "rect": [10, 100, 200, 20]},
           {"id": "b", "role": "Link", "name": "Igneous rock", "rect": [10, 300, 100, 20]},
           {"id": "c", "role": "Link", "name": "List of rock types", "rect": [10, 400, 100, 20]},
           {"id": "d", "role": "Link", "name": "Igneous rock", "rect": [10, 5000, 100, 20]}]
    assert so.first_result("click on the first result", els, win)["id"] == "b"
    assert so.first_result("click the Images tab", els, win) is None
    items = {1: {"kind": "button", "label": "navigation"}, 2: {"kind": "button", "label": "Main menu"}}
    assert so.menu_openers(items, set()) == [2, 1]


def test_homework_wording_fixes():
    q = "COMPARISON #2 _______ layer and _______ layer. The connection is….."
    assert "layer layer" not in hw.fill_blanks(q, "Ocean floor layer | Earthquakes || they match")
    assert hw.ordinal_ref("The second connection that I made is confirmed or rejected because") == 2
    assert hw.ordinal_ref("Explain the relationship:") == 0
    assert hw.finish_sentence("The first connection that I made is confirmed because",
                              "The layers line up.") == "The first connection that I made is confirmed because the layers line up."
    assert hw.first_sentence("Plates collide. Then more.") == "Plates collide."


def test_never_homework_in_chat_apps():
    assert hw.is_chat_app("ChatGPT") and hw.is_chat_app("Messages") and hw.is_chat_app("Claude")
    assert not hw.is_chat_app("Safari", "Algebra 1 Homework") and not hw.is_chat_app("Preview") and not hw.is_chat_app("Pages")


def test_reading_sheets_get_one_lookup():
    assert hw.needs_background("Of Mice and Men – Chapter 5 Reading Check & CER", "").startswith("Of Mice and Men")
    assert hw.needs_background("TASK Ch 10 Activity Plate Tectonics Connections Inquiry", "") == ""
    assert "NEVER make up a quote" in hw.ANSWER_PROMPT


def test_equations_from_an_earlier_part():
    assert hw.equations_in("The system is:\n12x + 8y = 1,480\nx + y = 150") == ["12x + 8y = 1480", "x + y = 150"]


def test_no_doubled_labels_in_blanks():
    q = "M.A.I.N.: M = __________, A = __________, I = __________, N = __________."
    out = hw.fill_blanks(q, "M = Militarism | A = Alliances | I = Imperialism | N = Nationalism || they built tension")
    assert "M = Militarism, A = Alliances" in out and "M = M =" not in out


def test_no_repeated_stems_or_pairs():
    out = hw.finish_sentence("The first connection that I made is confirmed because",
                             "the first connection is confirmed because mountains form at boundaries.")
    assert out == "The first connection that I made is confirmed because mountains form at boundaries."
    out = hw.finish_sentence("The connection is", "the connection between the geologic and topographic layers is that "
                                                  "mountains form at collisions.")
    assert out == "The connection is mountains form at collisions."
    assert hw.pair_of("COMPARISON #2 Geologic layer and Topographic layer. The") == \
        hw.pair_of("COMPARISON #1 Topographic layer and Geologic layer.")


def test_tidy_answers():
    assert hw.tidy("Let \\( A \\) be adults:\n\\[ A + S = 150 \\]") == "Let A be adults:\n A + S = 150" or \
        "\\(" not in hw.tidy("Let \\( A \\) be adults")
    assert hw.tidy("Claim: The ending was predictable.", "Claim:") == "The ending was predictable."


def test_blank_holds_a_few_words():
    q = "COMPARISON #1 ______ layer and ______ layer. The connection is….."
    out = hw.fill_blanks(q, "Topographic | Geologic The connection is that mountains form there || plates collide.")
    assert out.startswith("COMPARISON #1 Topographic layer and Geologic layer. The connection is")
    assert hw.pair_of(out) == frozenset({"topographic", "geologic"})


def test_fresh_pair_and_smooth_join():
    used = [frozenset({"plate boundaries", "earthquakes"})]
    assert hw.fresh_pair(used) == ("Plate Boundaries", "Volcanoes")
    assert hw.finish_sentence("The connection is", "this occurs when plates converge.") == \
        "The connection is that when plates converge."
