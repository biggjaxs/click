"""The Roxxe tile: a small floating chat window in the top-right corner of the screen.

- Frameless, rounded, stays on top (pin to turn that off), draggable by its header, resizable.
- Close hides it; bring it back from the menu bar icon or with Cmd+Shift+Space (Ctrl+Shift+Space on Windows).
- Before Roxxe is ready it shows the setup screen (downloads, permissions); then the chat.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

from click_protocol import winfix
from PySide6.QtCore import QEasingCurve, QPoint, QPointF, QPropertyAnimation, QRectF, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QBrush, QColor, QDesktopServices, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import (
    QApplication, QHBoxLayout, QLabel, QProgressBar, QPushButton, QSizeGrip, QStackedLayout, QVBoxLayout, QWidget,
)

TILE_W, TILE_H, MARGIN = 500, 700, 0
ORB_ROOM = 98  # the orb and its gap to the edge of the screen
GLOW = 52      # room around the flat chat panel for the flowing goo (and its droplets)
GOO_OFF = 14   # how far the goo reaches past the panel at rest
GOO_AMP = 8    # how much it ripples (calm)
PANEL_R = 30   # the flat panel's corner radius


def _dark() -> bool:
    return QApplication.palette().window().color().lightness() < 128


class IconButton(QPushButton):
    """Round glass button drawn with simple strokes (no emoji, no image files)."""

    light = False  # the page behind is light: dark icons

    def __init__(self, kind: str, tip: str):
        super().__init__()
        self.kind = kind
        self.checked_look = False
        self._hover = 0.0
        self.setToolTip(tip)
        self.setFixedSize(QSize(32, 32))
        self.setCursor(Qt.PointingHandCursor)
        self.setFlat(True)
        self.setStyleSheet("QPushButton { border: none; background: transparent; }")
        self._anim = QPropertyAnimation(self, b"hoverAmount", self)
        self._anim.setDuration(160)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)

    def _get_hover(self):
        return self._hover

    def _set_hover(self, v):
        self._hover = v
        self.update()

    from PySide6.QtCore import Property as _P
    hoverAmount = _P(float, _get_hover, _set_hover)

    def enterEvent(self, e):
        self._anim.stop(); self._anim.setEndValue(1.0); self._anim.start()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._anim.stop(); self._anim.setEndValue(0.0); self._anim.start()
        super().leaveEvent(e)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        h = self._hover
        down = self.isDown()
        r = QRectF(2, 2, 28, 28)
        if down:
            r = r.adjusted(1, 1, -1, -1)
        # Material-style icon button: no fill at rest, a soft round highlight on hover
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, int(18 * h)) if IconButton.light else QColor(227, 227, 227, int(20 * h)))
        p.drawEllipse(r)
        col = QColor("#4c8dff") if self.checked_look else QColor(78, 82, 90) if IconButton.light else QColor(200, 204, 212)
        p.setPen(QPen(col, 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        c = QPointF(16, 16)
        if self.kind == "close":
            p.drawLine(c + QPointF(-4, -4), c + QPointF(4, 4))
            p.drawLine(c + QPointF(4, -4), c + QPointF(-4, 4))
        elif self.kind == "min":
            p.drawLine(c + QPointF(-5, 0), c + QPointF(5, 0))
        elif self.kind == "plus":
            p.drawLine(c + QPointF(-5, 0), c + QPointF(5, 0))
            p.drawLine(c + QPointF(0, -5), c + QPointF(0, 5))
        elif self.kind == "menu":
            for dy in (-4, 0, 4):
                p.drawLine(c + QPointF(-5.5, dy), c + QPointF(5.5, dy))
        elif self.kind == "spark":  # a four-point sparkle
            path = QPainterPath(c + QPointF(0, -6.5))
            for pt in ((1.6, -1.6), (6.5, 0), (1.6, 1.6), (0, 6.5), (-1.6, 1.6), (-6.5, 0), (-1.6, -1.6), (0, -6.5)):
                path.lineTo(c + QPointF(*pt))
            p.drawPath(path)
        elif self.kind == "pin":
            path = QPainterPath(c + QPointF(-3, -6))
            path.lineTo(c + QPointF(3, -6))
            path.lineTo(c + QPointF(2, -1))
            path.lineTo(c + QPointF(5, 2))
            path.lineTo(c + QPointF(-5, 2))
            path.lineTo(c + QPointF(-2, -1))
            path.closeSubpath()
            p.drawPath(path)
            p.drawLine(c + QPointF(0, 2), c + QPointF(0, 7))
        elif self.kind == "open":  # open in browser: square with arrow
            p.drawRoundedRect(QRectF(10, 12, 10, 10), 2, 2)
            p.drawLine(QPointF(16, 16), QPointF(22, 10))
            p.drawLine(QPointF(18, 10), QPointF(22, 10))
            p.drawLine(QPointF(22, 10), QPointF(22, 14))
        p.end()


class Header(QWidget):
    """A see-through bar that floats over the page: Apple's window buttons, then round glass buttons. No words.
    Drag anywhere empty on it to move the window."""

    def __init__(self, tile: "Tile"):
        super().__init__(tile.frame)
        self.tile = tile
        self.setFixedHeight(40)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self._drag: QPoint | None = None
        lay = QHBoxLayout(self)
        lay.setContentsMargins(84 if sys.platform == "darwin" else 12, 0, 12, 0)  # level with Apple's window buttons  # (Apple's window buttons on the left)
        lay.setSpacing(8)
        self.menu = IconButton("menu", "Chats and sections")
        self.menu.clicked.connect(lambda: tile.web_click("#open-sidebar"))
        lay.addWidget(self.menu)
        self.status = QLabel("")  # only shows when something isn't ready (no words when all is well)
        self.status.setStyleSheet("color: #a1a1aa; font-size: 12px; padding-left: 6px;")
        lay.addWidget(self.status)
        lay.addStretch()
        self.spark = IconButton("spark", "Things to try")
        self.spark.clicked.connect(lambda: tile.web_click("#try-btn"))
        self.new = IconButton("plus", "New chat")
        self.new.clicked.connect(lambda: tile.web_click("#tile-new"))
        self.pin = IconButton("pin", "Keep on top")
        self.pin.checked_look = True
        self.pin.clicked.connect(tile.toggle_pin)
        self.browser = IconButton("open", "Open in browser")
        self.browser.clicked.connect(tile.open_in_browser)
        for b in (self.spark, self.new, self.pin, self.browser):  # (the window's own frame has minimize and close)
            lay.addWidget(b)

    def set_status(self, text: str, color: str = "#a1a1aa"):
        self.setToolTip(text)
        ready = text.startswith("Ready")
        self.status.setText("" if ready else text)  # all good: nothing to read
        self.status.setStyleSheet(f"color: {color}; font-size: 12px; padding-left: 6px;")

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            wh = self.tile.windowHandle()
            if wh is not None and wh.startSystemMove():  # let macOS move the window: perfectly smooth
                self._drag = None
                return
            self._drag = e.globalPosition().toPoint() - self.tile.frameGeometry().topLeft()

    def mouseMoveEvent(self, e):
        if self._drag is not None:
            self.tile.move(e.globalPosition().toPoint() - self._drag)

    def mouseReleaseEvent(self, e):
        self._drag = None
        self.tile.moved.emit()


class SetupView(QWidget):
    """First-run setup: shows each step with a progress bar, then permission checks."""

    continue_clicked = Signal()

    def __init__(self):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 18, 22, 22)
        lay.setSpacing(10)
        self.title = QLabel("Setting up Roxxe")
        self.title.setStyleSheet("font-size: 17px; font-weight: 600;")
        self.sub = QLabel("This happens once. Roxxe downloads its AI model so everything runs privately on "
                          "this computer.")
        self.sub.setWordWrap(True)
        self.sub.setStyleSheet("color: #8a8a94;")
        lay.addWidget(self.title)
        lay.addWidget(self.sub)
        lay.addSpacing(8)
        self.steps = QVBoxLayout()
        self.steps.setSpacing(8)
        lay.addLayout(self.steps)
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(5)
        self.bar.setStyleSheet("QProgressBar { background: rgba(127,127,127,0.18); border: none; border-radius: 2px; }"
                               "QProgressBar::chunk { background: #6d5dfc; border-radius: 2px; }")
        lay.addWidget(self.bar)
        self.detail = QLabel("")
        self.detail.setStyleSheet("color: #8a8a94; font-size: 12px;")
        self.detail.setWordWrap(True)
        lay.addWidget(self.detail)
        self.perm_box = QVBoxLayout()
        self.perm_box.setSpacing(6)
        lay.addLayout(self.perm_box)
        lay.addStretch()
        self.cont = QPushButton("Start using Roxxe")
        self.cont.setCursor(Qt.PointingHandCursor)
        self.cont.setStyleSheet("QPushButton { background: #6d5dfc; color: white; border: none; border-radius: 9px;"
                                " padding: 9px 14px; font-weight: 600; } QPushButton:disabled { background: #b9b2fd; }")
        self.cont.clicked.connect(self.continue_clicked.emit)
        self.cont.hide()
        lay.addWidget(self.cont)
        self._rows: dict[str, QLabel] = {}

    def set_step(self, key: str, text: str, state: str):
        """state: todo | active | done | error"""
        mark = {"todo": "<span style='color:#a1a1aa'>○</span>", "active": "<span style='color:#6d5dfc'>●</span>",
                "done": "<span style='color:#16a34a'>✓</span>", "error": "<span style='color:#dc2626'>!</span>"}[state]
        if key not in self._rows:
            lbl = QLabel()
            lbl.setTextFormat(Qt.RichText)
            self._rows[key] = lbl
            self.steps.addWidget(lbl)
        weight = "600" if state == "active" else "400"
        self._rows[key].setText(f"{mark}&nbsp;&nbsp;<span style='font-weight:{weight}'>{text}</span>")

    def set_progress(self, frac: float | None, detail: str = ""):
        if frac is None:
            self.bar.setRange(0, 0)
        else:
            self.bar.setRange(0, 1000)
            self.bar.setValue(int(frac * 1000))
        self.detail.setText(detail)

    def add_recheck(self, fn):
        if getattr(self, "_recheck", None):
            return
        self._recheck = QPushButton("Check again")
        self._recheck.setCursor(Qt.PointingHandCursor)
        self._recheck.clicked.connect(fn)
        self.layout().insertWidget(self.layout().count() - 1, self._recheck)

    def show_permissions(self, rows: list[tuple[str, str, bool, object]]):
        """rows: (name, why, granted, open_settings_callable)"""
        while self.perm_box.count():
            item = self.perm_box.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        if not rows:
            return
        head = QLabel(winfix.say("Allow Roxxe on this Mac"))
        head.setStyleSheet("font-weight: 600; margin-top: 8px;")
        self.perm_box.addWidget(head)
        for name, why, granted, opener in rows:
            row = QWidget()
            h = QHBoxLayout(row)
            h.setContentsMargins(0, 0, 0, 0)
            txt = QLabel(f"<b>{name}</b><br><span style='color:#8a8a94;font-size:12px'>{why}</span>")
            txt.setWordWrap(True)
            h.addWidget(txt, 1)
            if granted:
                ok = QLabel("<span style='color:#16a34a'>Allowed</span>")
                h.addWidget(ok)
            else:
                b = QPushButton("Open Settings")
                b.setCursor(Qt.PointingHandCursor)
                b.clicked.connect(opener)
                h.addWidget(b)
            self.perm_box.addWidget(row)


def _rr_point(r: QRectF, rad: float, u: float, panel_r: float = PANEL_R):
    """A point (and the outward direction) at fraction u around a rounded rectangle grown by
    rad - panel_r around r."""
    grow = rad - panel_r
    x0, y0, x1, y1 = r.left() - grow, r.top() - grow, r.right() + grow, r.bottom() + grow
    w, h = x1 - x0 - 2 * rad, y1 - y0 - 2 * rad
    arc = math.pi * rad / 2
    segs = [("line", w), ("arc", arc), ("line", h), ("arc", arc), ("line", w), ("arc", arc), ("line", h), ("arc", arc)]
    total = sum(L for _, L in segs)
    d = (u % 1.0) * total
    corners = [(x1 - rad, y0 + rad), (x1 - rad, y1 - rad), (x0 + rad, y1 - rad), (x0 + rad, y0 + rad)]
    for i, (kind, L) in enumerate(segs):
        if d <= L or i == len(segs) - 1:
            f = d / L if L else 0
            side = i // 2
            if kind == "line":
                if side == 0:
                    return QPointF(x0 + rad + f * w, y0), QPointF(0, -1)
                if side == 1:
                    return QPointF(x1, y0 + rad + f * h), QPointF(1, 0)
                if side == 2:
                    return QPointF(x1 - rad - f * w, y1), QPointF(0, 1)
                return QPointF(x0, y1 - rad - f * h), QPointF(-1, 0)
            cx, cy = corners[side]
            a = -math.pi / 2 + side * math.pi / 2 + f * math.pi / 2
            n = QPointF(math.cos(a), math.sin(a))
            return QPointF(cx + rad * n.x(), cy + rad * n.y()), n
        d -= L
    return QPointF(x0, y0), QPointF(0, -1)


def goo_path(panel: QRectF, panel_r: float, t: float, n: int = 140, off: float = GOO_OFF,
             amp: float = GOO_AMP) -> QPainterPath:
    """A wavy, flowing outline around the panel: always outside it, never still, never fast."""
    pts = []
    for i in range(n):
        u = i / n
        pt, nrm = _rr_point(panel, panel_r + off, u, panel_r)
        a = 2 * math.pi * u
        wob = amp * (0.5 * math.sin(4 * a + t * 0.8) + 0.3 * math.sin(7 * a - t * 1.1)
                         + 0.2 * math.sin(11 * a + t * 1.6) + 0.15 * math.sin(2 * a - t * 0.5))
        wob = max(-off + 4, wob)  # the goo never cuts into the chat
        pts.append(QPointF(pt.x() + nrm.x() * wob, pt.y() + nrm.y() * wob))
    path = QPainterPath()
    mid = lambda a, b: QPointF((a.x() + b.x()) / 2, (a.y() + b.y()) / 2)  # noqa: E731
    path.moveTo(mid(pts[-1], pts[0]))
    for i in range(n):
        path.quadTo(pts[i], mid(pts[i], pts[(i + 1) % n]))
    path.closeSubpath()
    return path


_rm = {"at": 0.0, "on": False}


def reduce_motion() -> bool:
    """The Mac's Accessibility > Display > Reduce motion setting: when on, the goo holds still."""
    import time

    if time.time() - _rm["at"] > 30:
        _rm["at"] = time.time()
        try:
            from AppKit import NSWorkspace

            ws = NSWorkspace.sharedWorkspace()
            _rm["on"] = bool(ws.respondsToSelector_("accessibilityDisplayShouldReduceMotion")
                             and ws.accessibilityDisplayShouldReduceMotion())
        except Exception:  # noqa: BLE001 - not a Mac
            _rm["on"] = False
    return _rm["on"]


def paint_goo(p: QPainter, area: QRectF, margin: float, panel_r: float, t: float, accent_hex: str,
              off: float = GOO_OFF, amp: float = GOO_AMP, droplets: bool = False) -> None:
    """Roxxe's panel look (Ask panel): a calm, solid dark glass card with a fine hairline edge, a soft shadow and a
    faint top light, like Apple's own panels. It doesn't animate (the old flowing goo did, which looked busy and cost
    processor time). The name is kept so every caller stays the same."""
    p.setRenderHint(QPainter.Antialiasing)
    panel = area.adjusted(margin, margin, -margin, -margin)
    radius = min(panel_r, 18.0)
    # soft shadow: a few faint, growing rounded rectangles under the card
    for i, alpha in enumerate((26, 18, 11, 6)):
        grow = 2 + i * 3.5
        sh = QPainterPath()
        sh.addRoundedRect(panel.adjusted(-grow, -grow + 6, grow, grow + 10), radius + grow, radius + grow)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, alpha))
        p.drawPath(sh)
    card = QPainterPath()
    card.addRoundedRect(panel, radius, radius)
    fill = QLinearGradient(panel.topLeft(), panel.bottomLeft())
    fill.setColorAt(0.0, QColor(30, 31, 37, 250))
    fill.setColorAt(1.0, QColor(20, 21, 26, 250))
    p.setBrush(fill)
    p.drawPath(card)
    # hairline edge, a touch brighter at the top (light from above)
    edge = QLinearGradient(panel.topLeft(), panel.bottomLeft())
    edge.setColorAt(0.0, QColor(255, 255, 255, 46))
    edge.setColorAt(1.0, QColor(255, 255, 255, 14))
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QBrush(edge), 1.0))
    p.drawPath(card)


class Tile(QWidget):
    moved = Signal()

    def __init__(self, url: str, profile_dir: str, accent: str = "#6d5dfc"):
        super().__init__(None, Qt.Window)  # a real Mac window: native buttons, resizing, rounded corners, full screen
        if sys.platform == "darwin":  # the page runs right up to the top edge, under Apple's window buttons
            self.setWindowFlag(Qt.ExpandedClientAreaHint, True)
            self.setWindowFlag(Qt.NoTitleBarBackgroundHint, True)
            if hasattr(Qt, "WA_ContentsMarginsRespectsSafeArea"):  # don't leave a strip free for the title bar
                self.setAttribute(Qt.WA_ContentsMarginsRespectsSafeArea, False)
        from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile
        from PySide6.QtWebEngineWidgets import QWebEngineView

        self.url = url
        self.accent = accent
        self.pinned = False
        self.setWindowTitle("Roxxe")
        self.setMinimumSize(380, 420)
        self.setStyleSheet("Tile { background: #131314; }")
        self.frame = QWidget(self)
        self.frame.setObjectName("frame")
        if hasattr(Qt, "WA_ContentsMarginsRespectsSafeArea"):
            self.frame.setAttribute(Qt.WA_ContentsMarginsRespectsSafeArea, False)
        self.frame.setStyleSheet("QWidget#frame { background: #131314; } QLabel { color: #f4f4f5; }")
        self._glow_t = 0.0
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(self.frame)
        lay = QVBoxLayout(self.frame)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.stack = QStackedLayout()
        lay.addLayout(self.stack, 1)
        self.setup = SetupView()
        self.setup.layout().setContentsMargins(22, 60, 22, 22)  # below the floating buttons
        self.stack.addWidget(self.setup)

        profile = QWebEngineProfile("click", self)
        profile.setPersistentStoragePath(profile_dir)
        profile.setPersistentCookiesPolicy(QWebEngineProfile.ForcePersistentCookies)
        profile.downloadRequested.connect(self._download)

        class Page(QWebEnginePage):
            def acceptNavigationRequest(page, qurl, nav_type, is_main):  # noqa: N805
                # Links to other websites open in your normal browser, not inside the tile.
                if is_main and qurl.host() not in (QUrl(self.url).host(), "") and qurl.scheme() in ("http", "https"):
                    QDesktopServices.openUrl(qurl)
                    return False
                return super().acceptNavigationRequest(qurl, nav_type, is_main)

        self.web = QWebEngineView()
        self.web.setPage(Page(profile, self.web))
        # solid: no see-through redrawing (smooth, light on the GPU). The colour matches the page's Light/Dark look, so
        # opening the window in Light mode doesn't flash dark first (remembered from the last time it loaded).
        self._bg_file = Path(profile_dir) / "page_bg.txt" if profile_dir else None
        try:
            bg = self._bg_file.read_text().strip() if self._bg_file and self._bg_file.exists() else ""
        except OSError:
            bg = ""
        self.web.page().setBackgroundColor(QColor(bg if QColor.isValidColorName(bg) else "#131314"))
        try:
            from PySide6.QtWebEngineCore import QWebEngineSettings

            # no added scroll animation: the Mac's own trackpad scrolling is already smooth, and an extra animation on
            # top makes scrolling lag behind your fingers (it felt sticky)
            self.web.settings().setAttribute(QWebEngineSettings.ScrollAnimatorEnabled, False)
        except Exception:  # noqa: BLE001
            pass
        self.web.loadFinished.connect(self._loaded)
        self.web.page().renderProcessTerminated.connect(
            lambda status, code: __import__("logging").getLogger("click.tile").error(
                "chat window renderer stopped: %s (exit %s)", status, code))
        self.stack.addWidget(self.web)
        self._tries = 0
        self._want_chat = False
        self.header = Header(self)  # floats over the page (made after the page so it sits on top)
        self.header.raise_()
        self._size_file = Path(profile_dir) / "window_size.txt" if profile_dir else None
        self.resize(*self._first_size())
        self.place_top_right()
        # instant hover without cursor glitches: macOS only gives hover to the active window. When Roxxe is already the
        # app in front (you just clicked the orb or the Ask box) and the mouse moves onto this window, it becomes the
        # active window, so buttons light up right away with the Mac's own mouse events. (Feeding the page pretend
        # mouse positions made the cursor flicker between shapes, so that's not done.) When another app is in front,
        # it behaves like every Mac window: a click brings it forward.
        self._hover_pump = QTimer(self)
        self._hover_pump.timeout.connect(self._take_hover)
        self._took_hover = False
        self._hover_pump.start(50)
        self.typing_elsewhere = lambda: False  # set by the app: the Ask box is open (don't take the keyboard from it)

    def _take_hover(self) -> None:
        from PySide6.QtGui import QCursor

        if not self.frameGeometry().contains(QCursor.pos()):
            self._took_hover = False
            return
        if not self.isVisible() or self.isActiveWindow() or QApplication.mouseButtons() != Qt.NoButton:
            return
        if QApplication.applicationState() != Qt.ApplicationActive or self.typing_elsewhere():
            return
        inside = self.frameGeometry().contains(QCursor.pos())
        if inside and not self._took_hover:
            self._took_hover = True  # once per visit: asking again and again resets the cursor and makes it flicker
            self.activateWindow()
        elif not inside:
            self._took_hover = False

    def _first_size(self) -> tuple[int, int]:
        """The size it had last time, or a comfortable one with room for the side menu, never bigger than the screen."""
        geo = QApplication.primaryScreen().availableGeometry()
        w, h = 1080, 760
        try:
            w, h = (int(x) for x in self._size_file.read_text().split())
        except (AttributeError, OSError, ValueError):
            pass
        side = 24 if sys.platform == "darwin" else 24 + ORB_ROOM  # its close button is where the orb sits: keep them apart
        return max(380, min(w, geo.width() - side)), max(420, min(h, geo.height() - 48))

    def _keep_size(self) -> None:
        if self._size_file and self.isVisible() and not (self.isMaximized() or self.isFullScreen()):
            try:
                self._size_file.write_text(f"{self.width()} {self.height()}")
            except OSError:
                pass

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.isVisible():
            if not hasattr(self, "_size_timer"):
                self._size_timer = QTimer(self)
                self._size_timer.setSingleShot(True)
                self._size_timer.timeout.connect(self._keep_size)
            self._size_timer.start(600)
        self.header.setGeometry(0, 0, self.frame.width(), self.header.height())
        self.header.raise_()

    def web_click(self, selector: str) -> None:
        """A floating button presses the matching button inside the page."""
        import json

        self.web.page().runJavaScript(f"(document.querySelector({json.dumps(selector)})||{{click(){{}}}}).click()")

    def moveEvent(self, e):
        super().moveEvent(e)
        # tell the orb where the chat went, once the window stops moving
        if not hasattr(self, "_moved_timer"):
            self._moved_timer = QTimer(self)
            self._moved_timer.setSingleShot(True)
            self._moved_timer.timeout.connect(self.moved.emit)
        self._moved_timer.start(150)

    # ---- liquid glass look ------------------------------------------------------------------------------
    def closeEvent(self, e):
        """The red close button hides the chat (Roxxe keeps running in the menu bar)."""
        e.ignore()
        self.hide_tile()

    # ---- window behaviour ------------------------------------------------------------------------------
    def place_top_right(self):
        geo = QApplication.primaryScreen().availableGeometry()
        self.move(max(geo.left(), geo.right() - self.width() - (MARGIN if sys.platform == "darwin" else ORB_ROOM)), geo.top() + MARGIN)

    def toggle(self):
        if self.isVisible():
            self.hide_tile()
        else:
            self.show_tile()

    def _fade(self, start: float, end: float, after=None):
        self._anim = QPropertyAnimation(self, b"windowOpacity", self)
        self._anim.setDuration(180)
        self._anim.setStartValue(start)
        self._anim.setEndValue(end)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        if after:
            self._anim.finished.connect(after)
        self._anim.start()

    def hide_tile(self):
        self._fade(1.0, 0.0, lambda: (self.hide(), self.setWindowOpacity(1.0)))

    def place_under(self, bubble):
        """Open just below the bubble, kept on screen."""
        geo = (bubble.screen() or QApplication.primaryScreen()).availableGeometry()
        b = bubble.home_geometry() if hasattr(bubble, 'home_geometry') else bubble.frameGeometry()
        x = min(max(geo.left() + 8, b.right() - self.width() + 4), geo.right() - self.width() - 8)
        y = b.bottom() + 4
        if y + self.height() > geo.bottom() - 8:
            y = max(geo.top() + 8, b.top() - self.height() - 4)
        if y < b.bottom() and x + self.width() > b.left() and b.left() - 4 - self.width() >= geo.left():
            x = b.left() - 4 - self.width()  # no room below the orb: beside it, so it never covers the window's buttons
        self.move(x, y)

    def show_tile(self):
        self.setWindowOpacity(0.0)
        self.show()
        self.raise_()
        self.activateWindow()
        self._fade(0.0, 1.0)
        if sys.platform == "darwin":
            _mac_round_and_float(self, self.pinned)
        self._title_colour()

    def _title_colour(self) -> None:
        if sys.platform == "win32":
            try:
                from .winsys import title_bar

                title_bar(int(self.winId()), self.web.page().backgroundColor().name())
            except Exception:  # noqa: BLE001 - only looks
                pass

    def toggle_pin(self):
        self.pinned = not self.pinned
        self.header.pin.checked_look = self.pinned
        self.header.pin.update()
        if sys.platform != "darwin":
            self.setWindowFlag(Qt.WindowStaysOnTopHint, self.pinned)
        self.show_tile()

    def open_in_browser(self):
        QDesktopServices.openUrl(QUrl(self.url))

    def show_chat(self, url: str | None = None):
        """Load the chat. Until it answers, show "Starting Roxxe…" and keep retrying (never an error page)."""
        if url:
            self.url = url
        self._want_chat = True
        self._tries = 0
        if self.stack.currentWidget() is not self.web:
            self.setup.title.setText("Starting Roxxe…")
            self.setup.sub.setText("Getting everything ready. This takes a few seconds on the first start.")
            self.setup.set_progress(None, "")
            self.setup.cont.hide()
        self._load()

    def _load(self):
        conv = getattr(self, "_open_conv", None)
        self.web.setUrl(QUrl(self.url + ("&" if "?" in self.url else "?") + "tile=1" + (f"&conv={int(conv)}" if conv else "")))

    def open_conversation(self, conv_id) -> None:
        """Show this chat (from the small chat's "Full chat"), including an answer that's still coming in."""
        if not conv_id:
            return
        self._open_conv = int(conv_id)
        if self.stack.currentWidget() is self.web:
            self.web.page().runJavaScript(f"window.roxxeOpen && window.roxxeOpen({int(conv_id)})")
        else:
            self._load()

    def _loaded(self, ok: bool):
        if not self._want_chat:
            return
        if ok:
            self.stack.setCurrentWidget(self.web)
            self._match_page_colour()
            return
        self._tries += 1
        self.stack.setCurrentWidget(self.setup)
        if self._tries in (8, 20, 40):  # say plainly what's wrong, but keep trying
            self.setup.title.setText("The full chat window can't load yet")
            err = getattr(getattr(self, "hub", None), "last_error", "")
            self.setup.sub.setText(_diagnose(self.url) + (f"\n\nError: {err}" if err else "") + "\n\nYou can still chat: click the orb in the top-right "
                                   "to open Ask Roxxe. Details: ~/Library/Application Support/Roxxe/companion.log")
        QTimer.singleShot(1500, self._load)

    def _match_page_colour(self):
        """Paint behind the page in the page's own background colour (Light or Dark), now and on the next start."""
        js = ("(() => { const c = getComputedStyle(document.body).backgroundColor.match(/\\d+/g) || [];"
              " return c.length >= 3 ? '#' + c.slice(0, 3).map(n => (+n).toString(16).padStart(2, '0')).join('') : ''; })()")

        def got(hex_):
            if isinstance(hex_, str) and QColor.isValidColorName(hex_):
                self.web.page().setBackgroundColor(QColor(hex_))
                try:
                    self._bg_file and self._bg_file.write_text(hex_)
                    self._title_colour()
                    IconButton.light = QColor(hex_).lightness() > 128
                    self.header.update()
                    for b in self.header.findChildren(IconButton):
                        b.update()
                except OSError:
                    pass
        try:
            self.web.page().runJavaScript(js, 0, got)
        except Exception:  # noqa: BLE001 - only a nicety
            pass

    def show_setup(self):
        self.stack.setCurrentWidget(self.setup)

    def _download(self, item):
        from pathlib import Path

        folder = Path.home() / "Downloads"
        item.setDownloadDirectory(str(folder))
        item.accept()

    def bottom_left_global(self) -> QPoint:
        g = self.frameGeometry()
        return QPoint(g.left() + 30, g.top() + 60)

    def showEvent(self, e):
        super().showEvent(e)
        QTimer.singleShot(0, self.moved.emit)


def _diagnose(url: str) -> str:
    import logging

    import httpx

    try:
        httpx.get(url + "/api/status", timeout=3).raise_for_status()
        msg = "Roxxe's chat part is running, but this window couldn't display it (a web view problem)."
    except Exception as exc:  # noqa: BLE001
        msg = f"Roxxe's chat part isn't answering ({exc.__class__.__name__}). It restarts itself automatically."
    logging.getLogger("click.tile").warning("chat window not loading: %s", msg)
    return msg


def _mac_round_and_float(widget, pinned: bool) -> None:
    """The modern Mac look: content runs under a see-through title bar, Apple's own window buttons sit over Roxxe's
    header, no title text. Pinned keeps it above other apps on every Space; otherwise it's a normal window that can
    go full screen."""
    if QApplication.platformName() != "cocoa":
        return
    try:
        import objc

        win = objc.objc_object(c_void_p=int(widget.winId())).window()
        win.setStyleMask_(win.styleMask() | (1 << 15))   # full-size content view
        win.setTitlebarAppearsTransparent_(True)
        win.setTitleVisibility_(1)                       # hidden title
        win.setLevel_(3 if pinned else 0)                # floating / normal
        win.setCollectionBehavior_(((1 << 0) | (1 << 8)) if pinned else (1 << 7))  # all Spaces / can go full screen
        win.setHasShadow_(True)
    except Exception:  # noqa: BLE001
        pass
