"""Roxxe's floating liquid bubble (the orb): click it to open or close the chat.

It's a soft, glowing blob whose edge ripples like liquid. Slow and calm when idle, brighter while Roxxe is thinking,
and red-tinted while Roxxe is using your mouse.

It stays out of the way: after a few quiet seconds it slides into the nearest side of the screen (stretching like
liquid as it moves) and fades to a faint glowing sliver. It springs back out when the mouse comes near that edge,
when Roxxe starts thinking or doing something, or when it's clicked. Drag it anywhere; it tucks into that side.
"""
from __future__ import annotations

import math
import time

from PySide6.QtCore import QEasingCurve, QParallelAnimationGroup, QPoint, QPointF, QPropertyAnimation, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QCursor, QPainter, QPainterPath, QPen, QRadialGradient, QTransform
from PySide6.QtWidgets import QApplication, QWidget

SIZE = 76          # window size (the blob itself is smaller, the rest is glow)
MARGIN = 18
PEEK = 14          # how much of the orb still shows when it's tucked into the side
QUIET_S = 6.0      # quiet seconds before it tucks away
NEAR_PX = 70       # the mouse this close to the tucked orb brings it back out


class LiquidBubble(QWidget):
    clicked = Signal()
    moved = Signal()

    def __init__(self, accent: str = "#6d5dfc"):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
                         | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_MacAlwaysShowToolWindow)
        self.setFixedSize(SIZE, SIZE)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("Roxxe: open or close the chat (Cmd/Ctrl+Shift+Space)")
        self.accent = QColor(accent)
        self.state = "idle"        # idle | thinking | acting | starting | error
        self._t0 = time.time()
        self._press: QPoint | None = None
        self._dragged = False
        self._energy = 0.0         # smoothly follows the state, so changes never jump
        geo = QApplication.primaryScreen().availableGeometry()
        self.move(geo.right() - SIZE - MARGIN + 8, geo.top() + MARGIN - 8)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(33)       # ~30 fps is plenty for a smooth ripple and stays light on the CPU
        self.tuck_enabled = True   # turned off by the setting "tuck_orb"
        self.tucked = False
        self._quiet_since = time.time()
        self._home = self.pos()    # where it sits when it's out
        self._anim: QParallelAnimationGroup | None = None
        self._last_pos = self.pos()
        self._vel = 0.0            # how fast it's moving (for the liquid stretch)
        self._frame = 0

    def set_state(self, state: str):
        if state != self.state:  # only repaint on real changes (no flicker)
            self.state = state
            if state in ("thinking", "acting", "error", "starting"):
                self.come_out()

    # ---- tucking into the side --------------------------------------------------------------------------
    def _screen(self):
        scr = QApplication.screenAt(self._home + QPoint(SIZE // 2, SIZE // 2)) or QApplication.primaryScreen()
        return scr.availableGeometry()

    def _side(self) -> str:
        geo = self._screen()
        return "left" if self._home.x() + SIZE / 2 < geo.center().x() else "right"

    def _tucked_pos(self) -> QPoint:
        geo = self._screen()
        y = max(geo.top(), min(self._home.y(), geo.bottom() - SIZE))
        x = geo.left() - SIZE + PEEK + 10 if self._side() == "left" else geo.right() - PEEK - 10
        return QPoint(x, y)

    def _slide(self, to: QPoint, opacity: float, ms: int, curve) -> None:
        if self._anim is not None:
            self._anim.stop()
        g = QParallelAnimationGroup(self)
        a = QPropertyAnimation(self, b"pos", self)
        a.setDuration(ms)
        a.setEndValue(to)
        a.setEasingCurve(curve)
        b = QPropertyAnimation(self, b"windowOpacity", self)
        b.setDuration(ms)
        b.setEndValue(opacity)
        g.addAnimation(a)
        g.addAnimation(b)
        g.start()
        self._anim = g

    def tuck(self) -> None:
        if self.tucked or not self.tuck_enabled or self._press is not None:
            return
        self.tucked = True
        self._slide(self._tucked_pos(), 0.45, 650, QEasingCurve.InOutCubic)

    def come_out(self) -> None:
        self._quiet_since = time.time()
        if not self.tucked:
            return
        self.tucked = False
        self._slide(self._home, 1.0, 520, QEasingCurve.OutBack)  # a little spring as it pops out

    def _tick(self) -> None:
        self._frame += 1
        pos = self.pos()
        self._vel += (min(1.0, (pos - self._last_pos).manhattanLength() / 25.0) - self._vel) * 0.35
        self._last_pos = pos
        if self._frame % 4 == 0:
            self._check_tuck()
        self.update()

    def _check_tuck(self) -> None:
        if not self.tuck_enabled:
            if self.tucked:
                self.come_out()
            return
        busy = self.state in ("thinking", "acting", "starting", "error") or bool(
            getattr(self, "keep_out_fn", None) and self.keep_out_fn())  # e.g. the chat is open
        cur = QCursor.pos()
        here = self.pos()
        near = abs(cur.x() - (here.x() + SIZE / 2)) < NEAR_PX + SIZE / 2 and \
            abs(cur.y() - (here.y() + SIZE / 2)) < NEAR_PX + SIZE / 2
        if self.tucked:
            if near or busy:
                self.come_out()
            return
        if busy or near or self._press is not None:
            self._quiet_since = time.time()
        elif time.time() - self._quiet_since > QUIET_S:
            self.tuck()

    # ---- drawing ---------------------------------------------------------------------------------------
    def _blob(self, c: QPointF, r: float, t: float, energy: float) -> QPainterPath:
        path = QPainterPath()
        n = 72
        for i in range(n + 1):
            a = 2 * math.pi * i / n
            wobble = (math.sin(3 * a + t * 1.3) * 0.045 + math.sin(5 * a - t * 1.9) * 0.03
                      + math.sin(2 * a + t * 0.7) * 0.035) * (1 + 1.6 * energy)
            rr = r * (1 + wobble)
            pt = QPointF(c.x() + rr * math.cos(a), c.y() + rr * math.sin(a))
            if i == 0:
                path.moveTo(pt)
            else:
                path.lineTo(pt)
        path.closeSubpath()
        return path

    def paintEvent(self, _):
        target = {"idle": 0.0, "starting": 0.1, "thinking": 0.35, "acting": 0.35, "error": 0.1,
                  "paused": 0.0}.get(self.state, 0.0)
        self._energy += (target - self._energy) * 0.08
        e = self._energy
        # Calm at all times: thinking only makes it glow a little brighter, never spin faster.
        self._phase = getattr(self, "_phase", 0.0) + 0.033 * (1 + 0.25 * e)
        t = self._phase
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c = QPointF(SIZE / 2, SIZE / 2)
        if self._vel > 0.02:  # moving: stretch sideways like a drop of liquid, squeeze a little up and down
            st = QTransform()
            st.translate(c.x(), c.y())
            st.scale(1 + 0.28 * self._vel, 1 - 0.16 * self._vel)
            st.translate(-c.x(), -c.y())
            p.setTransform(st)
        base = QColor("#ef4444") if self.state in ("acting", "error") else \
            QColor("#71717a") if self.state == "paused" else self.accent
        second = QColor("#22d3ee") if self.state not in ("acting", "error") else QColor("#f97316")
        breathe = 1 + 0.04 * math.sin(t * 1.6)
        r = SIZE * 0.30 * breathe
        # outer glow
        glow = QRadialGradient(c, SIZE / 2)
        g = QColor(base)
        g.setAlphaF(0.30 + 0.25 * e)
        glow.setColorAt(0.45, g)
        glow.setColorAt(1.0, QColor(0, 0, 0, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(glow)
        p.drawEllipse(c, SIZE / 2, SIZE / 2)
        # liquid body: a moving gradient between the accent and a cool cyan
        hx = c.x() + r * 0.45 * math.cos(t * 0.9)
        hy = c.y() + r * 0.45 * math.sin(t * 1.1)
        body = QRadialGradient(QPointF(hx, hy), r * 1.6)
        light = QColor(second)
        light.setAlphaF(0.95)
        body.setColorAt(0.0, light)
        body.setColorAt(0.55, base)
        dark = QColor(base).darker(160)
        body.setColorAt(1.0, dark)
        p.setBrush(body)
        p.drawPath(self._blob(c, r, t, e))
        # glossy highlight, like light on water
        shine = QRadialGradient(QPointF(c.x() - r * 0.35, c.y() - r * 0.45), r * 0.7)
        shine.setColorAt(0.0, QColor(255, 255, 255, 150))
        shine.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.setBrush(shine)
        p.drawPath(self._blob(c, r * 0.92, t + 0.6, e))
        if self.state == "error":
            p.setPen(QPen(QColor("white"), 2.4, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(c.x(), c.y() - 7), QPointF(c.x(), c.y() + 2))
            p.drawPoint(QPointF(c.x(), c.y() + 7))
        p.end()

    # ---- click to open/close, drag to move ---------------------------------------------------------------
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and self.tucked:
            self.come_out()  # clicking the sliver brings it out (and opens the chat, below)
        if e.button() == Qt.LeftButton:
            self._press = e.globalPosition().toPoint() - self.frameGeometry().topLeft()
            self._dragged = False

    def mouseMoveEvent(self, e):
        if self._press is not None:
            new = e.globalPosition().toPoint() - self._press
            if (new - self.pos()).manhattanLength() > 3:
                self._dragged = True
                if self._anim is not None:
                    self._anim.stop()
                self.setWindowOpacity(1.0)
                self.tucked = False
                self.move(new)
                self._home = new  # it tucks into whichever side it's left near
                self.moved.emit()

    def mouseReleaseEvent(self, e):
        if self._press is not None and not self._dragged:
            self.clicked.emit()
        self._press = None
        self._quiet_since = time.time()

    def enterEvent(self, e):  # the mouse over it: stay out
        self.come_out()
        super().enterEvent(e)

    def home_geometry(self):
        """Where the orb is when it's out (panels open next to this, even while it's tucked away)."""
        from PySide6.QtCore import QRect

        return QRect(self._home, self.size())

    def move_home(self, pos: QPoint) -> None:
        """Place the orb (from settings or the app): this is where it comes back out to."""
        self._home = QPoint(pos)
        if not self.tucked:
            self.move(pos)
