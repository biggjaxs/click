"""Signing in to Roxxe on this Mac with an email and a password.

The seat code says what a person may do (manager or employee). The sign-in keeps other people who use this Mac out of
their Roxxe. It all stays on this Mac: only a scrypt hash of the password is kept (in the encrypted database), nothing is
sent anywhere, so there is no reset email: the seat code sets a new password.
"""
from __future__ import annotations

import hashlib
import hmac
import secrets
import time

from . import team

KEY = "login"
MIN = 8
_misses: list[float] = []
device = None  # Touch ID, set by the Mac app itself (companion/touchid.py); None everywhere else


def _rec(db) -> dict:
    return db.get_setting(KEY, None) or {}


def _hash(password: str, salt: str) -> str:
    return hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1, dklen=32).hex()


def exists(db) -> bool:
    return bool(_rec(db).get("hash"))


def asks(db) -> bool:
    """Ask for the password every time Roxxe opens: yes, unless it was turned off in Settings (owner, Dec 23)."""
    return bool(_rec(db).get("ask", True))


def locked(db) -> bool:
    r = _rec(db)
    return bool(r.get("hash")) and (bool(r.get("locked")) or (asks(db) and not getattr(db, "signed_in", False)))


def wanted(db) -> bool:
    """Show "Create your sign-in": the seat is in, there's no password yet, and they haven't said "Not now"."""
    from . import business

    return business.is_on(db) and bool(team.info(db).get("seat_code")) and not exists(db) and not _rec(db).get("later")


def view(db) -> dict:
    return {"login": exists(db), "locked": locked(db), "wants_login": wanted(db), "ask_every_time": asks(db),
            "touch_name": device.name if device and device.available() else "", "touch": bool(_rec(db).get("touch"))}


def _check_new(password: str) -> str:
    p = str(password or "")
    if len(p) < MIN:
        raise ValueError(f"Use at least {MIN} characters for your password.")
    if len(p) > 200:
        raise ValueError("That password is too long.")
    if len(set(p)) < 3 or p.lower() in ("password", "12345678", "123456789", "password1", "qwertyui", "iloveyou"):
        raise ValueError("That password is too easy to guess. Try a few words together.")
    return p


def _set(db, password: str, **more) -> None:
    salt = secrets.token_hex(16)
    r = {**_rec(db), "salt": salt, "hash": _hash(password, salt), "locked": False, **more}
    r.pop("later", None)
    db.set_setting(KEY, r)
    db.signed_in = True  # until Roxxe closes ("ask every time Roxxe opens")


def create(db, email: str, password: str) -> None:
    from . import feedback

    if exists(db):
        raise ValueError("There's already a sign-in on this Mac.")
    if not str(email or "").strip():
        raise ValueError("Type your email first.")
    p = _check_new(password)
    feedback.update_account(db, email=email)  # also checks that it looks like an email address
    _set(db, p)


def later(db) -> None:
    db.set_setting(KEY, {**_rec(db), "later": time.time()})


def _tries() -> None:
    _misses[:] = [t for t in _misses if time.time() - t < 300]
    if len(_misses) >= 8:
        raise ValueError("Too many tries. Wait 5 minutes, then try again.")


def _right(db, password: str) -> bool:
    r = _rec(db)
    return bool(r.get("hash")) and hmac.compare_digest(_hash(str(password or "")[:200], r["salt"]), r["hash"])


def sign_in(db, email: str, password: str) -> None:
    from . import feedback

    _tries()
    same = str(email or "").strip().lower() == (feedback.account(db)["email"] or "").lower()
    if not (_right(db, password) and same):
        _misses.append(time.time())
        raise ValueError("That email or password isn't right.")
    _misses.clear()
    db.set_setting(KEY, {**_rec(db), "locked": False})
    db.signed_in = True  # until Roxxe closes ("ask every time Roxxe opens")


def unlock(db, password: str) -> None:
    """The password on the opening screen (this Mac already knows whose Roxxe it is, so no email)."""
    _tries()
    if not _right(db, password):
        _misses.append(time.time())
        raise ValueError("That password isn't right.")
    _misses.clear()
    db.set_setting(KEY, {**_rec(db), "locked": False})
    db.signed_in = True


def sign_out(db) -> None:
    db.set_setting(KEY, {**_rec(db), "locked": True})
    db.signed_in = False


def change(db, old: str, new: str) -> None:
    _tries()
    if not _right(db, old):
        _misses.append(time.time())
        raise ValueError("Your current password isn't right.")
    _set(db, _check_new(new))


def reset(db, code: str, new: str) -> None:
    """Forgot the password: the seat code (from the website or the manager) sets a new one."""
    _tries()
    have = team.normalize_seat(str(team.info(db).get("seat_code") or ""))
    if not have or not hmac.compare_digest(team.normalize_seat(str(code or "")).encode(), have.encode()):
        _misses.append(time.time())
        raise ValueError("That isn't the seat code for this Roxxe.")
    _set(db, _check_new(new))
    db.set_setting(KEY, {k: v for k, v in _rec(db).items() if k != "touch"})  # a new start: turn Touch ID on again yourself
    _misses.clear()


def set_touch(db, on: bool) -> None:
    """Touch ID on the opening screen. Turning it on asks for the finger, and remembers which fingerprints this Mac has."""
    if not on:
        db.set_setting(KEY, {k: v for k, v in _rec(db).items() if k != "touch"})
        return
    if not exists(db):
        raise ValueError("Create your password first. Touch ID is a quicker way in, and the password is the backup.")
    if not device or not device.available():
        raise ValueError("Touch ID isn't set up on this computer.")
    mark = device.state()
    if not mark:
        raise ValueError("Touch ID can't be used right now. Open the lid of your Mac, then try again.")
    if not device.prove():
        raise ValueError("Touch ID wasn't confirmed, so it's still off.")
    db.set_setting(KEY, {**_rec(db), "touch": mark})


def touch_ready(db) -> bool:
    """May the opening screen offer Touch ID? Not after signing out, and not if the Mac's fingerprints changed since."""
    r = _rec(db)
    return bool(device and r.get("hash") and r.get("touch") and not r.get("locked") and hmac.compare_digest(str(r["touch"]), device.state()))


def unlock_with_touch(db) -> bool:
    """Called by the Mac app right after macOS said yes. There is no web address for this on purpose: no page can ask."""
    if not touch_ready(db):
        return False
    db.signed_in = True
    return True


def ask_every_time(db, on: bool) -> None:
    db.set_setting(KEY, {**_rec(db), "ask": bool(on)})
    db.signed_in = True  # until Roxxe closes ("ask every time Roxxe opens")
