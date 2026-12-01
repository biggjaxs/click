"""v1.35 music fixes found by testing on the real Mac."""
from companion import music

IDX = {"tracks": [("Understand", "BoyWithUke", "Serotonin Dreams", "Pop"), ("Lie", "NF", "Perception", "Hip-Hop")],
       "playlists": ["best songs", "School playlist", "Recently Added", "kpop demon hunters"]}


def test_missing_playlist_is_not_searched_in_the_store():
    pick = music.choose({"kind": "playlist", "playlist": "workout"}, IDX)
    assert pick["how"] == "catalog"  # skills.play_music turns this into "you don't have a playlist called ..."
    mine = [p for p in IDX["playlists"] if p not in music.SYSTEM_PLAYLISTS]
    assert "Recently Added" not in mine
    assert music.closest("workout", mine) == []
    assert music.closest("school", mine) == ["School playlist"]


def test_existing_playlist_and_artist():
    assert music.choose({"kind": "playlist", "playlist": "school"}, IDX) == {"how": "playlist", "value": "School playlist"}
    assert music.choose({"kind": "any", "name": "boywithuke"}, IDX)["how"] == "artist"


def test_artist_mix_copies_songs_one_at_a_time():
    # copying the whole list at once fails on Apple Music songs ("Can't set user playlist ... to {shared track ...}")
    assert "repeat with t in ts" in music.PLAY_SCRIPT
    assert "duplicate ts to p" not in music.PLAY_SCRIPT


def test_lesson_steps_point_at_named_menus_and_not_at_keyboard_steps():
    from companion import tutor

    assert tutor.menu_named("Click File in the menu bar.") == "File"
    assert tutor.menu_named("Open the View menu.") == "View"
    assert tutor.menu_named("Click the New Folder button.") == ""
    assert tutor.keys_only("Press Shift + Command + 3 together to capture the whole screen.")
    assert not tutor.keys_only("Click Send.")


def test_homework_answers_go_after_the_answers_line_or_at_the_end():
    from companion import docs

    page = "Worksheet\n\n1. What is 2+2?\n\nAnswers:\n"
    assert page[:docs.answer_spot(page)].endswith("Answers:")
    plain = "Worksheet\n1. What is 2+2?\n\n"
    assert docs.answer_spot(plain) == len(plain.rstrip())
