"""Join a team on the same Wi-Fi with nothing to send, copy or press on the new person's side.

A new Roxxe that's on its setup screen finds the managers' Roxxes on this Wi-Fi and tells them it's there (its computer's
name, nothing else). It shows a 4-digit number. A manager sees the computer, types that number, and the person is added: a
seat is made the usual way and its code comes back over the Wi-Fi, locked so only that Roxxe can open it.

The number is only ever on the new person's screen, so nobody can add a computer they can't see. Both sides first promise
(seal) what they know and only then show it, so someone in between learns nothing useful, and a number works for one try.
All connections go from the new person's computer to the manager's, so it works the same on Mac, Windows and Linux.
Nothing is saved until the person is on the team. (Build 97's "Ask to join" still works against this one: action "ask".)
"""
from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import logging
import json
import os
import re
import secrets
import socket
import time

from . import team

log = logging.getLogger("click.nearby")
KEEP_S, HERE_S, MOST, PER_COMPUTER = 1800, 12, 25, 3
PAGE_S = 12        # the setup screen says it's still open every 1.5 seconds; after this long without it, stop
TRIES = 8          # wrong numbers from one company before this computer stops listening to it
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


def _proof(key: bytes, who: str, salt: str, number: str) -> str:
    """Says "I know the number" without showing it, tied to this one locked line between the two computers."""
    return hmac.new(key, f"{who}|{salt}|{number}".encode(), hashlib.sha256).hexdigest()


# --------------------------------------------------------------------------------------- the manager's side
_asks: dict[str, dict] = {}
_spent: dict[str, float] = {}   # numbers that didn't match: never sent again for 10 minutes
_told = 0.0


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
    if a in ("ask", "here"):
        name = team._clean(body.get("name") or (a == "here" and body.get("computer")) or "", 60)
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
                    "mine": mine, "pub": pub, "seal": seal, "number": "", "state": "new", "box": "", "here": a == "here", "proved": False, "try": None,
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
        x.update(state="waiting", number="" if x["here"] else _number(pub, x["pub"]))
        global _told
        if ON_ASK and (not x["here"] or time.time() - _told > 600):  # several new computers at once: one notice is enough
            _told = time.time()
            try:
                ON_ASK(x["name"])
            except Exception:  # noqa: BLE001
                log.info("telling the manager", exc_info=True)
    t = x["try"]
    if a == "look" and x["here"] and body.get("name"):
        x["name"] = team._clean(body["name"], 60) or x["name"]
    if a in ("seal", "open", "wrong") and not (t and x["state"] == "check"):
        return 409, {"detail": "nothing to check"}
    if a == "seal" and not t["theirs"]:  # they promised what they know: now ours may be shown
        t["theirs"] = str(body.get("proof") or "")[:64]
        return 200, {"salt": t["salt"]}
    if a == "open" and t["theirs"]:
        good = hmac.compare_digest(_proof(x["key"], "new", str(body.get("salt") or "")[:64], t["number"]).encode(), t["theirs"].encode())
        _settle(x, good)
        return 200, {"ok": good}
    if a == "wrong":
        _settle(x, False)
    return 200, {"state": x["state"], "box": x["box"], "proof": t["mine"] if t and x["state"] == "check" else ""}


def _settle(x: dict, good: bool) -> None:
    if not good:
        _spent[x["try"]["number"]] = time.time()
    x["proved"], x["state"] = good, "making" if good else "waiting"
    if not x["try"]["done"].done():
        x["try"]["done"].set_result(good)


async def _match(x: dict, number: str) -> None:
    """The manager typed the number from the other screen: does it match? Raises ValueError in plain words when not."""
    n = re.sub(r"\D", "", str(number or ""))
    if len(n) != 4:
        raise ValueError("Type the 4-digit number from their screen.")
    if time.time() - _spent.get(n, 0) < 600:
        raise ValueError("That number didn't work before. Type the new one on their screen.")
    salt = secrets.token_hex(16)
    x["try"] = {"number": n, "salt": salt, "mine": _proof(x["key"], "boss", salt, n), "theirs": "", "done": asyncio.get_running_loop().create_future()}
    x["state"] = "check"
    try:
        good = await asyncio.wait_for(asyncio.shield(x["try"]["done"]), 15)
    except asyncio.TimeoutError:
        if x["try"]["theirs"]:
            _spent[n] = time.time()
        x["state"] = "waiting"
        raise ValueError("Their computer didn't answer. Check that Roxxe is still open on their setup screen, then try again.") from None
    if not good:
        raise ValueError("That isn't the number on their screen. They have a new one now, so type that.")


def asking() -> list[dict]:
    """Who's waiting for an answer (still there: their Roxxe looks every few seconds)."""
    _tidy()
    now = time.time()
    return [{k: x[k] for k in ("id", "name", "job_role", "number", "at", "here")} for x in sorted(_asks.values(), key=lambda x: x["at"])
            if x["state"] == "waiting" and now - x["seen"] < HERE_S]


async def answer(db, ask_id: str, yes: bool, seat: str = "employee", early_code: str = "", number: str = "", name: str = "") -> dict:
    x = _asks.get(ask_id)
    if not x or x["state"] != "waiting" or time.time() - x["seen"] > HERE_S:
        raise ValueError("They're not on the setup screen anymore. Ask them to open Roxxe again.")
    if not yes:
        x["state"] = "declined"
        return {"message": f"{x['name']} wasn't added."}
    if x["here"]:
        who = team._clean(name, 60)
        if not who:
            raise ValueError("Type their name first.")
        if not x["proved"]:
            await _match(x, number)
        x["name"] = who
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
    code = out["invite"]["code"]
    x.update(state="invited", box=_lock(x["key"], json.dumps({"code": code, "name": x["name"]}) if x["here"] else code))
    return {"message": f"{x['name']} is joining your team now."}


# ------------------------------------------------------------------------------------- the new person's side
_me: dict = {"state": "none"}     # state, number, company, message; what the setup screen shows
_lines: dict[str, dict] = {}      # the managers' Roxxes that know about this computer: company id -> the locked line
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
    return [{"id": k, **v} for k, v in found.items()]


async def _post(addr: str, body: dict) -> tuple[int, dict]:
    import httpx

    async with httpx.AsyncClient(timeout=8, trust_env=False) as c:
        r = await c.post(f"http://{addr}/team/ask", json=body)
    try:
        got = r.json()
    except ValueError:
        got = {}
    return r.status_code, got if isinstance(got, dict) else {}


POST, LOOK = _post, look  # tests swap these for a pretend Wi-Fi
EVERY = 1.5


def _computer() -> str:
    return team._clean(socket.gethostname().split(".")[0].replace("-", " "), 40) or "New computer"


def state() -> dict:
    return {**{k: _me.get(k, "") for k in ("state", "number", "company", "message")},
            "near": [{"name": x["name"], "by": x["by"]} for x in _lines.values()]}


def here(db, name: str = "", after=None) -> dict:
    """The setup screen is open (it says so every second or two): be seen by the managers nearby while it is."""
    global _task
    if not team.needs_seat(db) or team.info(db).get("role"):
        return state()
    _me.update(seen=time.time(), name=team._clean(name, 60))
    if not _task or _task.done():
        _me.update(state="here", number=_new_number(), company="", message="")
        _task = asyncio.get_running_loop().create_task(_stay(db, after))
    return state()


def _new_number() -> str:
    return f"{secrets.randbelow(10000):04d}"


async def _stay(db, after) -> None:
    looking, last = None, 0.0
    try:
        while time.time() - _me["seen"] < PAGE_S and team.needs_seat(db):
            if looking and looking.done():
                try:
                    for place in looking.result():
                        if place["id"] not in _lines:
                            await _meet(place)
                except Exception:  # noqa: BLE001
                    log.info("looking for managers nearby", exc_info=True)
                looking, last = None, time.time()
            if not looking and time.time() - last > (3 if not _lines else 15):
                looking = asyncio.create_task(LOOK())
            for i, x in list(_lines.items()):
                got = await _check(x)
                if got is None:
                    _lines.pop(i, None)
                elif got.get("state") == "invited":
                    if await _join(db, x, str(got.get("box") or ""), after):
                        return
                    _lines.pop(i, None)
            await asyncio.sleep(EVERY)
        _me.update(state="none")
    finally:
        if looking:
            looking.cancel()
        gone = list(_lines.values())
        _lines.clear()
        for x in gone:
            if not x.get("joined"):
                try:
                    await POST(x["addr"], {"action": "cancel", "id": x["id"], "token": x["token"]})
                except Exception:  # noqa: BLE001
                    pass


async def _meet(place: dict) -> None:
    """Tell one manager's Roxxe that this computer is here, over a line only the two of them can read."""
    mine, pub = _pair()
    try:
        status, got = await POST(place["addr"], {"action": "here", "computer": _computer(), "name": _me.get("name") or "", "seal": _seal(pub)})
        if status != 200:
            return  # an older Roxxe, or it's busy: looked at again in a moment
        ids = {"id": got["id"], "token": got["token"]}
        key = _key(mine, got["pub"])
        status, _ = await POST(place["addr"], {"action": "show", "pub": pub, **ids})
    except Exception:  # noqa: BLE001
        return
    if status == 200:
        _lines[place["id"]] = {**ids, "key": key, "name": place["name"], "by": place["by"], "addr": place["addr"], "missed": 0, "wrong": 0}


async def _check(x: dict) -> dict | None:
    """Has this manager answered? None when their Roxxe is gone (it's found again when it's back)."""
    ids = {"id": x["id"], "token": x["token"]}
    try:
        status, got = await POST(x["addr"], {"action": "look", "name": _me.get("name") or "", **ids})
        x["missed"] = 0
        if status != 200:
            return None
        if got.get("state") == "check" and got.get("proof") and x["wrong"] < TRIES:
            await _prove(x, ids, str(got["proof"]))
        return got
    except Exception:  # noqa: BLE001
        x["missed"] += 1
        return None if x["missed"] > 5 else {}


async def _prove(x: dict, ids: dict, theirs: str) -> None:
    """The manager typed a number. Check it's the one on this screen, and show we know it too. One try for each number."""
    number, salt = _me["number"], secrets.token_hex(16)
    good = False
    try:
        status, got = await POST(x["addr"], {"action": "seal", "proof": _proof(x["key"], "new", salt, number), **ids})
        if status != 200:
            return
        good = hmac.compare_digest(_proof(x["key"], "boss", str(got.get("salt") or ""), number).encode(), theirs.encode())
        status, got = await POST(x["addr"], {"action": "open", "salt": salt, **ids} if good else {"action": "wrong", **ids})
        good = good and status == 200 and bool(got.get("ok"))
    finally:
        x["proved"] = good
        if not good:
            x["wrong"] += 1
            _me["number"] = _new_number()


async def _join(db, x: dict, box: str, after) -> bool:
    if not x.get("proved"):  # never join a company that didn't type the number on this screen
        return False
    _me.update(state="joining", company=x["name"])
    try:
        got = json.loads(_open(x["key"], box))
        seat = await team.check_seat(db, got["code"])
        if not seat["member"] and seat["seat"] == "manager":
            raise ValueError("That invite isn't for a team. Ask your manager to try again.")
        team.activate_seat(db, got["code"], seat, _me.get("name") or got["name"], "")
        x["joined"] = True
        _ok, msg = await team.join(db, x["addr"])
        if after:
            await after()
        _me.update(state="joined", message=msg)
        return True
    except ValueError as exc:
        _me.update(state="here", message=str(exc), number=_new_number())
    except Exception:  # noqa: BLE001
        log.warning("joining after a manager added this computer", exc_info=True)
        _me.update(state="here", message="Joining didn't work. Ask your manager to try again.", number=_new_number())
    return False
