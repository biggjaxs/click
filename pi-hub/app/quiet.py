"""Is Roxxe in light mode right now (a call is on, or the Mac is too hot)? The Mac app decides (companion/callmode.py);
the hub asks here before starting work nobody is waiting for. Always False when the hub runs on its own computer."""
from __future__ import annotations


def light() -> bool:
    try:
        from companion import callmode

        return callmode.active()
    except Exception:  # noqa: BLE001 - no Mac app in this process
        return False
