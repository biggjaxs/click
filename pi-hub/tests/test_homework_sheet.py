

def test_word_worksheet_answer_lines_and_one_line_directions():
    """A normal teacher worksheet: 'Directions: …' on one line, then numbered questions each with an empty
    ______ line under it. The lines aren't blanks, and the questions aren't directions."""
    page = ("Name: ________  Date: ______  Period: __\nChapter 5 Review: The American Revolution\n"
            "Directions: Read Chapter 5. Answer each question in complete sentences.\n"
            "1. In what year was the Declaration of Independence signed?\n__________________________\n\n"
            "2. The first battles were fought at Lexington and ____________.\n__________________________\n\n"
            "3. Explain one reason the colonists were angry about the Stamp Act.\n__________________________\n\n"
            "4. Describe the winter at Valley Forge.\n. . . . . . . . . . . . . . . .\n")
    from app import homework as hw

    items = hw.split_items(page)["items"]
    assert [i["kind"] for i in items] == ["short", "fill", "explain", "explain"]
    assert all("___" not in i["text"] or i["n"] == "2" for i in items)
    assert not hw.is_drill(items)


def test_answers_end_on_a_full_sentence_and_never_invent_page_numbers():
    from app import homework as hw

    assert hw.whole_sentences("France became an ally. It sent ships. They wanted to avenge the Seven") == \
        "France became an ally. It sent ships."
    assert hw.whole_sentences("Jefferson wrote it. It was signed in 1776. More.", 1) == "Jefferson wrote it."
    assert hw.whole_sentences("Concord") == "Concord"
    assert hw.no_made_up_pages("France. [find a quote on page 150]", "Which country helped?") == "France."
    assert hw.no_made_up_pages("He wanted land [find a quote on page 87].", "Use a quote to explain") == \
        "He wanted land [find a quote on page __]."


def test_scanned_worksheet_directions_wrap_and_lost_blank_is_still_a_question():
    from app import homework as hw

    page = ("Chapter 5 Review: The American Revolution\n"
            "Directions: Read Chapter 5 in your textbook. Answer each question in complete sentences\n"
            "unless it is a fill-in-the-blank.\n"
            "1. In what year was the Declaration of Independence signed?\n"
            "3. The first battles of the American Revolution were fought at Lexington and .\n"
            "4. Read the article on page 4.\n")
    kinds = {i["n"]: i["kind"] for i in hw.split_items(page)["items"]}
    assert kinds["1"] == "short" and kinds["3"] != "direction" and kinds["4"] == "direction"
