"""Updates inside the app: Roxxe knows when a newer build is out (it never installs without asking)."""
import calendar
import time

from companion import updater


def _rel(n, when="2026-12-22T10:00:00Z", **k):
    return {"tag_name": f"build-{n}", "published_at": when, **k}


def test_a_higher_build_number_is_newer():
    assert updater.newer(_rel(41), {"build": 40})
    assert not updater.newer(_rel(40), {"build": 40}) and not updater.newer(_rel(39), {"build": 40})
    assert not updater.newer(_rel(50, draft=True), {"build": 40}) and not updater.newer({"tag_name": "v2"}, {"build": 1})


def test_a_build_made_on_this_mac_compares_dates():
    built = calendar.timegm(time.strptime("2026-12-22T10:00:00Z", "%Y-%m-%dT%H:%M:%SZ"))
    assert not updater.newer(_rel(41, "2026-12-22T10:30:00Z"), {"build": 0, "built": built})  # the same code, published soon after
    assert updater.newer(_rel(41, "2026-12-23T10:00:00Z"), {"build": 0, "built": built})


def test_every_request_the_mac_app_answers_is_allowed_through():
    """The hub and the Mac app only pass requests for known services: a new one must be on that list too."""
    from click_protocol import SERVICES
    from companion import server

    table = next(v for k, v in vars(server).items() if isinstance(v, dict) and ("app", "about") in v)
    assert {svc for svc, _ in table} <= SERVICES


def test_m_series_macs_only_ever_get_their_own_file():
    from companion import updater as u

    f = lambda *names: [{"name": n} for n in names]  # noqa: E731
    rels = [{"tag_name": "linux-9", "assets": f("Roxxe-Linux.deb")}, {"tag_name": "build-90", "assets": f("Roxxe-Intel.dmg")},
            {"tag_name": "apple-84", "prerelease": True, "assets": f("Roxxe-AppleSilicon.dmg")},
            {"tag_name": "apple-88", "prerelease": True, "assets": f("Roxxe-AppleSilicon.dmg")},
            {"tag_name": "apple-89", "draft": True, "assets": f("Roxxe-AppleSilicon.dmg")}]
    r = u.newest_apple(rels)
    assert r["tag_name"] == "apple-88" and u.newest_apple(rels[:2]) == {}
    assert u.newer(r, {"build": 84}, True) and not u.newer(r, {"build": 88}, True)
    assert not u.newer(r, {"build": 84}), "an Intel Mac must never take it"


def test_a_laptop_without_a_graphics_card_gets_the_quick_ai(monkeypatch):
    from companion import hardware as h

    monkeypatch.setattr(h.sys, "platform", "win32")
    monkeypatch.setattr(h, "_nvidia", lambda: None)
    monkeypatch.setattr(h, "_other_gpu_name", lambda: "Intel UHD")
    info = h.detect()
    assert info["tier"] == "intel_mac" and info["device"] == "cpu"
    assert h.pick_models(info, {"models": {}, "image": {"enabled": None}})["chat"] == h.TIERS["intel_mac"]["chat"]
