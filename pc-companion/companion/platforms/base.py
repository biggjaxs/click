"""OS abstraction: windows, accessibility tree and focus checks.

All coordinates are "screen coordinates" as used by mss and the OS input APIs:
physical pixels on Windows (the process is DPI-aware), points on macOS.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field


@dataclass
class Rect:
    x: int
    y: int
    w: int
    h: int

    def contains(self, px: float, py: float) -> bool:
        return self.x <= px < self.x + self.w and self.y <= py < self.y + self.h

    @property
    def center(self) -> tuple[int, int]:
        return self.x + self.w // 2, self.y + self.h // 2

    def as_list(self) -> list[int]:
        return [self.x, self.y, self.w, self.h]


@dataclass
class Window:
    handle: int
    title: str
    app: str
    rect: Rect
    pid: int = 0
    focused: bool = False

    def public(self) -> dict:
        d = asdict(self)
        d["rect"] = self.rect.as_list()
        d.pop("handle", None)
        return d


@dataclass
class Element:
    name: str
    role: str
    rect: Rect
    value: str = ""
    is_password: bool = False
    enabled: bool = True
    window_title: str = ""
    extra: dict = field(default_factory=dict)


class Platform:
    name = "generic"

    def list_windows(self) -> list[Window]:
        """Visible top-level windows, top of the stack first."""
        return []

    def active_window(self) -> Window | None:
        wins = self.list_windows()
        return next((w for w in wins if w.focused), wins[0] if wins else None)

    def window_at(self, x: float, y: float) -> Window | None:
        for w in self.list_windows():
            if w.rect.contains(x, y):
                return w
        return None

    def ui_elements(self, window: Window, max_elements: int = 300) -> list[Element]:
        return []

    def element_at(self, x: float, y: float) -> Element | None:
        return None

    def desktop_items(self) -> list[Element]:
        """Icons on the desktop (files, folders, drives)."""
        return []

    def dock_items(self) -> list[Element]:
        """App icons in the Dock / taskbar."""
        return []

    def screen_signature(self):
        """A cheap fingerprint of what's on screen (front app and window, windows and menus open, typing).
        It changes when the user does something (opens a menu, a window appears...). None if unsupported."""
        return None

    def app_menus(self) -> list[Element]:
        """The front app's own menus (File, Edit, View...) plus the items of any menu that's open right now."""
        return []

    def menu_bar_items(self) -> list[Element]:
        """Items in the system menu bar / tray (Wi-Fi, battery, the app's File/Edit menus...)."""
        return []

    def focused_is_sensitive(self) -> bool:
        """True if the keyboard focus is in a password / secure field."""
        return False

    def front_dialog(self) -> dict | None:
        return None

    def raise_overlay(self, widget) -> None:
        widget.raise_()

    def screen_access(self) -> dict:
        """{"screen": can it see the screen's pixels, "read": can it read apps' text (Accessibility)}."""
        return {"screen": True, "read": True}

    def reset_own_permissions(self) -> bool:
        """Clear the system's remembered permission answers for Roxxe itself (so it can ask again)."""
        return False

    def all_access(self) -> dict:
        """Every permission Roxxe uses: screen (Screen Recording), read (Accessibility), keys (Input Monitoring, for
        keyboard shortcuts) and mic (Microphone). True = allowed, or not something to warn about."""
        return {**self.screen_access(), "keys": True, "mic": True}

    def open_privacy_settings(self, which: str) -> None:
        """Open the system settings page where Roxxe's permission is switched on ("screen" or "read")."""

    def lower_overlay(self, widget) -> None:
        """Take Roxxe's see-through layer off the screen while it has nothing to show."""
        widget.hide()

    def configure_overlay(self, widget, click_through: bool = True) -> None:
        """Make a Roxxe window float above all apps (and full-screen apps); optionally let clicks pass through."""

    def exclude_from_capture(self, widget) -> None:
        """Hide Roxxe's own overlay windows from screenshots."""

    def check_permissions(self) -> list[str]:
        """Return human-readable problems (e.g. missing macOS permissions)."""
        return []

    def request_permissions(self) -> None:
        pass
