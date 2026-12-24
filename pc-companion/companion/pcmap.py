"""Where things are on a Windows or Linux screen (macmap.py is the Mac's). The words live in click_protocol/places.py; this
finds the spot: the real button when the computer shows it, else where it always is on that desktop."""
from __future__ import annotations

import re
from dataclasses import dataclass

from click_protocol import places

from .platforms import Element, Rect

_SYSTEM = [re.compile(b, re.I) for k, (_, b, _) in places.SPOTS.items()
           if b and k not in ("files", "settings", "app store", "close button", "minimize button", "maximize button", "task manager", "trash", "shut down")]


def is_system_button(name: str) -> bool:
    """Start, search, Wi-Fi, sound, the clock...: part of the desktop, not one of your apps."""
    return any(p.search(name or "") for p in _SYSTEM)


def app_label(name: str) -> str:
    """"Google Chrome - 2 running windows pinned" -> "Google Chrome"."""
    return re.sub(r"(?:\s+-\s+\d+\s+running\s+windows?)?(?:\s+pinned)?$", "", name or "", flags=re.I).strip() or name


@dataclass
class PcGeometry:
    look: str                    # win11, win10, ubuntu, gnome, kde...
    screen: Rect
    bar: Rect | None = None      # the taskbar, panel or dock
    window: Rect | None = None   # the front window
    window_app: str = ""


def spot_rect(where: str, g: PcGeometry) -> Rect | None:
    """Where this always is on this desktop, or None when it depends (then Roxxe says where instead of pointing wrong)."""
    s, b = g.screen, g.bar
    if where.startswith("top"):  # GNOME's bar along the top
        w = {"top": s.w, "topleft": 90, "topmiddle": 150, "topright": 110}[where]
        return Rect({"topright": s.x + s.w - w, "topmiddle": s.x + (s.w - w) // 2}.get(where, s.x), s.y, w, 28)
    if where.startswith("win:"):
        if not g.window:
            return None
        n = {"close": 1, "full": 2, "min": 3}[where[4:]]
        if g.look == "gnome" and n > 1:
            return None
        step, h = (46, 32) if g.look.startswith("win") else (34, 34)
        return Rect(g.window.x + g.window.w - step * n, g.window.y, step, h)
    if not b:
        return None
    across = b.w >= b.h
    long, thick = (b.w, b.h) if across else (b.h, b.w)

    def part(start: float, size: float) -> Rect:
        a, z = int(max(0, start)), int(min(size, long))
        return Rect(b.x + a, b.y, z, b.h) if across else Rect(b.x, b.y + a, b.w, z)

    if where == "bar":
        return b
    if where == "corner":
        return part(long - 12, 12)
    if where == "notes":
        return part(long - 60, 48)
    if where == "clock":
        return part(long - 100, 90)
    if where == "tray":
        return part(long - 220, 110)
    if where in ("apps", "barend"):  # Ubuntu's dock: Show Apps is last, Trash is just before it
        return part(long - thick * (1 if where == "apps" else 2), thick)
    if where == "start" and g.look not in ("win11", "ubuntu", "gnome", "linux"):
        return part(0, thick * 1.2)  # (Windows 11 keeps Start in the middle or on the left: only its real button will do)
    return None


def _named(pattern: str, items: list[Element]) -> Element | None:
    rx = re.compile(pattern, re.I)
    return next((e for e in items if e.name and rx.search(e.name)), None)


def locate(query: str, g: PcGeometry, bar_items: list[Element], desktop: list[Element], window_items) -> Element | None:
    """The thing they asked about, with what to say about it, or None. window_items: gives the front window's own buttons."""
    hit = places.spot(query, g.look)
    if not hit:
        return None
    where = hit["where"]
    if where.startswith("win:"):
        found, area = _named(hit["button"], window_items()), g.window_app or "Window"
    elif where == "desktop":
        found, area = _named(hit["button"], [*desktop, *bar_items]), "Desktop"
    elif where in ("bar", "top"):
        found, area = None, "Taskbar" if g.look.startswith("win") else "Panel"
    else:
        found, area = (_named(hit["button"], bar_items) if hit["button"] else None), "Taskbar" if g.look.startswith("win") else "Panel"
        if found is None and where == "tray":  # Windows 11 has one button for network, sound and battery together
            found = _named(r"quick settings|network|internet access", bar_items)
        if found is None and where == "clock":
            found = _named(places.SPOTS["clock"][1], bar_items)
        if found is None and where == "start":
            found = _named(places.SPOTS["start"][1], bar_items)
    rect = found.rect if found else spot_rect(where, g)
    if rect is None:
        return None
    el = Element(name=hit["key"].capitalize() if hit["key"] != "wi-fi" else "Wi-Fi", role="Landmark", rect=rect, window_title=area)
    el.extra.update(key=hit["key"], note=hit["say"], from_map=found is None)
    return el
