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
