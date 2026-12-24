"""Touch ID for Roxxe's opening screen (Mac).

macOS does all the checking: Roxxe never sees a fingerprint, it's only told yes or no. The password always works too.
`state()` is macOS's own mark for the set of fingerprints on this Mac: if someone adds or removes a finger after Touch ID
was turned on, the mark changes and Roxxe asks for the password again.
"""
from __future__ import annotations

import hashlib
import logging
import sys
import threading
import warnings

log = logging.getLogger("roxxe.touchid")
BIOMETRICS = 1        # only a finger: never "or this Mac's password"
NOT_NOW = (-4, -8)    # the lid is closed, or too many wrong fingers: there is a sensor, it just can't be used right now
_cls = None


def _context():
    global _cls
    if sys.platform != "darwin":
        return None
    if _cls is None:
        import objc

        objc.registerMetaDataForSelector(b"LAContext", b"canEvaluatePolicy:error:", {"arguments": {3: {"type": b"o^@"}}})
        objc.registerMetaDataForSelector(b"LAContext", b"evaluatePolicy:localizedReason:reply:", {"arguments": {4: {
            "callable": {"retval": {"type": b"v"}, "arguments": {0: {"type": b"^v"}, 1: {"type": b"Z"}, 2: {"type": b"@"}}}}}})
        found: dict = {}
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            objc.loadBundle("LocalAuthentication", found, "/System/Library/Frameworks/LocalAuthentication.framework")
        _cls = found["LAContext"]
    return _cls.alloc().init()


def _can(ctx) -> tuple[bool, int]:
    ok, err = ctx.canEvaluatePolicy_error_(BIOMETRICS, None)
    return bool(ok), int(err.code()) if err is not None else 0


def available() -> bool:
    """This Mac has Touch ID with a finger set up (even if the lid is closed right now)."""
    try:
        ctx = _context()
        if ctx is None:
            return False
        ok, code = _can(ctx)
        return ok or (code in NOT_NOW and int(ctx.biometryType()) == 1)
    except Exception as exc:  # noqa: BLE001
        log.info("Touch ID isn't available: %s", exc)
        return False


def state() -> str:
    """The mark for the fingerprints on this Mac, "" when Touch ID can't be used right now."""
    try:
        ctx = _context()
        if ctx is None or not _can(ctx)[0]:
            return ""
        mark = ctx.evaluatedPolicyDomainState()
        return hashlib.sha256(bytes(mark)).hexdigest() if mark is not None else ""
    except Exception:  # noqa: BLE001
        return ""


class Ask:
    """One Touch ID question. wait() gives True only when macOS says the finger is right; cancel() takes it off the screen."""

    def __init__(self, reason: str):
        self.reason, self.ctx, self.ok, self._over = reason, None, False, threading.Event()

    def wait(self, timeout: float = 60) -> bool:
        try:
            self.ctx = _context()
            if self.ctx is None or self._over.is_set():
                return False
            self.ctx.setLocalizedFallbackTitle_("")  # no "Enter Password" button: Roxxe's own field is right there

            def reply(ok, _err):
                self.ok = bool(ok)
                self._over.set()
            self.ctx.evaluatePolicy_localizedReason_reply_(BIOMETRICS, self.reason, reply)
            if not self._over.wait(timeout):
                self.cancel()
                return False
            return self.ok
        except Exception as exc:  # noqa: BLE001
            log.info("Touch ID didn't work: %s", exc)
            return False

    def cancel(self) -> None:
        self._over.set()
        try:
            if self.ctx is not None:
                self.ctx.invalidate()
        except Exception:  # noqa: BLE001
            pass


class Device:
    """What the hub's login.py gets, so Settings can turn Touch ID on (that asks for the finger too)."""
    name = "Touch ID"

    def available(self) -> bool:
        return available()

    def state(self) -> str:
        return state()

    def prove(self) -> bool:
        return Ask("turn on Touch ID for Roxxe").wait()
