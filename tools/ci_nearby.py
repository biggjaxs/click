"""Two pretend Roxxes on this computer, over its real network: a manager's opens the team door and announces itself, a new
person's finds it, asks, gets a yes and joins, then starts over. Run by GitHub on Windows, Linux and Mac (python tools/ci_nearby.py)."""
import asyncio
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "pi-hub"), str(ROOT / "shared")]
os.environ.update(ROXXE_TEAM_PORT="47655", ROXXE_KEYS_IN_MEMORY="1", ROXXE_RANDOM_DEVICE="1")

from app import nearby, startover, team  # noqa: E402
from app.db import Database  # noqa: E402

BOSS, EMP = "RXM-TEST-AAAA-AAAA", "RXE-TEST-BBBB-BBBB"


async def main() -> str:
    d = Path(tempfile.mkdtemp())
    boss, emp = (Database(d / f"{n}.db", "ab" * 32) for n in ("boss", "emp"))
    for db in (boss, emp):
        db.set_setting("business_mode", True)

    async def invites(b):
        return 200, {"ok": True, "code": BOSS if b["action"] == "start" else EMP, "seat": "manager" if b["action"] == "start" else b["seat"],
                     "team_code": "TESTCO-AAAA-BBBB", "link": "https://roxxe.online/join/"}

    async def activate(code, device):
        lead = team.pretty_seat(code) == BOSS
        return {"ok": True, "seat": "manager" if lead else "employee", "member": not lead, "name": "", "company": "Test Co", "team_code": "TESTCO-AAAA-BBBB"}
    team.INVITE_WEBSITE, team.ASK_WEBSITE = invites, activate
    await team.start_early(boss, "pretend", "Test Co", "Maya")
    door = team.TeamServer(boss)
    await door.ensure()
    try:
        found = []
        for _ in range(3):
            found = [x for x in await nearby.look() if x["name"] == "Test Co"]
            if found:
                break
        if not found:
            return "NOT FOUND: the new Roxxe didn't see the manager's on this network"
        st = await nearby.ask(emp, found[0]["id"], "Sam Lee", "Sales")
        [x] = nearby.asking()
        assert x["number"] == st["number"]
        await nearby.answer(boss, x["id"], True)
        for _ in range(100):
            if nearby.state()["state"] not in ("waiting", "joining"):
                break
            await asyncio.sleep(0.2)
        assert nearby.state()["state"] == "joined" and team.info(emp)["joined"], nearby.state()
        assert await startover.begin(emp, d) and [x["name"] for x in startover.left(boss)] == ["Sam Lee"]
        return "OK: found, asked, joined, started over, manager told"
    finally:
        await door.stop()


if __name__ == "__main__":
    out = asyncio.run(main())
    print(("::notice::" if out.startswith("OK") else "::warning::") + f"Two Roxxes on {sys.platform}: {out}")
