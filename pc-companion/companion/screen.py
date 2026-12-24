"""Screen service: screenshots (with blocklisted windows blacked out), OCR, windows and UI elements."""
from __future__ import annotations

import base64
import difflib
import io
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

import logging
import re

from PIL import Image, ImageDraw

from click_protocol import computer, places

from .platforms import Element, Platform, Rect, Window
from .safety import is_blocked

MAX_SIDE = 1600


class ScreenError(RuntimeError):
    pass


class ElementCache:
    """Gives UI elements short ids ("e12") so the model can point at them by id."""

    def __init__(self):
        self._lock = threading.Lock()
        self._items: dict[str, Element] = {}
        self._n = 0

    def add(self, el: Element) -> str:
        with self._lock:
            self._n += 1
            eid = f"e{self._n}"
            self._items[eid] = el
            if len(self._items) > 1500:
                for k in list(self._items)[:500]:
                    del self._items[k]
            return eid

    def get(self, eid: str) -> Element | None:
        with self._lock:
            return self._items.get(str(eid))


def monitors() -> list[dict]:
    import mss

    with mss.mss() as sct:
        return [dict(m) for m in sct.monitors]  # [0] is the whole virtual screen


HIDE_SELF = None  # set by the app: (hide: bool) -> None, takes Roxxe's own layer out of its screenshots


def _grab(rect: Rect) -> Image.Image:
    if HIDE_SELF is not None:
        try:
            HIDE_SELF(True)
        except Exception:  # noqa: BLE001
            pass
    try:
        return _grab_now(rect)
    finally:
        if HIDE_SELF is not None:
            try:
                HIDE_SELF(False)
            except Exception:  # noqa: BLE001
                pass


def _grab_now(rect: Rect) -> Image.Image:
    try:
        import mss

        with mss.mss() as sct:
            shot = sct.grab({"left": rect.x, "top": rect.y, "width": rect.w, "height": rect.h})
            img = Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")
        if sys.platform == "darwin" and img.getbbox() is None:
            raise ScreenError("blank screenshot")  # newer macOS can return an empty image; use screencapture
        return img
    except Exception as exc:  # noqa: BLE001
        if sys.platform == "darwin":  # fallback: macOS built-in screencapture tool
            with tempfile.TemporaryDirectory() as tmp:
                out = Path(tmp) / "shot.png"
                subprocess.run(["screencapture", "-x", "-R", f"{rect.x},{rect.y},{rect.w},{rect.h}", str(out)],
                               check=True, timeout=15)
                return Image.open(out).convert("RGB")
        raise ScreenError(f"Could not take a screenshot: {exc}") from exc


log = logging.getLogger("click.screen")

SYNONYMS = {"system preferences": "system settings", "settings app": "system settings", "wifi": "wi-fi",
            "wi fi": "wi-fi", "control centre": "control center", "trash can": "trash", "bin": "trash",
            "file explorer": "finder", "files": "finder", "app store": "app store", "browser": "safari"}


def _norm(t: str) -> str:
    import re

    t = re.sub(r"[…\.\u2026:]+$", "", (t or "").lower().replace("\u2011", "-").replace("\u2010", "-")).strip()
    t = re.sub(r"\s+", " ", t)
    return SYNONYMS.get(t, t)


# other names macOS gives the same thing ("address bar" is Safari's "Smart Search field")
ALIASES = {"address bar": ["address and search", "smart search field", "search or enter website name", "url"],
           "url bar": ["address and search", "smart search field", "search or enter website name"],
           "search bar": ["search", "address and search", "smart search field"],
           "new tab": ["create a new tab", "new tab", "open a new tab"],
           "back button": ["back", "go back"], "back": ["go back"], "forward": ["go forward"],
           "reload": ["reload this page", "reload"], "refresh": ["reload this page", "reload"],
           "share": ["share"], "tabs": ["show tab overview", "tab overview"], "sidebar": ["show sidebar", "sidebar"],
           # what people call keys and symbols vs. what apps name them (Calculator: "Add", "All Clear"...)
           "plus": ["add", "+"], "add": ["+"], "minus": ["subtract", "-", "−"], "subtract": ["-", "−"],
           "times": ["multiply", "×", "x"], "multiply": ["×"], "divide": ["÷", "/"], "divided by": ["divide", "÷"],
           "equals": ["equals", "="], "equal": ["equals", "="], "clear": ["all clear", "clear", "ac", "delete"],
           "ac": ["all clear"], "percent": ["percent", "%"], "decimal": ["point", "."], "dot": ["point", "."],
           "square root": ["square root", "√"], "negative": ["negate", "+/-"], "plus minus": ["negate"],
           "close": ["close", "close window"], "minimize": ["minimise", "minimize"], "full screen": ["zoom", "full screen"]}
_FILLER = {"the", "a", "an", "my", "this", "that"}
_KINDS = {"box", "bar", "field", "icon", "area"}  # (not "tab": "new tab" is a real name)


def _words(t: str) -> list[str]:
    import re

    return [w for w in re.findall(r"[a-z0-9][a-z0-9'-]*", t) if w not in _FILLER]


def _score1(q: str, name: str) -> float:
    if not name:
        return 0.0
    if name == q:
        return 1.0
    qw, nw = _words(q), _words(name)
    if qw and nw:
        if all(w in nw for w in qw):  # every word asked for is in the name ("view history" in "view history tab")
            return 0.9 if len(nw) - len(qw) <= 3 else 0.78
        core = [w for w in qw if w not in _KINDS] or qw  # "search box": the word that matters is "search"
        if all(w in nw for w in core):
            return 0.86  # "search box" -> the "Search" button (but "random article" is not "Article")
    ratio = difflib.SequenceMatcher(None, q, name).ratio()
    if not set(qw) & set(nw):
        ratio *= 0.75  # no whole word in common ("add" is not "address bar")
    elif any(w not in nw for w in qw) and len(qw) >= 2:
        ratio *= 0.85  # a word they asked for is missing ("start a new article" is not "random article")
    return min(ratio, 0.84)


def _score(q: str, name: str) -> float:
    import re

    base = re.sub(r"\s+(?:key|button|icon|sign|symbol)$", "", q)  # "plus key" -> the aliases for "plus"
    alts = ALIASES.get(q, []) + (ALIASES.get(base, []) + [base] if base != q else [])
    return max([_score1(q, name)] + [_score1(a, name) * 0.98 for a in alts])


def _overlaps(a: Rect, b: Rect) -> bool:
    return a.x < b.x + b.w and b.x < a.x + a.w and a.y < b.y + b.h and b.y < a.y + a.h


def _installed_app(q: str) -> bool:
    import sys as _sys

    if _sys.platform != "darwin":
        return False
    from pathlib import Path as _P

    name = q.title() + ".app"
    return any((_P(d) / name).exists() for d in ("/Applications", "/System/Applications",
                                                   "/System/Applications/Utilities"))


class ScreenService:
    def __init__(self, platform: Platform, settings):
        self.platform = platform
        self.settings = settings
        self.own_rects = lambda: []  # set by the app: where Roxxe's own windows are
        self.elements = ElementCache()
        self._ocr = None

    # ---- helpers ----------------------------------------------------------------------------
    def _blocked(self, w: Window) -> bool:
        return is_blocked(w.title, w.app, self.settings["blocklist"])

    def _find_window(self, query: str | None) -> Window:
        wins = self.platform.list_windows()
        if not query:
            w = self.platform.active_window()
            if not w:
                raise ScreenError("No active window found.")
            return w
        q = query.lower()
        for w in wins:
            if q in w.title.lower() or q == w.app.lower():
                return w
        raise ScreenError(f"No open window matches '{query}'.")

    def _target_rect(self, target: str | None, region) -> tuple[Rect, Window | None]:
        mons = monitors()
        if region:
            x, y, w, h = (int(v) for v in region[:4])
            return Rect(x, y, max(1, w), max(1, h)), None
        target = (target or "full").strip()
        if target == "full":
            m = mons[0]
            return Rect(m["left"], m["top"], m["width"], m["height"]), None
        if target.startswith("monitor:"):
            idx = int(target.split(":", 1)[1] or 1)
            if not 1 <= idx < len(mons):
                raise ScreenError(f"There is no monitor {idx}. This computer has {len(mons) - 1}.")
            m = mons[idx]
            return Rect(m["left"], m["top"], m["width"], m["height"]), None
        win = self._find_window(None if target == "active_window" else target.split(":", 1)[-1])
        if self._blocked(win):
            raise ScreenError("That window is on the blocklist (e.g. a password manager or banking page), so Roxxe won't look at it.")
        return win.rect, win

    def capture_image(self, target: str | None = "full", region=None) -> tuple[Image.Image, Rect, list[str], Window | None]:
        rect, win = self._target_rect(target, region)
        img = _grab(rect)
        sx, sy = img.width / rect.w, img.height / rect.h  # Retina: image pixels per screen point
        draw = ImageDraw.Draw(img)
        blocked = []
        for w in self.platform.list_windows():
            if self._blocked(w):
                r = w.rect
                box = [(r.x - rect.x) * sx, (r.y - rect.y) * sy, (r.x + r.w - rect.x) * sx, (r.y + r.h - rect.y) * sy]
                if box[2] > 0 and box[3] > 0 and box[0] < img.width and box[1] < img.height:
                    draw.rectangle(box, fill=(0, 0, 0))
                    blocked.append(w.app or "blocked app")
        return img, rect, blocked, win

    @staticmethod
    def encode(img: Image.Image, fmt: str = "WEBP", max_side: int = MAX_SIDE) -> str:
        img = img.copy()
        img.thumbnail((max_side, max_side))
        buf = io.BytesIO()
        img.save(buf, fmt, quality=80)
        return base64.b64encode(buf.getvalue()).decode()

    # ---- tools ------------------------------------------------------------------------------------
    def capture(self, target: str | None = "full", region=None) -> dict:
        img, rect, blocked, win = self.capture_image(target, region)
        return {"image_b64": self.encode(img), "mime": "image/webp",
                "monitor": {"left": rect.x, "top": rect.y, "width": rect.w, "height": rect.h},
                "blocked_windows": sorted(set(blocked)),
                "active_window": win.public() if win else None}

    def ocr(self, region=None) -> dict:
        from .ocr import lines_to_text, recognize

        img, rect, _, _ = self.capture_image("active_window" if not region else None, region)
        return {"text": lines_to_text(recognize(img, fast=False)), "region": rect.as_list()}

    def _monitor_for_active(self) -> tuple[str, Window | None]:
        """The monitor the user is working on (where the active window is)."""
        win = self.platform.active_window()
        if win:
            cx, cy = win.rect.center
            for i, m in enumerate(monitors()[1:], start=1):
                if m["left"] <= cx < m["left"] + m["width"] and m["top"] <= cy < m["top"] + m["height"]:
                    return f"monitor:{i}", win
        return "monitor:1", win

    def context(self, target: str | None = None, image: bool = True, **_) -> dict:
        """Everything needed to answer "what's on my screen?" in one fast step:
        active window, other windows, all visible text (fast OCR) and a small screenshot."""
        import time

        from .ocr import lines_to_text, recognize

        t0 = time.perf_counter()
        if not target or target == "full":
            target, active = self._monitor_for_active()
        else:
            active = self.platform.active_window()
        img, rect, blocked, _ = self.capture_image(target, None)
        lines = recognize(img, fast=True)
        others = []
        for w in self.platform.list_windows()[:12]:
            if active and w.handle == active.handle:
                continue
            others.append("[hidden app]" if self._blocked(w) else f"{w.title} ({w.app})")
        out = {"text": lines_to_text(lines)[:6000], "windows": others, "blocked_windows": sorted(set(blocked)),
               "monitor": {"left": rect.x, "top": rect.y, "width": rect.w, "height": rect.h}}
        if active:
            out["active_window"] = ({"title": "[hidden: blocklisted app]", "app": ""} if self._blocked(active)
                                    else {"title": active.title, "app": active.app})
        try:
            out["layout"] = self._layout(lines, img, rect, active)
        except Exception:  # noqa: BLE001 - a nice extra; never block the answer
            log.exception("layout failed")
        if image:
            out["image_b64"] = self.encode(img, "JPEG", max_side=1024)  # small = fewer image tokens = faster
            out["mime"] = "image/jpeg"
        out["ms"] = int((time.perf_counter() - t0) * 1000)
        return out

    @staticmethod
    def _where(x: float, y: float, r: Rect) -> str:
        """'top-left', 'middle', 'bottom-right'... of the screen."""
        cx = (x - r.x) / max(1, r.w)
        cy = (y - r.y) / max(1, r.h)
        v = "top" if cy < 0.33 else "bottom" if cy > 0.66 else "middle"
        h = "left" if cx < 0.33 else "right" if cx > 0.66 else ""
        return f"{v}-{h}" if h else ("middle" if v == "middle" else v)

    def _layout(self, lines: list, img, rect: Rect, active) -> str:
        """WHERE things are, so the AI can say 'top-right' and Roxxe can point: text by screen area, the
        front window's buttons, the Dock."""
        sx, sy = rect.w / img.width, rect.h / img.height
        areas: dict[str, list[str]] = {}
        for ln in lines:
            if ln.get("conf", 1) < 0.4 or not ln["text"].strip():
                continue
            where = self._where(rect.x + (ln["x"] + ln["w"] / 2) * sx, rect.y + (ln["y"] + ln["h"] / 2) * sy, rect)
            areas.setdefault(where, []).append(ln["text"].strip())
        order = ["top-left", "top", "top-right", "middle-left", "middle", "middle-right",
                 "bottom-left", "bottom", "bottom-right"]
        parts = ["Screen areas: " + " | ".join(f"[{a}] " + " · ".join(areas[a][:25]) for a in order if a in areas)]
        if active and not self._blocked(active):
            seen, buttons, boxes = set(), [], 0
            for el in self.platform.ui_elements(active)[:150]:
                n = (el.name or "").strip()
                if (el.role or "").lower() in ("textfield", "textarea", "combobox") and not re.search(
                        r"(?i)search|address|url|website|smart", n):
                    boxes += 1  # a box to type in on the page (not the browser's address or search bar)
                if not n or n.lower() in seen or len(n) > 40:
                    continue
                seen.add(n.lower())
                buttons.append(f"{n} ({el.role.lower()}, {self._where(*el.rect.center, rect)})")
                if len(buttons) >= 45:
                    break
            # first, so it's never cut off when the layout is long
            parts.insert(0, f"Boxes to type in (text fields) in {active.app}: {boxes}")
            if buttons:
                parts.append(f"Things you can click in {active.app}: " + "; ".join(buttons))
        try:
            dock = [e.name for e in self.platform.dock_items()][:30]
            if dock:
                parts.append({"mac": "Dock: ", "windows": "Taskbar: "}.get(computer.system(), "Panel: ") + ", ".join(dock))
        except Exception:  # noqa: BLE001
            pass
        return "\n".join(parts)[:5000]

    def list_windows(self, **_) -> dict:
        out = []
        for w in self.platform.list_windows()[:60]:
            d = w.public()
            if self._blocked(w):
                d["title"], d["blocked"] = "[hidden: blocklisted app]", True
            out.append(d)
        return {"windows": out, "monitors": monitors()[1:]}

    def get_active_window(self, **_) -> dict:
        w = self.platform.active_window()
        if not w:
            return {"window": None}
        if self._blocked(w):
            return {"window": {"title": "[hidden: blocklisted app]", "blocked": True}}
        return {"window": w.public()}

    def _elements_payload(self, els: list[Element], limit: int = 200) -> list[dict]:
        out = []
        for el in els[:limit]:
            eid = self.elements.add(el)
            out.append({"id": eid, "name": el.name, "role": el.role, "rect": el.rect.as_list(),
                        **({"value": el.value} if getattr(el, "value", "") and not el.is_password else {}),
                        **({"password_field": True} if el.is_password else {}),
                        **({"disabled": True} if not el.enabled else {})})
        return out

    def get_ui_elements(self, window: str | None = None, **_) -> dict:
        win = self._find_window(window)
        if self._blocked(win):
            raise ScreenError("That window is on the blocklist, so Roxxe won't read it.")
        els = self.platform.ui_elements(win)
        return {"window": win.public(), "elements": self._elements_payload(els)}

    def find_ui_element(self, query: str, window: str | None = None, deep: bool = True, **_) -> dict:
        """Find something the user asked about. Looks, in order, at: the Dock (apps), the menu bar
        (Wi-Fi, battery, app menus), buttons in open windows, then visible text on screen.
        Roxxe's own windows (the chat, the orb) are never matched."""
        q = _norm(query)
        own = self.own_rects()
        scored: list[tuple[float, Element]] = []

        def add(el: Element, boost: float = 0.0):
            if any(_overlaps(el.rect, r) for r in own):
                return  # never point at Roxxe's own chat (it contains the user's question!)
            score = _score(q, _norm(el.name))
            if score >= 0.6:
                scored.append((min(1.0, score + boost), el))

        for getter, boost in ((self._dock_items, 0.04), (self._menu_items, 0.02),
                              (self.platform.desktop_items, 0.03)):
            try:
                for el in getter():
                    add(el, boost)
            except Exception:  # noqa: BLE001
                pass
        # Roxxe's built-in Mac map (Apple menu, Wi-Fi, Control Center, Dock, Trash...) works without
        # permissions and instantly; when it knows the thing, skip the slow window-by-window search.
        landmark = self._map_hit(query) or self._browser_hit(query)
        wins = [] if landmark is not None and not window else \
            ([self._find_window(window)] if window else self.platform.list_windows()[:4])
        for i, win in enumerate(wins):
            if self._blocked(win):
                continue
            for el in self.platform.ui_elements(win):
                if el.name:
                    add(el, -0.03 * i)
        source = "accessibility"
        # Roxxe's built-in Mac map: knows where the Apple menu, Wi-Fi, Control Center, Dock, Trash... are,
        # even without permissions. A precise Accessibility match still wins.
        best = max((sc for sc, _ in scored), default=0.0)
        if landmark is not None and landmark.window_title == "Menu bar":
            # use the real icon's exact position when macOS shows it (Wi-Fi, battery, clock...)
            from .macmap import exact_menu_item

            try:
                real = exact_menu_item(landmark.extra.get("key", ""), self._menu_items())
            except Exception:  # noqa: BLE001
                real = None
            if real is not None:
                real.extra["note"] = landmark.extra.get("note", "")
                scored.append((0.995, real))
                best = 0.995
                source = "menu bar (exact)"
        if landmark is not None:
            if best < 0.95:
                scored.append((0.97, landmark))
                source = "mac map"
            else:
                top = max(scored, key=lambda s: s[0])[1]
                top.extra.setdefault("note", landmark.extra.get("note", ""))
        if not scored or max(sc for sc, _ in scored) < 0.85:
            extra = self._app_on_screen(query)  # an app in the Dock or an open window, without permissions
            if extra is not None:
                scored.append((0.93, extra))
                source = "dock / windows"
        if (not scored or max(sc for sc, _ in scored) < 0.85) and landmark is None and deep:
            for sc, el in self._find_by_text(q):
                if not any(_overlaps(el.rect, r) for r in own):
                    scored.append((sc, el))
            source = "screen text"
        if not scored or max(sc for sc, _ in scored) < 0.85:
            fallback = self._app_fallback(q)
            if fallback:
                scored.append(fallback)
                source = "app launcher"
        scored.sort(key=lambda s: s[0], reverse=True)
        found = self._elements_payload([el for _, el in scored[:6]])
        for item, (score, el) in zip(found, scored):
            item["match"] = round(score, 2)
            item["where"] = el.window_title
            if el.extra.get("note"):
                item["note"] = el.extra["note"]
        out = {"query": query, "matches": found, "found_by": source,
               "hint": "Use the id with ghost_move/click." if found else "Nothing found on screen."}
        problems = self.platform.check_permissions()
        if problems and not found:
            out["permission_problem"] = " ".join(problems)
        return out

    # ---- always up to date: Roxxe keeps a fresh list of the Dock and menu bar in the background -----------
    def start_index(self, every: float = 4.0) -> None:
        import time as _t

        self._index = {"dock": [], "menu": [], "at": 0.0}

        if computer.system() != "mac":
            return  # Windows and Linux are read when something's asked for (and remembered for a few seconds)

        def loop():
            while True:
                try:
                    self._index = {"dock": self.platform.dock_items(), "menu": self.platform.menu_bar_items(),
                                   "at": _t.time()}
                except Exception:  # noqa: BLE001
                    pass
                _t.sleep(every)

        threading.Thread(target=loop, name="click-screen-index", daemon=True).start()

    def _fresh(self, key: str):
        import time as _t

        idx = getattr(self, "_index", None)
        if idx and _t.time() - idx["at"] < 6 and idx[key]:
            return idx[key]
        return None

    def _dock_items(self):
        return self._fresh("dock") or self.platform.dock_items()

    def _menu_items(self):
        return self._fresh("menu") or self.platform.menu_bar_items()

    def _app_on_screen(self, query: str):
        """Find an app by name: its open window (title bar) or its Dock icon."""
        q = _norm(query).removesuffix(" app").strip()
        if not q:
            return None
        try:
            own = self.own_rects()
            for w in self.platform.list_windows()[:20]:
                if _norm(w.app) == q and w.rect.w > 80 and not any(_overlaps(w.rect, r) for r in own):
                    bar = Rect(w.rect.x, w.rect.y, w.rect.w, min(28, w.rect.h))
                    el = Element(name=w.app, role="Window", rect=bar, window_title=w.app)
                    el.extra["note"] = f"Here's your {w.app} window."
                    return el
        except Exception:  # noqa: BLE001
            pass
        geo_fn = getattr(self, "geometry_fn", None)
        try:
            from . import macmap

            g = geo_fn() if geo_fn else (macmap.mac_geometry(None) if sys.platform == "darwin" else None)
            return macmap.dock_app(query, g) if g else None
        except Exception:  # noqa: BLE001
            log.exception("dock lookup failed")
            return None

    def _front(self):
        own = self.own_rects()
        return next((w for w in self.platform.list_windows()
                     if w.app not in ("Roxxe", "Python") and not any(_overlaps(w.rect, r) for r in own)), None)

    def _pc_hit(self, query: str):
        """The same for Windows and Linux: Start, the taskbar, the Recycle Bin, the clock..."""
        from . import pcmap

        try:
            if not places.spot(query, computer.look()):
                return None
            m = (monitors()[1:] or [None])[0]
            if not m:
                return None
            front = self._front()
            g = pcmap.PcGeometry(computer.look(), Rect(m["left"], m["top"], m["width"], m["height"]), getattr(self.platform, "bar_rect", lambda: None)(),
                                 front.rect if front else None, front.app if front else "")
            return pcmap.locate(query, g, [*self._menu_items(), *self._dock_items()], self.platform.desktop_items(),
                                lambda: self.platform.ui_elements(front) if front and not self._blocked(front) else [])
        except Exception:  # noqa: BLE001
            log.exception("pc map failed")
            return None

    def _browser_hit(self, query: str):
        """The address bar, new tab, extensions...: the real button in the browser that's in front, under whatever name it uses."""
        what = places.web_word(query)
        rx = places.WEB_BUTTONS.get(what or "")
        front = self._front() if rx else None
        if not front or not computer.browser_key(front.app) or self._blocked(front):
            return None
        el = next((e for e in self.platform.ui_elements(front, 200) if e.name and re.search(rx, e.name, re.I)), None)
        if el:
            el.extra["note"] = re.sub(r"\*\*", "", places.web(what, computer.browser_key(front.app), computer.system()) or "")
        return el

    def _map_hit(self, query: str):
        """Where Roxxe's Mac map says `query` is (or None)."""
        from . import macmap

        if computer.system() != "mac" and getattr(self, "geometry_fn", None) is None:
            return self._pc_hit(query)
        if not macmap.match(query):
            return None
        try:
            geo_fn = getattr(self, "geometry_fn", None)
            if geo_fn is None:
                if sys.platform != "darwin":
                    return None
                own = self.own_rects()
                front = next((w for w in self.platform.list_windows()
                              if w.app not in ("Roxxe", "Python") and not any(_overlaps(w.rect, r) for r in own)), None)
                g = macmap.mac_geometry(front)
            else:
                g = geo_fn()
            return macmap.locate(query, g) if g else None
        except Exception:  # noqa: BLE001
            log.exception("mac map failed")
            return None

    def _app_fallback(self, q: str):
        """An app that isn't in the Dock: point at the Apple menu (System Settings) or Spotlight."""
        try:
            items = self.platform.menu_bar_items()
        except Exception:  # noqa: BLE001
            return None
        if q in ("system settings", "settings", "system preferences", "preferences"):
            apple = next((el for el in items if _norm(el.name) in ("apple", "apple menu")), None)
            if apple:
                apple.extra["note"] = "System Settings is in the Apple menu: click it, then System Settings."
                return (0.8, apple)
        if _installed_app(q):
            spot = next((el for el in items if "spotlight" in _norm(el.name)), None)
            if spot:
                spot.extra["note"] = f"{q.title()} isn't in the Dock. Open Spotlight here and type its name."
                return (0.7, spot)
        return None

    def _find_by_text(self, q: str) -> list:
        """Locate visible text on the monitor the user is working on."""
        from .ocr import recognize

        target, _ = self._monitor_for_active()
        try:
            img, rect, _, _ = self.capture_image(target, None)
        except ScreenError:
            return []
        sx, sy = rect.w / img.width, rect.h / img.height
        hits = []
        lines = recognize(img, fast=True)  # Apple's fast reader first (made for real-time use)
        if not any(q in ln["text"].lower() for ln in lines):
            lines = recognize(img, fast=False)  # not seen: read again carefully
        for ln in lines:
            t = ln["text"].lower().strip()
            if not t:
                continue
            score = 1.0 if t == q else 0.92 if q in t and len(t) <= len(q) + 25 else \
                difflib.SequenceMatcher(None, q, t).ratio()
            if score >= 0.6:
                r = Rect(int(rect.x + ln["x"] * sx), int(rect.y + ln["y"] * sy),
                         max(4, int(ln["w"] * sx)), max(4, int(ln["h"] * sy)))
                w = self.platform.window_at(*r.center)
                if w and self._blocked(w):
                    continue
                hits.append((score - 0.02, Element(name=ln["text"][:120], role="Text", rect=r,
                                                   window_title=w.title if w else "")))
        return hits

    def element_rect(self, element_id: str) -> Rect:
        el = self.elements.get(element_id)
        if not el:
            raise ScreenError(f"Unknown element id {element_id}. Call find_ui_element or get_ui_elements again.")
        return el.rect

    def crop(self, rect: Rect) -> str:
        img, _, _, _ = self.capture_image(None, rect.as_list())
        return self.encode(img, "PNG", max_side=1200)
