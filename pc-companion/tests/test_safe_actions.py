"""Shortcuts that send, delete or quit always ask; private apps get no key presses; programs are never started by "open"."""
import asyncio
from types import SimpleNamespace

import pytest

from companion import safety, skills


@pytest.mark.parametrize("keys", ["return", "cmd+return", "cmd+delete", "cmd+q", "cmd+shift+d", "<cmd>+<backspace>", "shift+cmd+q", "enter", "ctrl+cmd+q"])
def test_risky_shortcuts(keys):
    assert safety.risky_shortcut(keys)


@pytest.mark.parametrize("keys", ["cmd+t", "cmd+c", "cmd+v", "cmd+s", "cmd+w", "cmd+z", "cmd+d", "f5", "cmd+shift+4", ""])
def test_everyday_shortcuts_stay_quick(keys):
    assert not safety.risky_shortcut(keys)


def test_no_keys_in_private_apps():
    app = SimpleNamespace(platform=SimpleNamespace(active_window=lambda: SimpleNamespace(title="Vault", app="1Password")),
                          settings={"blocklist": ["1password"]})
    sk = skills.Skills.__new__(skills.Skills)
    sk.app = app
    with pytest.raises(skills.SkillError):
        asyncio.run(sk.keys({"keys": "cmd+c"}))


def test_programs_are_shown_not_started():
    for name in ("setup.command", "x.sh", "Installer.pkg", "Thing.app", "a.py", "b.scpt"):
        assert name.lower().endswith(skills.RUNS_CODE)
    for name in ("budget.xlsx", "photo.png", "notes.txt", "menu.pdf", "song.mp3", "installer.dmg"):
        assert not name.lower().endswith(skills.RUNS_CODE)
