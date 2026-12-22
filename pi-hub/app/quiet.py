"""Is Roxxe in light mode right now (a call is on, or the Mac is too hot)? The Mac app decides (companion/callmode.py);
the hub asks here before starting work nobody is waiting for. Always False when the hub runs on its own computer."""
from __future__ import annotations

from contextlib import contextmanager


def light() -> bool:
    try:
        from companion import callmode

        return callmode.active()
    except Exception:  # noqa: BLE001 - no Mac app in this process
        return False


def calm() -> bool:
    """Light mode, a hot Mac, or nobody at the Mac: background work that uses the AI waits (companion/rest.py)."""
    try:
        from companion import callmode

        return callmode.calm()
    except Exception:  # noqa: BLE001
        return False


def slow() -> bool:
    """The Mac is so hot that macOS runs it at under half speed: the small model answers, and shorter."""
    try:
        from companion import callmode

        return callmode.slow()
    except Exception:  # noqa: BLE001
        return False


def measure() -> None:
    """Look at the Mac's speed now (start-up doesn't wait for the next half-minute check). May take a moment."""
    try:
        from companion import callmode

        callmode.too_hot()
    except Exception:  # noqa: BLE001
        pass


def on_wake(fn) -> None:
    """Called (from another thread) when the models are back in memory after a rest."""
    try:
        from companion import rest

        rest.after_wake = fn
    except Exception:  # noqa: BLE001
        pass


def wake(reason: str = "") -> None:
    """Someone is starting to use Roxxe: get the everyday models back into memory if they were resting."""
    try:
        from companion import rest

        rest.wake(reason)
    except Exception:  # noqa: BLE001 - no Mac app in this process
        pass


def resting() -> bool:
    """Roxxe's models are out of memory because nobody is using it: background work must not load them back."""
    try:
        from companion import rest

        return rest.resting()
    except Exception:  # noqa: BLE001
        return False


def touch() -> None:
    try:
        from companion import rest

        rest.touch()
    except Exception:  # noqa: BLE001
        pass


@contextmanager
def background():
    """AI work nobody is waiting for: it doesn't count as somebody using Roxxe."""
    try:
        from companion import rest
    except Exception:  # noqa: BLE001
        rest = None
    if rest:
        rest.background(True)
    try:
        yield
    finally:
        if rest:
            rest.background(False)
