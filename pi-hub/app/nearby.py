"""Ask to join: a new Roxxe on the office Wi-Fi asks the manager's Roxxe for an invite, with no link or code to pass on.

The new person picks the company and presses Ask to join. They show up on the manager's Control Center. The manager
presses Invite and confirms; a seat is made the usual way and its code comes back over the Wi-Fi, locked so that only
the Roxxe that asked can open it. Both screens show the same 4-digit number, so the manager knows it's really them.
Nothing is saved until the person is on the team: requests live in memory and are gone after a while.
"""
from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import logging
import os
import secrets
import time

from . import team

log = logging.getLogger("click.nearby")
KEEP_S, HERE_S, MOST, PER_COMPUTER = 1800, 25, 25, 3
ON_ASK = None  # main sets this: tells the manager that someone is asking


# ------------------------------------------------------------------------------------------------ the lock
def _key(mine, theirs: str) -> bytes:
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PublicKey
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF

    raw = mine.exchange(X25519PublicKey.from_public_bytes(base64.b64decode(theirs, validate=True)))
    return HKDF(hashes.SHA256(), 32, None, b"roxxe-ask-to-join").derive(raw)


def _pair():
    from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey

    k = X25519PrivateKey.generate()
    return k, base64.b64encode(k.public_key().public_bytes_raw()).decode()


def _lock(key: bytes, text: str) -> str:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    n = os.urandom(12)
    return base64.b64encode(n + AESGCM(key).encrypt(n, text.encode(), b"seat")).decode()


def _open(key: bytes, box: str) -> str:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    raw = base64.b64decode(box)
    return AESGCM(key).decrypt(raw[:12], raw[12:], b"seat").decode()


def _seal(pub: str) -> str:
    """Sent before either half of the lock is shown, so nobody in between can pick halves that make the numbers match."""
    return hashlib.sha256(f"roxxe-seal|{pub}".encode()).hexdigest()


def _number(a: str, b: str) -> str:
    return f"{int(hashlib.sha256(f'roxxe|{a}|{b}'.encode()).hexdigest(), 16) % 10000:04d}"


# --------------------------------------------------------------------------------------- the manager's side
_asks: dict[str, dict] = {}


def _tidy() -> None:
    now = time.time()
    for k in [k for k, x in _asks.items() if now - x["seen"] > KEEP_S]:
        _asks.pop(k)


def door(db, ip: str, body: dict) -> tuple[int, dict]:
    """The manager's team door: someone asks to join, looks whether there's an answer, or changes their mind."""
    if team.info(db).get("role") != "owner":
        return 404, {"detail": "No company here."}
    _tidy()
    a = body.get("action")
    if a == "ask":
        name = team._clean(body.get("name", ""), 60)
        if not name:
            return 400, {"detail": "Type your name first."}
        if len(_asks) >= MOST or sum(x["ip"] == ip for x in _asks.values()) >= PER_COMPUTER:
            return 429, {"detail": "Too many people are asking right now. Try again in a few minutes."}
        seal = str(body.get("seal") or "")
        if len(seal) != 64:
            return 400, {"detail": "That didn't work. Try again."}
        mine, pub = _pair()
        i, token = secrets.token_hex(8), secrets.token_hex(24)
        _asks[i] = {"id": i, "token": token, "ip": ip, "name": name, "at": time.time(), "seen": time.time(), "key": None,
                    "mine": mine, "pub": pub, "seal": seal, "number": "", "state": "new", "box": "",
                    "job_role": body.get("job_role") if body.get("job_role") in team.ROLES else "Other"}
        return 200, {"id": i, "token": token, "pub": pub}
    x = _asks.get(str(body.get("id") or ""))
    if not x or not hmac.compare_digest(x["token"].encode(), str(body.get("token") or "").encode()):
        return 410, {"detail": "gone"}
    x["seen"] = time.time()
    if a == "cancel":
        _asks.pop(x["id"])
        return 200, {"state": "gone"}
    if a == "show" and x["state"] == "new":  # their half of the lock, which has to match the seal they sent first
        pub = str(body.get("pub") or "")
        try:
            if not hmac.compare_digest(_seal(pub), x["seal"]):
                raise ValueError("doesn't match its seal")
            x["key"] = _key(x["mine"], pub)
        except Exception:  # noqa: BLE001
            _asks.pop(x["id"])
            return 400, {"detail": "That didn't work. Try again."}
        x.update(state="waiting", number=_number(pub, x["pub"]))
        if ON_ASK:
            try:
                ON_ASK(x["name"])
            except Exception:  # noqa: BLE001
                log.info("telling the manager", exc_info=True)
    return 200, {"state": x["state"], "box": x["box"]}


def asking() -> list[dict]:
    """Who's waiting for an answer (still there: their Roxxe looks every few seconds)."""
    _tidy()
    now = time.time()
    return [{k: x[k] for k in ("id", "name", "job_role", "number", "at")} for x in sorted(_asks.values(), key=lambda x: x["at"])
            if x["state"] == "waiting" and now - x["seen"] < HERE_S]


async def answer(db, ask_id: str, yes: bool, seat: str = "employee", early_code: str = "") -> dict:
    x = _asks.get(ask_id)
    if not x or x["state"] != "waiting" or time.time() - x["seen"] > HERE_S:
        raise ValueError("They're not asking anymore. Ask them to press Ask to join again.")
    if not yes:
        x["state"] = "declined"
        return {"message": f"{x['name']} wasn't added."}
    x["state"] = "making"  # a second click can't make a second seat
    try:
        from . import startover
        again = await startover.seat_again(db, x["name"], seat)  # they were on the team before and started over
        out = {"invite": {"code": again}} if again else await team.invite(db, seat, x["name"], early_code)
    except Exception:
        x["state"] = "waiting"
        raise
    if out.get("need_early"):
        x["state"] = "waiting"
        return out
    x.update(state="invited", box=_lock(x["key"], out["invite"]["code"]))
    return {"message": f"{x['name']} is joining your team now."}


# ------------------------------------------------------------------------------------- the new person's side
_near: dict[str, dict] = {}   # the companies found by the last look: id -> {name, addr}
_mine: dict = {"state": "none"}
_task: asyncio.Task | None = None


async def look(seconds: float = 4.0) -> list[dict]:
    """The companies whose manager's Roxxe is open on this Wi-Fi."""
    from zeroconf import ServiceStateChange
    from zeroconf.asyncio import AsyncServiceBrowser, AsyncServiceInfo, AsyncZeroconf

    names: list[str] = []
    found: dict[str, dict] = {}
    azc = AsyncZeroconf()

    def on_change(zeroconf, service_type, name, state_change):
        if state_change is ServiceStateChange.Added:
            names.append(name)
    browser = AsyncServiceBrowser(azc.zeroconf, [team.SERVICE], handlers=[on_change])
    try:
        end, seen = time.time() + seconds, 0
        while time.time() < end:
            await asyncio.sleep(0.3)
            new, seen = names[seen:], len(names)
            for name in new:
                si = AsyncServiceInfo(team.SERVICE, name)
                if await si.async_request(azc.zeroconf, 1500) and si.parsed_addresses():
                    p = {k.decode(): (v or b"").decode(errors="ignore") for k, v in (si.properties or {}).items()}
                    label = team._clean(p.get("name") or name.split(".")[0].removeprefix("Roxxe ").rsplit(" ", 1)[0], 60)
                    found[hashlib.sha256(name.encode()).hexdigest()[:12]] = {"name": label or "A company", "by": team._clean(p.get("by") or "", 30), "addr": f"{si.parsed_addresses()[0]}:{si.port}"}
    finally:
        await browser.async_cancel()
        await azc.async_close()
    _near.clear()
    _near.update(found)
    return [{"id": k, "name": v["name"], "by": v["by"]} for k, v in found.items()]


async def _post(addr: str, body: dict) -> tuple[int, dict]:
    import httpx

    async with httpx.AsyncClient(timeout=8, trust_env=False) as c:
        r = await c.post(f"http://{addr}/team/ask", json=body)
    try:
        got = r.json()
    except ValueError:
        got = {}
    return r.status_code, got if isinstance(got, dict) else {}


POST = _post  # tests swap this for a pretend Wi-Fi


async def ask(db, where: str, name: str, job_role: str = "", after=None) -> dict:
    global _task
    if not team.needs_seat(db) or team.info(db).get("role"):
        raise ValueError("This Roxxe is set up already.")
    name, place = team._clean(name, 60), _near.get(where)
    if not name:
        raise ValueError("Type your name first.")
    if not place:
        raise ValueError("I can't find that company anymore. Look again.")
    await cancel()
    key, pub = _pair()
    try:
        status, got = await POST(place["addr"], {"action": "ask", "name": name, "job_role": job_role, "seal": _seal(pub)})
        if status == 200 and got.get("id"):
            st, shown = await POST(place["addr"], {"action": "show", "id": got["id"], "token": got.get("token"), "pub": pub})
            if st != 200:
                status, got = st, shown
    except Exception as exc:  # noqa: BLE001
        raise ValueError("I couldn't reach your manager's Roxxe. Make sure it's open and on the same Wi-Fi.") from exc
    if status == 404:
        raise ValueError("Your manager's Roxxe needs an update first. Ask them for an invite link instead.")
    if status != 200 or not got.get("id") or not got.get("pub"):
        raise ValueError(got.get("detail") or "That didn't work. Try again.")
    _mine.clear()
    _mine.update(state="waiting", company=place["name"], number=_number(pub, got["pub"]), message="", name=name, job_role=job_role,
                 addr=place["addr"], id=got["id"], token=got["token"], key=_key(key, got["pub"]))
    _task = asyncio.create_task(_wait(db, dict(_mine), after))
    return state()


def state() -> dict:
    return {k: _mine.get(k, "") for k in ("state", "company", "number", "message")}


async def cancel() -> dict:
    global _task
    t, _task = _task, None
    if t and not t.done():
        if _mine.get("state") == "joining":  # the seat is being saved: let it finish
            _task = t
            return state()
        t.cancel()
        try:
            await POST(_mine["addr"], {"action": "cancel", "id": _mine["id"], "token": _mine["token"]})
        except Exception:  # noqa: BLE001
            pass
    _mine.clear()
    _mine["state"] = "none"
    return state()


async def _wait(db, me: dict, after, every: float = 2.0) -> None:
    """Look for the manager's answer; with an invite, join right away (the person already chose this company)."""
    missed = 0
    while True:
        await asyncio.sleep(every)
        try:
            status, got = await POST(me["addr"], {"action": "look", "id": me["id"], "token": me["token"]})
            missed = 0
        except Exception:  # noqa: BLE001
            missed += 1
            if missed > 45:
                _mine.update(state="gone", message="I lost your manager's Roxxe. Make sure it's open, then ask again.")
                return
            continue
        if status != 200:
            _mine.update(state="gone", message="Your request ran out. Ask again.")
            return
        if got.get("state") == "declined":
            _mine.update(state="declined", message="Your manager didn't add you. Check with them, then ask again.")
            return
        if got.get("state") == "invited":
            break
    _mine.update(state="joining")
    try:
        code = _open(me["key"], str(got.get("box") or ""))
        seat = await team.check_seat(db, code)
        if not seat["member"] and seat["seat"] == "manager":
            raise ValueError("That invite isn't for a team. Ask your manager to try again.")
        team.activate_seat(db, code, seat, me["name"], me["job_role"])
        _ok, msg = await team.join(db, me["addr"])
        if after:
            await after()
        _mine.update(state="joined", message=msg)
    except ValueError as exc:
        _mine.update(state="gone", message=str(exc))
    except Exception:  # noqa: BLE001
        log.warning("joining after an invite", exc_info=True)
        _mine.update(state="gone", message="Joining didn't work. Ask again in a minute.")
