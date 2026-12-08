"""Your bots as little orbs floating around Roxxe's orb.

Each bot you make (in the Bots page, or by saying "make a bot that...") shows up here as a mini orb in its own colour
with its emoji. They drift gently on an arc around the big orb, on the side facing the middle of the screen so they
never hang off the edge. A new bot pops in; a bot that's working pulses. Click one to talk to it (the Ask box opens
with "@Name " ready), hover to see its name. They hide with the orb when it tucks into the wall.

Only the little orbs take clicks: everything else in this window lets the mouse straight through.
"""
from __future__ import annotations

import math
import time

from PySide6.QtCore import QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QRadialGradient, QRegion
from PySide6.QtWidgets import QApplication, QToolTip, QWidget

MINI = 28            # a mini orb's size
RING = 62            # how far they float from the middle of the big orb
PAD = 22
SPAN_MAX = 250       # degrees of arc they may spread over


def arc_angles(n: int, facing: float, t: float = 0.0) -> list[float]:
    """Where each of n bots sits (degrees), spread on an arc centred on `facing`, drifting gently with time t."""
    if n <= 0:
        return []
    step = min(34.0, SPAN_MAX / max(1, n - 1)) if n > 1 else 0.0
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
        self._t0 = time.time()
        self._shown = 0.0                     # fades with the orb
        self._hover: str | None = None
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(40)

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
        t = time.time() - self._t0
        local = QPointF(self.width() / 2, self.height() / 2)
        spots = []
        for ang, bot in zip(arc_angles(len(self.bots), self._facing(c), t), self.bots):
            r = RING + 2.5 * math.sin(t * 1.4 + hash(bot.get("id")) % 7)
            p = local + QPointF(r * math.cos(math.radians(ang)), r * math.sin(math.radians(ang)))
            spots.append((p, bot))
        self._spots = spots
        region = QRegion()
        for p, _ in spots:
            region = region.united(QRegion(QRect(int(p.x() - MINI / 2 - 2), int(p.y() - MINI / 2 - 2), MINI + 4, MINI + 4),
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
            p.drawEllipse(pt, size / 2, size / 2)
            f = QFont("Apple Color Emoji")
            f.setPixelSize(max(6, int(size * 0.5)))
            p.setFont(f)
            p.setPen(QColor("white"))
            p.drawText(QRectF(pt.x() - size / 2, pt.y() - size / 2, size, size), Qt.AlignCenter,
                       str(bot.get("emoji") or "🤖"))
        p.end()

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
                tip = f"{bot.get('emoji', '')} {bot.get('name', '')}\n{str(bot.get('job', ''))[:90]}\nClick to talk to it"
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
