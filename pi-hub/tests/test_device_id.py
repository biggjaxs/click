"""One seat code = one computer, also after Roxxe was removed and installed again."""
from app import team


class DB(dict):
    def get_setting(self, k, d=None):
        return self.get(k, d)

    def set_setting(self, k, v):
        self[k] = v


def test_the_same_computer_keeps_its_id(monkeypatch):
    monkeypatch.delenv("ROXXE_RANDOM_DEVICE")
    own = team._own_id()
    a, b = team.device_id(DB()), team.device_id(DB())  # two fresh installs
    assert len(own) >= 16 and a == b and len(a) == 32 and own.replace("-", "").lower()[:12] not in a
    assert team.device_id(DB(device_id="old")) == "old"  # computers that already have one keep it
    monkeypatch.setattr(team, "_own_id", lambda: "")
    assert team.device_id(DB()) != team.device_id(DB())
