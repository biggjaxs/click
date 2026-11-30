"""Undo, routines and the routine scheduler (the Mac-only parts are stood in for)."""
import asyncio
import datetime as dt
import threading

from companion import skills as sk


class S(dict):
    def set(self, k, v):
        self[k] = v


class Sig:
    def emit(self, *a):
        pass


class FakeApp:
    def __init__(self):
        self.settings = S()
        self.bridge = type("B", (), {"narrate": Sig()})()
        self.ghost = type("G", (), {"home": (0, 0)})()
        self.confirmed = []

        async def confirm(kind, title, detail, x, y, a):
            self.confirmed.append((title, a.get("risk")))

        self.actions = type("A", (), {"killed": threading.Event(), "_confirm": staticmethod(confirm)})()


def test_undo_reverses_the_last_task(monkeypatch):
    app = FakeApp()
    s = sk.Skills(app)
    calls = []

    async def brightness(step):
        calls.append(step["action"])
        return "ok"

    monkeypatch.setattr(s, "brightness", brightness)
    asyncio.run(s.run({"plan": [{"skill": "brightness", "action": "up"}]}))
    out = asyncio.run(s.undo({"skill": "undo"}))
    assert calls == ["up", "down"] and "undid" in out
    assert app.confirmed[0][1] == "change"  # the change asked; undoing it didn't need to


def test_undo_says_what_it_cant_undo(monkeypatch):
    app = FakeApp()
    s = sk.Skills(app)

    async def send_message(step):
        return "sent"

    monkeypatch.setattr(s, "send_message", send_message)
    asyncio.run(s.run({"plan": [{"skill": "send_message", "to": "mom", "text": "hi"}]}))
    assert "can't be unsent" in asyncio.run(s.undo({"skill": "undo"}))


def test_routines_add_list_delete():
    app = FakeApp()
    s = sk.Skills(app)
    out = asyncio.run(s.routine({"op": "add", "days": list(range(7)), "time": "08:00", "text": "open mail and calendar",
                                 "when_text": "morning"}))
    assert "8 am" in out and app.settings["routines"][0]["text"] == "open mail and calendar"
    assert "open mail and calendar" in asyncio.run(s.routine({"op": "list"}))
    assert "stopped 1" in asyncio.run(s.routine({"op": "delete", "match": "morning"}))
    assert app.settings["routines"] == []


def test_routines_run_once_a_day_when_due():
    from companion.app import App

    sent = []
    fake = type("F", (), {})()
    fake.paused, fake.selftest = False, False
    fake.settings = S(routines=[{"days": list(range(7)), "time": "08:00", "text": "open mail", "when_text": "morning",
                                 "last": ""}])
    fake.ask = type("Q", (), {"send_text": staticmethod(lambda t, routine=False: sent.append((t, routine)) or True)})()
    fake.notify = lambda text: None
    early = dt.datetime(2026, 11, 27, 7, 59)
    assert App._check_routines(fake, early) == []
    assert App._check_routines(fake, early.replace(hour=8, minute=5)) == ["open mail"]
    assert App._check_routines(fake, early.replace(hour=8, minute=30)) == []  # already ran today
    assert sent == [("open mail", True)]
    fake.settings["routines"][0]["last"] = ""
    assert App._check_routines(fake, early.replace(hour=10)) == []  # more than an hour late: skip today


def test_hey_clicky_is_recognised():
    from companion.wakeword import heard_wake

    assert heard_wake("Hey Roxxe.") == (True, "")
    assert heard_wake("Hey, Roxxe, open Safari please.") == (True, "open Safari please")
    assert heard_wake("OK clicky what's the weather") == (True, "what's the weather")
    assert heard_wake("Roxxe") == (True, "")
    assert heard_wake("I clicked the button")[0] is False
    assert heard_wake("hey quick question")[0] is False
    assert heard_wake("K rocks, open safari.") == (True, "open safari")  # how speech-to-text hears "Hey Roxxe"
    assert heard_wake("The rocks are heavy")[0] is False


def test_check_everything_writes_a_safe_report(tmp_path, monkeypatch):
    from companion import config, selfcheck

    monkeypatch.setattr(config, "config_dir", lambda: tmp_path)

    class Plat:
        def check_permissions(self):
            return []

        def dock_items(self):
            return [1, 2]

        def menu_bar_items(self):
            raise RuntimeError("no access in " + str(tmp_path.home()) + "/secret")

        def active_window(self):
            return None

    fake = type("F", (), {})()
    fake.platform, fake.settings, fake.hardware = Plat(), S(blocklist=[]), {"ram_gb": 32}
    fake.screen = type("Sc", (), {"capture_image": staticmethod(lambda *a: (_ for _ in ()).throw(OSError("no screen")))})()
    fake.models = {"chat": "nope"}
    fake.inference = type("I", (), {"url": "http://127.0.0.1:9", "num_ctx": 4096, "smart_model": lambda s: None,
                                     "planner_model": lambda s: None})()
    fake.hub, fake.mode, fake.paused = None, "standalone", False
    fake.server = type("Sv", (), {"pi_connected": True})()
    lines, path = selfcheck.run(fake)
    text = path.read_text()
    assert "Permissions" in text and "AI: error" in text and "Screenshots: error" in text
    assert selfcheck.redact_ok(text) and str(tmp_path.home()) not in text
    assert selfcheck.summary(lines).endswith("need attention.")


def test_app_names_split_by_speech_to_text():
    apps = {"safari": "/Applications/Safari.app", "spotify": "/Applications/Spotify.app",
            "google chrome": "/Applications/Google Chrome.app"}
    assert sk.best_app("sa fari", apps).endswith("Safari.app")
    assert sk.best_app("spot if y", apps).endswith("Spotify.app")


def test_calls_are_noticed_only_for_real_call_windows():
    from companion.calls import detect_call

    W = lambda app, title: type("W", (), {"app": app, "title": title})()  # noqa: E731
    assert detect_call([W("zoom.us", "Zoom Meeting")]) == "Zoom"
    assert detect_call([W("Google Chrome", "Meet - abc-defg-hij")]) == "Google Meet"
    assert detect_call([W("Microsoft Teams", "Weekly sync | Meeting")]) == "Microsoft Teams"
    assert detect_call([W("FaceTime", "Mom")]) == "FaceTime"
    assert detect_call([W("FaceTime", "FaceTime")]) is None  # the app open, no call
    assert detect_call([W("zoom.us", "Zoom Workplace")]) is None
    assert detect_call([W("Safari", "How to use zoom - YouTube")]) is None


def test_call_summary_is_only_sent_after_a_yes(monkeypatch):
    from companion.calls import CallWatcher

    sent = []
    app = FakeApp()
    app.paused = False
    app.server = type("Sv", (), {"send_event_threadsafe": staticmethod(lambda *a: sent.append(a))})()
    app.bridge = type("B", (), {"voiceStatus": Sig(), "indicator": Sig(), "callOffer": Sig()})()
    w = CallWatcher(app)
    w.call = "Zoom"
    w.finish()  # never said yes: nothing was heard, nothing is sent
    assert sent == []
    w.call, w.recording, w.started = "Zoom", True, 1.0
    w.transcript = ["We agreed to ship the new menu on Friday and Sam will email the client about pricing today."]
    w.finish()
    assert sent and sent[0][:2] == ("system", "call_summary") and "Friday" in sent[0][2]["transcript"]
    assert w.transcript == [] and not w.recording


def test_tidy_moves_and_puts_back(tmp_path):
    import os
    import time as _t

    from companion import tidy

    old = _t.time() - 10 * 86400
    for n in ("photo.jpg", "report.pdf", "Invoice_March.pdf", "invoice-april.pdf", "setup.dmg", "notes.txt", ".hidden"):
        (tmp_path / n).write_text("x")
        os.utime(tmp_path / n, (old, old))
    (tmp_path / "new.png").write_text("x")  # changed today: left alone
    moves = tidy.plan(tmp_path)
    assert {d.parent.name for _s, d in moves} == {"Images", "Documents", "Installers"}
    assert not any(s.name in ("new.png", ".hidden") for s, _d in moves)
    done = tidy.apply(moves)
    assert (tmp_path / "Images" / "photo.jpg").exists() and not (tmp_path / "photo.jpg").exists()
    assert tidy.put_back(done) == len(done) and (tmp_path / "photo.jpg").exists() and not (tmp_path / "Images").exists()
    inv = tidy.plan(tmp_path, match="invoices", into="Invoices")
    assert sorted(s.name for s, _d in inv) == ["Invoice_March.pdf", "invoice-april.pdf"]


def test_habits_learn_the_start_of_the_day_and_flipping():
    from companion.habits import Habits

    h = Habits(S())
    day = 86400
    for d in range(5):  # five mornings: Mail, Slack, Calendar
        t0 = 1_000_000 + d * day
        for i, a in enumerate(("Mail", "Slack", "Calendar", "Safari")):
            h.saw(a, t0 + i * 60)
        h.saw("Pages", t0 + 3 * 3600)
    assert h.start_routine()[:3] == ["Mail", "Slack", "Calendar"]
    idea = h.idea(1_000_000 + 6 * day)
    assert "start my day" in idea["question"] and "mail" in idea["question"]
    assert h.idea(1_000_000 + 6 * day) is None  # offered once
    now = 2_000_000
    for i in range(20):
        h.saw("Excel" if i % 2 else "Mail", now + i * 20)
    assert h.flipping(now + 400) == ("Excel", "Mail")


def test_brain_paces_offers_and_lets_urgent_ones_through(monkeypatch):
    from companion import brain as B

    app = FakeApp()
    app.paused = False
    app.settings.update({"suggestions": "normal", "auto_small": False, "companion": True})
    shown = []
    app.bridge = type("Br", (), {"companionOffer": type("E", (), {"emit": staticmethod(shown.append)})(),
                                 "autoAction": Sig()})()
    b = B.Brain(app)
    monkeypatch.setattr(B, "battery", lambda: (10, False))
    monkeypatch.setattr(B, "free_disk_gb", lambda: 500.0)
    monkeypatch.setattr(b, "_slow_look", lambda now: {"downloads": 80})
    monkeypatch.setattr(b, "_meeting_soon", lambda: None)
    b.since = b.active_since = 0
    first = b._maybe_offer(1000.0, "Safari", "x", None)
    assert first["kind"] == "battery"  # urgent: always comes through
    second = b._maybe_offer(1010.0, "Safari", "x", None)
    assert second is None or second["kind"] in B.Brain.URGENT  # tidy waits about an hour after the last offer
    monkeypatch.setattr(B, "battery", lambda: (60, True))  # plugged in by then
    later = b._maybe_offer(1000.0 + 3700, "Safari", "x", None)
    assert later and later["kind"] == "tidy_downloads"


def test_idea_catalog_has_300_ideas_that_fit_what_is_on_screen():
    import time as _t

    from companion import ideas as I

    assert len(I.IDEAS) >= 300 and len({i.id for i in I.IDEAS}) == len(I.IDEAS)
    assert all(i.say and i.request for i in I.IDEAS)
    now = _t.mktime((2026, 12, 1, 15, 0, 0, 0, 0, -1))  # a Tuesday afternoon
    c = I.context("Safari", "Amazon.com: Shopping Cart", 180, 30 * 60, now, {"disk": 200})
    assert I.candidates(c)[0].id == "page-checkout"
    c = I.context("Microsoft Excel", "Q3 numbers.xlsx", 20 * 60, 60 * 60, now, {})
    assert any(i.id.startswith("app-0-spreadsheet") for i in I.candidates(c))
    c = I.context("Finder", "Desktop", 10, 10, now, {"uptime": 20})
    assert any(i.id == "mac-restart" for i in I.candidates(c, limit=10))
    late = _t.mktime((2026, 12, 1, 23, 30, 0, 0, 0, -1))
    assert any(i.id == "day-late" for i in I.candidates(I.context("Safari", "x", 0, 30 * 60, late, {}), limit=10))
