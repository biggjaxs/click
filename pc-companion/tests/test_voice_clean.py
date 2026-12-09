from companion import voice as V


def test_roxxe_name_heard_many_ways_but_only_when_called():
    for heard in ("Hay rocks, lower my brightness.", "Hey Roxxes, lower my brightness.", "Hey Roxy lower my brightness"):
        assert V.clean_transcript(heard).startswith("Hey Roxxe, lower my brightness"), heard
    assert V.clean_transcript("Roxxx, turn off the Wi-Fi.") == "Roxxe, turn off the Wi-Fi."
    assert V.clean_transcript("Rocks are cool.") == "Rocks are cool."
    assert V.clean_transcript("I like Roxy music") == "I like Roxy music"
    assert V.clean_transcript("[BLANK_AUDIO] Take a screenshot.") == "Take a screenshot."


def test_mic_listens_above_the_room_noise():
    assert V.voice_gate([-62, -61, -60]) == -50.0  # quiet room: a quiet voice still counts
    assert V.voice_gate([-45, -44, -46]) == -35.0  # some noise: speech must be louder than it
    assert V.voice_gate([-30, -29, -31]) == -28.0  # very noisy: capped so talking still works
