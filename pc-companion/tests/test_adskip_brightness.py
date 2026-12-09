from companion import adskip as A
from companion import brightness as B


def test_only_the_ad_skip_button_matches():
    for t in ("Skip", "Skip Ad", "Skip Ads", "skip ›", " Skip "):
        assert A._SKIP.match(t)
    for t in ("Skip navigation", "Skip to content", "Skipping", "Visit advertiser", ""):
        assert not A._SKIP.match(t)


def test_brightness_dims_monitors_it_cant_set_and_never_goes_black(monkeypatch):
    got = {}
    monkeypatch.setattr(B, "displays", lambda: [7])
    monkeypatch.setattr(B, "_direct", lambda d: None)  # an HDMI monitor
    monkeypatch.setattr(B, "_set_soft", lambda d, lv: got.__setitem__(d, max(B._MIN_SOFT, lv)) or B._soft.__setitem__(d, max(B._MIN_SOFT, lv)))
    assert B.set_level(0.0) == ["dimmed"] and got[7] == B._MIN_SOFT
    B._soft[7] = 0.5
    assert abs(B.change(-0.2) - 0.3) < 1e-6
