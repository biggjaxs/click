"""Roxxe's floating liquid bubble (the orb): click it to open or close the chat.

It's a soft, glowing blob whose edge ripples like liquid. Slow and calm when idle, brighter while Roxxe is thinking,
and red-tinted while Roxxe is using your mouse.

It stays out of the way: after a few quiet seconds it slides into the nearest side of the screen (stretching like
liquid as it moves) and fades to a faint glowing sliver. It springs back out when the mouse comes near that edge,
when Roxxe starts thinking or doing something, or when it's clicked. Drag it anywhere; it tucks into that side.
"""
from __future__ import annotations

import math
import os
import time

from PySide6.QtCore import (QEasingCurve, QParallelAnimationGroup, QPoint, QPointF, QPropertyAnimation, QRectF, Qt, QTimer,
                            QVariantAnimation, Signal)
from PySide6.QtGui import QColor, QCursor, QPainter, QPainterPath, QPen, QRadialGradient, QTransform
from PySide6.QtWidgets import QApplication, QWidget

from . import callmode

SIZE = 76          # window size (the blob itself is smaller, the rest is glow)
MARGIN = 18
QUIET_S = float(os.environ.get("ROXXE_TUCK_S", "30"))  # quiet seconds before it slides into the wall
PEEK_PX = 24       # how much of it still shows when it's tucked away (so you always know where it is)
PEEK_OPACITY = 0.6
FRAME_MS = 10      # 100 frames a second while it's moving or the mouse is on it
CALM_MS = 66       # ~15 while it just floats there: it drifts so slowly it looks the same (every frame is drawn
                   # by Python: at 30 a second the resting orb alone took about 40% of a core on the 2018 MacBook Pro)
TUCKED_MS = 250    # 4 while it's tucked into the wall (only a sliver shows)
CALL_MS = 500      # 2 during a call, when the Mac is hot or while you're away from the Mac (callmode.calm())
HOLD_S = 3.0       # hold the orb still this long (seconds) and Roxxe listens; let go and it answers in text
DRAG_START_PX = 4  # a press that moves further than this is a drag, not a click
CORNER_PX = 48     # the mouse this close to the corner pulls it back out
NEAR_PX = 70       # the mouse this close to the orb (while it's out) keeps it out


class LiquidBubble(QWidget):
    clicked = Signal()
    moved = Signal()
    holdTalk = Signal()      # held still for HOLD_S seconds: start listening
    holdRelease = Signal()   # let go after that: stop listening and answer (in text)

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
        self._holding = False   # listening while the orb is held down
        self._hold_t0 = 0.0
        self._hold_timer = QTimer(self)
        self._hold_timer.setSingleShot(True)
        self._hold_timer.timeout.connect(self._on_hold)
        self._dragged = False
        self._energy = 0.0         # smoothly follows the state, so changes never jump
        geo = QApplication.primaryScreen().availableGeometry()
        self.move(geo.right() - SIZE - MARGIN + 8, geo.top() + MARGIN - 8)
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)  # even frame spacing (a coarse timer makes motion stutter)
        self.timer.timeout.connect(self._tick)
        self.timer.start(FRAME_MS)
        self.tuck_enabled = True   # turned off by the setting "tuck_orb"
        self.tucked = False
        self._quiet_since = time.time()
        self._home = self.pos()    # where it sits when it's out
        self._anim: QParallelAnimationGroup | None = None
        self._last_pos = self.pos()
        self._vel = 0.0            # how fast it's moving (for the liquid stretch)
        self._round = 1.0          # 1 = round, 0 = squeezed flat into the wall
        self._frame = 0
        app = QApplication.instance()  # the screen got smaller, or a display was unplugged: come back into view
        app.screenRemoved.connect(lambda *_: QTimer.singleShot(500, self.back_on_screen))
        app.primaryScreenChanged.connect(lambda *_: QTimer.singleShot(500, self.back_on_screen))
        for s in app.screens():
            s.geometryChanged.connect(lambda *_: QTimer.singleShot(500, self.back_on_screen))
        app.screenAdded.connect(lambda s: s.geometryChanged.connect(lambda *_: QTimer.singleShot(500, self.back_on_screen)))

    def set_state(self, state: str):
        if state != self.state:  # only repaint on real changes (no flicker)
            self.state = state
            if state in ("thinking", "acting", "error", "starting"):
                self.come_out()

    # ---- hiding in the wall / coming back out ------------------------------------------------------------------
    def _screen_full(self):
        scr = QApplication.screenAt(self._home + QPoint(SIZE // 2, SIZE // 2)) or QApplication.primaryScreen()
        return scr.geometry()

    def _side(self) -> str:
        geo = self._screen_full()
        return "left" if self._home.x() + SIZE / 2 < geo.center().x() else "right"

    def _hidden_pos(self) -> QPoint:
        """Tucked into the edge of the screen, with a little of it still peeking out."""
        geo = self._screen_full()
        y = max(geo.top(), min(self._home.y(), geo.bottom() - SIZE))
        reach = SIZE // 2 - 22 + PEEK_PX + 12  # the blob (~44 px, a little squeezed) shows PEEK_PX past the edge
        return QPoint(geo.left() - SIZE + reach if self._side() == "left" else geo.right() - reach, y)

    def _near_peek(self, cur) -> bool:
        p = self._hidden_pos()
        return abs(cur.x() - (p.x() + SIZE / 2)) < SIZE / 2 + 30 and abs(cur.y() - (p.y() + SIZE / 2)) < SIZE / 2 + 20

    def _corner(self) -> QPoint:
        """The screen corner it comes back from (the top corner on its side)."""
        geo = self._screen_full()
        return QPoint(geo.left() if self._side() == "left" else geo.right(), geo.top())

    def _morph(self, start: float, end: float, ms: int, curve) -> None:
        """The liquid squeeze: 0 = squeezed flat into the wall, 1 = round."""
        m = QVariantAnimation(self)
        m.setStartValue(float(start))
        m.setEndValue(float(end))
        m.setDuration(ms)
        m.setEasingCurve(curve)
        m.valueChanged.connect(lambda v: setattr(self, "_round", float(v)))
        m.start()
        self._morph_anim = m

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
        """Squeezed into the wall: it stretches toward the edge, flattens and slips out of sight."""
        if self.tucked or not self.tuck_enabled or self._press is not None:
            return
        self.tucked = True
        self._fast(True)
        self._morph(self._round, 0.85, 800, QEasingCurve.InOutSine)  # a little squeezed against the wall, not gone
        self._slide(self._hidden_pos(), PEEK_OPACITY, 900, QEasingCurve.InOutCubic)

    def come_out(self) -> None:
        """Pulled back out of the wall at the corner: it starts flat and thin, then springs round with a wobble."""
        self._quiet_since = time.time()
        if not self.tucked:
            return
        self.tucked = False
        if self._anim is not None:
            self._anim.stop()
        self._fast(True)
        # slides straight out from where it was peeking: smooth, with a soft settle (no jumpy spring)
        self._morph(self._round, 1.0, 700, QEasingCurve.OutBack)
        self._slide(self._home, 1.0, 650, QEasingCurve.OutCubic)

    def _fast(self, on: bool) -> None:
        """100 frames a second while something moves (smooth liquid), fewer while it only floats or is tucked away.
        The animation runs on real time, so changing the frame rate never changes its speed."""
        want = FRAME_MS if on else CALL_MS if callmode.calm() else TUCKED_MS if self.tucked else CALM_MS
        if self.timer.interval() != want:
            self.timer.setInterval(want)

    def _tick(self) -> None:
        self._frame += 1
        now = time.monotonic()
        dt = min(0.05, max(0.001, now - getattr(self, "_last_t", now - 0.016)))
        self._last_t = now
        pos = self.pos()
        move = pos - self._last_pos
        self._vel += (min(1.0, move.manhattanLength() / 25.0) - self._vel) * min(1.0, dt * 20)
        self._last_pos = pos
        self._jiggle(move.x() / dt if dt else 0.0, move.y() / dt if dt else 0.0, dt)
        running = self._anim is not None and self._anim.state() == QParallelAnimationGroup.Running
        self._fast(running or self._vel > 0.02 or self._press is not None or self._wobbling() or self.underMouse())
        if self._frame % max(1, round(100 / self.timer.interval())) == 0:
            self._check_tuck()
        self.update()

    def _wobbling(self) -> bool:
        return max(map(abs, (*getattr(self, "_spring", (0.0,)), *getattr(self, "_spring_v", (0.0,))))) > 0.01

    def _check_tuck(self) -> None:
        if not self.tuck_enabled:
            if self.tucked:
                self.come_out()
            return
        busy = self.state in ("thinking", "acting", "starting", "error") or bool(
            getattr(self, "keep_out_fn", None) and self.keep_out_fn())  # e.g. the chat is open, a suggestion shows
        cur = QCursor.pos()
        if self.tucked:
            c = self._corner()
            in_corner = abs(cur.x() - c.x()) <= CORNER_PX and abs(cur.y() - c.y()) <= CORNER_PX
            if in_corner or busy or self._near_peek(cur):
                self.come_out()
            return
        home = self._home
        near = abs(cur.x() - (home.x() + SIZE / 2)) < NEAR_PX + SIZE / 2 and \
            abs(cur.y() - (home.y() + SIZE / 2)) < NEAR_PX + SIZE / 2
        if busy or near or self._press is not None:
            self._quiet_since = time.time()
        elif time.time() - self._quiet_since > QUIET_S:
            self.tuck()

    # ---- liquid physics -----------------------------------------------------------------------------------
    def _jiggle(self, vx: float, vy: float, dt: float) -> None:
        """A drop of liquid on a spring: moving stretches it along the way it goes; when it stops it wobbles
        back to round (a damped spring), instead of snapping."""
        sx, sy = getattr(self, "_spring", (0.0, 0.0))
        ux, uy = getattr(self, "_spring_v", (0.0, 0.0))
        tx, ty = max(-1.0, min(1.0, vx / 2400.0)), max(-1.0, min(1.0, vy / 2400.0))  # pulled by the motion
        k, damp = 140.0, 9.0                                                         # springy, settles in ~0.6 s
        ux += (k * (tx - sx) - damp * ux) * dt
        uy += (k * (ty - sy) - damp * uy) * dt
        self._spring, self._spring_v = (sx + ux * dt, sy + uy * dt), (ux, uy)

    # ---- drawing ---------------------------------------------------------------------------------------
    def _blob(self, c: QPointF, r: float, t: float, energy: float, n: int = 40) -> QPainterPath:
        """The liquid outline: soft waves that drift around the edge, plus the spring stretch, drawn as one smooth
        curve (Catmull-Rom through the points), so there are no corners."""
        sx, sy = getattr(self, "_spring", (0.0, 0.0))
        amt = min(0.45, math.hypot(sx, sy) * 1.6)
        ang = math.atan2(sy, sx)
        pts = []
        for i in range(n):
            a = 2 * math.pi * i / n
            wobble = (math.sin(3 * a + t * 1.1) * 0.040 + math.sin(5 * a - t * 1.6) * 0.022
                      + math.sin(2 * a + t * 0.6) * 0.032) * (1 + 1.6 * energy)
            stretch = amt * (0.55 * math.cos(2 * (a - ang)) + 0.25 * math.cos(a - ang))  # long along the motion
            rr = r * (1 + wobble + stretch)
            pts.append(QPointF(c.x() + rr * math.cos(a), c.y() + rr * math.sin(a)))
        path = QPainterPath(pts[0])
        for i in range(n):
            p0, p1, p2, p3 = pts[i - 1], pts[i], pts[(i + 1) % n], pts[(i + 2) % n]
            path.cubicTo(p1 + (p2 - p0) / 6.0, p2 - (p3 - p1) / 6.0, p2)
        path.closeSubpath()
        return path

    def paintEvent(self, _):
        target = {"idle": 0.0, "starting": 0.1, "thinking": 0.35, "acting": 0.35, "error": 0.1,
                  "paused": 0.0}.get(self.state, 0.0)
        now = time.monotonic()
        dt = min(0.05, now - getattr(self, "_paint_t", now - 0.016))
        self._paint_t = now
        self._energy += (target - self._energy) * min(1.0, dt * 2.5)
        e = self._energy
        # Calm at all times, on real time (never faster at 60 fps than at 30): thinking only glows a little brighter.
        self._phase = getattr(self, "_phase", 0.0) + dt * (1 + 0.25 * e)
        t = self._phase
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c = QPointF(SIZE / 2, SIZE / 2)
        rnd = max(0.0, self._round)
        if rnd < 0.999 or rnd > 1.001:
            # going into / out of the wall: squeezed thin, then springy round (moving is the spring, in _blob)
            sx = 0.15 + 0.85 * rnd
            sy = 1.0 + 0.6 * (1 - min(1.0, rnd))
            st = QTransform()
            edge = SIZE if self._side() == "right" else 0.0  # squeeze toward the wall it's going into
            st.translate(edge, c.y())
            st.scale(sx, sy)
            st.translate(-edge, -c.y())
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
        shape = self._blob(c, r, t, e)
        p.drawPath(shape)
        # liquid inside: soft blobs of colour slowly swirling round each other (like ink in water)
        p.save()
        p.setClipPath(shape)
        for k, (col, sp, rad, ph) in enumerate(((second, 0.55, 0.62, 0.0), (base.lighter(150), -0.42, 0.55, 2.1),
                                               (QColor("#a78bfa") if self.state not in ("acting", "error") else
                                                QColor("#fca5a5"), 0.33, 0.5, 4.2))):
            bx = c.x() + r * 0.42 * math.cos(t * sp + ph) + r * 0.12 * math.sin(t * 1.3 + k)
            by = c.y() + r * 0.42 * math.sin(t * sp * 1.15 + ph)
            ink = QRadialGradient(QPointF(bx, by), r * rad)
            cc = QColor(col)
            cc.setAlphaF(0.55)
            ink.setColorAt(0.0, cc)
            cc.setAlphaF(0.0)
            ink.setColorAt(1.0, cc)
            p.setBrush(ink)
            p.drawEllipse(QPointF(bx, by), r * rad, r * rad)
        # a deeper edge, so it looks round and full of liquid
        rim = QRadialGradient(c, r * 1.12)
        rim.setColorAt(0.72, QColor(0, 0, 0, 0))
        rim.setColorAt(1.0, QColor(0, 0, 0, 70))
        p.setBrush(rim)
        p.drawPath(shape)
        p.restore()
        # glossy highlight, like light on water (it slides a little as the liquid moves)
        sx_, sy_ = getattr(self, "_spring", (0.0, 0.0))
        shine = QRadialGradient(QPointF(c.x() - r * (0.35 + sx_ * 0.4), c.y() - r * (0.45 + sy_ * 0.4)), r * 0.7)
        shine.setColorAt(0.0, QColor(255, 255, 255, 150))
        shine.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.setBrush(shine)
        p.drawPath(self._blob(c, r * 0.92, t + 0.6, e))
        # a thin bright line along the top edge
        p.setBrush(Qt.NoBrush)
        edge_pen = QRadialGradient(QPointF(c.x(), c.y() - r), r * 1.4)
        edge_pen.setColorAt(0.0, QColor(255, 255, 255, 110))
        edge_pen.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.setPen(QPen(edge_pen, 1.2))
        p.drawPath(shape)
        p.setPen(Qt.NoPen)
        hold = self.hold_progress()
        if hold > 0:  # holding it: a ring fills up; full ring (gently pulsing) = listening, talk now
            ring = QColor(255, 255, 255, 230)
            if self._holding:
                ring.setAlpha(150 + int(80 * (0.5 + 0.5 * math.sin(now * 5))))
            p.setPen(QPen(ring, 3.0, Qt.SolidLine, Qt.RoundCap))
            p.setBrush(Qt.NoBrush)
            rr = r + 5
            p.drawArc(QRectF(c.x() - rr, c.y() - rr, rr * 2, rr * 2), 90 * 16, -int(360 * 16 * hold))
            if self._holding:  # a small microphone in the middle
                p.setPen(QPen(QColor("white"), 2.2, Qt.SolidLine, Qt.RoundCap))
                p.drawRoundedRect(QRectF(c.x() - 3.5, c.y() - 9, 7, 12), 3.5, 3.5)
                p.drawArc(QRectF(c.x() - 7, c.y() - 5, 14, 12), 200 * 16, 140 * 16)
                p.drawLine(QPointF(c.x(), c.y() + 7), QPointF(c.x(), c.y() + 10))
            p.setPen(Qt.NoPen)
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
            self.last_press = time.time()  # (so grabbing the orb isn't mistaken for opening Roxxe from the Dock)
            if self._anim is not None:
                self._anim.stop()  # grab it where it is right now, even mid-slide
            self._press_at = e.globalPosition().toPoint()
            self._press = self._press_at - self.frameGeometry().topLeft()
            self._dragged = False
            self._hold_t0 = time.monotonic()
            self._hold_timer.start(int(HOLD_S * 1000))  # held still this long: Roxxe listens

    def _on_hold(self) -> None:
        if self._press is not None and not self._dragged:
            self._holding = True
            self.update()
            self.holdTalk.emit()

    def hold_progress(self) -> float:
        """0..1 while the orb is being held still (drawn as a ring filling up), 1 while listening."""
        if self._holding:
            return 1.0
        if self._press is None or self._dragged or not self._hold_timer.isActive():
            return 0.0
        held = time.monotonic() - self._hold_t0
        return 0.0 if held < 0.35 else min(1.0, (held - 0.35) / (HOLD_S - 0.35))  # a quick click shows nothing

    def mouseMoveEvent(self, e):
        if self._press is None or self._holding:
            return  # (while you hold it to talk, it stays put)
        cur = e.globalPosition().toPoint()
        if not self._dragged:
            # the small dead zone is only for telling a click from a drag; once dragging it follows every
            # pixel (it used to wait for 3+ px each time, so slow drags stuck and then jumped)
            if (cur - self._press_at).manhattanLength() <= DRAG_START_PX:
                return
            self._dragged = True
            self._hold_timer.stop()  # dragging, not holding
            if self._anim is not None:
                self._anim.stop()
            self.setWindowOpacity(1.0)
            self._round = 1.0
            self.tucked = False
        new = cur - self._press
        if new != self.pos():
            self.move(new)
            self._home = new  # it tucks into whichever side it's left near
            self.moved.emit()

    def _on_screen(self, pos: QPoint) -> QPoint:
        """Keep the whole orb on a screen (never lost behind the menu bar, the Dock or off the edge)."""
        scr = QApplication.screenAt(pos + QPoint(SIZE // 2, SIZE // 2)) or QApplication.screenAt(QCursor.pos()) \
            or QApplication.primaryScreen()
        g = scr.availableGeometry()
        return QPoint(max(g.left() - 8, min(pos.x(), g.right() - SIZE + 8)),
                      max(g.top() - 8, min(pos.y(), g.bottom() - SIZE + 8)))

    def mouseReleaseEvent(self, e):
        self._hold_timer.stop()
        if self._holding:  # let go after talking: Roxxe answers (in text)
            self._holding = False
            self._press = None
            self._quiet_since = time.time()
            self.update()
            self.holdRelease.emit()
            return
        if self._press is not None and self._dragged:
            fixed = self._on_screen(self.pos())
            if fixed != self.pos():  # let go partly off the screen: it glides back fully into view
                self._home = fixed
                self._slide(fixed, 1.0, 260, QEasingCurve.OutCubic)
                self.moved.emit()
        if self._press is not None and not self._dragged:
            ux, uy = getattr(self, "_spring_v", (0.0, 0.0))
            self._spring_v = (ux + 2.2, uy - 1.4)  # a little "plop" of the liquid when it's tapped
            self.clicked.emit()
        self._press = None
        self._quiet_since = time.time()

    def enterEvent(self, e):  # the mouse over it: stay out
        self.come_out()
        super().enterEvent(e)

    def back_on_screen(self) -> None:
        """If the orb's spot isn't on any screen any more, put it back where it can be seen."""
        c = self._home + QPoint(SIZE // 2, SIZE // 2)
        if QApplication.screenAt(c) is not None and QApplication.screenAt(c).availableGeometry().contains(c):
            return
        g = QApplication.primaryScreen().availableGeometry()
        self._home = QPoint(g.right() - SIZE - MARGIN + 8, g.top() + MARGIN - 8)
        if self._anim is not None:
            self._anim.stop()
        self.tucked = False
        self._round = 1.0
        self.setWindowOpacity(1.0)
        self.move(self._home)
        self._quiet_since = time.time()
        self.moved.emit()

    def home_geometry(self):
        """Where the orb is when it's out (panels open next to this, even while it's tucked away)."""
        from PySide6.QtCore import QRect

        return QRect(self._home, self.size())

    def move_home(self, pos: QPoint) -> None:
        """Place the orb (from settings or the app): this is where it comes back out to."""
        self._home = QPoint(pos)
        if not self.tucked:
            self.move(pos)
