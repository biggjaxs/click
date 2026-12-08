"""Pointing picks the thing asked for, not something that merely shares some letters."""
from companion.screen import _norm, _score


def s(q, n):
    return _score(_norm(q), _norm(n))


def test_letters_inside_a_word_are_not_a_match():
    assert s("address bar", "Add") < 0.6
    assert s("random article", "Start a new article") < 0.6
    assert s("new tab", "For new editors") < 0.6


def test_real_names_and_mac_aliases_match():
    assert s("address bar", "Address and Search") > 0.9
    assert s("new tab", "Create a new tab") > 0.9
    assert s("view history", "View history") == 1.0
    assert s("wi-fi", "WiFi") == 1.0


def test_half_a_name_is_not_enough():
    assert s("random article", "Article") < 0.85
    assert s("search box", "Search") >= 0.85
