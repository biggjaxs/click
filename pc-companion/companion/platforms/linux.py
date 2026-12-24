"""Linux: windows through X11's own list. On Wayland other apps' windows are hidden from every app, so the lists stay empty."""
from __future__ import annotations

import logging
import threading

from .base import Element, Platform, Rect, Window

log = logging.getLogger("click.platform.linux")
_lock = threading.RLock()  # one conversation with the X server at a time
_disp = None


def _display():
    global _disp
    if _disp is None:
        from Xlib import display

        _disp = display.Display()
    return _disp


def _prop(d, win, name: str, kind=None):
    from Xlib import X

    try:
        p = win.get_full_property(d.intern_atom(name), kind or X.AnyPropertyType)
        return p.value if p else None
    except Exception:  # noqa: BLE001 - the window closed meanwhile
        return None


def _text(v) -> str:
    return v.decode("utf-8", "replace") if isinstance(v, bytes) else str(v or "")


def close_window(handle: int) -> None:
    from Xlib import X
    from Xlib.protocol import event

    with _lock:
        d = _display()
        root = d.screen().root
        ev = event.ClientMessage(window=d.create_resource_object("window", handle), client_type=d.intern_atom("_NET_CLOSE_WINDOW"),
                                 data=(32, [X.CurrentTime, 2, 0, 0, 0]))
        root.send_event(ev, event_mask=X.SubstructureRedirectMask | X.SubstructureNotifyMask)
        d.flush()


class LinuxPlatform(Platform):
    name = "linux"

    def list_windows(self) -> list[Window]:
        import os

        global _disp
        with _lock:
            try:
                d = _display()
                root = d.screen().root
                ids = _prop(d, root, "_NET_CLIENT_LIST_STACKING")
                if ids is None:
                    ids = _prop(d, root, "_NET_CLIENT_LIST")
                act = _prop(d, root, "_NET_ACTIVE_WINDOW")
                active = int(act[0]) if act is not None and len(act) else 0
                hidden = d.intern_atom("_NET_WM_STATE_HIDDEN")
                out = []
                for i in reversed(list(ids) if ids is not None else []):
                    w = d.create_resource_object("window", int(i))
                    pid = _prop(d, w, "_NET_WM_PID")
                    pid = int(pid[0]) if pid is not None and len(pid) else 0
                    state = _prop(d, w, "_NET_WM_STATE")
                    if pid == os.getpid() or (state is not None and hidden in list(state)):
                        continue
                    try:
                        g, at = w.get_geometry(), w.translate_coords(root, 0, 0)
                        cls = w.get_wm_class() or ("", "")
                    except Exception:  # noqa: BLE001 - closed meanwhile
                        continue
                    title = _text(_prop(d, w, "_NET_WM_NAME") or _prop(d, w, "WM_NAME"))
                    if g.width < 40 or g.height < 40 or not (title or cls[1]):
                        continue
                    out.append(Window(int(i), title, cls[1] or cls[0], Rect(-at.x, -at.y, g.width, g.height), pid, int(i) == active))
                return out
            except Exception:  # noqa: BLE001 - no X11 here, or it restarted
                log.debug("couldn't list windows", exc_info=True)
                _disp = None
                return []

    def active_window(self) -> Window | None:
        return next((w for w in self.list_windows() if w.focused), None)

    def bar_rect(self) -> Rect | None:
        """The desktop's main panel or dock (the biggest one)."""
        with _lock:
            try:
                d = _display()
                root = d.screen().root
                dock, best = d.intern_atom("_NET_WM_WINDOW_TYPE_DOCK"), None
                todo = [(w, 0) for w in root.query_tree().children]
                while todo:
                    w, depth = todo.pop()
                    kind = _prop(d, w, "_NET_WM_WINDOW_TYPE")
                    if kind is not None and dock in list(kind):
                        g, at = w.get_geometry(), w.translate_coords(root, 0, 0)
                        r = Rect(-at.x, -at.y, g.width, g.height)
                        if best is None or r.w * r.h > best.w * best.h:
                            best = r
                    elif depth < 1:  # (window managers wrap each window in a frame)
                        todo += [(c, depth + 1) for c in w.query_tree().children]
                return best
            except Exception:  # noqa: BLE001 - no X11 here
                return None

    def ui_elements(self, window: Window, max_elements: int = 300) -> list[Element]:
        from .. import atspi

        return atspi.window_elements(window, max_elements)

    def dock_items(self) -> list[Element]:
        from .. import atspi, pcmap

        return [e for e in atspi.panel_elements() if not pcmap.is_system_button(e.name)]

    def menu_bar_items(self) -> list[Element]:
        from .. import atspi, pcmap

        return [e for e in atspi.panel_elements() if pcmap.is_system_button(e.name)]

    def element_at(self, x: float, y: float) -> Element | None:
        w = self.window_at(x, y)
        hits = [e for e in self.ui_elements(w) if e.rect.contains(x, y)] if w else []
        return min(hits, key=lambda e: e.rect.w * e.rect.h, default=None)

    def focused_is_sensitive(self) -> bool:
        w = self.active_window()
        return any(e.is_password and e.extra.get("focused") for e in self.ui_elements(w)) if w else False

    def screen_signature(self):
        ws = self.list_windows()
        return tuple((w.handle, w.title, w.focused) for w in ws[:12]) if ws else None

    def screen_access(self) -> dict:
        from ..linsys import can_see_screen

        ok = can_see_screen()
        return {"screen": ok, "read": ok}
