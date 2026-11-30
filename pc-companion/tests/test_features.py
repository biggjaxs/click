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

    assert heard_wake("Hey Clicky.") == (True, "")
    assert heard_wake("Hey, Clicky, open Safari please.") == (True, "open Safari please")
    assert heard_wake("OK clicky what's the weather") == (True, "what's the weather")
    assert heard_wake("Clicky") == (True, "")
    assert heard_wake("I clicked the button")[0] is False
    assert heard_wake("hey quick question")[0] is False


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
