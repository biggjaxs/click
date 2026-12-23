"""Updates inside the app: Roxxe knows when a newer build is out (it never installs without asking)."""
import calendar
import ssl
import sys
import time

import pytest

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
    r = u.newest_early(rels, "apple")
    assert r["tag_name"] == "apple-88" and u.newest_early(rels[:2], "apple") == {}
    assert u.newer(r, {"build": 84}, "apple") and not u.newer(r, {"build": 88}, "apple")
    assert not u.newer(r, {"build": 84}), "an Intel Mac must never take it"


def test_a_laptop_without_a_graphics_card_gets_the_quick_ai(monkeypatch):
    from companion import hardware as h

    monkeypatch.setattr(h.sys, "platform", "win32")
    monkeypatch.setattr(h, "_nvidia", lambda: None)
    monkeypatch.setattr(h, "_other_gpu_name", lambda: "Intel UHD")
    info = h.detect()
    assert info["tier"] == "intel_mac" and info["device"] == "cpu"
    assert h.pick_models(info, {"models": {}, "image": {"enabled": None}})["chat"] == h.TIERS["intel_mac"]["chat"]


def _updater(monkeypatch, tmp_path, platform, name, data=b"new roxxe", digest=None, build=4):
    """A pretend installed Roxxe on Windows or Linux, and a pretend releases page (two small files)."""
    import hashlib
    import json
    import threading

    page, file = tmp_path / "page.json", tmp_path / name
    file.write_bytes(data)
    kind = platform.replace("win32", "windows")
    sha = digest or "sha256:" + hashlib.sha256(data).hexdigest()
    asset = {"name": name, "size": len(data), "digest": sha, "browser_download_url": file.as_uri()}
    page.write_text(json.dumps([{"tag_name": "build-900", "assets": [{"name": "Roxxe-Intel.dmg"}]},
                                {"tag_name": f"{kind}-9", "prerelease": True, "name": "nine", "assets": [asset]},
                                {"tag_name": f"{kind}-10", "prerelease": True, "name": "ten", "assets": [asset]},
                                {"tag_name": f"{kind}-11", "prerelease": True, "assets": []}]))
    monkeypatch.setattr(updater, "ALL", page.as_uri())
    monkeypatch.setattr(updater, "LATEST", "file:///nowhere")
    monkeypatch.setattr(ssl, "enum_certificates", lambda store: [], raising=False)  # (Python only has it on Windows)
    monkeypatch.setattr(updater.sys, "platform", platform)
    monkeypatch.setattr(updater, "installed", lambda: True)
    monkeypatch.setattr(updater, "this_build", lambda: {"version": "1", "build": build, "built": 0.0})
    monkeypatch.setattr(threading.Thread, "start", lambda self: self.run())
    st = {}
    settings = type("S", (), {"get": lambda self, k, d=None: st.get(k, d), "set": lambda self, k, v: st.__setitem__(k, v)})()
    told, quits = [], []
    return updater.Updater(settings, told.append), told, quits


def test_windows_finds_checks_and_installs_its_update(monkeypatch, tmp_path):
    u, told, quits = _updater(monkeypatch, tmp_path, "win32", "Roxxe-Windows-Setup.exe")
    ran = []
    monkeypatch.setattr(updater.subprocess, "Popen", lambda a, **k: ran.append((a, k["env"])))
    v = u.check()
    assert v["state"] == "available" and v["tag"] == "windows-10" and v["can_install"] and v["os"] == "windows" and len(told) == 1
    u.check()
    assert len(told) == 1  # said once, not every day
    v = u.install(lambda: quits.append(1))
    assert v["state"] == "restarting" and quits == [1] and ran[0][0][1:] == ["/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/RELAUNCH=1"]
    assert ran[0][1]["PYINSTALLER_RESET_ENVIRONMENT"] == "1"


def test_a_damaged_or_unchecked_download_never_runs(monkeypatch, tmp_path):
    ran = []
    for digest in ("sha256:" + "0" * 64, "none"):
        u, _, quits = _updater(monkeypatch, tmp_path, "win32", "Roxxe-Windows-Setup.exe", digest=digest)
        monkeypatch.setattr(updater.subprocess, "Popen", lambda a, **k: ran.append(a))
        u.check()
        v = u.install(lambda: quits.append(1))
        assert v["state"] == "available" and "damaged" in v["error"] and ran == [] and quits == []


def test_the_newest_windows_and_linux_stay_quiet(monkeypatch, tmp_path):
    for p, n in (("win32", "Roxxe-Windows-Setup.exe"), ("linux", "Roxxe-Linux.deb")):
        u, told, _ = _updater(monkeypatch, tmp_path, p, n, build=10)
        assert u.check()["state"] == "current" and told == []


def test_linux_asks_for_the_password_and_carries_on_if_its_refused(monkeypatch, tmp_path):
    u, _, quits = _updater(monkeypatch, tmp_path, "linux", "Roxxe-Linux.deb")
    ran, opened, code = [], [], [126]
    monkeypatch.setattr(updater.subprocess, "run", lambda a, **k: ran.append(a) or type("R", (), {"returncode": code[0], "stderr": "", "stdout": ""}))
    monkeypatch.setattr(updater.subprocess, "Popen", lambda a, **k: opened.append(a))
    u.check()
    v = u.install(lambda: quits.append(1))
    assert "password" in v["error"] and v["state"] == "available" and not opened and not quits  # still running, can try again
    code[0] = 0
    v = u.install(lambda: quits.append(1))
    assert v["state"] == "restarting" and quits == [1] and len(opened) == 1
    assert ran[-1][:5] == ["pkexec", "apt-get", "install", "-y", "--reinstall"] and ran[-1][5].endswith("Roxxe-Linux.deb")


def test_the_check_brings_its_own_certificates(monkeypatch):
    monkeypatch.setenv("SSL_CERT_FILE", "/nonexistent/cert.pem")  # like on a customer's computer
    monkeypatch.setenv("SSL_CERT_DIR", "/nonexistent")
    assert len(updater._certs().get_ca_certs()) > 50


@pytest.mark.skipif(sys.platform == "win32", reason="how Linux does it")
def test_reopening_waits_for_the_old_one(tmp_path):
    import subprocess

    work, mark, new = tmp_path / "wo rk", tmp_path / "opened", tmp_path / "new 'roxxe"
    work.mkdir()
    new.write_text(f"#!/bin/sh\ntouch '{mark}'\n")
    new.chmod(0o755)
    old = subprocess.Popen(["sleep", "1"])
    r = subprocess.Popen(updater.reopen_command(old.pid, new, work))
    time.sleep(0.4)
    assert not mark.exists()
    old.wait()
    r.wait(timeout=10)
    assert mark.exists() and not work.exists()
