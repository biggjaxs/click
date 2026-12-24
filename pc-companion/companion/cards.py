"""Roxxe's suggestion card: when Roxxe notices something it can help with, the orb comes out of the wall and a
small glass card slides out beside it, with what it noticed and one button to do it.

    [orb]  ( (icon)  Your Downloads folder has 80 loose files...        )
           (          [ Tidy my Downloads ]   Not now               x   )

It stays while the mouse is over it, and slides away by itself after a while. Nothing happens unless the button is
pressed (small safe things Roxxe did by itself show the same card with an "Undo" button instead).
"""
from __future__ import annotations

import re

from click_protocol import winfix
from PySide6.QtCore import QEasingCurve, QParallelAnimationGroup, QPoint, QPropertyAnimation, QRect, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath
from PySide6.QtWidgets import (QApplication, QHBoxLayout, QLabel, QPushButton, QVBoxLayout,
                               QWidget)

ICONS = {"battery": "\U0001F50B", "battery_care": "\U0001F50B", "meeting": "\U0001F4C5", "break": "\U0001F9D8",
         "focus": "\U0001F3AF", "summary": "\U0001F4DD", "briefing": "☀️", "disk": "\U0001F4BE",
         "trash": "\U0001F5D1️", "tidy_downloads": "\U0001F4C1", "tidy_desktop": "\U0001F5C2️",
         "apps": "\U0001F9F9", "habit": "✨", "auto": "✅", "idea": "\U0001F4A1", "backup": "\U0001F6DF",
         "clipboard": "\U0001F4CB", "task": "☑️", "note": "\U0001F5D2️", "security": "\U0001F512"}


_EMOJI = re.compile("(?:[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\u2300-\u23FF\u2190-\u21FF](?<![\u2318\u2325\u2303\u21E7\u2713\u2715\u2190-\u21FF]))"
                    "[\uFE0F\u200D\U0001F3FB-\U0001F3FF]*[ \t]?")


def no_emoji(text: str) -> str:
    """The words without emojis (keyboard symbols like ⌘ ⇧ ⌥, arrows and ✓ stay)."""
    return _EMOJI.sub("", str(text or "")).replace("\uFE0F", "").replace("\u200D", "")


class SuggestionCard(QWidget):
    accepted = Signal(dict)
    dismissed = Signal(dict)

    WIDTH = 340

    def __init__(self, accent: str = "#6d5dfc"):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.accent = QColor(accent)
        self.offer: dict | None = None
        self.queue: list = []  # cards waiting their turn
        self.setFixedWidth(self.WIDTH)
        root = QVBoxLayout(self)
        root.setContentsMargins(26, 24, 20, 24)  # (8 of it is room for the shadow)
        root.setSpacing(14)
        top = QHBoxLayout()
        top.setSpacing(10)
        self.icon = QLabel()  # a small accent dot (no emojis: they look cheesy)
        self.icon.setFixedSize(8, 14)
        self.icon.setStyleSheet(f"background:{self.accent.name()}; border-radius:4px; margin-top:6px;")
        self.text = QLabel()
        self.text.setWordWrap(True)
        self.text.setFixedWidth(self.WIDTH - 26 - 20 - 8 - 22 - 20)  # so long text wraps onto more lines
        self.text.setStyleSheet("color: rgba(255,255,255,0.95); font-size: 13px; line-height: 1.35;")
        close = QPushButton("✕")
        close.setCursor(Qt.PointingHandCursor)
        close.setFixedSize(22, 22)
        close.setStyleSheet("QPushButton { color: rgba(255,255,255,0.55); background: transparent; border: none;"
                            " font-size: 12px; } QPushButton:hover { color: white; }")
        close.clicked.connect(lambda: self._close(False))
        top.addWidget(self.icon, 0, Qt.AlignTop)
        top.addWidget(self.text, 1, Qt.AlignTop)
        top.addWidget(close, 0, Qt.AlignTop)
        root.addLayout(top)
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addSpacing(18)  # the buttons start where the words start (after the dot and its gap)
        self.go = QPushButton()
        self.go.setCursor(Qt.PointingHandCursor)
        self.go.clicked.connect(lambda: self._close(True))
        self.later = QPushButton("Not now")
        self.later.setCursor(Qt.PointingHandCursor)
        self.later.clicked.connect(lambda: self._close(False))
        self.later.setStyleSheet("QPushButton { color: rgba(255,255,255,0.7); background: rgba(255,255,255,0.08);"
                                 " border: none; border-radius: 9px; padding: 6px 12px; font-size: 12px; }"
                                 "QPushButton:hover { background: rgba(255,255,255,0.16); color: white; }")
        row.addWidget(self.go)
        row.addWidget(self.later)
        row.addStretch(1)
        root.addLayout(row)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._maybe_away)
        self._anim = None

    def _style_go(self) -> None:
        a = self.accent.name()
        self.go.setStyleSheet(f"QPushButton {{ color: white; background: {a}; border: none; border-radius: 9px; padding: 6px 14px; "
                              f"font-size: 12px; font-weight: 600; }} QPushButton:hover {{ background: {self.accent.lighter(112).name()}; }}")

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = self.rect().adjusted(8, 8, -8, -8)
        for i in range(6):  # a soft shadow, painted here: an effect on the whole window made it flicker on Windows
            around = QPainterPath()
            around.addRoundedRect(r.adjusted(-i, -i + 1, i, i), 18 + i, 18 + i)
            p.fillPath(around, QColor(0, 0, 0, 16))
        path = QPainterPath()
        path.addRoundedRect(r, 18, 18)
        p.fillPath(path, QColor(28, 28, 32))  # solid: easy to read over anything
        p.setPen(QColor(255, 255, 255, 26))
        p.drawPath(path)
        p.end()

    # ---- showing ------------------------------------------------------------------------------------------------
    def show_offer(self, offer: dict, orb_rect: QRect | None) -> None:
        # one card at a time: if one is still waiting for an answer, this one waits its turn (two news stories
        # arriving together used to replace each other before you could read the first)
        if self.offer is not None and self.isVisible() and offer.get("kind") == "reminder":  # a timer can't wait its turn
            if self.offer.get("kind") != "reminder":
                self.queue.insert(0, (self.offer, orb_rect))  # the other one comes back afterwards
        elif self.offer is not None and self.isVisible() and offer is not self.offer:
            if not any(o.get("say") == offer.get("say") for o, _ in self.queue) and offer.get("say") != self.offer.get("say"):
                self.queue.append((offer, orb_rect))
            return
        self._show_now(offer, orb_rect)

    def _next(self) -> None:
        if self.queue and self.offer is None:
            offer, rect = self.queue.pop(0)
            self._show_now(offer, rect)

    def _show_now(self, offer: dict, orb_rect: QRect | None) -> None:
        self.offer = offer
        self.text.setText(winfix.say(no_emoji(offer.get("say", ""))))
        label = offer.get("label") or "OK"
        self.go.setText(label)
        action = bool(label) and label not in ("ok", "OK")  # (not isVisible(): that's always no before the card shows)
        self.go.setVisible(action)
        self.later.setText("Not now")
        # a fortune or a heads-up has one button ("Thanks"); a suggestion has its action and "Not now"
        self.later.setVisible(not (offer.get("info") and action))
        if offer.get("info") and not action:
            self.later.setText("Thanks")
        self._style_go()
        self.text.setMinimumHeight(self.text.heightForWidth(self.text.width()))
        self.layout().activate()
        self.setFixedHeight(self.layout().sizeHint().height())
        geo = ((QApplication.screenAt(orb_rect.center()) if orb_rect else None) or QApplication.primaryScreen()).availableGeometry()
        if orb_rect:
            x = orb_rect.left() - self.width() - 4 if orb_rect.center().x() > geo.center().x() else orb_rect.right() + 4
            y = orb_rect.top()
        else:
            x, y = geo.right() - self.width() - 16, geo.top() + 16
        x = max(geo.left() + 8, min(x, geo.right() - self.width() - 8))
        y = max(geo.top() + 8, min(y, geo.bottom() - self.height() - 8))
        final = QPoint(x, y)
        self.move(final + QPoint(24 if x > geo.center().x() else -24, 0))
        self.setWindowOpacity(0.0)
        self.show()
        self.raise_()
        self._animate(final, 1.0, 380, QEasingCurve.OutCubic)
        # it stays until they answer ("Not now" / "Thanks" / the action): no disappearing before they've read it
        if offer.get("stay_s"):
            self._timer.start(int(offer["stay_s"] * 1000))

    def _animate(self, to: QPoint, opacity: float, ms: int, curve) -> None:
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

    def _maybe_away(self) -> None:
        if self.underMouse():
            self._timer.start(4000)  # they're reading it: stay
            return
        self._close(False, quiet=True)

    def _close(self, accepted: bool, quiet: bool = False) -> None:
        offer, self.offer = self.offer, None
        self._timer.stop()
        to = self.pos() + QPoint(18, 0)
        self._animate(to, 0.0, 260, QEasingCurve.InCubic)
        QTimer.singleShot(280, lambda: self.hide() if self.offer is None else None)  # (a new card may have come in meanwhile)
        QTimer.singleShot(420, self._next)  # the next waiting card, if any
        if offer is None:
            return
        if accepted:
            self.accepted.emit(offer)
        elif not quiet:
            self.dismissed.emit(offer)
