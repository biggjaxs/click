"""The video maker: tidy scripts, sensible scene lengths, and a real MP4 when the helper is built."""
import os
import subprocess

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtGui import QGuiApplication

from companion import videomaker as vm


def test_cleans_any_script():
    s = vm.clean({"title": "x" * 200, "color": "red", "scenes": [
        {"kind": "weird", "heading": "Hi"}, {"kind": "points", "points": []}, "junk",
        {"kind": "points", "heading": "Facts", "points": ["a", "b", "", "c", "d", "e", "f"]}]})
    assert s["color"] == "#6d5dfc" and len(s["title"]) <= 70
    assert s["scenes"][0]["kind"] == "title" and s["scenes"][-1]["kind"] == "end"
    assert all(sc["kind"] in vm.KINDS for sc in s["scenes"])
    assert max(len(sc["points"]) for sc in s["scenes"]) <= 5


def test_scenes_last_long_enough_to_read_and_hear():
    sc = {"kind": "points", "heading": "H", "text": "", "points": ["one two", "three four", "five six"], "say": ""}
    assert vm.scene_seconds(sc) >= 5.5
    assert vm.scene_seconds(sc, spoken=9.0) >= 9.9


def test_every_kind_of_scene_draws():
    QGuiApplication.instance() or QGuiApplication([])
    story = vm.clean({"title": "Test", "scenes": [
        {"kind": "title", "heading": "Hello", "text": "sub"},
        {"kind": "points", "heading": "P", "points": ["a long point that might need to wrap onto two lines", "b"]},
        {"kind": "big", "heading": "1,350", "text": "things"}, {"kind": "quote", "heading": "Me", "text": "A quote."}]})
    pt = vm.Painter(story)
    for i in range(len(story["scenes"])):
        for lt in (0.0, 0.5, 2.0):
            img = pt.frame(lt, i, lt, 4.0, 20.0)
            assert img.width() == vm.W and not img.isNull()


@pytest.mark.skipif(not vm.helper_path(), reason="the roxxe-video helper isn't built here")
def test_makes_a_real_mp4(tmp_path):
    QGuiApplication.instance() or QGuiApplication([])
    res = vm.make({"title": "Tiny", "voice": False, "scenes": [{"kind": "title", "heading": "Tiny test"}]}, tmp_path)
    assert res.get("path"), res
    head = open(res["path"], "rb").read(12)
    assert head[4:8] == b"ftyp" and res["seconds"] >= 3


def test_colours_never_go_muddy():
    QGuiApplication.instance() or QGuiApplication([])
    for c in ("#F5E495", "#FFD700", "#cccc66", "#eeeeee", "#1c7ed6", "#2f9e44"):
        pt = vm.Painter(vm.clean({"title": "t", "color": c, "scenes": [{"kind": "title", "heading": "t"}]}))
        h, s, v, _ = pt.accent.getHsvF()
        assert s >= 0.65 and v >= 0.85 and not (0.1 < h < 0.26), (c, h, s, v)


def test_no_colour_in_the_video_is_yellow_olive():
    QGuiApplication.instance() or QGuiApplication([])
    for c in ("#F5E495", "#FFD700", "#e8590c", "#ff922b", "#94d82d"):
        pt = vm.Painter(vm.clean({"title": "t", "color": c, "scenes": [{"kind": "title", "heading": "t"}]}))
        for col in (pt.accent, pt.deep, pt.mid, pt.cool):
            assert not (0.1 < col.hsvHueF() < 0.26), (c, col.name())
