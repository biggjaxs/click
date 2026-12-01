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


def test_ding_fallback_uses_short_overlapping_pieces(monkeypatch):
    import sys
    import threading
    import time
    import types

    import numpy as np

    reads = {"n": 0}

    class FakeStream:
        def __init__(self, **kw):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self, n):
            reads["n"] += 1
            time.sleep(0.001)
            return np.full((n, 1), reads["n"], dtype="int16"), False

    monkeypatch.setitem(sys.modules, "sounddevice", types.SimpleNamespace(InputStream=FakeStream))

    class Settings(dict):
        pass

    app = types.SimpleNamespace(settings=Settings(call_keywords=["budget"]))
    w = calls.CallWatcher(app)
    w.alerts_only = True
    pieces = []
    monkeypatch.setattr(w, "_transcribe", lambda audio, rate, kind="summary": pieces.append((kind, len(audio), int(audio[0][0]))))
    t = threading.Thread(target=w._record)
    t.start()
    while reads["n"] < 75:
        time.sleep(0.01)
    w._stop_rec.set()
    t.join(5)
    alerts = [p for p in pieces if p[0] == "alert"]
    assert alerts and all(n == 16000 * 3 for _, n, _ in alerts)       # 3-second pieces
    assert alerts[1][2] == alerts[0][2] + 20                           # each starts 1 second before the last ended
    assert not [p for p in pieces if p[0] == "summary"]                # "just ding me": nothing kept for a summary
