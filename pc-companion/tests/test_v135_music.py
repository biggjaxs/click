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
