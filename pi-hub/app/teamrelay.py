"""Remote employees: team traffic for people who aren't on the office Wi-Fi.

When the manager turns on "Remote employees", an employee's Roxxe that can't reach the manager's Roxxe on the Wi-Fi
leaves its request in a private mailbox on roxxe.online; the manager's Roxxe picks it up, answers it exactly as it
answers on the Wi-Fi (the same team door, the same checks), and leaves the answer there.

Everything is locked (AES-256-GCM) on the Mac with a key made from the team code, which never leaves the team's Macs.
The website only sees scrambled data under a mailbox number, and deletes each piece once it's picked up (or after
10 minutes). It never sees names, messages, facts or training results.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import logging
import os
import secrets
import time

log = logging.getLogger("click.teamrelay")

SITE = os.environ.get("ROXXE_SITE", "https://roxxe.online").rstrip("/")
SETTING = "team_remote"          # the manager's switch
MAX_BYTES = 3_000_000
IDLE_S = 20                      # between checks when nobody's using it: every check counts towards the website's
                                 # monthly limit (5 s was ~500,000 a month per company). Must stay below ask()'s wait


def keys(join_code: str) -> dict:
    from . import team

    base = team.normalize(join_code or "")
    if len(base) < 8:
        raise ValueError("no team code")
    h = lambda what: hashlib.sha256(f"roxxe-relay|{what}|{base}".encode()).digest()  # noqa: E731
    return {"box": h("box").hex(), "auth": h("auth").hex(), "enc": h("enc")}


def seal(key: bytes, obj) -> str:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    nonce = secrets.token_bytes(12)
    raw = json.dumps(obj, separators=(",", ":")).encode()
    return base64.b64encode(nonce + AESGCM(key).encrypt(nonce, raw, b"roxxe")).decode()


def unseal(key: bytes, data: str):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    raw = base64.b64decode(data or "")
    return json.loads(AESGCM(key).decrypt(raw[:12], raw[12:], b"roxxe"))


async def _call(k: dict, op: str, **extra) -> dict:
    import httpx

    async with httpx.AsyncClient(timeout=20) as c:
        r = await c.post(f"{SITE}/api/relay", json={"box": k["box"], "auth": k["auth"], "op": op, **extra})
    data = r.json() if r.content else {}
    if r.status_code != 200 or not data.get("ok"):
        raise ConnectionError(data.get("error") or f"relay said {r.status_code}")
    return data


CALL = _call  # tests swap this for a pretend website


# ------------------------------------------------------------------------------------------- the employee's side
async def ask(join_code: str, path: str, body: dict, headers: dict | None = None, timeout: float = 45) -> tuple[int, dict]:
    """Send one team request through the mailbox and wait for the manager's Roxxe to answer it."""
    k = keys(join_code)
    rid = secrets.token_hex(12)
    sealed = seal(k["enc"], {"path": path, "body": body, "headers": headers or {}, "at": time.time()})
    if len(sealed) > MAX_BYTES:
        return 413, {"detail": "That's too big to send to your manager's Roxxe."}
    await CALL(k, "put", kind="req", id=rid, data=sealed)
    end = time.time() + timeout
    wait = 0.8
    while time.time() < end:
        await asyncio.sleep(wait)
        wait = min(2.5, wait * 1.3)
        got = await CALL(k, "take_resp", id=rid)
        if got.get("data"):
            out = unseal(k["enc"], got["data"])
            return int(out.get("status") or 500), out.get("body") or {}
    return 504, {"detail": "Your manager's Roxxe didn't answer. Is it open, with Remote employees turned on?"}


# ------------------------------------------------------------------------------------------- the manager's side
async def serve_once(db, port: int) -> int:
    """Pick up waiting requests, answer each with this Mac's own team door, and leave the answers. Returns how many."""
    import httpx

    from . import team

    c = team.info(db)
    if c.get("role") != "owner" or not db.get_setting(SETTING, False) or not c.get("join_code"):
        return 0
    k = keys(c["join_code"])
    got = await CALL(k, "take_reqs")
    n = 0
    for item in got.get("items") or []:
        try:
            req = unseal(k["enc"], item["data"])
        except Exception:  # noqa: BLE001
            continue  # not made with our team code: ignore it
        path = str(req.get("path") or "")
        if not path.startswith("/team/") or time.time() - float(req.get("at") or 0) > 600:
            continue
        hdrs = {k2: v for k2, v in (req.get("headers") or {}).items() if k2.lower() == "authorization"}
        try:
            async with httpx.AsyncClient(timeout=15) as cl:
                r = await cl.post(f"http://127.0.0.1:{port}{path}", json=req.get("body") or {}, headers=hdrs)
            status, body = r.status_code, (r.json() if r.content else {})
        except Exception as exc:  # noqa: BLE001
            status, body = 503, {"detail": f"The manager's Roxxe couldn't answer ({type(exc).__name__})."}
        try:
            await CALL(k, "put", kind="resp", id=item["id"], data=seal(k["enc"], {"status": status, "body": body}))
            n += 1
        except Exception:  # noqa: BLE001
            log.info("relay: couldn't leave an answer", exc_info=True)
    return n


async def loop(services) -> None:
    """The manager's Roxxe checks the mailbox every few seconds while Remote employees is on."""
    from . import team

    db = services.db
    idle = 0
    while True:
        try:
            if team.info(db).get("role") == "owner" and db.get_setting(SETTING, False):
                n = await serve_once(db, team.TEAM_PORT)
                idle = 0 if n else idle + 1
                await asyncio.sleep(2 if idle < 15 else IDLE_S)  # quicker while someone is talking to it
                continue
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001
            log.info("relay: %s", exc)
            await asyncio.sleep(15)
            continue
        await asyncio.sleep(10)
