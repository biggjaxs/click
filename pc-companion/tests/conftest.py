import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parent / "shared"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(autouse=True)
def _somebody_at_a_cool_mac(monkeypatch):
    """Tests don't depend on whether somebody is at this Mac, or how hot it is, while they run."""
    from companion import brain, callmode

    monkeypatch.setattr(brain, "idle_seconds", lambda: 0.0)
    callmode.set_away(False)
    callmode.set_hot(False)
    callmode.set_speed(100)
    yield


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
