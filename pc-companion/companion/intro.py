"""The start-up animation: plays every time Roxxe opens, and turns into the password screen when there's a sign-in.

A clean card in the middle of the screen: a colour ring draws itself around Roxxe's orb, the orb blooms, the name
rises in letter by letter, a line says hello (or what version it is now), then everything glides into the corner
where the orb lives and the card fades away. About 4 seconds; a click skips it. With a sign-in (pi-hub/app/login.py)
the card stays: the orb and the name move up, the password field slides in, and the right password plays the ending. No dimming, no glow: calm motion only.
With macOS "Reduce motion" on, it simply fades in and out.
"""
from __future__ import annotations

import math
import sys
import threading
import time

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QConicalGradient, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QApplication, QGraphicsOpacityEffect, QLabel, QLineEdit, QPushButton, QWidget

DURATION_MS = 4200
W, H = 460, 340
GROW = 64          # how much taller the card gets for the password
HOLD = 0.775       # the animation waits here (everything has landed, nothing has left yet)
WAIT_S = 15        # Roxxe's hub not answering for this long: carry on (the chat window asks for the password instead)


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
    _checked = Signal(object)   # is there a sign-in? (from the background check)
    _touched = Signal(str)      # Touch ID: "offered", "ok" or "no"
    _answered = Signal(str)     # "" = the password was right, else what to say

    def __init__(self, accent: str = "#7c3aed", title: str = "Roxxe", line: str = "", target: QPointF | None = None,
                 locked=None, unlock=None, touch=None):
        """locked() -> True/False, or None while the hub is still starting. unlock(password) -> "" or what went wrong.
        Both run in the background, so the animation never stutters."""
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.Tool | Qt.WindowType.NoDropShadowWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow)
        self.setWindowTitle("Roxxe")
        self.accent = QColor(accent)
        self.title, self.line = title, line
        self.reduced = _reduce_motion()
        self.dark = _dark()
        self.t = 0.0
        scr = QApplication.primaryScreen().availableGeometry()
        self.setGeometry(scr.center().x() - W // 2, scr.center().y() - H // 2 - 30, W, H + (GROW if locked else 0))
        self.target = target or QPointF(scr.right() - 60, scr.bottom() - 60)
        self.anim = QVariantAnimation(self)
        self.anim.setStartValue(0.0)
        self.anim.setEndValue(1.0)
        self.anim.setDuration(1800 if self.reduced else DURATION_MS)
        self.anim.setEasingCurve(QEasingCurve.Type.Linear)
        self.anim.valueChanged.connect(self._tick)
        self.anim.finished.connect(self._done)
        self._closed = False
        # the password part
        self._locked_fn, self._unlock_fn = locked, unlock
        self._state = "ask" if locked else "open"      # ask (finding out) -> locked or open
        self._holding = False
        self.m = 0.0                                   # 0 = the animation, 1 = the password screen
        self._shake = 0.0
        self.morph = QVariantAnimation(self)
        self.morph.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self.morph.valueChanged.connect(self._morphed)
        self.morph.finished.connect(self._morph_done)
        self.shaker = QVariantAnimation(self)
        self.shaker.setStartValue(0.0)
        self.shaker.setEndValue(1.0)
        self.shaker.setDuration(420)
        self.shaker.valueChanged.connect(self._shook)
        self._checked.connect(self._know)
        self._answered.connect(self._answer)
        self._touch = touch          # (may it be offered?, the unlock) or None
        self._finger = None
        self._touched.connect(self._touch_said)
        self.form = None
        if locked:
            self._build_form()

    # -------------------------------------------------------------------------------------------------- running
    def play(self) -> None:
        self.show()
        self.raise_()
        self.anim.start()
        if self._state == "ask":
            threading.Thread(target=self._find_out, name="roxxe-sign-in-check", daemon=True).start()
        else:
            QTimer.singleShot(self.anim.duration() + 1500, self._done)  # never stays up, whatever happens

    def mousePressEvent(self, _e):  # noqa: N802 - a click skips it
        if self.t < HOLD - 0.01 and not self._holding:
            self.anim.setCurrentTime(int(self.anim.duration() * HOLD))

    def _tick(self, v) -> None:
        self.t = float(v)
        if self.t >= self._hold_at() and self._state != "open" and not self._holding:
            self._holding = True
            self.anim.pause()
            if self._state == "locked":
                self._show_form()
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

    # ---------------------------------------------------------------------------------------------- the password
    def _hold_at(self) -> float:
        return 0.5 if self.reduced else HOLD

    def _find_out(self) -> None:
        end = time.time() + WAIT_S
        got = None
        while got is None and time.time() < end:
            try:
                got = self._locked_fn()
            except Exception:  # noqa: BLE001  (still starting)
                got = None
            if got is None:
                time.sleep(0.25)
        try:
            self._checked.emit(bool(got))
        except RuntimeError:  # the window is gone
            pass

    def _know(self, locked) -> None:
        self._state = "locked" if locked else "open"
        if self._holding:
            self._show_form() if locked else self._leave()

    def _leave(self) -> None:
        """Play the ending (the glide into the corner)."""
        self._state, self._holding = "open", False
        self.anim.resume()
        QTimer.singleShot(self.anim.duration(), self._done)

    def _build_form(self) -> None:
        fg, sub = ("#f5f5f7", "#a5a5ac") if self.dark else ("#16161a", "#696970")
        field, edge = ("#26262b", "#3b3b42") if self.dark else ("#f5f5f7", "#dcdce1")
        a = self.accent.name()
        ink = "#16161a" if self.accent.lightnessF() > 0.7 else "#ffffff"
        font = "font-family: '.AppleSystemUIFont', 'Segoe UI';"
        self.form = QWidget(self)
        self.form.setGeometry(70, 256, W - 140, 112)
        self.field = QLineEdit(self.form)
        self.field.setEchoMode(QLineEdit.EchoMode.Password)
        self.field.setPlaceholderText("Password")
        self.field.setAccessibleName("Password")
        self.field.setAttribute(Qt.WidgetAttribute.WA_MacShowFocusRect, False)
        self.field.setGeometry(0, 4, W - 140, 46)
        self.field.setStyleSheet(
            f"QLineEdit {{ {font} font-size: 15px; color: {fg}; background: {field}; border: 1px solid {edge};"
            f" border-radius: 23px; padding: 0 52px 0 20px; selection-background-color: {a}; }}"
            f"QLineEdit:focus {{ border: 1.5px solid {a}; }}")
        self.go = QPushButton("\u2192", self.form)
        self.go.setAccessibleName("Sign in")
        self.go.setCursor(Qt.CursorShape.PointingHandCursor)
        self.go.setGeometry(W - 140 - 41, 9, 36, 36)
        self.go.setStyleSheet(f"QPushButton {{ {font} font-size: 17px; color: {ink}; background: {a}; border: 0;"
                              f" border-radius: 18px; }} QPushButton:pressed {{ background: {self.accent.darker(115).name()}; }}"
                              f"QPushButton:disabled {{ background: {edge}; color: {sub}; }}")
        self.go.setEnabled(False)
        self.note = QLabel("", self.form)
        self.note.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.note.setGeometry(0, 56, W - 140, 20)
        self.note.setStyleSheet(f"{font} font-size: 13px; color: {'#ff8a80' if self.dark else '#c62828'};")
        self.forgot = QPushButton("Forgot your password?", self.form)
        self.forgot.setCursor(Qt.CursorShape.PointingHandCursor)
        self.forgot.setGeometry(50, 82, W - 240, 24)
        self.forgot.setStyleSheet(f"QPushButton {{ {font} font-size: 13px; color: {sub}; background: transparent; border: 0; }}"
                                  f"QPushButton:hover {{ color: {fg}; }}")
        self.field.textChanged.connect(lambda t: (self.go.setEnabled(bool(t)), self.note.setText("")))
        self.field.returnPressed.connect(self._try)
        self.go.clicked.connect(self._try)
        self.forgot.clicked.connect(self._other_way)
        self.finger = QPushButton("Use Touch ID", self.form)
        self.finger.setCursor(Qt.CursorShape.PointingHandCursor)
        self.finger.setGeometry(28, 82, 130, 24)
        self.finger.setStyleSheet(self.forgot.styleSheet())
        self.finger.clicked.connect(self._ask_finger)
        self.finger.hide()
        self._fade = QGraphicsOpacityEffect(self.form)
        self._fade.setOpacity(0.0)
        self.form.setGraphicsEffect(self._fade)
        self.form.hide()

    def _show_form(self) -> None:
        self.form.show()
        self.morph.stop()
        self.morph.setStartValue(self.m)
        self.morph.setEndValue(1.0)
        self.morph.setDuration(1 if self.reduced else 620)
        self.morph.start()
        self._take_keys()

    def _take_keys(self) -> None:
        """Typing goes to the password field."""
        if sys.platform == "darwin" and QApplication.platformName() == "cocoa":
            try:
                from AppKit import NSApplication

                NSApplication.sharedApplication().activateIgnoringOtherApps_(True)
            except Exception:  # noqa: BLE001
                pass
        self.raise_()
        self.activateWindow()
        self.field.setFocus()

    def _morphed(self, v) -> None:
        self.m = float(v)
        self._fade.setOpacity(part(self.m, 0.45, 1.0))
        self.form.move(70, int(256 + 16 * (1 - part(self.m, 0.3, 1.0))))
        self.update()

    def _morph_done(self) -> None:
        if self.m <= 0.001:
            self.form.hide()
            self._leave()
        else:
            self.form.setGraphicsEffect(None)  # crisp text and no extra drawing while it waits
            self.field.setFocus()
            self._ask_finger()

    def _ask_finger(self) -> None:
        """Touch ID, when it was turned on in Settings. The password field stays usable the whole time."""
        if not self._touch or self._finger is not None or self._closed or self._state != "locked":
            return
        from .touchid import Ask

        ask = self._finger = Ask("open Roxxe")

        def go():
            offered = ok = False
            try:
                offered = bool(self._touch[0]())
                if offered:
                    self._emit_touch("offered")
                    ok = ask.wait() and bool(self._touch[1]())
            except Exception:  # noqa: BLE001 - the password still works
                ok = False
            self._emit_touch("ok" if ok else "no")
        threading.Thread(target=go, name="roxxe-touch-id", daemon=True).start()

    def _emit_touch(self, what: str) -> None:
        try:
            self._touched.emit(what)
        except RuntimeError:  # the window is gone
            pass

    def _touch_said(self, what: str) -> None:
        if what == "offered":  # two small buttons side by side
            w = self.form.width()
            self.finger.setGeometry(0, 82, w // 3, 24)
            self.forgot.setGeometry(w // 3, 82, w - w // 3, 24)
            self.finger.show()
            return
        self._finger = None
        if what == "ok" and self._state == "locked":
            self.field.clear()
            self._back_to_ending()

    def _drop_finger(self) -> None:
        if self._finger is not None:
            self._finger.cancel()

    def _try(self) -> None:
        pw = self.field.text()
        if not pw or not self.field.isEnabled():
            return
        self.field.setEnabled(False)
        self.go.setEnabled(False)

        def ask():
            try:
                out = self._unlock_fn(pw)
            except Exception:  # noqa: BLE001
                out = "Roxxe is still starting. Try again in a moment."
            try:
                self._answered.emit(out or "")
            except RuntimeError:
                pass
        threading.Thread(target=ask, name="roxxe-sign-in", daemon=True).start()

    def _answer(self, wrong: str) -> None:
        if not wrong:
            self.field.clear()
            self._back_to_ending()
            return
        self.field.setEnabled(True)
        self.go.setEnabled(True)
        self.field.selectAll()
        self.field.setFocus()
        self.note.setText(wrong)
        if not self.reduced:
            self.shaker.start()

    def _shook(self, v) -> None:
        v = float(v)
        self.form.move(70 + int(9 * math.sin(v * math.pi * 6) * (1 - v)), 256)

    def _other_way(self) -> None:
        """Forgot it: the chat window opens on its sign-in screen, where the seat code sets a new password."""
        self.field.clear()
        self._back_to_ending()

    def _back_to_ending(self) -> None:
        self._drop_finger()
        self._fade = QGraphicsOpacityEffect(self.form)
        self.form.setGraphicsEffect(self._fade)
        self.morph.stop()
        self.morph.setStartValue(self.m)
        self.morph.setEndValue(0.0)
        self.morph.setDuration(1 if self.reduced else 420)
        self.morph.start()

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
        card = QRectF(10, 10, W - 20, H - 20 + GROW * self.m)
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
        m = self.m
        home = QPointF(W / 2, 128 - 34 * m)
        corner = self.mapFromGlobal(self.target.toPoint())
        dx, dy = corner.x() - home.x(), corner.y() - home.y()
        dist = max(1.0, math.hypot(dx, dy))
        glide = min(70.0, dist * 0.25) * out  # moves toward the corner, the card fades as it goes
        c = QPointF(home.x() + dx / dist * glide, home.y() + dy / dist * glide)
        colors = self._colors()

        # the ring draws itself
        ring_t = ease_out(part(t, 0.06, 0.40))
        r = 46.0 * (1 - 0.55 * out) * (1 - 0.16 * m)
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
        orb_r = 30.0 * orb_t * (1 - 0.5 * out) * (1 - 0.16 * m)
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
        p.save()  # the name gets a little smaller and moves up to make room for the password
        p.translate(W / 2, -44 * m)
        p.scale(1 - 0.26 * m, 1 - 0.26 * m)
        p.translate(-W / 2, base * 0.26 * m / max(0.01, 1 - 0.26 * m))
        for i, ch in enumerate(self.title):
            lt = ease_out(part(t, 0.38 + i * 0.045, 0.62 + i * 0.045)) if not self.reduced else 1
            col = QColor(fg)
            col.setAlphaF(lt * (1 - out))
            p.setPen(col)
            p.drawText(QPointF(x, base + 14 * (1 - lt)), ch)
            x += fm.horizontalAdvance(ch)
        p.restore()
        # a thin accent line grows under the name
        lt = ease_out(part(t, 0.58, 0.80))
        if lt > 0 and not self.reduced:
            lg = QLinearGradient(W / 2 - 60, 0, W / 2 + 60, 0)
            lg.setColorAt(0, colors[0])
            lg.setColorAt(1, colors[2])
            pen = QPen(lg, 3)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            col_alpha = (1 - out) * (1 - part(m, 0, 0.12))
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
            rect = QRectF(30, base + 34 + 8 * (1 - st) - 62 * m, W - 60, 40)
            p.drawText(rect, Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop, self.line)
            del path
        p.end()


def show_intro(accent: str, line: str, target: QPointF | None, then, locked=None, unlock=None, touch=None) -> Intro:
    """Play it, then call then() (always, even if something goes wrong)."""
    try:
        w = Intro(accent, "Roxxe", line, target, locked, unlock, touch)
        w.finished.connect(then)
        w.play()
        return w
    except Exception:  # noqa: BLE001 - never stand between someone and Roxxe
        then()
        return None  # type: ignore[return-value]


if __name__ == "__main__":  # try it: python -m companion.intro
    app = QApplication(sys.argv)
    show_intro(sys.argv[1] if len(sys.argv) > 1 else "#7c3aed", "Welcome back, Sam", None, app.quit,
               lambda: True, lambda pw: "" if pw == "test" else "That password isn't right.")
    app.exec()
