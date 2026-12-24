"""Start over: an employee (or a manager with nobody on their team yet) makes Roxxe forget everything on their computer and begins again from the first screen.

Their manager is told first. Nothing is deleted while Roxxe is running: a mark is left in Roxxe's folder, Roxxe closes and
opens again, and the companion (companion/startover.py) deletes it all before anything is loaded. If the manager's Roxxe
couldn't be reached, only what's needed to tell it later is kept (goodbye.json), and that goes once it's delivered.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import time
from pathlib import Path

from . import team

log = logging.getLogger("click.startover")
MARK, GOODBYE, WORDS, KEEP_S = "start-over", "goodbye.json", "START OVER", 30 * 86400
ON_LEFT = None  # main sets this: tells the manager
_next_try = 0.0


def _write(path: Path, text: str) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)


def allowed(db) -> bool:
    """A manager can't leave a team behind. One who's alone (set up a company by mistake, say) can start over and join another."""
    c = team.info(db)
    return bool(c.get("role")) and not (c["role"] == "owner" and c.get("members"))


def check(db, password: str = "", words: str = "") -> None:
    """Not a manager whose team needs this Roxxe, and only after proving it's really them who wants this."""
    from . import login

    if not allowed(db):
        raise ValueError("You run this company, so starting over would leave your team without a manager's Roxxe.")
    if str(words or "").strip().upper() != WORDS:
        raise ValueError(f"Type {WORDS} to confirm.")
    if login.exists(db):
        login.unlock(db, password)


async def begin(db, folder: Path) -> bool:
    """Tell the manager, forget the connected apps' keys, leave the mark. True when the manager's Roxxe knows already."""
    from . import connectors

    c, told = team.info(db), True
    if c.get("role") == "employee" and c.get("joined"):
        try:
            status, _ = await team.owner_post(db, "/team/left", {"device_id": c["device_id"]}, timeout=8)
        except Exception:  # noqa: BLE001
            status = 0
        told = status in (200, 403, 410)  # 403, 410: they're not on that team anymore
        if not told:
            _write(folder / GOODBYE, json.dumps({"addr": c.get("owner_address") or "", "code": c.get("join_code") or "",
                                                 "device_id": c["device_id"], "token": c["token"], "at": time.time()}))
    _write(folder / MARK, "1")

    def keys() -> None:
        for name in forget_names():
            try:
                if connectors.secret_get(name):
                    connectors.secret_del(name)
            except Exception:  # noqa: BLE001
                log.warning("a connected app's key wasn't deleted (%s)", name)
    await asyncio.to_thread(keys)
    return told


def forget_names() -> list[str]:
    from . import connectors

    own = [f"{p}_{k}" for p in ("google", "microsoft", "quickbooks", *connectors.CONNECTORS) for k in ("refresh", "client_id", "client_secret")]
    return list(dict.fromkeys([*connectors.CONNECTORS, *own]))


async def say_goodbye(folder: Path) -> None:
    """After starting over: the manager's Roxxe was off at the time, so tell it now. Tried every 5 minutes, for 30 days."""
    global _next_try
    p = folder / GOODBYE
    if time.time() < _next_try or not p.exists():
        return
    _next_try = time.time() + 300
    try:
        g = json.loads(p.read_text(encoding="utf-8"))
        if time.time() - float(g["at"]) > KEEP_S:
            raise ValueError("too old")
    except Exception:  # noqa: BLE001
        p.unlink(missing_ok=True)
        return
    if await SEND(g) in (200, 403, 410):
        p.unlink(missing_ok=True)


async def _send(g: dict) -> int:
    import httpx

    from . import teamrelay

    body, headers = {"device_id": g["device_id"]}, {"Authorization": f"Bearer {g['token']}"}
    try:
        async with httpx.AsyncClient(timeout=6, trust_env=False) as c:
            r = await c.post(f"http://{g['addr']}/team/left", json=body, headers=headers)
        if r.status_code != 404:
            return r.status_code
    except Exception:  # noqa: BLE001
        pass
    try:
        return (await teamrelay.ask(g["code"], "/team/left", body, headers, timeout=45))[0]
    except Exception:  # noqa: BLE001
        return 0


SEND = _send  # tests swap this


# --------------------------------------------------------------------------------------- the manager's side
def door(db, auth: str, body: dict) -> tuple[int, dict]:
    """Someone on the team started over: they're off the team, their seat waits for the manager to decide."""
    import hmac

    c, did = team.info(db), str(body.get("device_id") or "")
    m, token = (c.get("members") or {}).get(did), (auth or "").removeprefix("Bearer ").strip()
    if c.get("role") != "owner" or not m or not hmac.compare_digest(m["token"].encode(), token.encode()):
        return 403, {"detail": "Not on this team."}
    c["members"].pop(did)
    c["left"] = [*(c.get("left") or []), {"id": did, "name": m.get("name") or "Someone", "seat_code": m.get("seat_code") or "",
                                          "job_role": m.get("job_role") or "", "at": time.time()}][-30:]
    team._save(db, c)
    log.info("team: %s started over", m.get("name"))
    if ON_LEFT:
        try:
            ON_LEFT(m.get("name") or "Someone")
        except Exception:  # noqa: BLE001
            log.info("telling the manager", exc_info=True)
    return 200, {"ok": True}


def left(db) -> list[dict]:
    """The people the manager hasn't answered about yet."""
    return [{k: x[k] for k in ("id", "name", "job_role", "at")} for x in team.info(db).get("left") or [] if not x.get("seen")]


def _drop(db, left_id: str) -> None:
    c = team.info(db)
    c["left"] = [x for x in c.get("left") or [] if x["id"] != left_id]
    team._save(db, c)


async def answer(db, left_id: str, close: bool) -> dict:
    """Close their seat for good, or keep it: then it's theirs again when they ask to join."""
    c = team.info(db)
    x = next((x for x in c.get("left") or [] if x["id"] == left_id), None)
    if not x:
        raise ValueError("That's been taken care of already.")
    if not close:
        x["seen"] = True
        team._save(db, c)
        return {"message": f"{x['name']}'s seat is waiting for them."}
    _drop(db, left_id)
    if not x["seat_code"]:
        return {"message": f"{x['name']} is off the team."}
    _shut(db, x["seat_code"])
    return await team._finish_close(db, x["name"], x["seat_code"], False)


def _shut(db, code: str) -> None:
    c = team.info(db)
    c["closed_seats"] = sorted({*(c.get("closed_seats") or []), code})
    team._save(db, c)


async def seat_again(db, name: str, seat: str) -> str:
    """They started over and are asking to join again: the same seat with a new code, so nobody pays for two. "" if there's none."""
    x = next((x for x in reversed(team.info(db).get("left") or []) if x["name"].lower() == name.lower() and x["seat_code"]
              and team.seat_kind(x["seat_code"]) == seat), None)
    if not x:
        return ""
    out = await team._finish_close(db, x["name"], x["seat_code"], True)
    if not out.get("new_code"):
        return ""
    _shut(db, x["seat_code"])
    _drop(db, x["id"])
    return out["new_code"]
