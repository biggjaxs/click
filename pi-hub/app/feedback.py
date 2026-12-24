"""Feedback and problem reports, and the person's account on this Mac.

- **Rate an answer**: thumbs up or down under each answer; a thumbs down asks what went wrong (wrong, too slow,
  didn't do it...). Kept on this Mac. The manager only ever sees the counts ("92% helpful"), never the chats.
- **Send feedback**: an idea or a problem, in the person's own words. On an employee's Roxxe it can also go to the
  manager (their choice, every time).
- **Report a problem**: a report file for whoever supports this Roxxe: version, Mac, permissions and Roxxe's own
  warnings and errors. Chats, typing and file names are never in it; the person sees the file before sending it.
- **Account**: the person's profile (name, email, job, seat, company, since when) and signing this Mac out.
"""
from __future__ import annotations

import logging
import platform
import re
import time

from click_protocol import pcreminders

from pathlib import Path

from . import team

log = logging.getLogger("click.feedback")
KEY = "feedback"
ACCOUNT = "account"
REASONS = {"wrong": "Wrong or made up", "slow": "Too slow", "didnt": "Didn't do what I asked", "long": "Too long",
           "unclear": "Hard to understand", "other": "Something else"}


def _store(db) -> dict:
    s = db.get_setting(KEY, None) or {}
    s.setdefault("ratings", [])
    s.setdefault("notes", [])
    return s


def rate(db, up: bool, reason: str = "", note: str = "", conv: int | None = None) -> dict:
    s = _store(db)
    s["ratings"] = (s["ratings"] + [{"at": time.time(), "up": bool(up), "reason": reason if reason in REASONS else "",
                                     "note": str(note or "")[:500], "conv": conv}])[-500:]
    db.set_setting(KEY, s)
    return counts(db)


def note(db, kind: str, text: str, to_manager: bool = False) -> dict:
    s = _store(db)
    item = {"at": time.time(), "kind": "problem" if kind == "problem" else "idea", "text": str(text or "").strip()[:4000],
            "to_manager": bool(to_manager)}
    s["notes"] = (s["notes"] + [item])[-200:]
    db.set_setting(KEY, s)
    return item


def counts(db, days: int = 30) -> dict:
    since = time.time() - days * 86400
    rs = [r for r in _store(db)["ratings"] if r["at"] >= since]
    up = sum(1 for r in rs if r["up"])
    why: dict[str, int] = {}
    for r in rs:
        if not r["up"] and r.get("reason"):
            why[r["reason"]] = why.get(r["reason"], 0) + 1
    return {"up": up, "down": len(rs) - up, "helpful": round(100 * up / len(rs)) if rs else None, "why": why}


def view(db) -> dict:
    s = _store(db)
    return {"counts": counts(db), "notes": list(reversed(s["notes"][-30:])), "reasons": REASONS}


# ---------------------------------------------------------------------------------------------------- problem report
_SECRETS = re.compile(r"(?i)(bearer\s+|token[=: ]+|key[=: ]+|password[=: ]+)\S+|[\w.+-]+@[\w-]+\.[\w.]+|\?\S+")


def report_text(db, version: str = "", build: str = "", permissions: dict | None = None, what: str = "") -> str:
    """The problem report: no chats, no typing, no file names; only Roxxe's own warnings and errors."""
    folder = pcreminders.folder()
    c = team.info(db)
    lines = ["Roxxe problem report", "=" * 40, time.strftime("Made %Y-%m-%d %H:%M"),
             f"Roxxe {version or '?'}" + (f" (build {build})" if build else ""),
             ("macOS " + platform.mac_ver()[0] if platform.mac_ver()[0] else platform.platform()) + f" on {platform.machine()}",
             f"Seat: {c.get('seat') or c.get('role') or 'not set up'}", ""]
    if what.strip():
        lines += ["What happened (in their words):", what.strip()[:3000], ""]
    if permissions:
        lines += ["Mac permissions:"] + [f"  {k}: {'on' if v else 'OFF'}" for k, v in permissions.items()] + [""]
    fb = counts(db)
    lines += [f"Answers rated in the last 30 days: {fb['up']} helpful, {fb['down']} not helpful", ""]
    for name in ("companion.log", "crash.log"):
        p = folder / name
        try:
            raw = p.read_text(errors="replace").splitlines()[-4000:]
        except OSError:
            continue
        keep = [ln for ln in raw if re.search(r"\b(WARNING|ERROR|CRITICAL|Traceback|Error:|Exception)\b", ln)
                or ln.startswith(("  File ", "    "))]
        if keep:
            lines += [f"--- {name}: warnings and errors (last {min(len(keep), 250)}) ---"]
            lines += [_SECRETS.sub(lambda m: (m.group(1) or "") + "[hidden]", ln)[:400] for ln in keep[-250:]] + [""]
    return "\n".join(lines)


def save_report(text: str, name: str = "Roxxe problem report") -> Path:
    desk = Path.home() / "Desktop"
    desk = desk if desk.is_dir() else Path.home()
    p = desk / time.strftime(f"{name} %Y-%m-%d %H.%M.%S.txt")
    p.write_text(text, encoding="utf-8")
    return p


# ---------------------------------------------------------------------------------------------------------- account
def account(db) -> dict:
    c = team.info(db)
    a = db.get_setting(ACCOUNT, None) or {}
    name = c.get("your_name") or a.get("name") or ""
    return {"name": name, "email": a.get("email", ""), "job_role": c.get("job_role") or a.get("job_role", ""),
            "company": c.get("company_name") or "", "role": c.get("role") or "",
            "seat": c.get("seat") or ("manager" if c.get("role") == "owner" else "employee" if c.get("role") else ""),
            "seat_code": team.pretty_seat(c["seat_code"]) if c.get("seat_code") else "",
            "since": c.get("seat_at") or a.get("since") or c.get("created_at") or 0,
            "initials": "".join(w[0] for w in name.split()[:2]).upper() or "R",
            "signed_in": bool(c.get("seat_code")) or not team.needs_seat(db)}


def update_account(db, name: str | None = None, email: str | None = None, job_role: str | None = None) -> dict:
    a = db.get_setting(ACCOUNT, None) or {}
    c = team.info(db)
    if name is not None and name.strip():
        a["name"] = name.strip()[:60]
        if c.get("role"):
            c["your_name"] = a["name"]
    if email is not None:
        e = email.strip()[:120]
        if e and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", e):
            raise ValueError("That email address doesn't look right.")
        if not e and (db.get_setting("login", None) or {}).get("hash"):
            raise ValueError("You sign in with this email, so it can't be empty.")
        a["email"] = e
    if job_role is not None and job_role.strip() and c.get("role") == "employee":
        c["job_role"] = job_role.strip()[:60]
    a.setdefault("since", time.time())
    db.set_setting(ACCOUNT, a)
    if c.get("role"):
        team._save(db, c)
    return account(db)


def sign_out(db) -> None:
    """This Mac asks for the seat code again. Everything else stays (memory, company, chats), so signing back in
    with the same code picks up where it left off."""
    c = team.info(db)
    for k in ("seat_code", "seat_at"):
        c.pop(k, None)
    team._save(db, c)
