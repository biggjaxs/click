"""macOS implementation: Quartz for windows, the Accessibility API (pyobjc) for UI elements.

Needs two one-time permissions in System Settings > Privacy & Security:
Screen Recording (to see window titles and take screenshots) and Accessibility (for UI elements,
the ghost cursor's real clicks and the kill-switch hotkey).
"""
from __future__ import annotations

import subprocess
import logging
import os
import threading

from .base import Element, Platform, Rect, Window

log = logging.getLogger("click.platform.macos")

try:
    import Quartz
    from AppKit import NSWorkspace
    from ApplicationServices import (
        AXIsProcessTrusted, AXIsProcessTrustedWithOptions, AXUIElementCopyAttributeValue,
        AXUIElementCopyElementAtPosition, AXUIElementCreateApplication, AXUIElementCreateSystemWide,
        AXValueGetValue, kAXTrustedCheckOptionPrompt, kAXValueCGPointType, kAXValueCGSizeType,
    )
except ImportError as exc:  # pragma: no cover - only on macOS
    raise ImportError("pyobjc is required on macOS: pip install pyobjc") from exc


try:
    from ApplicationServices import AXUIElementGetPid
except ImportError:  # pragma: no cover
    AXUIElementGetPid = None

_OWN_PID = os.getpid()


def _behind_me() -> int:
    """The app whose normal window is on top, not counting Roxxe (when you ask from Roxxe's own chat)."""
    try:
        opts = Quartz.kCGWindowListOptionOnScreenOnly | Quartz.kCGWindowListExcludeDesktopElements
        for w in Quartz.CGWindowListCopyWindowInfo(opts, Quartz.kCGNullWindowID) or []:
            pid = int(w.get("kCGWindowOwnerPID", 0))
            if pid != _OWN_PID and int(w.get("kCGWindowLayer", 0)) == 0 and \
                    int(w.get("kCGWindowBounds", {}).get("Height", 0)) > 60 and \
                    str(w.get("kCGWindowOwnerName", "")) not in ("Window Server", "Dock"):
                return pid
    except Exception:  # noqa: BLE001
        pass
    return -1


def _is_own(element) -> bool:
    """True if this accessibility element belongs to Roxxe itself."""
    if AXUIElementGetPid is None or element is None:
        return False
    try:
        err, pid = AXUIElementGetPid(element, None)
    except Exception:  # noqa: BLE001
        return False
    return err == 0 and pid == _OWN_PID


def _attr(element, name):
    # Asking macOS about Roxxe's OWN windows from a background thread makes macOS close Roxxe instantly
    # (AppKit answers those questions on our main thread). Helpers that run in the background
    # (the pop-up helper, the screen index...) therefore never look at Roxxe's own windows.
    if threading.current_thread() is not threading.main_thread() and _is_own(element):
        return None
    err, value = AXUIElementCopyAttributeValue(element, name, None)
    return value if err == 0 else None


def _own_window_at(x: float, y: float) -> bool:
    """Is the top window under this point one of Roxxe's own?"""
    try:
        opts = Quartz.kCGWindowListOptionOnScreenOnly | Quartz.kCGWindowListExcludeDesktopElements
        for w in Quartz.CGWindowListCopyWindowInfo(opts, Quartz.kCGNullWindowID) or []:  # front to back
            b = w.get("kCGWindowBounds", {})
            if int(w.get("kCGWindowLayer", 0)) > 1000 or float(w.get("kCGWindowAlpha", 1)) < 0.05:
                continue  # Roxxe's click-through pointer layer and invisible windows
            if b.get("X", 0) <= x <= b.get("X", 0) + b.get("Width", 0) and \
                    b.get("Y", 0) <= y <= b.get("Y", 0) + b.get("Height", 0):
                return int(w.get("kCGWindowOwnerPID", 0)) == _OWN_PID
    except Exception:  # noqa: BLE001
        return True  # can't tell: don't risk it
    return False


def _rect_of(element) -> Rect | None:
    pos, size = _attr(element, "AXPosition"), _attr(element, "AXSize")
    if pos is None or size is None:
        return None
    ok1, p = AXValueGetValue(pos, kAXValueCGPointType, None)
    ok2, s = AXValueGetValue(size, kAXValueCGSizeType, None)
    if not (ok1 and ok2):
        return None
    return Rect(int(p.x), int(p.y), int(s.width), int(s.height))


def _real_display() -> bool:
    """False in the headless self-test, where windows aren't real macOS windows."""
    try:
        from PySide6.QtGui import QGuiApplication

        return QGuiApplication.platformName() == "cocoa"
    except Exception:  # noqa: BLE001
        return False


def _role_name(role: str) -> str:
    return (role or "").removeprefix("AX")


def _child_text(el, depth: int = 0) -> str:
    """The words inside a web link or button (its AXStaticText children), up to a few levels down."""
    if depth > 3:
        return ""
    bits = []
    for c in (_attr(el, "AXChildren") or [])[:6]:
        if (_attr(c, "AXRole") or "") == "AXStaticText":
            v = _attr(c, "AXValue") or ""
            if v:
                bits.append(str(v).strip())
        else:
            t = _attr(c, "AXTitle") or _attr(c, "AXDescription") or _child_text(c, depth + 1)
            if t:
                bits.append(str(t).strip())
        if sum(len(b) for b in bits) > 80:
            break
    return " ".join(b for b in bits if b)[:120]


class MacPlatform(Platform):
    name = "macos"

    def list_windows(self) -> list[Window]:
        opts = Quartz.kCGWindowListOptionOnScreenOnly | Quartz.kCGWindowListExcludeDesktopElements
        info = Quartz.CGWindowListCopyWindowInfo(opts, Quartz.kCGNullWindowID) or []
        front = NSWorkspace.sharedWorkspace().frontmostApplication()
        front_pid = front.processIdentifier() if front else -1
        import os

        own = os.getpid()
        out, seen_front = [], False
        for w in info:
            if w.get("kCGWindowLayer", 1) != 0:
                continue
            pid = int(w.get("kCGWindowOwnerPID", 0))
            if pid == own:
                continue
            b = w.get("kCGWindowBounds", {})
            rect = Rect(int(b.get("X", 0)), int(b.get("Y", 0)), int(b.get("Width", 0)), int(b.get("Height", 0)))
            if rect.w < 40 or rect.h < 30:
                continue
            app = w.get("kCGWindowOwnerName", "") or ""
            title = w.get("kCGWindowName", "") or app
            focused = pid == front_pid and not seen_front
            seen_front = seen_front or focused
            out.append(Window(int(w.get("kCGWindowNumber", 0)), title, app, rect, pid, focused))
        return out

    def _ax_window(self, window: Window):
        app = AXUIElementCreateApplication(window.pid)
        wins = _attr(app, "AXWindows") or []
        for w in wins:
            if (_attr(w, "AXTitle") or "") == window.title:
                return w
        return _attr(app, "AXFocusedWindow") or (wins[0] if wins else None)

    def ui_elements(self, window: Window, max_elements: int = 300) -> list[Element]:
        root = self._ax_window(window)
        if root is None:
            return []
        out: list[Element] = []
        stack = [(root, 0, False)]
        later: list = []  # web pages: read after the app's own toolbar, tabs and address bar (so they always fit)
        win_rect = _rect_of(root)
        import time as _t

        stop_at = _t.time() + 1.2  # huge windows: take what we have rather than make the user wait
        while (stack or later) and len(out) < max_elements and _t.time() < stop_at:
            if not stack:
                stack = [later.pop(0)]
            el, depth, page = stack.pop()
            role = _attr(el, "AXRole") or ""
            if role == "AXWebArea" and not page:
                later.append((el, depth, True))
                continue
            children = _attr(el, "AXChildren") or []
            if depth < 25:
                stack.extend((c, depth + 1, page) for c in reversed(list(children)))
            if el is root:
                continue
            name = (_attr(el, "AXTitle") or _attr(el, "AXDescription") or _attr(el, "AXHelp") or "")
            if not name and role in ("AXTextField", "AXTextArea", "AXComboBox", "AXSearchField"):
                name = _attr(el, "AXPlaceholderValue") or ""
            if not name and role in ("AXLink", "AXButton", "AXTab", "AXRadioButton", "AXCell", "AXRow"):
                name = _child_text(el)  # web links/buttons: the words are inside them (a text child)
            if not name and role not in ("AXButton", "AXTextField", "AXTextArea", "AXCheckBox", "AXPopUpButton",
                                         "AXMenuItem", "AXComboBox", "AXSearchField"):
                continue
            rect = _rect_of(el)
            if not rect or rect.w <= 1 or rect.h <= 1:
                continue
            if win_rect and (rect.y + rect.h <= win_rect.y or rect.y >= win_rect.y + win_rect.h
                             or rect.x + rect.w <= win_rect.x or rect.x >= win_rect.x + win_rect.w):
                continue  # scrolled out of sight (far down a long page): you can't see it, so it can't be pointed at
            subrole = _attr(el, "AXSubrole") or ""
            value = ""
            if role in ("AXTextField", "AXTextArea", "AXComboBox", "AXSearchField", "AXCheckBox", "AXRadioButton"):
                v = _attr(el, "AXValue") if subrole != "AXSecureTextField" else ""  # never read passwords
                value = str(v)[:80] if v is not None else ""
            out.append(Element(name=str(name)[:120], role=_role_name(role), rect=rect, value=value,
                               is_password=subrole == "AXSecureTextField", enabled=_attr(el, "AXEnabled") is not False,
                               window_title=window.title))
        return out

    def desktop_items(self) -> list[Element]:
        """Icons on the desktop. They belong to Finder's desktop, not to any window."""
        finder = [a for a in NSWorkspace.sharedWorkspace().runningApplications()
                  if (a.bundleIdentifier() or "") == "com.apple.finder"]
        if not finder:
            return []
        app = AXUIElementCreateApplication(finder[0].processIdentifier())
        out: list[Element] = []
        for area in _attr(app, "AXChildren") or []:
            if (_attr(area, "AXRole") or "") != "AXScrollArea":
                continue  # Finder windows are AXWindow; the desktop is a scroll area
            stack = [(area, 0)]
            while stack and len(out) < 500:
                el, depth = stack.pop()
                for c in _attr(el, "AXChildren") or []:
                    if depth < 5:
                        stack.append((c, depth + 1))
                if el is area:
                    continue
                title = _attr(el, "AXTitle") or _attr(el, "AXDescription") or _attr(el, "AXFilename") or ""
                rect = _rect_of(el)
                if title and rect and rect.w > 4 and rect.h > 4:
                    out.append(Element(name=str(title)[:120], role="DesktopIcon", rect=rect, window_title="Desktop"))
        return out

    def dock_items(self) -> list[Element]:
        """App icons in the Dock, so "show me System Settings" can point at its icon."""
        dock = [a for a in NSWorkspace.sharedWorkspace().runningApplications()
                if (a.bundleIdentifier() or "") == "com.apple.dock"]
        if not dock:
            return []
        out: list[Element] = []
        app = AXUIElementCreateApplication(dock[0].processIdentifier())
        for lst in _attr(app, "AXChildren") or []:
            for el in _attr(lst, "AXChildren") or []:
                title = _attr(el, "AXTitle") or ""
                rect = _rect_of(el)
                if title and rect:
                    out.append(Element(name=str(title), role="DockItem", rect=rect, window_title="Dock"))
        return out

    def screen_signature(self):
        """Front app + its windows (titles, sizes) + open menus/pop-ups + whether the focused box has text.
        Built from the window list (no reading of window contents) and, for text boxes, only the LENGTH of
        what's in them (never the text itself), so a lesson can tell when you've typed something."""
        opts = Quartz.kCGWindowListOptionOnScreenOnly | Quartz.kCGWindowListExcludeDesktopElements
        info = Quartz.CGWindowListCopyWindowInfo(opts, Quartz.kCGNullWindowID) or []
        front = NSWorkspace.sharedWorkspace().frontmostApplication()
        fpid = front.processIdentifier() if front else -1
        wins, menus = [], 0
        for w in info:
            pid = int(w.get("kCGWindowOwnerPID", 0))
            if pid == _OWN_PID:
                continue
            layer = int(w.get("kCGWindowLayer", 0))
            if pid == fpid and layer == 0:
                b = w.get("kCGWindowBounds", {})
                wins.append((str(w.get("kCGWindowName", "") or "")[:80], int(b.get("Width", 0)) // 10,
                             int(b.get("Height", 0)) // 10))
            elif layer in (101, 3, 8, 19, 20, 24, 25) and int(w.get("kCGWindowBounds", {}).get("Height", 0)) > 20:
                menus += 1  # an open menu, pop-up, sheet or popover
        typed = 0
        try:
            # Ask only the app in front, and never Roxxe itself: asking the whole system which box has the focus
            # while you type in Roxxe's own chat (mid-lesson) made macOS close Roxxe (crash log, Nov 30).
            if fpid <= 0 or fpid == _OWN_PID:
                raise LookupError("Roxxe is in front")
            el = _attr(AXUIElementCreateApplication(fpid), "AXFocusedUIElement")
            if el is not None and (_attr(el, "AXRole") or "") in ("AXTextField", "AXTextArea", "AXComboBox",
                                                                  "AXSearchField") \
                    and (_attr(el, "AXSubrole") or "") != "AXSecureTextField":
                typed = len(str(_attr(el, "AXValue") or ""))  # how much, never what
        except Exception:  # noqa: BLE001
            pass
        return (front.localizedName() if front else "", tuple(sorted(wins)), menus), typed

    def app_menus(self) -> list[Element]:
        """The front app's own menus (File, Edit, View...) and the items of a menu that's open right now
        (from the menu bar, or a right-click menu), so a lesson can point at 'New Folder' inside 'File'."""
        front = NSWorkspace.sharedWorkspace().frontmostApplication()
        if front is None or front.processIdentifier() == _OWN_PID:
            return []
        app = AXUIElementCreateApplication(front.processIdentifier())
        out: list[Element] = []

        def menu_items(menu, depth=0):
            for it in _attr(menu, "AXChildren") or []:
                name = _attr(it, "AXTitle") or ""
                rect = _rect_of(it)
                if name and rect and rect.w > 2 and rect.h > 2:
                    out.append(Element(name=str(name)[:80], role="MenuItem", rect=rect, window_title="Menu"))
                for sub in _attr(it, "AXChildren") or []:  # an open submenu
                    if depth < 2 and (_attr(sub, "AXRole") or "") == "AXMenu" and _rect_of(sub):
                        menu_items(sub, depth + 1)

        bar = _attr(app, "AXMenuBar")
        for i, item in enumerate(_attr(bar, "AXChildren") or [] if bar is not None else []):
            name = _attr(item, "AXTitle") or ""
            rect = _rect_of(item)
            if i == 0 or not name or not rect:  # skip the Apple menu
                continue
            el = Element(name=str(name)[:80], role="MenuBarItem", rect=rect, window_title="Menu bar")
            # what's inside this menu (readable even while it's closed): lets a lesson know that
            # "New Private Window" is under File before anything is opened. Menus rarely change, so this
            # is remembered for a few minutes per app (reading every menu each step would be slow).
            ck = (front.processIdentifier(), str(name))
            hit = self._menu_cache.get(ck) if hasattr(self, "_menu_cache") else None
            if hit and __import__("time").time() - hit[0] < 300:
                el.extra["items"] = hit[1]
                out.append(el)
                if _attr(item, "AXSelected"):
                    for menu in _attr(item, "AXChildren") or []:
                        menu_items(menu)
                continue
            inside = []
            for menu in _attr(item, "AXChildren") or []:
                for it in (_attr(menu, "AXChildren") or [])[:40]:
                    t = _attr(it, "AXTitle") or ""
                    if t:
                        inside.append(str(t)[:50])
                        for sub in _attr(it, "AXChildren") or []:  # one level of submenus: New > Playlist
                            for st in (_attr(sub, "AXChildren") or [])[:12]:
                                u = _attr(st, "AXTitle") or ""
                                if u:
                                    inside.append(f"{str(t)[:30]} > {str(u)[:30]}")
            el.extra["items"] = inside
            if not hasattr(self, "_menu_cache"):
                self._menu_cache = {}
            self._menu_cache[ck] = (__import__("time").time(), inside)
            out.append(el)
            if _attr(item, "AXSelected"):  # this menu is open: its items are on screen
                for menu in _attr(item, "AXChildren") or []:
                    menu_items(menu)
        for child in _attr(app, "AXChildren") or []:  # a right-click menu
            if (_attr(child, "AXRole") or "") == "AXMenu":
                menu_items(child)
        return out

    def menu_bar_items(self) -> list[Element]:
        """Menu bar icons (Wi-Fi, battery, sound, Control Center...) and the front app's menus."""
        ws = NSWorkspace.sharedWorkspace()
        pids = [a.processIdentifier() for a in ws.runningApplications()
                if (a.bundleIdentifier() or "") in ("com.apple.controlcenter", "com.apple.systemuiserver",
                                                    "com.apple.Spotlight", "com.apple.TextInputMenuAgent")]
        front = ws.frontmostApplication()
        if front:
            pids.append(front.processIdentifier())
        out: list[Element] = []
        for pid in pids:
            app = AXUIElementCreateApplication(pid)
            for attr in ("AXExtrasMenuBar", "AXMenuBar"):
                bar = _attr(app, attr)
                for el in (_attr(bar, "AXChildren") or []) if bar is not None else []:
                    name = _attr(el, "AXTitle") or _attr(el, "AXDescription") or _attr(el, "AXIdentifier") or ""
                    rect = _rect_of(el)
                    if name and rect and rect.w > 2:
                        out.append(Element(name=str(name)[:80], role="MenuBarItem", rect=rect, window_title="Menu bar"))
        return out

    def set_window_frame(self, window: "Window", x: int, y: int, w: int, h: int) -> bool:
        """Move and resize a window (top-left screen points) through Accessibility."""
        from ApplicationServices import (AXUIElementSetAttributeValue, AXValueCreate, kAXValueCGPointType,
                                         kAXValueCGSizeType)

        ax = self._ax_window(window)
        if ax is None:
            return False
        ok = AXUIElementSetAttributeValue(ax, "AXPosition", AXValueCreate(kAXValueCGPointType, Quartz.CGPoint(x, y))) == 0
        AXUIElementSetAttributeValue(ax, "AXSize", AXValueCreate(kAXValueCGSizeType, Quartz.CGSize(w, h)))
        AXUIElementSetAttributeValue(ax, "AXPosition", AXValueCreate(kAXValueCGPointType, Quartz.CGPoint(x, y)))
        return ok

    def front_dialog(self) -> dict | None:
        """The pop-up in front (an alert, an error sheet, a "not responding" box...), or None.
        Returns its app, title, message text, button names and where it is. Never looks inside dialogs that
        have password fields."""
        ws = NSWorkspace.sharedWorkspace()
        front = ws.frontmostApplication()
        pid = front.processIdentifier() if front is not None else -1
        if pid == _OWN_PID:  # asked from Roxxe's own window: look at the app just behind it
            pid = _behind_me()
        if pid <= 0:
            return None
        app = AXUIElementCreateApplication(pid)
        win = _attr(app, "AXFocusedWindow")
        if win is None:
            return None
        sub = str(_attr(win, "AXSubrole") or "")
        sheet = next((c for c in (_attr(win, "AXChildren") or []) if _attr(c, "AXRole") == "AXSheet"), None)
        box = sheet if sheet is not None else win
        texts, buttons, secure = [], [], False

        def walk(el, depth=0):
            nonlocal secure
            if depth > 4 or len(texts) > 30:
                return
            for c in _attr(el, "AXChildren") or []:
                role = str(_attr(c, "AXRole") or "")
                if (_attr(c, "AXSubrole") or "") == "AXSecureTextField":
                    secure = True
                if role == "AXStaticText":
                    v = str(_attr(c, "AXValue") or "").strip()
                    if v:
                        texts.append(v[:300])
                elif role == "AXButton":
                    t = str(_attr(c, "AXTitle") or _attr(c, "AXDescription") or "").strip()
                    if t and t not in buttons:
                        buttons.append(t[:40])
                walk(c, depth + 1)

        walk(box)
        rect = _rect_of(box)
        is_dialog = sheet is not None or sub in ("AXDialog", "AXSystemDialog")
        small = rect is not None and rect.w < 760 and rect.h < 520
        if secure or not texts or not buttons or not (is_dialog or small):
            return None
        title = str(_attr(win, "AXTitle") or "")
        from AppKit import NSRunningApplication

        owner = NSRunningApplication.runningApplicationWithProcessIdentifier_(pid)
        return {"app": str((owner.localizedName() if owner else "") or ""), "title": title, "text": " ".join(texts)[:900],
                "buttons": buttons[:6], "rect": rect.as_list() if rect else None}

    def form_fields(self) -> list[dict]:
        """Text boxes in the window in front, with the label people see next to each one. Password fields
        are left out entirely."""
        ws = NSWorkspace.sharedWorkspace()
        front = ws.frontmostApplication()
        if front is None:
            return []
        win = _attr(AXUIElementCreateApplication(front.processIdentifier()), "AXFocusedWindow")
        if win is None:
            return []
        fields, last_text = [], [""]

        def label_of(el) -> str:
            t = _attr(el, "AXTitleUIElement")
            for v in ((_attr(t, "AXValue") if t is not None else None), _attr(el, "AXDescription"),
                      _attr(el, "AXPlaceholderValue"), _attr(el, "AXTitle"), _attr(el, "AXHelp")):
                if v and str(v).strip():
                    return str(v).strip()
            return last_text[0]

        def walk(el, depth=0):
            if depth > 14 or len(fields) >= 40:
                return
            for c in _attr(el, "AXChildren") or []:
                role = str(_attr(c, "AXRole") or "")
                sub = str(_attr(c, "AXSubrole") or "")
                if role == "AXStaticText":
                    v = str(_attr(c, "AXValue") or "").strip()
                    if v:
                        last_text[0] = v[:80]
                elif role in ("AXTextField", "AXTextArea", "AXComboBox") and sub != "AXSecureTextField":
                    rect = _rect_of(c)
                    if rect and rect.w > 20:
                        fields.append({"ax": c, "label": label_of(c)[:80], "value": str(_attr(c, "AXValue") or ""),
                                       "rect": rect})
                walk(c, depth + 1)

        walk(win)
        return fields

    def set_field(self, field: dict, value: str) -> bool:
        """Put text straight into a text box (no typing); True if it took."""
        from ApplicationServices import AXUIElementSetAttributeValue

        el = field["ax"]
        AXUIElementSetAttributeValue(el, "AXFocused", True)
        err = AXUIElementSetAttributeValue(el, "AXValue", value)
        return err == 0 and str(_attr(el, "AXValue") or "") == value

    def element_at(self, x: float, y: float) -> Element | None:
        if threading.current_thread() is not threading.main_thread() and _own_window_at(x, y):
            return None  # asking macOS about Roxxe's own window from a background thread closes Roxxe
        err, el = AXUIElementCopyElementAtPosition(AXUIElementCreateSystemWide(), float(x), float(y), None)
        if err != 0 or el is None:
            return None
        rect = _rect_of(el) or Rect(int(x), int(y), 1, 1)
        role = str(_attr(el, "AXRole") or "")
        if role in ("AXTextField", "AXTextArea", "AXComboBox", "AXSearchField"):
            # a text box: name it by its label, never by what's typed in it
            t = _attr(el, "AXTitleUIElement")
            name = ((_attr(t, "AXValue") if t is not None else None) or _attr(el, "AXDescription")
                    or _attr(el, "AXPlaceholderValue") or _attr(el, "AXTitle") or "")
        else:
            name = _attr(el, "AXTitle") or _attr(el, "AXDescription") or _attr(el, "AXValue") or ""
        return Element(name=str(name)[:120], role=_role_name(role), rect=rect,
                       is_password=(_attr(el, "AXSubrole") or "") == "AXSecureTextField")

    def focused_is_search_box(self) -> bool:
        """The typing focus is a search box (Return there just runs a search, it can't send anything)."""
        try:
            front = NSWorkspace.sharedWorkspace().frontmostApplication()
            fpid = front.processIdentifier() if front else -1
            if fpid <= 0 or fpid == _OWN_PID:
                return False
            el = _attr(AXUIElementCreateApplication(fpid), "AXFocusedUIElement")
            if el is None:
                return False
            role, sub = _attr(el, "AXRole") or "", _attr(el, "AXSubrole") or ""
            if sub == "AXSearchField" or role == "AXSearchField":
                return True
            if role not in ("AXTextField", "AXComboBox") or sub == "AXSecureTextField":
                return False
            name = " ".join(str(_attr(el, a) or "") for a in ("AXTitle", "AXDescription", "AXPlaceholderValue",
                                                               "AXHelp", "AXIdentifier")).lower()
            return any(k in name for k in ("search", "find", "address", "query"))
        except Exception:  # noqa: BLE001 - if we can't tell, it asks like before
            return False

    def focused_is_sensitive(self) -> bool:
        try:
            front = NSWorkspace.sharedWorkspace().frontmostApplication()
            fpid = front.processIdentifier() if front else -1
            if fpid == _OWN_PID:
                return False  # Roxxe's own chat box (asking about it from a background thread would close Roxxe)
            if fpid <= 0:
                return True
            el = _attr(AXUIElementCreateApplication(fpid), "AXFocusedUIElement")
            if el is None:
                return False
            if (_attr(el, "AXSubrole") or "") == "AXSecureTextField":
                return True
            name = str(_attr(el, "AXTitle") or _attr(el, "AXDescription") or "").lower()
            return any(k in name for k in ("password", "passcode", "one-time", "verification code", "pin"))
        except Exception:  # noqa: BLE001 - if we can't tell, be safe
            return True

    def configure_overlay(self, widget, click_through: bool = True) -> None:
        """Qt's "stay on top" isn't enough on macOS: other apps, full-screen apps and other Spaces
        would hide the cursor. Raise it to the status-bar level and show it on every Space."""
        if not _real_display():
            return
        try:
            import objc

            win = objc.objc_object(c_void_p=int(widget.winId())).window()
            # Cursor overlay at pop-up-menu level; the clickable orb one level above it, so the two
            # never fight over which is on top (that caused a flicker when pausing).
            win.setLevel_(101 if click_through else 102)
            # canJoinAllSpaces | stationary | ignoresCycle | fullScreenAuxiliary
            win.setCollectionBehavior_((1 << 0) | (1 << 4) | (1 << 6) | (1 << 8))
            win.setIgnoresMouseEvents_(bool(click_through))  # the orb must stay clickable
            win.setHasShadow_(False)
            try:
                win.setHidesOnDeactivate_(False)  # never vanish when you click into another app
            except Exception:  # noqa: BLE001
                pass
            win.orderFrontRegardless()
        except Exception:  # noqa: BLE001
            log.warning("could not raise the overlay window")

    def raise_overlay(self, widget) -> None:
        """Bring Roxxe's layer back to the very front (other apps, full-screen apps and display sleep
        can push it back)."""
        if not _real_display():
            return
        try:
            import objc

            win = objc.objc_object(c_void_p=int(widget.winId())).window()
            if not win.isVisible():
                widget.show()
            win.orderFrontRegardless()
        except Exception:  # noqa: BLE001
            pass

    def lower_overlay(self, widget) -> None:
        """Take Roxxe's see-through layer off the screen while it has nothing to show. (Ordered out rather than
        hidden, so it keeps its level, Spaces and click-through settings for when it comes back.) A full-screen
        window left on top of everything, redrawing a few times a second, made the Mac reset the pointer shape over
        Roxxe's own buttons: the arrow/hand flicker."""
        if not _real_display():
            widget.hide()
            return
        try:
            import objc

            objc.objc_object(c_void_p=int(widget.winId())).window().orderOut_(None)
        except Exception:  # noqa: BLE001
            widget.hide()

    def exclude_from_capture(self, widget) -> None:
        if not _real_display():
            return
        try:
            import objc

            view = objc.objc_object(c_void_p=int(widget.winId()))
            view.window().setSharingType_(0)  # NSWindowSharingNone
        except Exception:  # noqa: BLE001
            log.info("could not exclude overlay from capture")

    def check_permissions(self) -> list[str]:
        problems = []
        if not Quartz.CGPreflightScreenCaptureAccess():
            problems.append("Screen Recording is not allowed yet (System Settings > Privacy & Security > Screen Recording).")
        if not AXIsProcessTrusted():
            problems.append("Accessibility is not allowed yet (System Settings > Privacy & Security > Accessibility).")
        return problems

    def screen_access(self) -> dict:
        try:
            screen = bool(Quartz.CGPreflightScreenCaptureAccess())
        except Exception:  # noqa: BLE001
            screen = True
        try:
            read = bool(AXIsProcessTrusted())
        except Exception:  # noqa: BLE001
            read = True
        return {"screen": screen, "read": read}

    def reset_own_permissions(self, which: list | None = None) -> bool:
        """macOS remembers each permission against the exact app it saw. If that was an older Roxxe, Settings can show
        Roxxe switched on while this one is refused. Clear Roxxe's own entries (only its bundle id, with Apple's
        tccutil), and only for the permissions that aren't working (`which`: screen/read/keys/mic), so macOS asks
        again for this version. One that works is never touched."""
        try:
            from Foundation import NSBundle

            bid = NSBundle.mainBundle().bundleIdentifier() or ""
        except Exception:  # noqa: BLE001
            bid = ""
        if not bid or not bid.startswith("app.roxxe"):
            return False  # never anything but Roxxe's own entries (not Python or Terminal when run from source)
        if which is None:
            access = self.all_access()
            which = [k for k in ("screen", "read", "keys", "mic") if not access.get(k, True)]
        names = {"screen": "ScreenCapture", "read": "Accessibility", "keys": "ListenEvent", "mic": "Microphone"}
        services = [names[k] for k in which if k in names]
        ok = True
        for service in services:
            r = subprocess.run(["tccutil", "reset", service, bid], capture_output=True, text=True)
            ok = ok and r.returncode == 0
        return ok

    def all_access(self) -> dict:
        access = dict(self.screen_access())
        try:
            from AVFoundation import AVCaptureDevice, AVMediaTypeAudio

            # 0 = never asked (macOS asks the first time you talk; nothing to warn about), 3 = allowed,
            # 1/2 = blocked or switched off
            access["mic"] = AVCaptureDevice.authorizationStatusForMediaType_(AVMediaTypeAudio) not in (1, 2)
        except Exception:  # noqa: BLE001
            access["mic"] = True
        return access

    def open_privacy_settings(self, which: str) -> None:
        pane = {"screen": "Privacy_ScreenCapture", "keys": "Privacy_ListenEvent",
                "mic": "Privacy_Microphone"}.get(which, "Privacy_Accessibility")
        subprocess.run(["open", f"x-apple.systempreferences:com.apple.preference.security?{pane}"], capture_output=True)

    def request_permissions(self) -> None:
        """macOS's own requests, only for what's missing. Accessibility first: when both pop up at the same moment,
        macOS shows the Screen Recording one and quietly drops the Accessibility one."""
        try:
            access = self.screen_access()
        except Exception:  # noqa: BLE001
            access = {}
        try:
            if not access.get("read", False):
                AXIsProcessTrustedWithOptions({kAXTrustedCheckOptionPrompt: True})
            if not access.get("screen", False):
                Quartz.CGRequestScreenCaptureAccess()
        except Exception:  # noqa: BLE001
            pass

