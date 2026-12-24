"""First-run setup: downloads carry on, failures are in plain words, and there's always a way out."""
import http.server
import os
import subprocess
import sys
import threading
import time

import httpx
import pytest
from PySide6.QtWidgets import QApplication, QWidget

from companion import removal, setup

app = QApplication.instance() or QApplication([])


@pytest.fixture
def site():
    body = os.urandom(3 << 20)
    seen = []

    class H(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def do_GET(self):  # noqa: N802
            r = self.headers.get("Range")
            seen.append(r)
            at = int(r[6:-1]) if r else 0
            if at >= len(body):
                self.send_response(416)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            self.send_response(206 if r else 200)
            self.send_header("Content-Length", str(len(body) - at))
            self.end_headers()
            if len(seen) == 1:  # the connection drops halfway
                self.wfile.write(body[: 2 << 20])
                self.close_connection = True
                return
            self.wfile.write(body[at:])

        def log_message(self, *a):
            pass
    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{s.server_port}/f", body, seen
    s.shutdown()


def test_a_dropped_download_carries_on(site, tmp_path, monkeypatch):
    monkeypatch.setattr(setup.time, "sleep", lambda s: None)
    url, body, seen = site
    w, f = setup.SetupWorker("http://x", []), tmp_path / "big"
    w._download(url, f, "x")
    assert f.read_bytes() == body and len(seen) == 2 and seen[1].startswith("bytes=") and seen[1] != "bytes=0-"
    w._download(url, f, "x")  # "Try again" with the whole file here: nothing is downloaded twice
    assert f.read_bytes() == body and len(seen) == 3


def _windows_install(monkeypatch, tmp_path, good: bool, code: int = 0):
    import hashlib

    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    ran = []
    monkeypatch.setattr(setup.SetupWorker, "_download", lambda self, url, dest, label: dest.write_bytes(b"real"))
    monkeypatch.setattr(setup.SetupWorker, "_wait_up", lambda self, s=0: "1")
    monkeypatch.setattr(setup.shutil, "disk_usage", lambda p: type("D", (), {"free": 1e12}))
    monkeypatch.setattr(setup.subprocess, "run", lambda a, **k: ran.append(a) or type("R", (), {"returncode": code}))
    sums = f"{hashlib.sha256(b'real' if good else b'other').hexdigest()}  ./OllamaSetup.exe"
    monkeypatch.setattr(setup.httpx, "get", lambda *a, **k: httpx.Response(200, text=sums, request=httpx.Request("GET", "http://x")))
    return ran, tmp_path / "Roxxe-setup" / "OllamaSetup.exe"


def test_the_ai_engine_only_runs_when_it_is_the_real_one(monkeypatch, tmp_path):
    ran, exe = _windows_install(monkeypatch, tmp_path, good=False)
    with pytest.raises(RuntimeError, match="damaged"):
        setup.SetupWorker("http://x", [])._install_ollama_windows()
    assert ran == [] and not exe.exists()
    ran, exe = _windows_install(monkeypatch, tmp_path, good=True, code=5)
    with pytest.raises(RuntimeError, match="Try again"):
        setup.SetupWorker("http://x", [])._install_ollama_windows()
    assert len(ran) == 1 and exe.exists()  # kept for "Try again"
    ran, exe = _windows_install(monkeypatch, tmp_path, good=True)
    setup.SetupWorker("http://x", [])._install_ollama_windows()
    assert len(ran) == 1 and not exe.exists()


def test_reasons_are_plain_words():
    raw = subprocess.TimeoutExpired(["powershell", "-NoProfile"], 120)
    for e in (raw, PermissionError(5, "denied"), httpx.ConnectError("[Errno 11001] getaddrinfo failed")):
        t = setup.plain_reason(e)
        assert "Try again" in t and "powershell" not in t and "Errno" not in t
    assert setup.plain_reason(RuntimeError("Ollama 0.1 is too old.")) == "Ollama 0.1 is too old."


def _window(**k):
    from companion.onboarding import Onboarding

    w = Onboarding("#5e5ce6", QWidget(), lambda: [], **k)
    w.show()
    return w


def test_setup_always_has_a_way_out():
    did = []
    w = _window(quit_fn=lambda: did.append("quit"), remove_fn=lambda: did.append("remove"))
    w._go(3, animate=False)
    assert w.leave.isVisible()
    w.leave.click()
    assert w.stack.currentWidget() is w.p_leave and not w.next.isVisible()
    stay, bye, gone = w.leave_buttons
    stay.click()
    assert w.stack.currentIndex() == 3 and w.next.isVisible() and w.leave.isVisible()
    w.leave.click()
    bye.click()
    assert did == ["quit"]
    w2 = _window(quit_fn=lambda: None, remove_fn=lambda: did.append("remove"))
    w2._ask_leave()
    w2.leave_buttons[2].click()
    assert did[-1] == "remove"
    w3 = _window(quit_fn=lambda: None)  # nothing to uninstall (running from the source)
    w3._ask_leave()
    assert not w3.leave_buttons[2].isVisible()
    for x in (w, w2, w3):
        x.close()


def test_a_removal_that_fails_says_so():
    def no():
        raise RuntimeError("Roxxe wasn't removed.")
    w = _window(quit_fn=lambda: None, remove_fn=no)
    w._ask_leave()
    w.leave_buttons[2].click()
    assert "wasn't removed" in w.leave_note.text() and w.leave_buttons[0].isEnabled()
    w.close()


@pytest.mark.skipif(sys.platform != "darwin", reason="how a Mac does it")
def test_the_mac_removal_waits_then_uses_the_trash(tmp_path):
    a, d, t = tmp_path / "Ro $(x) 'xxe.app", tmp_path / "da ta", tmp_path / "Trash"
    for p in (a, d, t):
        p.mkdir()
    p = subprocess.Popen(["sleep", "1"])
    r = subprocess.Popen(removal.mac_script(p.pid, a, d, t))
    time.sleep(0.4)
    assert a.exists()  # still open: nothing moves yet
    p.wait()
    r.wait(timeout=10)
    assert not a.exists() and not d.exists() and len(list(t.iterdir())) == 2
    a.mkdir()
    d.mkdir()
    subprocess.run(removal.mac_script(p.pid, a, None, t), timeout=10)
    assert not a.exists() and d.exists()  # finished setup before: chats and memory stay


def _until(ok):
    for _ in range(100):
        QApplication.processEvents()
        if ok():
            return
        time.sleep(0.02)
    raise AssertionError("still waiting")


def _answers(monkeypatch, replies):
    from companion.onboarding import Onboarding

    sent = []
    monkeypatch.setattr(Onboarding, "_already_seated", lambda self: None)
    monkeypatch.setattr(Onboarding, "_post", lambda self, path, body: (sent.append((path, body)), replies[path])[1])
    return sent


def test_a_manager_starts_with_the_early_access_code(monkeypatch):
    sent = _answers(monkeypatch, {"/api/company/early": (400, {"detail": "That early access code isn't right."})})
    w = _window(hub_url_fn=lambda: "http://x")
    w._go(w.CODE, animate=False)
    assert w.early.isVisible() and not w.code.isVisible() and not w.next.isEnabled()
    w.early.setText("pretend-code")
    w._update_buttons()
    w.next.click()
    assert "company's name" in w.code_msg.text() and not sent
    w.company.setText("Sweet Crumbs")
    w.name.setText("Maya")
    w.next.click()
    _until(lambda: "isn't right" in w.code_msg.text())
    assert w.next.isEnabled() and not w.seat_done
    monkeypatch.setattr(type(w), "_post", lambda self, p, b: (200, {"role": "owner", "your_name": "Maya", "seat": "manager"}))
    w.next.click()
    _until(lambda: w.seat_done)
    assert sent[0][1] == {"early_code": "pretend-code", "company_name": "Sweet Crumbs", "your_name": "Maya"} and w.stack.currentIndex() != w.CODE
    w.close()


@pytest.mark.parametrize("seat", ["employee", "manager"])
def test_an_opened_invite_fills_itself_in(monkeypatch, seat):
    code = f"RX{'M' if seat == 'manager' else 'E'}-AAAA-BBBB-CCCC"
    sent = _answers(monkeypatch, {"/api/company/check": (200, {"seat": seat, "member": True, "name": "Sam Lee", "company": "Sweet Crumbs", "known_name": "", "code": code, "roles": ["Sales", "Owner or manager"]}),
                                  "/api/company/activate": (200, {"role": "employee", "your_name": "Sam Lee"})})
    w = _window(hub_url_fn=lambda: "http://x", invite_fn=lambda: code)
    w._look_for_invite()
    _until(lambda: w.seat)
    assert w.stack.currentIndex() == w.CODE and w.name.text() == "Sam Lee" and "Sweet Crumbs" in w.p2.title.text()
    assert not w.company.isVisible() and w.role.isVisible() == (seat == "employee") and w.next.text() == "Join my team"
    assert [p for p, _ in sent] == ["/api/company/check"]  # joining waits for the person
    w.next.click()
    _until(lambda: w.seat_done)
    assert sent[-1][1]["your_name"] == "Sam Lee"
    w.close()


def test_a_whole_invite_link_can_be_pasted():
    w = _window(hub_url_fn=lambda: "")
    w._start_as(True)
    w._code_typed("https://roxxe.online/join/#RXE-AAAA-BBBB-CCCC")
    assert w.code.text() == "RXE-AAAA-BBBB-CCCC"
    w.close()


def _until(cond, secs=5):
    end = time.time() + secs
    while time.time() < end and not cond():
        app.processEvents()
        time.sleep(0.01)
    return cond()


def test_ask_to_join_fills_everything_in(monkeypatch):
    from companion.onboarding import Onboarding

    st = {"state": "waiting", "company": "Sweet Crumbs", "number": "0412", "message": ""}
    sent = []

    def post(self, path, body):
        sent.append(body)
        if body["action"] == "look":
            return 200, {"companies": [{"id": "a", "name": "Sweet Crumbs", "by": "Maya"}], "roles": ["Owner or manager", "Sales"]}
        return 200, dict(st)

    class R:
        def __init__(self, d):
            self.d = d

        def json(self):
            return self.d
    company = {"role": "employee", "seat": "employee", "joined": True, "company_name": "Sweet Crumbs", "your_name": "Sam"}
    monkeypatch.setattr(httpx, "get", lambda url, **k: R(company if url.endswith("/api/company") else dict(st)))
    monkeypatch.setattr(Onboarding, "_post", post)
    monkeypatch.setattr(Onboarding, "_already_seated", lambda self: None)
    w = _window(hub_url_fn=lambda: "http://x")
    w._go(w.CODE, animate=False)
    w.other.click()
    assert _until(lambda: w.teams.count() == 1) and "Maya" in w.teams.itemText(0) and w.next.text() == "Ask to join"
    w.next.click()
    assert "name" in w.code_msg.text() and not w.waiting  # a name first
    w.name.setText("Sam")
    w.next.click()
    assert _until(lambda: "0412" in w.pill.text()) and not w.next.isEnabled()
    st.update(state="declined", message="Your manager didn't add you.")
    assert _until(lambda: "didn't add" in w.code_msg.text()) and w.next.isEnabled()  # can ask again
    st["state"] = "waiting"
    w.next.click()
    assert _until(lambda: "0412" in w.pill.text() and w.waiting)
    st["state"] = "joined"
    assert _until(lambda: w.seat_done) and w.stack.currentIndex() == w.CODE + 1
    assert sent[-1]["where"] == "a" and w.seat == {"seat": "employee", "member": True}
    w.close()
