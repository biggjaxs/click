"""Touch ID on the opening screen, and seat codes that fill themselves in."""
import pytest

from app import login, team
from app.db import Database


class Finger:
    name = "Touch ID"

    def __init__(self):
        self.yes, self.mark, self.here = True, "a", True

    def available(self):
        return self.here

    def state(self):
        return self.mark

    def prove(self):
        return self.yes


@pytest.fixture
def db(tmp_path, monkeypatch):
    d = Database(tmp_path / "t.db", "0" * 64)
    monkeypatch.setattr(login, "device", Finger())
    login._misses.clear()
    team._offer.update(code="", how="", at=0.0)
    yield d


def close_and_open(d):
    d.signed_in = False


def test_touch_needs_a_password_and_the_finger(db):
    with pytest.raises(ValueError, match="password first"):
        login.set_touch(db, True)
    login._set(db, "three blue vans")
    login.device.yes = False
    with pytest.raises(ValueError, match="still off"):
        login.set_touch(db, True)
    assert not login.view(db)["touch"]
    login.device.mark = ""  # the lid is closed
    with pytest.raises(ValueError, match="lid"):
        login.set_touch(db, True)


def test_touch_opens_roxxe_and_the_password_still_works(db):
    login._set(db, "three blue vans")
    close_and_open(db)
    assert login.locked(db) and not login.unlock_with_touch(db) and login.locked(db)  # never without turning it on
    login.unlock(db, "three blue vans")
    login.set_touch(db, True)
    close_and_open(db)
    assert login.locked(db) and login.unlock_with_touch(db) and not login.locked(db)
    close_and_open(db)
    login.unlock(db, "three blue vans")
    assert not login.locked(db)


@pytest.mark.parametrize("change", ["finger", "lid", "signed out", "reset", "off", "no device"])
def test_touch_is_not_offered(db, change, monkeypatch):
    login._set(db, "three blue vans")
    login.set_touch(db, True)
    if change == "finger":
        login.device.mark = "b"
    elif change == "lid":
        login.device.mark = ""
    elif change == "signed out":
        login.sign_out(db)
    elif change == "reset":
        code = team.make_seat("manager")
        monkeypatch.setattr(team, "info", lambda _db: {"seat_code": code})
        login.reset(db, code, "four green vans")
    elif change == "off":
        login.set_touch(db, False)
    else:
        monkeypatch.setattr(login, "device", None)
    close_and_open(db)
    assert not login.touch_ready(db) and not login.unlock_with_touch(db) and login.locked(db)


def test_no_web_address_unlocks_with_touch():
    import inspect

    from app import main

    assert "unlock_with_touch" not in inspect.getsource(main)


@pytest.mark.parametrize("text,ok", [
    ("RXM-ABCD-EFGH-JKLM", True), ("  rxe-abcd-efgh-jklm\n", True), ("RXMABCDEFGHJKLM", True),
    ("roxxe://seat/RXM-ABCD-EFGH-JKLM", True), ("roxxe:seat/RXE-ABCD-EFGH-JKLM/", True),
    ("my code is RXM-ABCD-EFGH-JKLM", False), ("RXM-ABCD-EFGH", False), ("roxxe://other/RXM-ABCD-EFGH-JKLM", False),
    ("https://roxxe.online/RXM-ABCD-EFGH-JKLM", False), ("hunter2 password", False), ("", False), ("R" * 500, False)])
def test_only_a_whole_code_counts(text, ok):
    assert bool(team.seat_in(text)) is ok


def test_a_copied_code_never_replaces_the_link(db):
    assert team.offer_seat("roxxe://seat/RXM-AAAA-BBBB-CCCC", "link")
    assert not team.offer_seat("RXE-DDDD-EEEE-FFFF", "copied")
    assert team.offered() == {"code": "RXM-AAAA-BBBB-CCCC", "how": "link"}
    team._offer["at"] -= 1000
    assert team.offered()["code"] == ""
