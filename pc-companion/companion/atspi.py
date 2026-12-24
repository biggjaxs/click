"""Reading buttons, boxes and menus on Linux, through the desktop's own accessibility service (AT-SPI), the way screen readers do.
What's typed in a box is never asked for: only its name, kind and place."""
from __future__ import annotations

import logging
import threading
import time

from .platforms.base import Element, Rect

log = logging.getLogger("click.atspi")
_lock = threading.RLock()
_bus = None
_quiet_until = 0.0
_panel: tuple[float, list] = (0.0, [])

A = "org.a11y.atspi.Accessible"
FOCUSED, SENSITIVE, SHOWING = 12, 24, 25
ROLES = {"push button": "Button", "button": "Button", "toggle button": "Button", "push button menu": "Button", "entry": "TextField", "text": "TextArea",
         "password text": "TextField", "check box": "CheckBox", "switch": "CheckBox", "radio button": "RadioButton", "combo box": "ComboBox", "menu": "Menu",
         "menu item": "MenuItem", "check menu item": "MenuItem", "radio menu item": "MenuItem", "page tab": "Tab", "link": "Link", "icon": "Icon",
         "list item": "ListItem", "table cell": "Cell", "tree item": "Row", "label": "Text", "heading": "Text", "slider": "Slider",
         "spin button": "TextField", "document web": "Document"}
KEEP_UNNAMED = {"TextField", "TextArea", "Button", "CheckBox", "ComboBox"}
PANELS = ("plasmashell", "gnome-shell", "cinnamon", "xfce4-panel", "mate-panel", "budgie-panel", "lxqt-panel", "ubuntu-dock", "plank", "wrapper")


class Bus:
    """One quiet line to the accessibility service."""

    def __init__(self):
        from jeepney.bus import get_connectable_addresses
        from jeepney.io.blocking import DBusConnection, open_dbus_connection, prep_socket

        with open_dbus_connection(bus="SESSION") as s:
            self.conn = s
            addr = self.call("org.a11y.Bus", "/org/a11y/bus", "org.a11y.Bus", "GetAddress")[0]
            try:  # apps only describe their buttons once something says it's reading them
                self.call("org.a11y.Bus", "/org/a11y/bus", "org.freedesktop.DBus.Properties", "Set", "ssv", ("org.a11y.Status", "IsEnabled", ("b", True)))
            except Exception:  # noqa: BLE001
                pass
        self.conn = DBusConnection(prep_socket(next(iter(get_connectable_addresses(addr)))))

    def call(self, dest: str, path: str, iface: str, member: str, sig: str | None = None, args: tuple = (), timeout: float = 0.7):
        from jeepney import DBusAddress, MessageType, new_method_call

        r = self.conn.send_and_get_reply(new_method_call(DBusAddress(path, bus_name=dest, interface=iface), member, sig, args), timeout=timeout)
        if r.header.message_type == MessageType.error:
            raise OSError(str(r.body)[:120])
        return r.body


def bus():
    global _bus, _quiet_until
    if _bus is None:
        if time.monotonic() < _quiet_until:
            return None
        try:
            _bus = Bus()
        except Exception as exc:  # noqa: BLE001 - this desktop doesn't have it
            log.info("no accessibility service here: %s", exc)
            _quiet_until = time.monotonic() + 60
    return _bus


def _drop() -> None:
    global _bus
    _bus = None


def _children(b, ref) -> list:
    return [tuple(c) for c in b.call(ref[0], ref[1], A, "GetChildren")[0]]


def _name(b, ref) -> str:
    return str(b.call(ref[0], ref[1], "org.freedesktop.DBus.Properties", "Get", "ss", (A, "Name"))[0][1] or "")


def _states(b, ref) -> int:
    bits = b.call(ref[0], ref[1], A, "GetState")[0]
    return sum(int(v) << (32 * i) for i, v in enumerate(bits))


def _rect(b, ref) -> Rect | None:
    x, y, w, h = b.call(ref[0], ref[1], "org.a11y.atspi.Component", "GetExtents", "u", (0,))[0]
    return Rect(int(x), int(y), int(w), int(h)) if w > 1 and h > 1 else None


def apps(b) -> list:
    return _children(b, ("org.a11y.atspi.Registry", "/org/a11y/atspi/accessible/root"))


def walk(b, root, title: str, limit: int, seconds: float) -> list[Element]:
    """Every visible, named control under `root`, top first, within a time limit."""
    out, stack, stop = [], [(root, 0)], time.monotonic() + seconds
    while stack and len(out) < limit and time.monotonic() < stop:
        ref, depth = stack.pop()
        try:
            st = _states(b, ref)
            if depth and not st >> SHOWING & 1:
                continue  # a closed menu or another tab: nothing in it can be seen
            if depth:
                role = str(b.call(ref[0], ref[1], A, "GetRoleName")[0])
                kind = ROLES.get(role)
                if kind:
                    name, r = _name(b, ref).strip(), _rect(b, ref)
                    if r and (name or kind in KEEP_UNNAMED):
                        out.append(Element(name=name[:120], role=kind, rect=r, is_password=role == "password text", enabled=bool(st >> SENSITIVE & 1),
                                           window_title=title, extra={"focused": True} if st >> FOCUSED & 1 else {}))
            if depth < 30:
                stack += [(c, depth + 1) for c in reversed(_children(b, ref)[:200])]
        except OSError:
            continue  # it closed meanwhile
    return out


def window_elements(window, limit: int = 300, seconds: float = 1.2) -> list[Element]:
    with _lock:
        b = bus()
        if b is None:
            return []
        try:
            for app in apps(b):
                try:
                    pid = b.call("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "GetConnectionUnixProcessID", "s", (app[0],))[0]
                    if int(pid) != window.pid:
                        continue
                    frames = _children(b, app)
                    named = [f for f in frames if _name(b, f) == window.title]
                except OSError:
                    continue
                for f in named or (frames if len(frames) == 1 else []):
                    return walk(b, f, window.title, limit, seconds)
        except Exception:  # noqa: BLE001 - the service restarted
            log.debug("couldn't read the window", exc_info=True)
            _drop()
        return []


def panel_elements() -> list[Element]:
    """What's on the desktop's panels: the apps menu, open apps, network, sound, clock..."""
    global _panel
    with _lock:
        if time.monotonic() - _panel[0] < 5:
            return list(_panel[1])
        b, out = bus(), []
        if b is not None:
            try:
                for app in apps(b):
                    try:
                        if _name(b, app).lower() in PANELS:
                            out += [e for e in walk(b, app, "Panel", 80, 0.8) if e.name and e.role != "Text"]
                    except OSError:
                        continue
            except Exception:  # noqa: BLE001
                log.debug("couldn't read the panel", exc_info=True)
                _drop()
        _panel = (time.monotonic(), out)
        return list(out)
