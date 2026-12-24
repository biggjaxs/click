import os
os.environ["ROXXE_RANDOM_DEVICE"] = "1"
os.environ.setdefault("ROXXE_KEYS_IN_MEMORY", "1")  # never the real keyring
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from hub_fakes import FakeBackend, fake_embed  # noqa: E402,F401

HUB = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HUB))
sys.path.insert(0, str(HUB.parent / "shared"))


@pytest.fixture(autouse=True)
def mac_lessons(monkeypatch):
    """The lesson tests follow a pretend Mac's screens on every computer (the other words: test_other_computers.py)."""
    from app import guides

    monkeypatch.setattr(guides, "BUILT_IN", guides.MAC_LESSONS)


@pytest.fixture
def db(tmp_path):
    from app.db import Database

    d = Database(tmp_path / "t.db", "ab" * 32)
    yield d
    d.close()


@pytest.fixture
def memory(db):
    from app.audit import AuditLog
    from app.memory import Memory

    return Memory(db, AuditLog(db), fake_embed)


@pytest.fixture
def services(tmp_path, monkeypatch):
    monkeypatch.setenv("CLICK_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("CLICK_DB_KEY", "cd" * 32)
    from app.config import load_config
    from app.main import Services

    s = Services(load_config())
    s.memory.embedder = fake_embed
    s.orchestrator.pre_read = False  # tested on its own (it adds a background AI call after each answer)
    s.db.set_setting("business_mode", False)  # the personal features' own tests; business mode has test_business.py
    yield s
    s.db.close()


@pytest.fixture(autouse=True)
def pretend_seat_website(monkeypatch):
    """Seat codes are checked with the Roxxe website; tests use a pretend one that accepts any well-formed code (and
    refuses codes ending in ZZZZ, like a code that was never sold)."""
    from app import team

    calls = []

    async def site(code, device):
        calls.append((code, device))
        if code.endswith("ZZZZ"):
            raise ValueError("That code isn't right. Check each letter and try again.")
        return {"ok": True, "seat": "manager" if code[2] == "M" else "employee", "company": "",
                "team_code": f"ROXXE-{code[3:7]}-TEAM", "company_id": "c" + code[3:7].lower()}
    monkeypatch.setattr(team, "ASK_WEBSITE", site)
    monkeypatch.setattr(team, "_checked", {})
    return calls


# ---- the tests never touch the real computer: "open" and "osascript" do nothing here -------------------------------------
def _hands_off():
    import asyncio
    import os
    import subprocess
    import sys

    names = {"open", "osascript"}
    stand_in = [sys.executable, "-c", "import sys; sys.stderr.write('blocked: the tests may not touch real apps'); sys.exit(1)"]

    def swap(cmd):
        first = cmd[0] if isinstance(cmd, (list, tuple)) and cmd else str(cmd).split(" ")[0] if isinstance(cmd, str) else ""
        return stand_in if os.path.basename(str(first)) in names else cmd

    real = subprocess.Popen.__init__

    def init(self, args, *a, **kw):
        new = swap(args)
        if new is stand_in:
            kw.pop("shell", None)
            kw.pop("executable", None)
        real(self, new, *a, **kw)

    subprocess.Popen.__init__ = init
    real_exec = asyncio.create_subprocess_exec

    async def create(*cmd, **kw):
        return await real_exec(*swap(list(cmd)), **kw)

    asyncio.create_subprocess_exec = create


if __import__("sys").platform == "darwin":
    _hands_off()
