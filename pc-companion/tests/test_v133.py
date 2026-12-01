from companion import brain, calls, handwrite


def test_find_keywords_forgiving():
    hits = calls.find_keywords("so Jaxon should handle the budgets for the launch party", ["jackson", "budget", "launch party", "deadline"])
    words = [w for w, _ in hits]
    assert words == ["jackson", "budget", "launch party"]
    assert "budgets" in dict(hits)["budget"]


def test_howto_video_detection():
    b = sorted(brain.BROWSERS)[0]
    assert brain.howto_video(b, "How to Start Dropshipping (Beginner Guide) - YouTube")
    assert brain.howto_video(b, "(3) Build a Raised Garden Bed for $50 - YouTube")
    assert not brain.howto_video(b, "Artist - Song (Official Music Video) - YouTube")
    assert not brain.howto_video(b, "How to Start Dropshipping")  # not YouTube
    assert brain.video_title("(3) Build a Bed - YouTube") == "Build a Bed"


def test_handwrite_strokes_on_screen():
    s = handwrite.strokes("x = 4\nso 2x = 8", 100, 200, height=20)
    assert s and all(len(p) >= 2 for p in s)
    ys = [y for st in s for _, y in st]
    xs = [x for st in s for x, _ in st]
    assert min(xs) >= 99 and min(ys) >= 195 and max(ys) > 230  # two lines, top-down
