"""The start-up animation: plays the first time each new build of Roxxe opens (a fresh download or an update).

A clean card in the middle of the screen: a colour ring draws itself around Roxxe's orb, the orb blooms, the name
rises in letter by letter, a line says hello (or what version it is now), then everything glides into the corner
where the orb lives and the card fades away. About 4 seconds; a click skips it. No dimming, no glow: calm motion only.
With macOS "Reduce motion" on, it simply fades in and out.
"""
from __future__ import annotations

import math
import sys

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QConicalGradient, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QApplication, QWidget

DURATION_MS = 4200
W, H = 460, 340


def _reduce_motion() -> bool:
    if sys.platform != "darwin":
        return False
    try:
        from AppKit import NSWorkspace

        return bool(NSWorkspace.sharedWorkspace().accessibilityDisplayShouldReduceMotion())
    except Exception:  # noqa: BLE001
        return False


def _dark() -> bool:
    try:
        return QApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark
    except Exception:  # noqa: BLE001
        return False


def ease_out(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def spring(t: float) -> float:
    """0 -> 1 with a gentle overshoot (a bloom)."""
    t = max(0.0, min(1.0, t))
    return 1 - math.exp(-6 * t) * math.cos(7 * t)


def part(t: float, a: float, b: float) -> float:
    """How far t is through the stretch from a to b (0..1)."""
    return max(0.0, min(1.0, (t - a) / (b - a))) if b > a else float(t >= a)


class Intro(QWidget):
    finished = Signal()

    def __init__(self, accent: str = "#7c3aed", title: str = "Roxxe", line: str = "", target: QPointF | None = None):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.Tool | Qt.WindowType.NoDropShadowWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setWindowTitle("Roxxe")
        self.accent = QColor(accent)
        self.title, self.line = title, line
        self.reduced = _reduce_motion()
        self.dark = _dark()
        self.t = 0.0
        scr = QApplication.primaryScreen().availableGeometry()
        self.setGeometry(scr.center().x() - W // 2, scr.center().y() - H // 2 - 30, W, H)
        self.target = target or QPointF(scr.right() - 60, scr.bottom() - 60)
        self.anim = QVariantAnimation(self)
        self.anim.setStartValue(0.0)
        self.anim.setEndValue(1.0)
        self.anim.setDuration(1800 if self.reduced else DURATION_MS)
        self.anim.setEasingCurve(QEasingCurve.Type.Linear)
        self.anim.valueChanged.connect(self._tick)
        self.anim.finished.connect(self._done)
        self._closed = False

    # -------------------------------------------------------------------------------------------------- running
    def play(self) -> None:
        self.show()
        self.raise_()
        self.anim.start()
        QTimer.singleShot(self.anim.duration() + 1500, self._done)  # never stays up, whatever happens

    def mousePressEvent(self, _e):  # noqa: N802 - a click skips it
        if self.t < 0.80:
            self.anim.setCurrentTime(int(self.anim.duration() * 0.80))

    def _tick(self, v) -> None:
        self.t = float(v)
        self.setWindowOpacity(self._opacity())
        self.update()

    def _done(self) -> None:
        if self._closed:
            return
        self._closed = True
        self.anim.stop()
        self.hide()
        self.finished.emit()
        self.deleteLater()

    # ------------------------------------------------------------------------------------------------- the frames
    def _opacity(self) -> float:
        t = self.t
        if self.reduced:
            return part(t, 0, 0.25) * (1 - part(t, 0.75, 1))
        return ease_out(part(t, 0, 0.08)) * (1 - part(t, 0.86, 1.0))

    def _colors(self) -> list[QColor]:
        a = self.accent
        h, s, v, _ = a.getHsvF()
        h = max(0.0, h)
        return [a, QColor.fromHsvF((h + 0.08) % 1, min(1, s * 0.9 + 0.1), min(1, v * 1.05)),
                QColor.fromHsvF((h + 0.16) % 1, min(1, s * 0.8 + 0.15), 1.0), a]

    def paintEvent(self, _e):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        t = 1.0 if self.reduced else self.t
        out = ease_out(part(self.t, 0.78, 0.98)) if not self.reduced else 0.0  # the glide into the corner

        # the card
        card = QRectF(10, 10, W - 20, H - 20)
        bg = QColor(28, 28, 32) if self.dark else QColor(255, 255, 255)
        p.setPen(Qt.PenStyle.NoPen)
        for i, a in enumerate((10, 6, 3)):  # a soft, tight shadow under the card (not a glow)
            sh = QColor(0, 0, 0, a)
            p.setBrush(sh)
            p.drawRoundedRect(card.adjusted(-i - 1, -i + 1, i + 1, i + 3), 26 + i, 26 + i)
        card_scale = 1 - 0.04 * (1 - ease_out(part(self.t, 0, 0.12))) if not self.reduced else 1
        p.save()
        p.translate(card.center())
        p.scale(card_scale, card_scale)
        p.translate(-card.center())
        p.setBrush(bg)
        p.drawRoundedRect(card, 26, 26)
        p.restore()

        # where the orb is: centred near the top, gliding toward the real orb's corner at the end
        home = QPointF(W / 2, 128)
        corner = self.mapFromGlobal(self.target.toPoint())
        dx, dy = corner.x() - home.x(), corner.y() - home.y()
        dist = max(1.0, math.hypot(dx, dy))
        glide = min(70.0, dist * 0.25) * out  # moves toward the corner, the card fades as it goes
        c = QPointF(home.x() + dx / dist * glide, home.y() + dy / dist * glide)
        colors = self._colors()

        # the ring draws itself
        ring_t = ease_out(part(t, 0.06, 0.40))
        r = 46.0 * (1 - 0.55 * out)
        if ring_t > 0:
            grad = QConicalGradient(c, 90 - 360 * ring_t * 0.25)
            for i, col in enumerate(colors):
                grad.setColorAt(i / (len(colors) - 1), col)
            pen = QPen(grad, 5.0 * (1 - 0.4 * out))
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            span = -int(360 * 16 * ring_t)
            p.drawArc(QRectF(c.x() - r, c.y() - r, 2 * r, 2 * r), 90 * 16, span)

        # the orb blooms inside it
        orb_t = spring(part(t, 0.22, 0.62)) if not self.reduced else 1
        orb_r = 30.0 * orb_t * (1 - 0.5 * out)
        if orb_r > 0.5:
            g = QRadialGradient(QPointF(c.x() - orb_r * 0.35, c.y() - orb_r * 0.4), orb_r * 1.6)
            light = QColor(self.accent).lighter(150)
            g.setColorAt(0, light)
            g.setColorAt(0.55, self.accent)
            g.setColorAt(1, QColor(self.accent).darker(135))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(g)
            p.drawEllipse(c, orb_r, orb_r)
            hi = QColor(255, 255, 255, int(110 * orb_t))  # a small highlight, like light on a marble
            p.setBrush(hi)
            p.drawEllipse(QPointF(c.x() - orb_r * 0.32, c.y() - orb_r * 0.38), orb_r * 0.28, orb_r * 0.18)

        # the name rises in, letter by letter
        fg = QColor(245, 245, 247) if self.dark else QColor(22, 22, 26)
        font = QFont(".AppleSystemUIFont" if sys.platform == "darwin" else "Segoe UI", 38)
        font.setWeight(QFont.Weight.DemiBold)
        font.setLetterSpacing(QFont.SpacingType.PercentageSpacing, 97)
        p.setFont(font)
        fm = p.fontMetrics()
        total = fm.horizontalAdvance(self.title)
        x = W / 2 - total / 2
        base = 232.0
        for i, ch in enumerate(self.title):
            lt = ease_out(part(t, 0.38 + i * 0.045, 0.62 + i * 0.045)) if not self.reduced else 1
            col = QColor(fg)
            col.setAlphaF(lt * (1 - out))
            p.setPen(col)
            p.drawText(QPointF(x, base + 14 * (1 - lt)), ch)
            x += fm.horizontalAdvance(ch)
        # a thin accent line grows under the name
        lt = ease_out(part(t, 0.58, 0.80))
        if lt > 0 and not self.reduced:
            lg = QLinearGradient(W / 2 - 60, 0, W / 2 + 60, 0)
            lg.setColorAt(0, colors[0])
            lg.setColorAt(1, colors[2])
            pen = QPen(lg, 3)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            col_alpha = 1 - out
            p.setOpacity(col_alpha)
            p.setPen(pen)
            p.drawLine(QPointF(W / 2 - 40 * lt, base + 18), QPointF(W / 2 + 40 * lt, base + 18))
            p.setOpacity(1)

        # the hello line
        if self.line:
            st = ease_out(part(t, 0.62, 0.82)) if not self.reduced else 1
            f2 = QFont(font)
            f2.setPointSize(15)
            f2.setWeight(QFont.Weight.Normal)
            f2.setLetterSpacing(QFont.SpacingType.PercentageSpacing, 100)
            p.setFont(f2)
            sub = QColor(165, 165, 172) if self.dark else QColor(105, 105, 112)
            sub.setAlphaF(st * (1 - out))
            p.setPen(sub)
            path = QPainterPath()
            rect = QRectF(30, base + 34 + 8 * (1 - st), W - 60, 40)
            p.drawText(rect, Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop, self.line)
            del path
        p.end()


def show_intro(accent: str, line: str, target: QPointF | None, then) -> Intro:
    """Play it, then call then() (always, even if something goes wrong)."""
    try:
        w = Intro(accent, "Roxxe", line, target)
        w.finished.connect(then)
        w.play()
        return w
    except Exception:  # noqa: BLE001 - never stand between someone and Roxxe
        then()
        return None  # type: ignore[return-value]


if __name__ == "__main__":  # try it: python -m companion.intro
    app = QApplication(sys.argv)
    show_intro(sys.argv[1] if len(sys.argv) > 1 else "#7c3aed", "Welcome back, Jaxon \u00b7 Roxxe 1.36", None, app.quit)
    app.exec()
