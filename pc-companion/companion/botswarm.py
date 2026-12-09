"""Your bots as little orbs floating around Roxxe's orb.

Each bot you make (in the Bots page, or by saying "make a bot that...") shows up here as a mini orb in its own colour
with a clean line icon for what it does. They drift gently on an arc around the big orb, on the side facing the middle of the screen so they
never hang off the edge. A new bot pops in; a bot that's working pulses. Click one to talk to it (the Ask box opens
with "@Name " ready), hover to see its name. They hide with the orb when it tucks into the wall.

Only the little orbs take clicks: everything else in this window lets the mouse straight through.
"""
from __future__ import annotations

import math
import time

from PySide6.QtCore import QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtCore import QByteArray
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen, QRadialGradient, QRegion
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication, QToolTip, QWidget

MINI = 28            # a mini orb's size
RING = 66            # how far they float from the middle of the big orb
PAD = 22
SPAN_MAX = 250       # degrees of arc they may spread over
SPARK = "M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z"


def arc_angles(n: int, facing: float, t: float = 0.0) -> list[float]:
    """Where each of n bots sits (degrees), spread on an arc centred on `facing`, drifting gently with time t."""
    if n <= 0:
        return []
    step = min(42.0, SPAN_MAX / max(1, n - 1)) if n > 1 else 0.0
    start = facing - step * (n - 1) / 2
    return [start + i * step + 5.0 * math.sin(t * 0.45 + i * 1.3) for i in range(n)]


class BotSwarm(QWidget):
    picked = Signal(dict)   # a bot was clicked

    def __init__(self, bubble):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
                         | Qt.NoDropShadowWindowHint | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_MacAlwaysShowToolWindow)
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)
        side = 2 * (RING + MINI // 2 + PAD)
        self.setFixedSize(side, side)
        self.bubble = bubble
        self.bots: list[dict] = []
        self.running: set[str] = set()
        self.flash: dict[str, float] = {}     # bot id -> when it finished something (a little glow)
        self.born: dict[str, float] = {}      # bot id -> when it appeared (pop-in)
        self._spots: list[tuple[QPointF, dict]] = []
        self._t0 = time.monotonic()
        self._shown = 0.0                     # fades with the orb
        self._hover: str | None = None
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.start(10)     # 100 frames a second: they glide, never step
        bubble.moved.connect(self.follow)  # dragging the orb: stay with it on the same frame, never trail behind
        self._ang: dict[str, float] = {}      # where each bot is now (eases toward where it should be)
        self._mask_at = 0.0

    # ---- data from the hub -----------------------------------------------------------------------------------------
    def set_bots(self, bots: list[dict]) -> None:
        now = time.time()
        first = not self.bots and not self.born
        ids = {b.get("id") for b in bots}
        for b in bots:
            if b.get("id") not in self.born:
                self.born[b.get("id")] = now - (5 if first else 0)  # the ones you already had don't pop at startup
        self.born = {k: v for k, v in self.born.items() if k in ids}
        self.bots = [b for b in bots if not b.get("paused")][:12]
        self._tick()

    def set_running(self, bot_id: str, running: bool) -> None:
        if running:
            self.running.add(bot_id)
        else:
            self.running.discard(bot_id)
            self.flash[bot_id] = time.time()

    # ---- placement -------------------------------------------------------------------------------------------------
    def _orb_center(self) -> QPointF:
        g = self.bubble.geometry()
        return QPointF(g.center())

    def _facing(self, c: QPointF) -> float:
        """Toward the middle of the screen (Qt's y goes down, so angles go clockwise)."""
        scr = QApplication.screenAt(c.toPoint()) or QApplication.primaryScreen()
        mid = QPointF(scr.availableGeometry().center())
        return math.degrees(math.atan2(mid.y() - c.y(), mid.x() - c.x()))

    def follow(self) -> None:
        if self.isVisible():
            c = self._orb_center()
            self.move(int(c.x() - self.width() / 2), int(c.y() - self.height() / 2))

    def _tick(self) -> None:
        b = self.bubble
        want = 1.0 if (self.bots and b is not None and b.isVisible() and not b.tucked
                       and b.windowOpacity() > 0.85) else 0.0
        self._shown += (want - self._shown) * 0.25
        if self._shown < 0.03:
            if self.isVisible():
                self.hide()
            return
        c = self._orb_center()
        self.move(int(c.x() - self.width() / 2), int(c.y() - self.height() / 2))
        now = time.monotonic()
        dt = min(0.05, now - getattr(self, "_last_t", now - 0.016))
        self._last_t = now
        t = now - self._t0
        local = QPointF(self.width() / 2, self.height() / 2)
        spots = []
        ease = 1 - math.exp(-dt * 4.0)  # glide to a new place over about half a second (a new bot, a moved orb)
        for ang, bot in zip(arc_angles(len(self.bots), self._facing(c), t), self.bots):
            bid = bot.get("id")
            cur = self._ang.get(bid, ang)
            diff = (ang - cur + 180) % 360 - 180  # the short way round
            cur += diff * ease
            self._ang[bid] = cur
            seed = (sum(map(ord, str(bid))) % 17) / 3.0
            r = RING + 2.5 * math.sin(t * 1.2 + seed)  # a gentle float in and out
            a = math.radians(cur)
            p = local + QPointF(r * math.cos(a), r * math.sin(a) + 1.5 * math.sin(t * 1.7 + seed))
            spots.append((p, bot))
        self._spots = spots
        if now - self._mask_at > 0.1:  # only the bots take clicks (with room to float until the next update)
            self._mask_at = now
            region = QRegion()
            for p, _ in spots:
                pad = MINI / 2 + 7
                region = region.united(QRegion(QRect(int(p.x() - pad), int(p.y() - pad), int(2 * pad), int(2 * pad)),
                                               QRegion.Ellipse))
            if not region.isEmpty():
                self.setMask(region)
        if not self.isVisible():
            self.show()
        self.update()

    # ---- drawing ---------------------------------------------------------------------------------------------------
    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        now = time.time()
        for pt, bot in self._spots:
            bid = bot.get("id")
            age = now - self.born.get(bid, now - 5)
            pop = 1.0 if age > 0.6 else max(0.05, 1 + 0.25 * math.sin(age / 0.6 * math.pi) - (1 - age / 0.6) ** 2)
            pulse = 1.0
            if bid in self.running:
                pulse = 1 + 0.12 * (0.5 + 0.5 * math.sin(now * 7))
            size = MINI * pop * pulse * (1.12 if self._hover == bid else 1.0)
            col = QColor(str(bot.get("color") or "#6d5dfc"))
            p.setOpacity(self._shown)
            glow = max(0.0, 1 - (now - self.flash.get(bid, 0)) / 3) if bid in self.flash else 0.0
            if bid in self.running or glow:
                ring = QColor(col)
                ring.setAlphaF(0.35 if bid in self.running else 0.45 * glow)
                p.setPen(QPen(ring, 3))
                p.setBrush(Qt.NoBrush)
                p.drawEllipse(pt, size / 2 + 3, size / 2 + 3)
            g = QRadialGradient(pt + QPointF(-size * 0.18, -size * 0.2), size * 0.7)
            g.setColorAt(0.0, col.lighter(165))
            g.setColorAt(0.55, col)
            g.setColorAt(1.0, col.darker(150))
            p.setPen(QPen(QColor(255, 255, 255, 70), 1))
            p.setBrush(g)
            p.drawPath(self._drop(pt, size / 2, now + (sum(map(ord, str(bid))) % 11)))
            icon = self._glyph(str(bot.get("glyph_path") or SPARK))
            gs = size * 0.52
            p.setRenderHint(QPainter.SmoothPixmapTransform)
            p.drawImage(QRectF(pt.x() - gs / 2, pt.y() - gs / 2, gs, gs), icon)
        p.end()

    _glyphs: dict = {}

    @classmethod
    def _glyph(cls, path: str) -> QImage:
        """The bot's line icon (sent by the hub, the same drawing as on the Bots page), drawn in white once."""
        img = cls._glyphs.get(path)
        if img is None:
            svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="white" '
                   'stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><path d="'
                   + path.replace('"', "") + '"/></svg>')
            img = QImage(96, 96, QImage.Format_ARGB32_Premultiplied)
            img.fill(Qt.transparent)
            pr = QPainter(img)
            QSvgRenderer(QByteArray(svg.encode())).render(pr)
            pr.end()
            cls._glyphs[path] = img
        return img

    @staticmethod
    def _drop(c: QPointF, r: float, t: float) -> QPainterPath:
        """A little liquid drop: round, with a soft wave drifting round its edge (one smooth curve)."""
        n, pts = 20, []
        for i in range(n):
            a = 2 * math.pi * i / n
            rr = r * (1 + 0.05 * math.sin(3 * a + t * 1.6) + 0.035 * math.sin(2 * a - t * 1.1))
            pts.append(QPointF(c.x() + rr * math.cos(a), c.y() + rr * math.sin(a)))
        path = QPainterPath(pts[0])
        for i in range(n):
            p0, p1, p2, p3 = pts[i - 1], pts[i], pts[(i + 1) % n], pts[(i + 2) % n]
            path.cubicTo(p1 + (p2 - p0) / 6.0, p2 - (p3 - p1) / 6.0, p2)
        path.closeSubpath()
        return path

    # ---- mouse -----------------------------------------------------------------------------------------------------
    def _at(self, pos) -> dict | None:
        for pt, bot in self._spots:
            if (pt.x() - pos.x()) ** 2 + (pt.y() - pos.y()) ** 2 <= (MINI / 2 + 3) ** 2:
                return bot
        return None

    def mouseMoveEvent(self, e):
        bot = self._at(e.position())
        hid = bot.get("id") if bot else None
        if hid != self._hover:
            self._hover = hid
            if bot:
                tip = f"{bot.get('name', '')}\n{str(bot.get('job', ''))[:90]}\nClick to talk to it"
                QToolTip.showText(e.globalPosition().toPoint(), tip, self)
            else:
                QToolTip.hideText()

    def leaveEvent(self, e):
        self._hover = None
        QToolTip.hideText()
        super().leaveEvent(e)

    def mouseReleaseEvent(self, e):
        bot = self._at(e.position())
        if bot and e.button() == Qt.LeftButton:
            self.picked.emit(bot)
