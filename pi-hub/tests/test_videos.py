"""Videos from code: which requests mean "make me a video", and the script the AI writes."""
import json

import pytest

from app import videos as v

YES = ["make a video about volcanoes", "Make me a short video on the water cycle", "create an animated video explaining photosynthesis",
       "can you make a 30 second video about sharks", "generate a quick explainer about black holes",
       "make a promo video for my lawn mowing business", "build me a 1 minute video about the moon landing",
       "make a cool video about why the sky is blue", "produce a video about recycling please",
       "turn this into a video", "make an explainer video about fractions", "make a video with no voice about cats"]
NO = ["make a video game about dragons", "watch a video about volcanoes", "play the video", "find a video about cooking on youtube",
      "make a website about volcanoes", "what's this video about", "summarize the video", "open the video",
      "make a program that counts to 10", "send this video to mom"]


@pytest.mark.parametrize("text", YES)
def test_knows_a_video_request(text):
    assert v.wants(text), text


@pytest.mark.parametrize("text", NO)
def test_leaves_other_requests_alone(text):
    assert not v.wants(text), text


def test_topic_voice_and_length():
    assert v.topic("make a video about volcanoes please") == "volcanoes"
    assert v.topic("create an animated video explaining photosynthesis") == "photosynthesis"
    assert not v.voice_wanted("make a video with no voice about cats") and v.voice_wanted("make a video about cats")
    assert v.scene_count("make a 30 second video") == 5 and v.scene_count("a 1 minute video") == 9
    assert v.scene_count("make a video") == 5


def test_reads_the_script_the_ai_writes():
    raw = "Here you go: " + json.dumps({"title": "Sharks", "color": "#1c7ed6", "scenes": [
        {"kind": "title", "heading": "Sharks", "say": "Let's talk sharks."}]})
    s = v.parse(raw, "make a video about sharks with no voice")
    assert s["title"] == "Sharks" and s["voice"] is False
    assert v.parse("no json here", "x") is None and v.parse('{"scenes": []}', "x") is None


def test_never_shows_made_up_quotes_or_copied_numbers():
    raw = json.dumps({"title": "Sleep", "scenes": [
        {"kind": "title", "heading": "Sleep", "say": "s", "points": ["x"]},
        {"kind": "quote", "heading": "Albert Einstein", "text": "Sleep helps your brain grow", "say": "s"},
        {"kind": "big", "heading": "1,350", "text": "cells", "say": "1,350 cells"},
        {"kind": "big", "heading": "8 hours", "text": "of sleep", "say": "Teens need about 8 hours."},
        {"kind": "big", "heading": "42", "text": "?", "say": "no number said here"}]})
    s = v.parse(raw, "make a video about sleep")
    kinds = [(sc["kind"], sc.get("heading")) for sc in s["scenes"]]
    assert ("quote", "") in kinds                  # the idea stays, the name goes
    assert ("big", "8 hours") in kinds             # a number the narrator backs up stays
    assert all(h not in ("1,350", "42", "Albert Einstein") for _, h in kinds)
    assert s["scenes"][0]["points"] == []


def test_tidies_weak_scenes():
    raw = json.dumps({"title": "Title", "scenes": [
        {"kind": "title", "heading": "Water Cycle", "say": "s"},
        {"kind": "idea", "text": "Water Cycle", "say": "s"},
        {"kind": "idea", "text": "Water never stops moving around our planet", "say": "s"},
        {"kind": "big", "heading": "97", "text": "", "say": "97% of Earth's water is in the oceans."}]})
    s = v.parse(raw, "make a video about the water cycle")
    assert s["title"] == "Water Cycle"
    texts = [sc.get("text") for sc in s["scenes"]]
    assert "Water Cycle" not in texts and "Water never stops moving around our planet" in texts
    assert any(sc["kind"] == "big" and "oceans" in sc["text"] for sc in s["scenes"])


def test_ads_never_get_made_up_numbers():
    assert "no numbers" in v.prompt("make a promo video for my lawn mowing business")
    assert "no numbers" not in v.prompt("make a video about the moon")
    raw = json.dumps({"title": "Mow", "scenes": [{"kind": "title", "heading": "Mow", "say": "s"},
                                                 {"kind": "big", "heading": "200", "text": "lawns", "say": "200 lawns"}]})
    assert all(sc["kind"] != "big" for sc in v.parse(raw, "make a promo video for my lawn business")["scenes"])


@pytest.mark.parametrize("text", ["make a short video about how rainbows form", "make a video about how clouds form",
                                  "create a video about my blog", "make a video about building a website",
                                  "make an explainer about online sign-up forms"])
def test_website_picker_never_takes_a_video(text):
    from app import webhelp
    assert v.wants(text) and webhelp.wants(text) is None, text


@pytest.mark.parametrize("text,tool", [("make a sign-up form for my club", "Google Forms"),
                                       ("build me a website for my bakery", "Wix"),
                                       ("make a survey about lunch", "Google Forms")])
def test_website_picker_still_works(text, tool):
    from app import webhelp
    assert (webhelp.wants(text) or {}).get("tool") == tool, text
