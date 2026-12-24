"""Roxxe for Business: the company, join codes, signed licenses, and the office-network link (the "Private Network").

Owner: sets up the company once and gets a join code (like BAKERY-7K3Q-9XPA). Their Roxxe opens a small team door on
the office Wi-Fi (port 47400) and announces itself there, so employees' Roxxes can find it. Only these things come in
through that door: a request to join (with the join code), and training results (name, role, lesson, scores, license
dates). Never chats, memories, files or screens. Nothing goes to the internet.

Employee: types the join code, their name and their role. Their Roxxe finds the owner's on the office Wi-Fi, joins,
gets its own secret key, and from then on sends its training results every time they change.

Licenses are signed (HMAC-SHA256) with that secret key, so a license file can't be edited without it showing: remote
staff can email their license file and the owner adds it in the Control Center.
"""

import asyncio
import hashlib
import os
import hmac
import json
import logging
import re
import secrets
import socket
import time

from . import workkit

log = logging.getLogger("click.team")

KEY = "company"
TEAM_PORT = int(os.environ.get("ROXXE_TEAM_PORT") or 47400)  # a test copy can use another
SERVICE = "_roxxe-team._tcp.local."
ROLES = ["Owner or manager", "Sales", "Customer service", "Marketing", "Admin and office", "Operations", "Tech and IT",
         "Finance and bookkeeping", "HR and hiring", "Other"]
ONLINE_S = 150  # an employee's Roxxe checks in every minute: seen in the last 2.5 minutes = online
_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # no 0/O, 1/I/L: easy to read out loud
EXPIRING_DAYS = 30


# ------------------------------------------------------------------------------------------------------- the company
def info(db) -> dict:
    got = db.get_setting(KEY, None)
    return dict(got) if isinstance(got, dict) else {}


def _save(db, c: dict) -> None:
    db.set_setting(KEY, c)


def normalize(code: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", (code or "").upper())


def code_id(code: str) -> str:
    """Announced on the Wi-Fi so employees find the right company, without giving the code away."""
    return hashlib.sha256(("roxxe-team|" + normalize(code)).encode()).hexdigest()[:16]


def make_code(company: str) -> str:
    slug = re.sub(r"[^A-Z0-9]", "", (company or "").upper())[:8] or "TEAM"
    part = lambda: "".join(secrets.choice(_ALPHABET) for _ in range(4))  # noqa: E731
    return f"{slug}-{part()}-{part()}"


def my_name(db) -> str:
    return info(db).get("your_name", "")


def setup_owner(db, company: str, your_name: str) -> dict:
    company, your_name = _clean(company, 60), _clean(your_name, 60)
    if not company or not your_name:
        raise ValueError("Please type the company name and your name.")
    c = {"role": "owner", "company_name": company, "your_name": your_name, "job_role": "Owner or manager",
         "company_id": secrets.token_hex(8), "join_code": make_code(company), "secret": secrets.token_hex(32),
         "members": {}, "set_up": time.time()}
    _save(db, c)
    return c


def setup_employee(db, code: str, your_name: str, job_role: str) -> dict:
    your_name = _clean(your_name, 60)
    if len(normalize(code)) < 8 or not your_name:
        raise ValueError("Please type the join code from your manager and your name.")
    c = {"role": "employee", "join_code": code.strip().upper(), "your_name": your_name,
         "job_role": job_role if job_role in ROLES else "Other", "joined": False, "set_up": time.time()}
    _save(db, c)
    return c


# ---------------------------------------------------------------------------------------------------- seat codes
# Every Roxxe needs a seat code before anything works: RXM-.... for a manager, RXE-.... for an employee. The code
# decides which one; nobody picks. For now Roxxe checks codes by itself, with no internet: each code carries a check
# that only real codes pass (made with tools/make_seat_codes.py). All codes from one batch ("group") belong to the
# same company, so an employee code finds the Roxxe of the manager with a code from the same batch.
# (Later the Roxxe website will hand out codes after payment; website/payments aren't part of this yet.)
SEAT_RE = re.compile(r"^RX([ME])([A-Z0-9]{12})$")
SITE = os.environ.get("ROXXE_SITE", "https://roxxe.online").rstrip("/")
# The website's test copy (same code list). Only asked when roxxe.online doesn't know invites yet, because the new
# version of the site hasn't been published there.
PREVIEW = "" if os.environ.get("ROXXE_SITE") else "https://windows--roxxe-ai.netlify.app"


def normalize_seat(code: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", (code or "").upper())


def pretty_seat(code: str) -> str:
    n = normalize_seat(code)
    return "-".join([n[:3]] + [n[i:i + 4] for i in range(3, len(n), 4)])


_offer = {"code": "", "how": "", "at": 0.0}  # only in memory


def seat_in(text: str) -> str:
    """The seat code when the text is exactly one (or an invite link with one), else ""."""
    t = str(text or "").strip()
    if len(t) > 90:
        return ""
    m = re.fullmatch(r"(?:roxxe:(?://)?seat/|https://(?:roxxe\.online|windows--roxxe-ai\.netlify\.app)/join/?#)?(RX[ME](?:-?[A-Z0-9]{4}){3})/?", t, re.I)
    return pretty_seat(m.group(1)) if m else ""


def offer_seat(text: str, how: str) -> bool:
    """how: "link" (the website's button) or "copied"."""
    code = seat_in(text)
    if not code or how == "copied" and _offer["how"] == "link" and offered()["code"]:
        return False
    _offer.update(code=code, how=how, at=time.time())
    return True


def offered() -> dict:
    fresh = time.time() - _offer["at"] < 900
    return {"code": _offer["code"] if fresh else "", "how": _offer["how"] if fresh else ""}


def make_seat(kind: str, group: str | None = None) -> str:
    """A code with the right shape (for tests and examples). Real codes only come from the Roxxe website, which is the
    only place that can say a code was really bought."""
    group = (group or "").upper() or "".join(secrets.choice(_ALPHABET) for _ in range(4))
    if not re.fullmatch(f"[{_ALPHABET}]{{4}}", group):
        raise ValueError("A batch is 4 letters or digits (no 0, O, 1, I or L).")
    letter = "M" if kind == "manager" else "E"
    return pretty_seat(f"RX{letter}{group}" + "".join(secrets.choice(_ALPHABET) for _ in range(8)))


def seat_kind(code: str) -> str | None:
    m = SEAT_RE.match(normalize_seat(code))
    return {"M": "manager", "E": "employee"}[m.group(1)] if m else None


def _own_id() -> str:
    """This computer's own number, or "" if it can't be read."""
    import re
    import subprocess
    import sys
    from pathlib import Path

    if os.environ.get("ROXXE_RANDOM_DEVICE"):  # tests: several pretend computers on one
        return ""
    try:
        if sys.platform == "win32":
            import winreg

            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography", 0,
                                winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as k:
                return str(winreg.QueryValueEx(k, "MachineGuid")[0])
        if sys.platform == "darwin":
            out = subprocess.run(["/usr/sbin/ioreg", "-rd1", "-c", "IOPlatformExpertDevice"], capture_output=True, text=True, timeout=5).stdout
            m = re.search(r'"IOPlatformUUID" = "([^"]+)"', out)
            return m[1] if m else ""
        return Path("/etc/machine-id").read_text().strip()
    except Exception:  # noqa: BLE001
        return ""


def device_id(db) -> str:
    """An id for this computer (so one seat code works on one computer): its own number, scrambled so it can't be turned back.
    The same after removing and reinstalling Roxxe, so the seat code still works. Random if the number can't be read."""
    d = db.get_setting("device_id", None)
    if not d:
        own = _own_id()
        d = hashlib.sha256(f"roxxe-seat:{own}".encode()).hexdigest()[:32] if len(own) >= 16 else secrets.token_hex(16)
        db.set_setting("device_id", d)
    return d


async def _post_site(path: str, body: dict, old=lambda status, data: status == 404) -> tuple[int, dict]:
    """Ask the website. When its answer shows the live site is still the version without invites, ask its test copy."""
    import httpx

    status, data = 0, {}
    async with httpx.AsyncClient(timeout=20) as c:
        for site in filter(None, (SITE, PREVIEW)):
            r = await c.post(site + path, json=body)
            try:
                got = r.json()
            except ValueError:
                got = {}
            got = got if isinstance(got, dict) else {}
            if status and r.status_code == 404:  # the copy doesn't know it either: the first answer stands
                break
            status, data = r.status_code, got
            if not old(status, data):
                break
    return status, data


async def _ask_website(code: str, device: str) -> dict:
    """Ask the Roxxe website whether this code is real. Only the code and the scrambled computer id are sent."""
    import httpx

    try:
        status, data = await _post_site("/api/activate", {"code": pretty_seat(code), "device": device},
                                        lambda st, d: st == 200 and "member" not in d)
    except httpx.HTTPError as exc:
        raise ValueError("Roxxe needs the internet once to check your code. Connect to Wi-Fi and try again.") from exc
    if status != 200 or not data.get("ok"):
        raise ValueError(data.get("error") or "Roxxe couldn't check your code just now. Try again in a minute.")
    return data


ASK_WEBSITE = _ask_website   # tests swap this for a pretend website
_checked: dict[str, tuple[float, dict]] = {}   # setup checks the code, then activates it: one question to the website


async def _seat_website(body: dict) -> tuple[int, dict]:
    invited_manager = seat_kind(str(body.get("code") or "")) == "manager"
    return await _post_site("/api/seat", body, lambda st, d: st == 404 or invited_manager and st == 400)


SEAT_WEBSITE = _seat_website   # tests swap this for a pretend website


async def _invite_website(body: dict) -> tuple[int, dict]:
    return await _post_site("/api/invite", body)


INVITE_WEBSITE = _invite_website   # tests swap this for a pretend website


async def _ask_invites(body: dict) -> tuple[int, dict]:
    import httpx

    try:
        return await INVITE_WEBSITE(body)
    except httpx.HTTPError as exc:
        raise ValueError("Roxxe needs the internet for this. Connect to Wi-Fi and try again.") from exc


async def start_early(db, early_code: str, company: str, your_name: str) -> dict:
    """A new manager's first step: the early access code makes their company and their own manager seat."""
    if info(db).get("role"):
        raise ValueError("This Roxxe is set up already.")
    company, your_name = _clean(company, 60), _clean(your_name, 60)
    if not str(early_code or "").strip():
        raise ValueError("Type your early access code first.")
    if not company or not your_name:
        raise ValueError("Please type your company's name and your name.")
    status, got = await _ask_invites({"action": "start", "early_code": str(early_code).strip()[:60], "company": company,
                                      "name": your_name, "device": device_id(db)})
    code = str(got.get("code") or "")
    if status != 200 or not got.get("ok") or seat_kind(code) != "manager":
        raise ValueError(got.get("error") or "Roxxe couldn't check your code just now. Try again in a minute.")
    group = normalize_seat(code)[3:7]
    return activate_seat(db, code, {"seat": "manager", "member": False, "group": group,
                                    "team_code": str(got.get("team_code") or "") or f"ROXXE-{group}"}, your_name, "", company)


def can_invite(db) -> bool:
    c = info(db)
    return c.get("seat") == "manager" and bool(c.get("seat_code"))


def invites(db) -> list[dict]:
    """The invites nobody has used yet (as far as this Roxxe knows)."""
    c = info(db)
    joined = {m.get("seat_code") for m in (c.get("members") or {}).values()}
    return [x for x in c.get("invites") or [] if x["code"] not in joined]


async def invite(db, seat: str, name: str = "", early_code: str = "") -> dict:
    """A manager invites one person: the website makes a seat and a link that opens Roxxe with the code filled in."""
    if not can_invite(db):
        raise ValueError("Only managers can invite people.")
    seat, name = "manager" if seat == "manager" else "employee", _clean(name, 60)
    if not name:
        raise ValueError("Type their name first.")
    c, early_code = info(db), str(early_code or "").strip()[:60]
    ask = {"action": "invite", "manager_code": c["seat_code"], "device": device_id(db), "seat": seat, "name": name, "early_code": early_code}
    if early_code and c.get("role") == "owner":  # a code from before the website kept a list: this puts the company on it
        ask.update(company=c.get("company_name") or "", team_code=c.get("join_code") or "", company_id=c.get("company_id") or "")
    status, got = await _ask_invites(ask)
    if status == 403 and got.get("need_early"):
        return {"need_early": True, "message": got.get("error") if early_code else ""}
    link = str(got.get("link") or "")
    if status != 200 or not got.get("ok") or not seat_in(got.get("code")) or not link.startswith(("https://", "http://127.0.0.1")):
        raise ValueError(got.get("error") or "Roxxe couldn't make the invite just now. Try again in a minute.")
    new = {"name": name, "seat": seat, "code": pretty_seat(got["code"]), "link": link, "at": time.time()}
    c = info(db)
    c["invites"] = [new] + invites(db)[:199]
    _save(db, c)
    return {"invite": new}


async def cancel_invite(db, code: str) -> str:
    c, code = info(db), pretty_seat(code)
    if not can_invite(db) or not any(x["code"] == code for x in c.get("invites") or []):
        raise ValueError("That invite isn't on your list.")
    status, got = await _ask_invites({"action": "cancel", "manager_code": c["seat_code"], "device": device_id(db), "code": code})
    if status not in (200, 409):
        raise ValueError(got.get("error") or "Roxxe couldn't cancel the invite just now. Try again in a minute.")
    c = info(db)
    c["invites"] = [x for x in c.get("invites") or [] if x["code"] != code]
    _save(db, c)
    return "Invite canceled. The link doesn't work anymore." if status == 200 else str(got.get("error") or "They've already joined.")


def invite_email(db, x: dict) -> dict:
    c = info(db)
    first = (x.get("name") or "").split(" ")[0]
    text = (f"Hi {first},\n\nYou're invited to join {c.get('company_name') or 'our team'} on Roxxe, a private AI assistant that runs on your "
            f"own computer.\n\nOpen this link on your work computer:\n{x['link']}\n\nIt shows you how to download Roxxe and join the team. "
            f"The link is only for you, so please don't pass it on.\n\n{c.get('your_name') or ''}").strip()
    return {"skill": "email_draft", "to": "", "subject": f"Join {c.get('company_name') or 'our team'} on Roxxe", "text": text}


def needs_seat(db) -> bool:
    """Nothing works until this Roxxe has a seat code (only while the business features are on)."""
    from . import business
    return business.is_on(db) and not info(db).get("seat_code") and not os.environ.get("ROXXE_NO_SEAT")


async def check_seat(db, code: str) -> dict:
    """Check a seat code with the Roxxe website (once, while setting up). Raises ValueError with words for the person."""
    kind = seat_kind(code)
    if not kind:
        raise ValueError("That doesn't look like a Roxxe seat code. It starts with RXM or RXE, like RXM-AB12-CD34-EF56.")
    c = info(db)
    if c.get("role"):  # this Roxxe is set up already: the code has to match what it is
        mine = "manager" if c["role"] == "owner" or c.get("seat") == "manager" else "employee"
        if kind != mine:
            raise ValueError(f"That's {'a manager' if kind == 'manager' else 'an employee'} code, but this Roxxe "
                             f"is set up as {'a manager' if mine == 'manager' else 'an employee'} of "
                             f"{c.get('company_name') or 'your company'}. Type {'a manager (RXM)' if mine == 'manager' else 'an employee (RXE)'} code.")
    n = normalize_seat(code)
    hit = _checked.get(n)
    if hit and time.time() - hit[0] < 900:
        got = hit[1]
    else:
        got = await ASK_WEBSITE(n, device_id(db))
        _checked[n] = (time.time(), got)
    seat = got.get("seat") if got.get("seat") in ("manager", "employee") else kind
    member = seat == "employee" or bool(got.get("member"))  # an invited manager joins the first manager's team
    if c.get("role") and member != (c["role"] != "owner"):
        raise ValueError("That code is an invite to join a team, but this Roxxe already runs one. Type this Roxxe's own manager code."
                         if member else "That code is for the manager who started a company. Use the invite your manager sent you.")
    team_code = str(got.get("team_code") or "") or f"ROXXE-{n[3:7]}"
    return {"seat": seat, "member": member, "name": _clean(str(got.get("name") or ""), 60), "group": n[3:7], "team_code": team_code, "company_id": str(got.get("company_id") or ""),
            "company": c.get("company_name") or str(got.get("company") or ""), "known_name": c.get("your_name") or ""}


def activate_seat(db, code: str, seat: dict, your_name: str = "", job_role: str = "", company: str = "") -> dict:
    """Save a checked seat. A Roxxe that was set up already keeps everything (company, team, memories); it only gets
    its seat. A new manager seat sets up the company; a new employee seat joins the manager's."""
    c = info(db)
    if c.get("role"):
        if c["role"] == "owner":
            c["join_code"] = seat["team_code"]  # employees with codes from this batch find this Roxxe
    elif not seat.get("member", seat["seat"] == "employee"):
        if not _clean(your_name, 60) or not _clean(company, 60):
            raise ValueError("Please type your company's name and your name.")
        c = setup_owner(db, company, your_name)
        c["join_code"] = seat["team_code"]
    else:
        if not _clean(your_name, 60):
            raise ValueError("Please type your name.")
        c = setup_employee(db, seat["team_code"], your_name, "Owner or manager" if seat["seat"] == "manager" else job_role)
    db.set_setting("seat_closed", None)
    c.update({"seat": seat["seat"], "seat_code": pretty_seat(code), "seat_group": seat["group"], "seat_at": time.time()})
    _save(db, c)
    return c


def leave(db) -> None:
    _save(db, {})
    db.set_setting("business_mode", True)  # the next company needs its own seat code
    for k in ("hub", "hub_cache", "hub_seen", "hub_draft", "hub_caught_up"):  # the Team Hub goes with the company
        db.set_setting(k, None)


def _clean(s: str, n: int) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w .,'&()\-]", "", str(s or ""))).strip()[:n]


def public(db) -> dict:
    """What the app's screens may show (never the secret keys)."""
    c = info(db)
    out = {"seat_closed": bool(db.get_setting("seat_closed", None)), **{k: c.get(k) for k in ("role", "company_name", "your_name", "job_role", "joined", "owner_address",
                                 "last_report", "last_error", "seat", "seat_code")}}
    if c.get("role") == "owner":
        out["join_code"] = c.get("join_code")
        out["address"] = f"{local_ip()}:{TEAM_PORT}"
    out["can_invite"] = can_invite(db)
    out["roles"] = ROLES
    return out


# ------------------------------------------------------------------------------------------- training results
def progress(db) -> dict:
    """This person's AI License progress, as the Control Center shows it."""
    from . import ailicense

    s = db.get_setting(ailicense.KEY, None) or {}
    lic = s.get("license")
    stage = s.get("stage")
    return {"stage": stage, "lesson": (s.get("lesson", 0) + 1) if stage in ("drill", "between") or
            s.get("resume") in ("drill", "between") else None,
            "lessons_done": len(s.get("done") or []), "lessons_total": len(ailicense.LESSONS),
            "license": {k: lic[k] for k in ("number", "issued", "expires", "quiz", "practical")} if lic else None,
            "paused": stage == "paused", "week_asks": week_asks(db), "done": sorted(s.get("done") or []),
            "lesson_titles": [L["title"] for L in ailicense.LESSONS], "stats": workkit.summary(db),
            **_extras(db)}


def _extras(db) -> dict:
    """Company training, answer ratings and rule reminders: counts only, never what anyone typed."""
    out = {}
    try:
        from . import rulebook

        out["training"] = rulebook.progress_summary(db)
        out["reminders"] = int(db.get_setting(rulebook.REMINDED, 0) or 0)
    except Exception:  # noqa: BLE001
        pass
    try:
        from . import feedback

        out["feedback"] = feedback.counts(db)
    except Exception:  # noqa: BLE001
        pass
    return out


def week_asks(db) -> int | None:
    """How many times this person asked Roxxe for something in the last 7 days. Only the number is shared with the
    owner: never what was asked."""
    try:
        row = db.one("SELECT COUNT(*) AS n FROM messages WHERE role='user' AND created_at > ?", (time.time() - 7 * 86400,))
        return int((row or {}).get("n") or 0)
    except Exception:  # noqa: BLE001
        return None


def status_of(p: dict, now: float | None = None) -> tuple[str, str]:
    """(key, words) for a progress record: licensed / expiring / expired / test / in_progress / not_started."""
    now = now or time.time()
    lic = (p or {}).get("license")
    stage = (p or {}).get("stage")
    if lic and stage not in ("quiz", "practical"):
        days = int((lic["expires"] - now) // 86400)
        if days < 0:
            return "expired", "License expired"
        if days <= EXPIRING_DAYS:
            return "expiring", f"Expires in {days} day{'s' if days != 1 else ''}"
        return "licensed", "Licensed"
    if stage in ("quiz", "practical"):
        return "test", "Taking the test"
    if stage or (p or {}).get("lessons_done"):
        n = (p or {}).get("lesson") or (p or {}).get("lessons_done") or 1
        return "in_progress", f"Lesson {n} of {(p or {}).get('lessons_total', 6)}" + (" (paused)" if p.get("paused") else "")
    return "not_started", "Not started"


# ------------------------------------------------------------------------------------------------- signing
def _canon(payload: dict) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()


def sign(key: str, payload: dict) -> str:
    return hmac.new(key.encode(), _canon(payload), hashlib.sha256).hexdigest()


def my_key(db) -> str | None:
    c = info(db)
    return c.get("secret") if c.get("role") == "owner" else c.get("token")


def license_file(db) -> dict | None:
    """The signed license file (to email to the owner). None until there's a license and a company to sign it."""
    from . import ailicense

    lic = (db.get_setting(ailicense.KEY, None) or {}).get("license")
    c, key = info(db), my_key(db)
    if not lic or not key:
        return None
    payload = {"name": lic["name"], "number": lic["number"], "issued": lic["issued"], "expires": lic["expires"],
               "quiz": lic["quiz"], "practical": lic["practical"], "company_id": c.get("company_id"),
               "device_id": c.get("device_id") or "owner", "job_role": c.get("job_role", "")}
    return {"roxxe_license": 1, "payload": payload, "sig": sign(key, payload)}


def verify_file(db, data: dict) -> tuple[bool, str]:
    """Owner side: is this license file real and from someone on the team? Adds it to the Control Center if so."""
    c = info(db)
    if c.get("role") != "owner":
        return False, "Only the owner's Roxxe can add license files."
    try:
        payload, sig = data["payload"], str(data["sig"])
    except (KeyError, TypeError):
        return False, "That isn't a Roxxe license file."
    if payload.get("company_id") != c.get("company_id"):
        return False, "That license is from a different company."
    member = c.get("members", {}).get(payload.get("device_id", ""))
    if not member:
        return False, "That person isn't on your team yet. Share the join code with them first."
    if not hmac.compare_digest(sign(member["token"], payload), sig):
        return False, "This license file has been changed since it was made, so it can't be trusted."
    member.setdefault("progress", {})["license"] = {k: payload[k] for k in ("number", "issued", "expires", "quiz",
                                                                            "practical")}
    member["verified_license"] = payload["number"]
    member["last_seen"] = time.time()
    _save(db, c)
    return True, f"Added {member['name']}'s license ({payload['number']})."


# --------------------------------------------------------------------------------------------- the owner's side
_fails: dict[str, list[float]] = {}


def _too_many(ip: str) -> bool:
    now = time.time()
    _fails[ip] = [t for t in _fails.get(ip, []) if now - t < 600]
    return len(_fails[ip]) >= 10


def owner_join(db, ip: str, body: dict) -> tuple[int, dict]:
    c = info(db)
    if c.get("role") != "owner":
        return 404, {"detail": "No company here."}
    if _too_many(ip):
        return 429, {"detail": "Too many wrong codes. Wait 10 minutes."}
    if not hmac.compare_digest(normalize(body.get("code", "")), normalize(c["join_code"])):
        _fails.setdefault(ip, []).append(time.time())
        return 403, {"detail": "That join code isn't right. Check it with your manager."}
    seat = pretty_seat(str(body.get("seat_code") or ""))
    if c.get("closed_seats") and (not seat or seat in c["closed_seats"]):  # someone who was removed can't walk back in
        return 403, {"detail": "This seat was closed. Ask your manager for a new code."}
    name = _clean(body.get("name", ""), 60)
    if not name:
        return 400, {"detail": "Your name is missing."}
    device_id, token = secrets.token_hex(6), secrets.token_hex(32)
    c.setdefault("members", {})[device_id] = {"name": name, "job_role": body.get("job_role") if body.get("job_role")
                                              in ROLES else "Other", "token": token, "joined": time.time(),
                                              "last_seen": time.time(), "progress": {}, "seat_code": seat}
    _save(db, c)
    log.info("team: %s joined", name)
    return 200, {"device_id": device_id, "token": token, "company_name": c["company_name"],
                 "company_id": c["company_id"]}


def owner_report(db, auth: str, body: dict) -> tuple[int, dict]:
    c = info(db)
    did = str(body.get("device_id", ""))
    member = c.get("members", {}).get(did)
    token = (auth or "").removeprefix("Bearer ").strip()
    gone = (c.get("removed") or {}).get(did)
    if c.get("role") == "owner" and gone and token and hmac.compare_digest(gone["token"], token):
        return 410, {"removed": True, "sig": sign(token, {"removed": did})}  # signed: nobody else on the Wi-Fi can say this
    if c.get("role") != "owner" or not member or not hmac.compare_digest(member["token"], token):
        return 403, {"detail": "Not on this team."}
    p = body.get("progress") if isinstance(body.get("progress"), dict) else {}
    member["progress"] = {k: p.get(k) for k in ("stage", "lesson", "lessons_done", "lessons_total", "license", "paused",
                                                "week_asks")}
    tr = p.get("training") if isinstance(p.get("training"), dict) else {}
    member["progress"]["training"] = {k: tr.get(k) for k in ("done", "total", "score")
                                      if isinstance(tr.get(k), int) and not isinstance(tr.get(k), bool)}
    fb = p.get("feedback") if isinstance(p.get("feedback"), dict) else {}
    member["progress"]["feedback"] = {k: int(fb.get(k) or 0) for k in ("up", "down") if isinstance(fb.get(k), int)}
    member["progress"]["reminders"] = int(p.get("reminders") or 0) if isinstance(p.get("reminders"), int) else 0
    member["stats"] = workkit.clean_summary(p.get("stats"))  # counts only: what kind of work, time saved, safety alerts
    if isinstance(body.get("license_file"), dict):
        lf = body["license_file"]
        if hmac.compare_digest(sign(token, lf.get("payload", {})), str(lf.get("sig", ""))):
            member["verified_license"] = lf["payload"].get("number")
    member["name"] = _clean(body.get("name") or member["name"], 60)
    if seat_kind(str(body.get("seat_code") or "")):
        member["seat_code"] = pretty_seat(body["seat_code"])
    member["last_seen"] = time.time()
    _save(db, c)
    return 200, {"ok": True, "company_name": c["company_name"]}


def team_view(db) -> dict:
    """The Control Center: everyone on the team (the owner too) and how far each has got."""
    c = info(db)
    now = time.time()
    me = progress(db)
    people = [{"id": "owner", "name": c.get("your_name", "You"), "job_role": c.get("job_role", ""), "you": True,
               "progress": me, "stats": me.get("stats") or {}, "last_seen": now, "online": True, "verified": True}]
    for did, m in (c.get("members") or {}).items():
        seen = m.get("last_seen") or 0
        people.append({"id": did, "name": m["name"], "job_role": m.get("job_role", ""), "progress": m.get("progress") or {},
                       "stats": m.get("stats") or {}, "last_seen": seen, "online": now - seen < ONLINE_S,
                       "verified": bool(m.get("verified_license"))})
    counts: dict[str, int] = {}
    for p in people:
        p["status"], p["status_words"] = status_of(p["progress"], now)
        counts[p["status"]] = counts.get(p["status"], 0) + 1
    order = {"expired": 0, "expiring": 1, "not_started": 2, "in_progress": 3, "test": 4, "licensed": 5}
    people.sort(key=lambda p: (order.get(p["status"], 9), p["name"].lower()))
    return {"company_name": c.get("company_name"), "join_code": c.get("join_code"),
            "address": f"{local_ip()}:{TEAM_PORT}", "people": people, "counts": counts,
            "totals": workkit.totals(db, people), "new_codes": c.get("new_codes") or [], "invites": invites(db),
            "closing": [x["name"] for x in c.get("seats_to_close") or []]}


def remove_member(db, device_id: str) -> bool:
    c = info(db)
    m = (c.get("members") or {}).pop(device_id, None)
    if not m:
        return False
    c.setdefault("removed", {})[device_id] = {"token": m["token"], "name": m.get("name", ""), "at": time.time()}
    if m.get("seat_code"):
        c["closed_seats"] = sorted({*(c.get("closed_seats") or []), m["seat_code"]})
    _save(db, c)
    return True


async def close_seat(db, device_id: str, keep: bool = False) -> dict:
    """The manager removes someone. They're off the team at once; then the website closes their seat: deleted (the bill
    gets smaller), or kept with a new code for the next person. Without internet it's done later by itself."""
    c = info(db)
    m = (c.get("members") or {}).get(device_id)
    if c.get("role") != "owner" or not m:
        raise ValueError("That person isn't on your team.")
    name, code = m.get("name") or "They", m.get("seat_code") or ""
    remove_member(db, device_id)
    if not code:
        return {"message": f"{name} is off the team. I don't know their seat code yet, so their seat is still open."}
    return await _finish_close(db, name, code, keep)


async def _finish_close(db, name: str, code: str, keep: bool) -> dict:
    c = info(db)
    todo = [x for x in c.get("seats_to_close") or [] if x["code"] != code]
    try:
        status, data = await SEAT_WEBSITE({"action": "replace" if keep else "delete", "code": code,
                                           "manager_code": c.get("seat_code") or "", "device": device_id(db)})
    except Exception:  # noqa: BLE001
        status, data = 0, {}
    done = status == 200 and data.get("ok")
    if not done and (status == 0 or status >= 500):
        todo.append({"name": name, "code": code, "keep": keep})
    c = info(db)
    c["seats_to_close"] = todo
    _save(db, c)
    if not done:
        return {"message": f"{name} is off the team. " + ("I couldn't reach roxxe.online, so I'll close the seat as soon as I can." if status == 0 or status >= 500 else
                (data.get("error") or "The website couldn't close their seat."))}
    if keep:
        return {"message": f"{name} is off the team. Here's the new code for the next person.", "new_code": data.get("new_code") or ""}
    return {"message": f"{name} is off the team and their seat is deleted." + (" Your bill is one seat smaller from the next charge." if data.get("billed") else "")}


async def finish_closing(db) -> None:
    """Seats that couldn't be closed without internet: try again."""
    for x in list(info(db).get("seats_to_close") or []):
        out = await _finish_close(db, x["name"], x["code"], bool(x.get("keep")))
        if out.get("new_code"):
            c = info(db)
            c["new_codes"] = [*(c.get("new_codes") or []), {"name": x["name"], "code": out["new_code"]}][-20:]
            _save(db, c)


def removed_from_team(db) -> None:
    """Employee: the manager removed this person. The company's knowledge comes off this Mac and Roxxe asks for a new code."""
    from . import companybrain, rulebook

    leave(db)
    db.set_setting(companybrain.CACHE, None)
    db.set_setting(rulebook.PROGRESS, None)
    db.set_setting("seat_closed", True)
    log.info("team: this seat was closed by the manager")


async def seat_still_open(db) -> bool:
    """Employee: only when the manager's Roxxe hasn't answered for a week, ask the website once a day if this seat is
    still open. Only the code and this computer's scrambled id are sent. No clear answer means it is."""
    c, now = info(db), time.time()
    if c.get("role") != "employee" or not c.get("seat_code") or now - float(c.get("last_report") or c.get("seat_at") or now) < 7 * 86400 \
            or now - float(c.get("seat_asked") or 0) < 86400:
        return True
    c["seat_asked"] = now
    _save(db, c)
    try:
        status, data = await SEAT_WEBSITE({"action": "check", "code": c["seat_code"], "device": device_id(db)})
    except Exception:  # noqa: BLE001
        return True
    return not (status == 200 and data.get("open") is False)


def local_ip() -> str:
    """This computer's address on the office network (no data is sent: a UDP 'connect' only picks the route)."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))
            return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"


def team_app(db_getter):
    """The small team door the owner's Roxxe opens on the office Wi-Fi: join, report, the Team Hub, the owner's phone."""
    from fastapi import FastAPI, Request
    from fastapi.responses import JSONResponse

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    @app.post("/team/join")
    async def join(request: Request):
        body = await _body(request)
        code, out = owner_join(db_getter(), request.client.host if request.client else "?", body)
        return JSONResponse(out, status_code=code)

    @app.post("/team/ask")
    async def ask_door(request: Request):  # a new person on this Wi-Fi asks for an invite
        from . import nearby
        body = await _body(request)
        code, out = nearby.door(db_getter(), request.client.host if request.client else "?", body)
        return JSONResponse(out, status_code=code)

    @app.post("/team/left")
    async def left_door(request: Request):  # someone on the team started Roxxe over
        from . import startover
        body = await _body(request)
        code, out = startover.door(db_getter(), request.headers.get("authorization", ""), body)
        return JSONResponse(out, status_code=code)

    @app.post("/team/report")
    async def report(request: Request):
        body = await _body(request)
        code, out = owner_report(db_getter(), request.headers.get("authorization", ""), body)
        return JSONResponse(out, status_code=code)

    @app.post("/team/brain")
    async def brain_door(request: Request):
        from . import companybrain
        body = await _body(request)
        code, out = companybrain.door(db_getter(), request.headers.get("authorization", ""), body)
        return JSONResponse(out, status_code=code)

    @app.post("/team/hub")
    async def hub_door(request: Request):
        from . import hub
        body = await _body(request)
        code, out = hub.door(db_getter(), request.headers.get("authorization", ""), body)
        return JSONResponse(out, status_code=code)

    # the owner's phone: a small remote page on the office Wi-Fi, paired with a 6-digit code from the computer
    @app.get("/phone")
    async def phone_page():
        from fastapi.responses import HTMLResponse
        from . import phone
        return HTMLResponse(phone.PAGE, headers={"Cache-Control": "no-store"})

    @app.post("/phone/pair")
    async def phone_pair(request: Request):
        from . import hub
        body = await _body(request)
        code, out = hub.phone_pair(db_getter(), request.client.host if request.client else "?", str(body.get("pin", "")),
                                   str(body.get("label", "")))
        return JSONResponse(out, status_code=code)

    @app.post("/phone/api")
    async def phone_api(request: Request):
        from . import hub
        db = db_getter()
        if not hub.phone_ok(db, request.headers.get("authorization", "")):
            return JSONResponse({"detail": "This phone isn't paired."}, status_code=403)
        body = await _body(request)
        if body.get("action") == "view":
            return JSONResponse(hub.phone_view(db))
        code, out = hub.act(db, hub.OWNER, body)
        return JSONResponse(out, status_code=code)

    return app


async def _body(request) -> dict:
    raw = await request.body()
    if len(raw) > 20000:
        return {}
    try:
        got = json.loads(raw or b"{}")
        return got if isinstance(got, dict) else {}
    except ValueError:
        return {}


class TeamServer:
    """Runs the team door and announces it on the Wi-Fi while this Roxxe is a company owner."""

    def __init__(self, db):
        self.db = db
        self.server = None
        self.task = None
        self.zc = None

    @property
    def running(self) -> bool:
        return self.task is not None and not self.task.done()

    async def ensure(self) -> None:
        c = info(self.db)
        if c.get("role") == "owner" and self.running and c.get("join_code") != getattr(self, "announced", None):
            await self.stop()  # the team code changed (a seat code came in): announce the new one
        if c.get("role") == "owner" and not self.running:
            await self.start()
        elif info(self.db).get("role") != "owner" and self.running:
            await self.stop()

    async def start(self) -> None:
        import uvicorn

        config = uvicorn.Config(team_app(lambda: self.db), host="0.0.0.0", port=TEAM_PORT, log_level="warning",
                                log_config=None, access_log=False)
        self.server = uvicorn.Server(config)
        self.task = asyncio.create_task(self.server.serve())
        for _ in range(200):  # really open before telling the Wi-Fi about it (a busy computer can need a few seconds)
            if self.server.started or self.task.done():
                break
            await asyncio.sleep(0.05)
        await self._announce()

    async def _announce(self) -> None:
        try:
            from zeroconf import ServiceInfo
            from zeroconf.asyncio import AsyncZeroconf

            c = info(self.db)
            self.zc = AsyncZeroconf()
            name = re.sub(r"[^A-Za-z0-9 -]", "", c.get("company_name", "Team"))[:40] or "Team"
            self.si = ServiceInfo(SERVICE, f"Roxxe {name} {c['company_id'][:6]}.{SERVICE}",
                                  addresses=[socket.inet_aton(local_ip())], port=TEAM_PORT,
                                  properties={"cid": code_id(c["join_code"]), "v": "1", "name": c.get("company_name", "")[:60],
                                              "by": (c.get("your_name") or "").split(" ")[0][:30]})  # whose it is, when two have the same name
            await self.zc.async_register_service(self.si)
            self.announced = c["join_code"]
        except Exception:  # noqa: BLE001
            log.warning("team: couldn't announce on the network (employees can type the address instead)",
                        exc_info=True)

    async def stop(self) -> None:
        if self.zc:
            try:
                await self.zc.async_unregister_all_services()
                await self.zc.async_close()
            except Exception:  # noqa: BLE001
                pass
            self.zc = None
        if self.server:
            self.server.should_exit = True
        if self.task:
            try:
                await asyncio.wait_for(self.task, 5)
            except Exception:  # noqa: BLE001
                self.task.cancel()
        self.server = self.task = None


# ------------------------------------------------------------------------------------------- the employee's side
async def find_owner(code: str, seconds: float = 4.0) -> str | None:
    """Look on the office Wi-Fi for the company with this join code. Returns "ip:port" or None."""
    try:
        from zeroconf import ServiceStateChange
        from zeroconf.asyncio import AsyncServiceBrowser, AsyncServiceInfo, AsyncZeroconf
    except Exception:  # noqa: BLE001
        return None
    want, names = code_id(code), []
    azc = AsyncZeroconf()

    def on_change(zeroconf, service_type, name, state_change):
        if state_change is ServiceStateChange.Added:
            names.append(name)
    browser = AsyncServiceBrowser(azc.zeroconf, [SERVICE], handlers=[on_change])
    try:
        deadline = time.time() + seconds
        seen = 0
        while time.time() < deadline:
            await asyncio.sleep(0.3)
            for name in names[seen:]:
                si = AsyncServiceInfo(SERVICE, name)
                if await si.async_request(azc.zeroconf, 1500):
                    props = {k.decode(): (v or b"").decode() for k, v in (si.properties or {}).items()}
                    if props.get("cid") == want and si.parsed_addresses():
                        return f"{si.parsed_addresses()[0]}:{si.port}"
            seen = len(names)
        return None
    finally:
        await browser.async_cancel()
        await azc.async_close()


async def owner_post(db, path: str, body: dict, auth: bool = True, timeout: float = 8) -> tuple[int, dict]:
    """Employee: one request to the manager's Roxxe. The office Wi-Fi first; when that can't reach it (working from
    home), the team's private, locked mailbox (teamrelay.py). Raises ConnectionError when neither works."""
    import httpx

    from . import teamrelay

    c = info(db)
    headers = {"Authorization": f"Bearer {c['token']}"} if auth and c.get("token") else {}
    addr = c.get("owner_address") or ""
    wifi_first = c.get("via") != "relay" or time.time() - float(c.get("via_at") or 0) > 600  # back in the office?
    if addr and wifi_first:
        try:
            async with httpx.AsyncClient(timeout=min(timeout, 6)) as client:
                r = await client.post(f"http://{addr}{path}", json=body, headers=headers)
            _note_via(db, "wifi")
            return r.status_code, (r.json() if r.content else {})
        except Exception:  # noqa: BLE001
            pass
    try:
        code, data = await teamrelay.ask(c["join_code"], path, body, headers, timeout=max(timeout, 45))
    except Exception as exc:  # noqa: BLE001
        raise ConnectionError(str(exc)) from exc
    if code == 504:
        raise ConnectionError(data.get("detail", ""))
    _note_via(db, "relay")
    return code, data


def _note_via(db, via: str) -> None:
    c = info(db)
    if c.get("via") != via or time.time() - float(c.get("via_at") or 0) > 300:
        c.update(via=via, via_at=time.time())
        _save(db, c)


async def join(db, address: str | None = None) -> tuple[bool, str]:
    """Employee: find the owner's Roxxe (or use the typed address) and join the team."""
    import httpx

    c = info(db)
    if c.get("role") != "employee":
        return False, "Set up as an employee first."
    addr = (address or "").strip() or c.get("owner_address") or await find_owner(c["join_code"])
    ask = {"code": c["join_code"], "name": c["your_name"], "job_role": c.get("job_role"), "seat_code": c.get("seat_code") or ""}
    via = "wifi"
    try:
        if not addr:
            raise ConnectionError("not on this Wi-Fi")
        if ":" not in addr:
            addr += f":{TEAM_PORT}"
        async with httpx.AsyncClient(timeout=8) as client:
            r = await client.post(f"http://{addr}/team/join", json=ask)
        status, data = r.status_code, r.json()
    except Exception as exc:  # noqa: BLE001
        from . import teamrelay  # not on the office Wi-Fi: try the team's private mailbox (Remote employees)
        log.info("team join on the Wi-Fi failed (%s): trying the remote mailbox", exc)
        try:
            status, data = await teamrelay.ask(c["join_code"], "/team/join", ask, timeout=45)
            via = "relay"
        except Exception:  # noqa: BLE001
            status, data = 504, {}
        if status == 504:
            c["last_error"] = "Couldn't find your company's Roxxe."
            _save(db, c)
            return False, ("I couldn't find your company's Roxxe. On the office Wi-Fi, make sure your manager's Roxxe is "
                           "open. Working from somewhere else? Ask your manager to turn on Remote employees in My Company.")
    if status != 200:
        c["last_error"] = data.get("detail", "Joining failed.")
        _save(db, c)
        return False, c["last_error"]
    c.update({"joined": True, "owner_address": addr if via == "wifi" else (c.get("owner_address") or ""),
              "device_id": data["device_id"], "token": data["token"], "via": via, "via_at": time.time(),
              "company_name": data["company_name"], "company_id": data["company_id"], "last_error": ""})
    _save(db, c)
    await report(db, force=True)
    return True, f"You're on the {data['company_name']} team."


_last_sent: dict[str, str] = {}


async def report(db, force: bool = False) -> bool:
    """Employee: send training results to the owner's Roxxe when they've changed (or force)."""
    c = info(db)
    if c.get("role") != "employee" or not c.get("joined"):
        return False
    body = {"device_id": c["device_id"], "name": c["your_name"], "progress": progress(db),
            "license_file": license_file(db), "seat_code": c.get("seat_code") or ""}
    digest = hashlib.sha256(_canon(body)).hexdigest()
    if not force and _last_sent.get("d") == digest:
        return True
    try:
        status, got = await owner_post(db, "/team/report", body)
        if status == 410 and hmac.compare_digest(sign(c["token"], {"removed": c["device_id"]}), str(got.get("sig") or "")):
            removed_from_team(db)
            return False
        ok = status == 200
    except Exception:  # noqa: BLE001
        ok = False
    c = info(db)
    if ok:
        _last_sent["d"] = digest
        c.update({"last_report": time.time(), "last_error": ""})
    else:
        c["last_error"] = "Couldn't reach your company's Roxxe (results are sent when it's back)."
        # working remotely, a check-in every minute through the mailbox is too much: every 5 minutes is enough
    _save(db, c)
    return ok


def reminder(db, now: float | None = None) -> dict | None:
    """A renewal reminder card, once a day, when this person's license expires within 30 days (or has expired)."""
    from . import ailicense

    lic = (db.get_setting(ailicense.KEY, None) or {}).get("license")
    if not lic:
        return None
    now = now or time.time()
    days = int((lic["expires"] - now) // 86400)
    today = time.strftime("%Y-%m-%d", time.localtime(now))
    if days > EXPIRING_DAYS or db.get_setting("license_reminded", "") == today:
        return None
    db.set_setting("license_reminded", today)
    say = ("Your AI License has expired. Renew it to stay certified?" if days < 0 else
           f"Your AI License expires in {days} day{'s' if days != 1 else ''}. Renew it now? It's a quick test.")
    return {"kind": "license", "say": say, "label": "Renew it", "question": "renew my AI license"}


async def loop(services) -> None:
    """Keeps the team link going: the owner's door open, employees' results sent, renewal reminders."""
    db = services.db
    server = getattr(services, "team_server", None)
    n = 0
    while True:
        try:
            if server:
                await server.ensure()
            from . import startover
            await startover.say_goodbye(services.cfg.data_dir.parent)
            c = info(db)
            if c.get("role") == "owner" and c.get("seats_to_close") and n % 60 == 0:
                await finish_closing(db)
            if c.get("role") == "employee" and n % 60 == 5 and not await seat_still_open(db):
                removed_from_team(db)
                c = info(db)
            remote = c.get("via") == "relay"  # working from home: through the mailbox, less often
            if c.get("role") == "employee":
                if not c.get("joined") and n % 30 == 0:
                    await join(db)
                elif c.get("joined") and n % (30 if remote else 3) == 0:
                    await report(db, force=remote or n % 6 == 0)  # a check-in every minute, so the owner sees who's online
            if c.get("role") == "owner" or (c.get("joined") and (not remote or n % 6 == 0)):
                from . import hub
                await hub.check(services)  # pop-up cards for new announcements, tasks, messages
            if c.get("role") == "employee" and c.get("joined") and n % 30 == 1:
                from . import companybrain
                await companybrain.sync(db)  # a fresh copy of the Company Brain every 5 minutes
            if c.get("role") == "owner" and getattr(services, "orchestrator", None):
                from . import companystudy
                if companystudy.due(services.orchestrator):  # one small piece of studying, when it's in nobody's way
                    services.orchestrator._spawn(companystudy.step(services.orchestrator))
            from . import teamcoach
            card = reminder(db) or teamcoach.cards(db)  # renewal reminders, the owner's Monday report, a welcome tour
            if card and getattr(services, "memory", None) and getattr(services.memory, "suggest", None):
                await services.memory.suggest(card)
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001
            log.warning("team loop", exc_info=True)
        n += 1
        await asyncio.sleep(10)




def journey(db) -> dict:
    """The owner's checklist, from setup to an AI-Certified Business, and whether the company is certified."""
    c = info(db)
    view = team_view(db)
    people = view["people"]
    staff = [p for p in people if not p.get("you")]
    licensed = [p for p in staff if p["status"] in ("licensed", "expiring")]  # managers don't take the course
    steps = [
        {"key": "setup", "title": "Set up your company", "done": True},
        {"key": "invite", "title": "Invite your team", "done": bool(staff),
         "note": f"{len(staff)} joined" if staff else ("Open Roxxe on their computer, then press Invite people"
                                                       if c.get("seat") else "Share your join code")},
        {"key": "team", "title": "Everyone licensed", "done": bool(staff) and len(licensed) == len(staff),
         "note": f"{len(licensed)} of {len(staff)} licensed"},
    ]
    certified = all(s["done"] for s in steps)
    if certified and not c.get("certified_at"):
        c["certified_at"] = time.time()
        c["certified_number"] = f"RXB-{time.strftime('%Y')}-{secrets.randbelow(10 ** 6):06d}"
        _save(db, c)
    elif not certified and c.get("certified_at"):
        c.pop("certified_at", None)  # someone's license lapsed or a new person joined: certified again once they're done
        _save(db, c)
    return {"steps": steps, "certified": certified, "certified_at": c.get("certified_at"),
            "certified_number": c.get("certified_number"),
            "licensed": len(licensed), "people": len(staff)}


def company_certificate_html(db) -> str:
    import html as _h
    from datetime import datetime

    c, j = info(db), journey(db)
    e = _h.escape
    names = "".join(f"<li>{e(p['name'])}</li>" for p in team_view(db)["people"])
    when = datetime.fromtimestamp(j["certified_at"] or time.time()).strftime("%B %-d, %Y")
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>AI-Certified Business \u2014 {e(c.get('company_name', ''))}</title>
<style>body{{margin:0;min-height:100vh;display:grid;place-items:center;background:#1d1e20;font-family:-apple-system,"Helvetica Neue",Arial,sans-serif;color:#f3f1ec}}
.c{{width:720px;max-width:92vw;padding:44px 48px;border-radius:24px;box-sizing:border-box;text-align:center;background:linear-gradient(160deg,#141416,#2b261d);border:1px solid rgba(212,178,106,.6);box-shadow:0 30px 80px rgba(0,0,0,.5)}}
.b{{letter-spacing:.3em;font-weight:700;font-size:13px;color:#d4b26a}}h1{{font-size:40px;margin:14px 0 6px;letter-spacing:-.02em}}
.n{{font-size:28px;font-weight:600;margin:18px 0 4px}}.m{{color:#a3a097;font-size:14px;line-height:1.6}}
ul{{list-style:none;padding:0;margin:18px 0;columns:2;color:#d6d3cb;font-size:14px}}li{{padding:2px 0}}
.p{{margin-top:22px}}.p button{{background:#d4b26a;color:#141210;border:0;border-radius:999px;padding:10px 20px;font-size:14px;cursor:pointer}}
@media print{{body{{background:#fff}}.p{{display:none}}}}</style></head><body><div><div class="c">
<div class="b">ROXXE</div><h1>AI-Certified Business</h1>
<div class="n">{e(c.get('company_name', ''))}</div>
<div class="m">Every team member holds a current AI License: trained in safe, effective AI use, privacy rules and fact-checking.<br>
Certified {when} \u00b7 No. {e(j['certified_number'] or '')}</div><ul>{names}</ul>
<div class="m">Certification stays current while every team member's AI License is current.</div></div>
<div class="p" style="text-align:center"><button onclick="window.print()">Print or save as PDF</button></div></div></body></html>
"""


# ---------------------------------------------------------------------------------------------------- first steps
# A short checklist on the chat's start screen. Managers: teach Roxxe the company, then bring in the team.
# Employees: a few small "day one" touchpoints. Each step ticks itself off when it's really done; the person can
# also hide the whole card. Nothing here is sent anywhere.
FIRST_STEPS = "first_steps"


def _seen(db) -> dict:
    return dict(db.get_setting(FIRST_STEPS, None) or {})


def mark_step(db, key: str) -> dict:
    """Remember a touchpoint that can't be checked any other way (read the rules, said hello) or hide the card."""
    s = _seen(db)
    if key == "show":  # bring the card back (Help > "Show the getting-started checklist")
        s.pop("hidden", None)
        db.set_setting(FIRST_STEPS, s)
    elif key in ("hidden", "rules", "hello", "ask"):
        s[key] = time.time()
        db.set_setting(FIRST_STEPS, s)
    return first_steps(db)


def first_steps(db) -> dict:
    c = info(db)
    role, seen = c.get("role"), _seen(db)
    if not role:
        return {"steps": [], "hidden": True}
    try:
        from . import companybrain, rulebook

        fs = companybrain.facts(db, "owner" if role == "owner" else "employee")
        rules_n, mods = len(rulebook.rules(db)), len(rulebook.training(db).get("modules") or [])
        mine = rulebook.my_progress(db)
    except Exception:  # noqa: BLE001
        fs, rules_n, mods, mine = [], 0, 0, {}
    web = sum(1 for f in fs if (f.get("src") or "").startswith("website"))
    if role == "owner":
        staff = [p for p in team_view(db)["people"] if not p.get("you")]
        steps = [
            {"key": "setup", "title": "Set up your company", "done": bool(c.get("setup_done")),
             "note": "Done. Change it any time." if c.get("setup_done")
             else "Your type of business, details and accounts. About 3 minutes.",
             "do": ["Start setup", "panel:setup"]},
            {"key": "website", "title": "Teach Roxxe your website", "done": web > 0,
             "note": f"{web} fact{'' if web == 1 else 's'} from your website" if web else "Roxxe reads only your site and learns the basics.",
             "do": ["Add my website", "panel:brain"]},
            {"key": "rules", "title": "Write down your rules", "done": rules_n > 0,
             "note": f"{rules_n} rule{'' if rules_n == 1 else 's'}. Roxxe reminds people when something would break one." if rules_n
             else "Prices, refunds, what not to promise. Roxxe gently reminds people.",
             "do": ["Add rules", "panel:rules"]},
            {"key": "training", "title": "Build your training", "done": mods > 0,
             "note": f"{mods} lesson{'' if mods == 1 else 's'} ready for new people" if mods
             else "Paste your handbook or notes; Roxxe turns them into short lessons.",
             "do": ["Build training", "panel:rules"]},
            {"key": "invite", "title": "Bring in your team", "done": bool(staff),
             "note": f"{len(staff)} joined" if staff else "Open Roxxe on their computer, then press Invite people here to add them.",
             "do": ["Invite people", "panel:invite"]},
        ]
    else:
        steps = [
            {"key": "hello", "title": "Say hi to Roxxe", "done": "hello" in seen,
             "note": "Ask it anything: it knows your company.", "do": ["Say hi", "say:Hi Roxxe! What can you help me with at work?"]},
            {"key": "rules", "title": "Read the company rules", "done": "rules" in seen,
             "note": f"{rules_n} short rules from your manager" if rules_n else "Your manager hasn't added any yet.",
             "do": ["Show the rules", "say:What are our company rules?"]},
            {"key": "training", "title": "Start your training", "done": bool(mine) or progress(db).get("lessons_done", 0) > 0,
             "note": "A few minutes a lesson, with two quick questions.",
             "do": ["Start training", "say:start my training" if mods else "say:start my AI license"]},
            {"key": "ask", "title": "Ask a question about work", "done": "ask" in seen,
             "note": "Roxxe shows where each answer came from.", "do": ["Try one", "fill:How do we handle a refund?"]},
        ]
    if role == "employee" and not rules_n:
        steps = [s for s in steps if s["key"] != "rules"]
    done = sum(1 for s in steps if s["done"])
    return {"role": role, "steps": steps, "done": done, "total": len(steps),
            "hidden": "hidden" in seen or done == len(steps)}
