"""A website open in the browser can call this Mac's own address too: Roxxe must not listen to it."""
import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app import main


@pytest.fixture
def client(monkeypatch, services):
    monkeypatch.setenv("CLICK_STANDALONE", "1")
    monkeypatch.setattr(main, "services", services)
    return TestClient(main.app)  # (no start-up: only the doors are tested)


def test_other_sites_are_refused(client):
    assert client.get("/api/settings").status_code == 200
    assert client.get("/api/settings", headers={"origin": "http://testserver"}).status_code == 200
    for h in ({"origin": "https://evil.example"}, {"origin": "null"}, {"host": "evil.example"}, {"host": "evil.example:47390"}):
        assert client.get("/api/settings", headers=h).status_code == 403, h
        assert client.put("/api/settings", json={}, headers=h).status_code == 403, h


def test_other_sites_cannot_open_the_chat(client):
    with pytest.raises(WebSocketDisconnect) as e:
        with client.websocket_connect("/ws", headers={"origin": "https://evil.example"}) as ws:
            ws.receive_json()
    assert e.value.code == 4403


@pytest.mark.parametrize("said", ["stop", "STOP", "stop stop stop", "please stop", "wait stop", "no no stop", "stop roxxe", "roxxe stop", "stop right now", "stop what youre doing",
                                  "stop talking", "nvm", "never mind", "cancel that", "hold on", "abort", "forget it", "dont do that", "ok stop it please", "stoppp"])
def test_every_way_to_say_stop(said):
    assert main._STOP_RE.match(said)


@pytest.mark.parametrize("said", ["stop the music", "stop by the bank tomorrow", "cancel my 3pm meeting", "wait for the oven", "hold on to this note: call bob", "how do i stop spam"])
def test_not_stop(said):
    assert not main._STOP_RE.match(said)


def test_an_employee_or_no_seat_cannot_get_around_the_seat_code(services, monkeypatch):
    from app import business, team

    monkeypatch.delenv("ROXXE_NO_SEAT", raising=False)
    monkeypatch.setattr(main, "S", lambda: services)
    db, c = services.db, TestClient(main.app)
    db.set_setting("business_mode", True)
    assert team.needs_seat(db)
    assert c.put("/api/business", json={"business_mode": False}).status_code == 403  # no seat yet
    assert c.post("/api/company/setup", json={"role": "owner", "company_name": "X", "your_name": "Y"}).status_code == 403
    team.setup_employee(db, "ABCD-1234", "Sam", "Other")
    e = team.info(db); e["seat_code"] = "RXE-TEST"; team._save(db, e)
    assert c.put("/api/business", json={"business_mode": False}).status_code == 403
    assert business.gate(db, "turn off business mode") == (business.MANAGER_SWITCH, False) and business.is_on(db)
    assert c.post("/api/company/setup", json={"role": "owner", "company_name": "X", "your_name": "Y"}).status_code == 403
    for path, body in (("/api/brain", {"action": "reset"}), ("/api/brain", {"action": "remove", "id": 1}), ("/api/rulebook", {"action": "add_rules", "text": "x"}),
                       ("/api/team/savings", {}), ("/api/hub/phone", {}), ("/api/team/remote", {"on": True})):
        assert c.post(path, json=body).status_code in (400, 403), path
    assert c.get("/api/team").status_code == 403
    assert team.info(db)["role"] == "employee"
    db.set_setting("business_mode", False)
    team.leave(db)
    assert business.is_on(db) and team.needs_seat(db)


def test_a_manager_can_still_switch_business_mode(services, monkeypatch):
    from app import team

    monkeypatch.setattr(main, "S", lambda: services)
    db, c = services.db, TestClient(main.app)
    db.set_setting("business_mode", True)
    team.setup_owner(db, "Sweet Crumbs", "Maya")
    o = team.info(db); o["seat_code"] = "RXM-TEST"; team._save(db, o)
    assert c.get("/api/business").json()["can_switch"] is True
    assert c.put("/api/business", json={"business_mode": False}).status_code == 200
