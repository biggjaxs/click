"""v1.35: Roxxe says what really happened (never a blind "Done"), and music requests the way people say them."""
import pytest

from app import language
from app.orchestrator import report_steps


def test_report_says_what_really_happened():
    steps = [{"step": "Open Music", "result": "opened music"},
             {"step": "Play “Drake” in Music",
              "result": "Drake isn't in the library; opened it in Apple Music (press Play there)"}]
    msg = report_steps("Play “Drake”", steps)
    assert "isn't in the library" in msg and "press Play" in msg
    assert not msg.startswith("Done")
    assert "Opened music" not in msg  # the open step is noise when the next step says it all


def test_report_plain_done_when_nothing_more_to_say():
    assert report_steps("Pause the music", [{"step": "Pause the music", "result": "pause the music"}]) == \
        "Done: Pause the music."
    assert report_steps("Open Calculator", []) == "Done: Open Calculator."


def test_report_missing_playlist_is_said():
    steps = [{"step": "Play “workout” in Music",
              "result": "you don't have a playlist called “workout”. Your playlists: best songs, School playlist."}]
    msg = report_steps("Play “workout”", steps)
    assert msg.startswith("You don't have a playlist called")


@pytest.mark.parametrize("text,kind,field,value", [
    ("play Drake", "any", "name", "drake"),
    ("can u play somthin by benson boone", "artist", "artist", "benson boone"),
    ("play sumthin from nf", "artist", "artist", "nf"),
    ("play something by drake", "artist", "artist", "drake"),
    ("play some jams by drake", "artist", "artist", "drake"),
    ("play the song lie by NF", "song", "song", "lie"),
    ("play gods plan by drake", "song", "song", "gods plan"),
    ("play my workout playlist", "playlist", "playlist", "workout"),
    ("put on my school playlist", "playlist", "playlist", "school"),
    ("play anything", "library", "kind", "library"),
])
def test_music_wordings(text, kind, field, value):
    plan = language.plan(text, language.DialogState())
    step = plan["plan"][-1]
    assert step["skill"] == "play_music"
    assert step["kind"] == kind
    assert str(step[field]).lower() == value


@pytest.mark.parametrize("text,action", [
    ("pause", "pause"), ("pause the music", "pause"), ("stop the music", "pause"), ("next song", "next"),
])
def test_music_controls(text, action):
    plan = language.plan(text, language.DialogState())
    assert plan["plan"] == [{"skill": "music_control", "action": action}]


def test_stop_with_nothing_running_is_flagged_not_guessed():
    st = language.DialogState()
    st.live = {"at": 1, "music": {"playing": False}}
    assert not language.plan("pause", st)
    assert st.nothing_running  # the chat then says "Nothing is playing..." instead of asking the AI
