"""Your bots (helpers) as little glass bubbles that slide out from Roxxe's orb when you hover over it.

They stay hidden normally. Move the mouse onto the orb and they slide out one after another in a neat row toward the
middle of the screen, as clear glass bubbles tinted with each helper's colour and showing its line icon. Move away
and they tuck back into the orb. Hover a bubble to see its name; click it to talk to it (the Ask box opens with
"@Name " ready). A helper that's working shows a soft ring.

Light on the computer: while they're hidden it only checks where the mouse is a few times a second; it draws
frames only while they're out or moving.
"""
from __future__ import annotations

import math
import time

from PySide6.QtCore import QByteArray, QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QCursor, QImage, QLinearGradient, QPainter, QPen, QRadialGradient, QRegion
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication, QToolTip, QWidget

MINI = 34            # a bubble's size
GAP = 10             # space between bubbles
PAD = 10             # room around the row (for the shadow and the hover grow)
MAX_BOTS = 10
NEAR = 26            # how close (beyond the orb's edge) the mouse must come to bring them out
STAY = 0.7           # seconds they wait after the mouse leaves, so you can reach them
SPARK = "M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z"


def ease_out_back(x: float) -> float:
    """0..1 -> 0..1 with a small, soft overshoot (a springy slide)."""
    x = max(0.0, min(1.0, x))
    c = 1.35
    return 1 + (c + 1) * (x - 1) ** 3 + c * (x - 1) ** 2


def row_offsets(n: int, direction: int) -> list[float]:
    """How far along the row (from the orb's edge) each bubble's centre sits, in the given direction (+1 / -1)."""
    return [direction * (MINI / 2 + i * (MINI + GAP)) for i in range(n)]


class BotSwarm(QWidget):
    picked = Signal(dict)   # a helper was clicked

    def __init__(self, bubble):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
                         | Qt.NoDropShadowWindowHint | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_MacAlwaysShowToolWindow)
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)
        self.bubble = bubble
        self.bots: list[dict] = []
        self.running: set[str] = set()
        self.flash: dict[str, float] = {}
        self.born: dict[str, float] = {}
        self._spots: list[tuple[QPointF, dict, float]] = []
        self._out = 0.0            # 0 = tucked in, 1 = fully out
        self._want = 0.0
        self._last_near = 0.0
        self._hover: str | None = None
        self._dir = -1
        self._last_t = time.monotonic()
        # cheap check of where the mouse is (always), and smooth frames only while something is moving or out
        self.watch = QTimer(self)
        self.watch.timeout.connect(self._check)
        self.watch.start(80)
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self._tick)
        bubble.moved.connect(self.follow)

    # ---- data from the hub -----------------------------------------------------------------------------------------
    def set_bots(self, bots: list[dict]) -> None:
        now = time.time()
        for b in bots:
            self.born.setdefault(b.get("id"), now)
        ids = {b.get("id") for b in bots}
        self.born = {k: v for k, v in self.born.items() if k in ids}
        self.bots = [b for b in bots if not b.get("paused")][:MAX_BOTS]
        self._layout()
        if self.isVisible():
            self.update()

    def set_running(self, bot_id: str, running: bool) -> None:
        if running:
            self.running.add(bot_id)
        else:
            self.running.discard(bot_id)
            self.flash[bot_id] = time.time()
        if self.isVisible():
            self.update()

    # ---- where things are ------------------------------------------------------------------------------------------
    def _orb_rect(self) -> QRect:
        return self.bubble.geometry()

    def _direction(self) -> int:
        """Slide toward the middle of the screen (left when the orb is on the right half)."""
        g = self._orb_rect()
        scr = QApplication.screenAt(g.center()) or QApplication.primaryScreen()
        return -1 if g.center().x() > scr.availableGeometry().center().x() else 1

    def _layout(self) -> None:
        """Size and place the window so it holds the whole row beside the orb."""
        n = max(1, len(self.bots))
        g = self._orb_rect()
        self._dir = self._direction()
        length = n * MINI + (n - 1) * GAP + 2 * PAD
        h = MINI + 2 * PAD
        cy = g.center().y()
        if self._dir < 0:
            x = g.left() + 6 - length
        else:
            x = g.right() - 6
        self.setGeometry(int(x), int(cy - h / 2), int(length), int(h))

    def follow(self) -> None:
        if self.isVisible():
            self._layout()

    def _mouse_near(self) -> bool:
        if not self.bubble.isVisible() or getattr(self.bubble, "tucked", False):
            return False
        pos = QCursor.pos()
        g = self._orb_rect()
        c = g.center()
        r = g.width() / 2 + NEAR
        if (pos.x() - c.x()) ** 2 + (pos.y() - c.y()) ** 2 <= r * r:
            return True
        return self.isVisible() and self._out > 0.2 and self.geometry().adjusted(-8, -12, 8, 12).contains(pos)

    # ---- motion ----------------------------------------------------------------------------------------------------
    def _check(self) -> None:
        if not self.bots:
            if self.isVisible():
                self.hide()
            return
        now = time.monotonic()
        if self._mouse_near():
            self._last_near = now
        want = 1.0 if now - self._last_near < STAY else 0.0
        if want != self._want:
            self._want = want
            if want:
                self._layout()
                self.show()
                self.raise_()
            self._last_t = now
        # whenever they aren't where they should be (out, or tucked away), make sure they're moving there: they can
        # never get stuck half-way or left out, whatever happened in between
        if (self._want and self._out < 1.0) or (not self._want and (self._out > 0.0 or self.isVisible())):
            if not self.timer.isActive():
                self._last_t = now
                self.timer.start(16)

    def _tick(self) -> None:
        now = time.monotonic()
        dt = min(0.05, now - self._last_t)
        self._last_t = now
        speed = 3.2 if self._want else 4.5  # out over about 0.3 s, back in a little quicker
        self._out = min(1.0, self._out + dt * speed) if self._want else max(0.0, self._out - dt * speed)
        busy = bool(self.running)
        if self._out <= 0.0 and not self._want:
            self.timer.stop()
            self.hide()
            return
        if self._out >= 1.0 and self._want and not busy and not self._hover:
            self.timer.setInterval(100)  # fully out and still: hardly any drawing needed
        else:
            self.timer.setInterval(16)
        self._place()
        self.update()

    def _place(self) -> None:
        cy = self.height() / 2
        base = (self.width() - PAD) if self._dir < 0 else PAD
        spots = []
        n = len(self.bots)
        for i, (off, bot) in enumerate(zip(row_offsets(n, self._dir), self.bots)):
            # each one leaves a moment after the one before it (a little ripple), and comes back first-in-last-out
            delay = 0.12 * i / max(1, n)
            k = (self._out - delay) / (1 - delay) if self._out > delay else 0.0
            k = ease_out_back(k) if self._want else k * k * (3 - 2 * k)
            x = base + off * k - self._dir * (1 - k) * 4
            spots.append((QPointF(x, cy), bot, max(0.0, min(1.0, k))))
        self._spots = spots
        region = QRegion()
        for p, _, k in spots:
            if k > 0.05:
                rr = MINI / 2 + 4
                region = region.united(QRegion(QRect(int(p.x() - rr), int(p.y() - rr), int(2 * rr), int(2 * rr)),
                                               QRegion.Ellipse))
        if not region.isEmpty():
            self.setMask(region)

    # ---- drawing: clear glass bubbles ------------------------------------------------------------------------------
    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        now = time.time()
        for pt, bot, k in self._spots:
            if k <= 0.02:
                continue
            bid = bot.get("id")
            col = QColor(str(bot.get("color") or "#6d5dfc"))
            size = MINI * (0.55 + 0.45 * k) * (1.1 if self._hover == bid else 1.0)
            r = size / 2
            p.setOpacity(min(1.0, k * 1.4))
            rect = QRectF(pt.x() - r, pt.y() - r, size, size)
            # the glass body: the helper's colour, see-through, lighter at the top
            body = QLinearGradient(rect.topLeft(), rect.bottomLeft())
            top, bottom = QColor(col), QColor(col)
            top.setAlpha(120)
            bottom.setAlpha(70)
            body.setColorAt(0, top.lighter(130))
            body.setColorAt(1, bottom)
            p.setPen(Qt.NoPen)
            p.setBrush(body)
            p.drawEllipse(rect)
            # a soft inner light, and the bright edge where the light hits
            inner = QRadialGradient(pt + QPointF(-r * 0.3, -r * 0.35), r * 1.1)
            inner.setColorAt(0, QColor(255, 255, 255, 46))
            inner.setColorAt(1, QColor(255, 255, 255, 0))
            p.setBrush(inner)
            p.drawEllipse(rect)
            rim = QLinearGradient(rect.topLeft(), rect.bottomRight())
            rim.setColorAt(0.0, QColor(255, 255, 255, 190))
            rim.setColorAt(0.45, QColor(255, 255, 255, 30))
            rim.setColorAt(0.85, QColor(255, 255, 255, 25))
            rim.setColorAt(1.0, QColor(255, 255, 255, 90))
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(rim, 1.0))
            p.drawEllipse(rect.adjusted(0.5, 0.5, -0.5, -0.5))
            # working: a soft breathing ring; just finished: a short glow
            glow = max(0.0, 1 - (now - self.flash.get(bid, 0)) / 3) if bid in self.flash else 0.0
            if bid in self.running or glow:
                ring = QColor(col)
                ring.setAlphaF((0.35 + 0.25 * math.sin(now * 5)) if bid in self.running else 0.5 * glow)
                p.setPen(QPen(ring, 2))
                p.drawEllipse(rect.adjusted(-3, -3, 3, 3))
            icon = self._glyph(str(bot.get("glyph_path") or SPARK))
            gs = size * 0.5
            p.drawImage(QRectF(pt.x() - gs / 2, pt.y() - gs / 2, gs, gs), icon)
        p.end()

    _glyphs: dict = {}

    @classmethod
    def _glyph(cls, path: str) -> QImage:
        """The helper's line icon (the same drawing as on the AI helpers page), drawn in white once."""
        img = cls._glyphs.get(path)
        if img is None:
            svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="white" '
                   'stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="'
                   + path.replace('"', "") + '"/></svg>')
            img = QImage(96, 96, QImage.Format_ARGB32_Premultiplied)
            img.fill(Qt.transparent)
            pr = QPainter(img)
            QSvgRenderer(QByteArray(svg.encode())).render(pr)
            pr.end()
            cls._glyphs[path] = img
        return img

    # ---- mouse -----------------------------------------------------------------------------------------------------
    def _at(self, pos) -> dict | None:
        for pt, bot, k in self._spots:
            if k > 0.5 and (pt.x() - pos.x()) ** 2 + (pt.y() - pos.y()) ** 2 <= (MINI / 2 + 3) ** 2:
                return bot
        return None

    def mouseMoveEvent(self, e):
        self._last_near = time.monotonic()
        bot = self._at(e.position())
        hid = bot.get("id") if bot else None
        if hid != self._hover:
            self._hover = hid
            if not self.timer.isActive():
                self.timer.start(16)
            if bot:
                QToolTip.showText(e.globalPosition().toPoint(), f"{bot.get('name', '')}\nClick to talk to it", self)
            else:
                QToolTip.hideText()

    def leaveEvent(self, e):
        self._hover = None
        QToolTip.hideText()
        super().leaveEvent(e)

    def mouseReleaseEvent(self, e):
        bot = self._at(e.position())
        if bot and e.button() == Qt.LeftButton:
            self._want = 0.0
            self._last_near = 0.0
            if not self.timer.isActive():
                self.timer.start(16)
            self.picked.emit(bot)
