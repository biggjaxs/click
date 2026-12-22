"""v1.37: the contact page, settings checks, the chats list in pages, and the getting-started API."""
import asyncio
from pathlib import Path

import pytest
from fastapi import HTTPException

from app import main


@pytest.fixture
def hub(services, monkeypatch, tmp_path):
    monkeypatch.setattr(main, "services", services)
    monkeypatch.setattr(Path, "home", lambda: tmp_path)  # messages land in a throwaway "home", not the real Desktop
    (tmp_path / "Desktop").mkdir()
    return services


def test_a_contact_message_is_saved_as_a_file_never_sent(hub, tmp_path):
    with pytest.raises(HTTPException):
        asyncio.run(main.contact({"text": "   "}))
    r = asyncio.run(main.contact({"text": "The Help page is great.", "about": "An idea"}))
    files = list((tmp_path / "Desktop").glob("Roxxe message *.txt"))
    assert len(files) == 1 and r.get("ok") is not False
    body = files[0].read_text()
    assert "About: An idea" in body and "The Help page is great." in body


def test_settings_only_take_known_values(hub):
    for bad in ({"corners": "nonsense"}, {"accent_color": "red; drop"}, {"density": "huge"}):
        with pytest.raises(HTTPException):
            asyncio.run(main.put_settings(bad))
    s = asyncio.run(main.put_settings({"density": "compact", "menu_hidden": ["gallery", 5], "reduce_motion": "yes"}))
    assert s["density"] == "compact" and s["menu_hidden"] == ["gallery"] and s["reduce_motion"] is True


def test_the_chats_list_comes_in_pages(hub):
    for i in range(7):
        hub.db.execute("INSERT INTO conversations(title, created_at, updated_at) VALUES (?, ?, ?)", (f"Chat {i}", i, i))
    first = asyncio.run(main.list_conversations(limit=3))
    rest = asyncio.run(main.list_conversations(limit=3, offset=3))
    items = lambda r: r if isinstance(r, list) else r.get("conversations", r.get("items", []))
    a, b = items(first), items(rest)
    assert len(a) <= 3 and len(b) <= 3
    assert not ({c["id"] for c in a} & {c["id"] for c in b})


def test_the_getting_started_api(hub):
    assert asyncio.run(main.get_first_steps()) == {"steps": [], "hidden": True}  # no company yet
    assert asyncio.run(main.post_first_steps({"key": "hidden"}))["hidden"]
