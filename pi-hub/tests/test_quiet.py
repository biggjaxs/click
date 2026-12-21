"""During a call (or on a hot Mac) the hub starts nothing nobody asked for, and never hunts for a computer it knows."""
import asyncio
import sys
from types import SimpleNamespace

from app import quiet
from app.pc_link import PcLink


def test_light_follows_the_mac_app(monkeypatch):
    on = {"v": True}
    fake = SimpleNamespace(active=lambda: on["v"])
    monkeypatch.setitem(sys.modules, "companion", SimpleNamespace(callmode=fake))
    assert quiet.light()
    on["v"] = False
    assert not quiet.light()


def test_no_searching_for_a_computer_we_already_know():
    link = SimpleNamespace(cfg=SimpleNamespace(manual_pc_host="127.0.0.1"))
    asyncio.run(PcLink._start_discovery(link))
    assert not hasattr(link, "_zc")
