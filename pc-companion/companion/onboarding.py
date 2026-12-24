"""First-launch welcome: a short, calm setup, one thing per screen.

1. Welcome           (animated orb)
2. Your seat code    (Roxxe for Business: the code from the Roxxe website decides manager or employee; required)
3. Permissions       (Mac only; buttons open the right settings)
4. Getting ready     (downloads with progress; runs in the background from the first page)
5. You're ready      (how to use it) -> the orb and chat appear

Pages glide in (a short fade and slide), the progress bar at the top grows, nothing on the screen gets highlighted.
"""
from __future__ import annotations

import math
import re
import threading
import time

from click_protocol import winfix
from PySide6.QtCore import QEasingCurve, QPointF, QPropertyAnimation, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QRadialGradient
from PySide6.QtWidgets import (
    QApplication, QComboBox, QGraphicsOpacityEffect, QHBoxLayout, QLabel, QLineEdit, QPushButton, QStackedLayout,
    QVBoxLayout, QWidget,
)

TEXT = "color: #f4f4f5;"
SUB = "color: rgba(244,244,245,0.62); font-size: 13.5px;"
FIELD = ("QLineEdit, QComboBox { background: rgba(255,255,255,0.05); color: #f4f4f5; border: 1px solid "
         "rgba(255,255,255,0.14); border-radius: 12px; padding: 0 14px; font-size: 15px; }"
         "QLineEdit:focus, QComboBox:focus { border-color: %s; }"
         "QComboBox QAbstractItemView { background: #1b1b20; color: #f4f4f5; selection-background-color: %s; }")


class Orb(QWidget):
    """A large version of the liquid orb, for the welcome page."""

    def __init__(self, size: int, accent: str):
        super().__init__()
        self.setFixedSize(size, size)
        self.accent = QColor(accent)
        self.t0 = time.time()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update)
        self.timer.start(33)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        s = self.width()
        t = time.time() - self.t0
        c = QPointF(s / 2, s / 2)
        r = s * 0.30 * (1 + 0.035 * math.sin(t * 1.4))
        glow = QRadialGradient(c, s / 2)
        g = QColor(self.accent)
        g.setAlphaF(0.35)
        glow.setColorAt(0.45, g)
        glow.setColorAt(1, QColor(0, 0, 0, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(glow)
        p.drawEllipse(c, s / 2, s / 2)
        path = QPainterPath()
        for i in range(97):
            a = 2 * math.pi * i / 96
            w = 1 + math.sin(3 * a + t * 1.2) * 0.05 + math.sin(5 * a - t * 1.7) * 0.03
            pt = QPointF(c.x() + r * w * math.cos(a), c.y() + r * w * math.sin(a))
            path.moveTo(pt) if i == 0 else path.lineTo(pt)
        body = QRadialGradient(QPointF(c.x() + r * 0.4 * math.cos(t), c.y() + r * 0.4 * math.sin(t * 1.1)), r * 1.6)
        body.setColorAt(0, QColor("#22d3ee"))
        body.setColorAt(0.55, self.accent)
        body.setColorAt(1, self.accent.darker(170))
        p.setBrush(body)
        p.drawPath(path)
        shine = QRadialGradient(QPointF(c.x() - r * 0.35, c.y() - r * 0.45), r * 0.7)
        shine.setColorAt(0, QColor(255, 255, 255, 140))
        shine.setColorAt(1, QColor(255, 255, 255, 0))
        p.setBrush(shine)
        p.drawEllipse(c + QPointF(-r * 0.2, -r * 0.25), r * 0.6, r * 0.5)
        p.end()


class Tile(QWidget):
    """A rounded, coloured square with a white symbol, like the icons in Apple's setup screens."""

    def __init__(self, symbol: str, color: str, size: int = 56):
        super().__init__()
        self.symbol, self.color = symbol, QColor(color)
        self.setFixedSize(size, size)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = self.rect().adjusted(1, 1, -1, -1)
        path = QPainterPath()
        path.addRoundedRect(r, r.width() * 0.26, r.width() * 0.26)
        top, bottom = QColor(self.color).lighter(118), QColor(self.color).darker(112)
        from PySide6.QtGui import QFont, QLinearGradient
        g = QLinearGradient(0, 0, 0, r.height())
        g.setColorAt(0, top)
        g.setColorAt(1, bottom)
        p.fillPath(path, g)
        f = QFont()
        f.setPixelSize(int(r.height() * 0.46))
        f.setWeight(QFont.DemiBold)
        p.setFont(f)
        p.setPen(QColor("white"))
        p.drawText(r, Qt.AlignCenter, self.symbol)
        p.end()


def feature_row(symbol: str, color: str, title: str, text: str) -> QWidget:
    """One line of a "here's what you get" list: a small tile, a bold title and a short line under it."""
    w = QWidget()
    h = QHBoxLayout(w)
    h.setContentsMargins(0, 0, 0, 0)
    h.setSpacing(14)
    h.addWidget(Tile(symbol, color, 38), 0, Qt.AlignTop)
    lbl = QLabel(f"<div style='font-size:14px; font-weight:600; color:#f4f4f5'>{title}</div>"
                 f"<div style='font-size:12.5px; color:rgba(244,244,245,0.6); margin-top:2px'>{text}</div>")
    lbl.setWordWrap(True)
    h.addWidget(lbl, 1)
    return w


def _button(text: str, primary: bool, accent: str) -> QPushButton:
    b = QPushButton(text)
    b.setCursor(Qt.PointingHandCursor)
    b.setMinimumHeight(40)
    if primary:
        b.setStyleSheet(f"QPushButton {{ background: {accent}; color: white; border: none; border-radius: 20px;"
                        " padding: 0 24px; font-weight: 600; font-size: 14px; }"
                        "QPushButton:disabled { background: rgba(255,255,255,0.12); color: rgba(255,255,255,0.4); }")
    else:
        b.setStyleSheet("QPushButton { background: rgba(255,255,255,0.07); color: #f4f4f5; border: none;"
                        " border-radius: 20px; padding: 0 18px; font-size: 14px; }"
                        "QPushButton:hover { background: rgba(255,255,255,0.13); }")
    return b


def format_seat(text: str) -> str:
    """RXMAAAABBBBCCCC -> RXM-AAAA-BBBB-CCCC (as you type)."""
    n = re.sub(r"[^A-Z0-9]", "", (text or "").upper())[:15]
    return "-".join([p for p in [n[:3]] + [n[i:i + 4] for i in range(3, len(n), 4)] if p])


class Progress(QWidget):
    """A thin bar at the top that grows smoothly from step to step."""

    def __init__(self, accent: str):
        super().__init__()
        self.accent = QColor(accent)
        self._value = 0.0
        self.setFixedHeight(4)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.target = 0.0

    def set_value(self, v: float):
        self.target = max(0.0, min(1.0, v))
        self.timer.start(16)

    def _tick(self):
        self._value += (self.target - self._value) * 0.18
        if abs(self.target - self._value) < 0.002:
            self._value = self.target
            self.timer.stop()
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 22))
        p.drawRoundedRect(self.rect(), 2, 2)
        p.setBrush(self.accent)
        w = int(self.width() * self._value)
        if w:
            p.drawRoundedRect(0, 0, w, self.height(), 2, 2)
        p.end()


class Onboarding(QWidget):
    finished = Signal()
    show_cursor = Signal()  # kept for older callers; the welcome no longer flies the cursor around the screen
    _seat_result = Signal(object)  # from the checking thread back to the window

    CODE = 1  # the seat code page

    def __init__(self, accent: str, setup_view, permission_rows_fn, hub_url_fn=None,
                 quit_fn=None, remove_fn=None, removes_data: bool = True):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Window)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setWindowTitle("Welcome to Roxxe")
        self.accent = accent
        self.permission_rows_fn = permission_rows_fn
        self.hub_url_fn = hub_url_fn
        self.setup_done = False
        self.seat_done = hub_url_fn is None  # no hub to ask (older callers, tests): no code step
        self.seat: dict | None = None
        self.who: dict = {}
        self._seat_result.connect(self._on_seat_result)
        self.setFixedSize(580, 620)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(40, 26, 40, 28)
        outer.setSpacing(18)
        self.bar = Progress(accent)
        outer.addWidget(self.bar)
        self.stack = QStackedLayout()
        outer.addLayout(self.stack, 1)
        nav = QHBoxLayout()
        self.skip = QPushButton("Skip")
        self.skip.setCursor(Qt.PointingHandCursor)
        self.skip.setFlat(True)
        self.skip.setStyleSheet("QPushButton { color: rgba(244,244,245,0.38); border: none; font-size: 12.5px; }"
                                "QPushButton:hover { color: #fff; }")
        self.skip.clicked.connect(self._skip)
        self._leaving_ok = False  # the window may close (finished, or the person chose to leave)
        self.quit_fn, self.remove_fn = quit_fn, remove_fn
        self.leave = QPushButton("Quit")
        self.leave.setCursor(Qt.PointingHandCursor)
        self.leave.setFlat(True)
        self.leave.setStyleSheet(self.skip.styleSheet().replace("0.38", "0.68"))
        self.leave.clicked.connect(self._ask_leave)
        self.leave.setVisible(quit_fn is not None)
        nav.addWidget(self.leave)
        nav.addSpacing(10)
        nav.addWidget(self.skip)
        nav.addStretch()
        self.back = _button("Back", False, accent)
        self.next = _button("Get started", True, accent)
        self.back.clicked.connect(lambda: self._go(self.stack.currentIndex() - 1))
        self.next.clicked.connect(self._next)
        nav.addWidget(self.back)
        nav.addWidget(self.next)
        outer.addLayout(nav)

        # 1 welcome
        p1 = self._page("Welcome to Roxxe", winfix.say("Your company's private AI, right on this Mac."), center=True)
        p1.layout().insertWidget(0, Orb(128, accent), 0, Qt.AlignHCenter)
        feats = QVBoxLayout()
        feats.setContentsMargins(34, 14, 34, 0)
        feats.setSpacing(16)
        for row in (("\u2726", "#5e5ce6", "Knows your company", "Learns your website, rules and handbook, and answers like someone who works there."),
                    ("\u2713", "#34c759", "Trains your team", "Turns your material into short lessons and helps with real work every day."),
                    ("\u2302", "#0a84ff", "Private by design", winfix.say("Its AI runs on this Mac. Nothing you type is sent to an AI company."))):
            feats.addWidget(feature_row(*row))
        p1.layout().insertLayout(p1.layout().count() - 1, feats)
        # 2 seat code
        self.p2 = self._page("Enter your seat code", "From the Roxxe website, or from your manager. It starts with RXM "
                             "(manager) or RXE (employee).", center=True, icon=("\u2318", "#ff9f0a"))
        self.code = QLineEdit()
        self.code.setPlaceholderText("RXM-XXXX-XXXX-XXXX")
        self.code.setMinimumHeight(56)
        self.code.setAlignment(Qt.AlignCenter)
        self.code.setStyleSheet(FIELD % (accent, accent) + "QLineEdit { font: 600 20px 'Menlo'; letter-spacing: 2px; }")
        self.code.textEdited.connect(self._code_typed)
        self.code.returnPressed.connect(self._next)
        self.pill = QLabel()
        self.pill.hide()
        self.company = QLineEdit()
        self.company.setPlaceholderText("Your company's name")
        self.company.setMinimumHeight(46)
        self.company.setStyleSheet(FIELD % (accent, accent))
        self.company.returnPressed.connect(self._next)
        self.company.hide()
        self.name = QLineEdit()
        self.name.setPlaceholderText("Your name")
        self.name.setMinimumHeight(46)
        self.name.setStyleSheet(FIELD % (accent, accent))
        self.name.returnPressed.connect(self._next)
        self.name.hide()
        self.role = QComboBox()
        self.role.setMinimumHeight(46)
        self.role.setStyleSheet(FIELD % (accent, accent))
        self.role.hide()
        self.code_msg = QLabel("Roxxe checks your code right here on this computer.")
        self.code_msg.setWordWrap(True)
        self.code_msg.setAlignment(Qt.AlignHCenter)
        self.pill.setAlignment(Qt.AlignHCenter)
        self.code_msg.setStyleSheet("color: rgba(244,244,245,0.45); font-size: 12.5px;")
        lay2 = self.p2.layout()
        at = lay2.count() - 1  # before the stretch
        for w in (self.code, self.pill, self.company, self.name, self.role, self.code_msg):
            lay2.insertWidget(at, w)
            at += 1
        # 3 permissions
        self.p3 = self._page("A few permissions", "So Roxxe can see your screen when you ask and point things out. "
                             "Turn Roxxe on in each list, then come back here.", center=True, icon=("\u25C9", "#0a84ff"))
        self.perm_box = QVBoxLayout()
        self.p3.layout().insertLayout(self.p3.layout().count() - 1, self.perm_box)
        recheck = _button("Check again", False, accent)
        recheck.clicked.connect(self._fill_permissions)
        self.p3.layout().insertWidget(self.p3.layout().count() - 1, recheck, 0, Qt.AlignHCenter)
        # 4 setup (the setup view does the real work; it started when the welcome opened)
        p4 = QWidget()
        l4 = QVBoxLayout(p4)
        l4.setContentsMargins(0, 0, 0, 0)
        setup_view.setStyleSheet("QLabel { color: #f4f4f5; }")
        l4.addWidget(setup_view)
        # 5 ready
        self.p5 = self._page("You're all set", "", center=True, icon=("\u2713", "#34c759"))
        self.tips_box = QWidget()
        self.tips = QVBoxLayout(self.tips_box)
        self.tips.setContentsMargins(34, 8, 34, 0)
        self.tips.setSpacing(16)
        self.p5.layout().insertWidget(self.p5.layout().count() - 1, self.tips_box)
        self._fill_tips()
        for page in (p1, self.p2, self.p3, p4, self.p5):
            self.stack.addWidget(page)
        self.pages = 5
        # (not one of the numbered pages) leaving: close it for now, or take it off the computer
        self.p_leave = self._page("Leave setup?", "Roxxe closes completely. Open it again any time and setup carries on where it "
                                  "stopped.", center=True, icon=("\u2715", "#8e8e93"))
        ll = self.p_leave.layout()
        stay, bye, gone = (_button("Keep going", True, accent), _button("Quit for now", False, accent),
                           _button("Remove Roxxe from this computer", False, accent))
        stay.clicked.connect(self._stay)
        bye.clicked.connect(lambda: self._leave(self.quit_fn))
        gone.clicked.connect(lambda: self._leave(self.remove_fn))
        gone.setVisible(remove_fn is not None)
        self.leave_buttons = (stay, bye, gone)
        self.leave_note = QLabel(("Removing deletes Roxxe and everything it saved during setup. " if removes_data else
                                  "Removing deletes the app. Your chats and memory stay on this computer. ")
                                 + "Ollama, the free AI engine, is a separate program: remove it like any other app if you don't want it.")
        self.leave_note.setWordWrap(True)
        self.leave_note.setAlignment(Qt.AlignHCenter)
        self.leave_note.setStyleSheet("color: rgba(244,244,245,0.45); font-size: 12.5px;")
        self.leave_note.setVisible(remove_fn is not None)
        ll.insertSpacing(ll.count() - 1, 14)
        for w in (stay, bye, gone, self.leave_note):
            ll.insertWidget(ll.count() - 1, w)
        self.stack.addWidget(self.p_leave)
        self._go(0, animate=False)
        geo = QApplication.primaryScreen().availableGeometry()
        self.move(geo.center().x() - self.width() // 2, geo.center().y() - self.height() // 2)
        if hub_url_fn is not None:
            threading.Thread(target=self._already_seated, daemon=True, name="roxxe-seat-check").start()

    # ------------------------------------------------------------------ pages
    def _page(self, title: str, body: str, center: bool = False, icon: tuple | None = None) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 6, 0, 0)
        lay.setSpacing(12)
        if icon:
            lay.addSpacing(10)
            lay.addWidget(Tile(icon[0], icon[1], 60), 0, Qt.AlignHCenter)
            lay.addSpacing(4)
        t = QLabel(title)
        t.setStyleSheet(TEXT + "font-size: 27px; font-weight: 700; letter-spacing: -0.3px;")
        if center:
            t.setAlignment(Qt.AlignHCenter)
        lay.addWidget(t)
        w.title = t
        if body:
            b = QLabel(body)
            b.setWordWrap(True)
            b.setStyleSheet(SUB + "line-height: 150%;")
            if center:
                b.setAlignment(Qt.AlignHCenter)
            lay.addWidget(b)
            w.body = b
        lay.addStretch()
        return w

    def _fill_tips(self):
        mgr = (self.seat or {}).get("seat") == "manager"
        first = (self.who.get("your_name") or "").split(" ")[0]
        if first:
            self.p5.title.setText(f"You're all set, {first}")
        while self.tips.count():
            item = self.tips.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        if not self.seat:
            rows = []
        elif mgr:
            rows = [("1", "#5e5ce6", "Teach Roxxe your company", "The full chat opens on a short checklist: your website, your rules, your team."),
                    ("2", "#34c759", "Give your team their codes", "One employee code per person. They type it when Roxxe starts.")]
        else:
            rows = [("1", "#34c759", "Start your training", "Say \u201cstart my training\u201d. A few minutes a part, with two quick questions."),
                    ("2", "#5e5ce6", "Ask about your company", "Roxxe knows what your manager taught it, and says where each answer came from.")]
        rows += [("\u25CF", "#0a84ff", "Ask anything", "Click the orb in the top-right corner, or press Cmd + Shift + Space."),
                 ("\u25A0", "#ff453a", "Stop everything", "Press Control + Option + Esc, or say \u201cstop\u201d.")]
        for r in rows:
            self.tips.addWidget(feature_row(*r))

    def _fill_permissions(self):
        while self.perm_box.count():
            item = self.perm_box.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        rows = self.permission_rows_fn()
        if not rows:
            lbl = QLabel("Nothing to do on this computer.")
            lbl.setStyleSheet(SUB)
            self.perm_box.addWidget(lbl)
        for name, why, granted, opener in rows:
            row = QWidget()
            row.setStyleSheet("QWidget#row { background: rgba(255,255,255,0.04); border-radius: 12px; }")
            row.setObjectName("row")
            h = QHBoxLayout(row)
            h.setContentsMargins(14, 10, 10, 10)
            txt = QLabel(f"<b>{name}</b><br><span style='color:rgba(244,244,245,0.6)'>{why}</span>")
            txt.setStyleSheet(TEXT)
            txt.setWordWrap(True)
            h.addWidget(txt, 1)
            if granted:
                ok = QLabel("\u2713 Allowed")
                ok.setStyleSheet("color: #4ade80; font-weight: 600;")
                h.addWidget(ok)
            else:
                b = _button("Open Settings", False, self.accent)
                b.clicked.connect(opener)
                h.addWidget(b)
            self.perm_box.addWidget(row)

    # ------------------------------------------------------------------ the seat code
    def _post(self, path: str, body: dict) -> tuple[int, dict]:
        import httpx

        r = httpx.post(self.hub_url_fn().rstrip("/") + path, json=body, timeout=40)
        try:
            return r.status_code, r.json()
        except Exception:  # noqa: BLE001
            return r.status_code, {}

    def _already_seated(self):
        """Set up before (Roxxe reinstalled, or the company was set up in the chat): no code step."""
        import httpx

        for _ in range(60):  # the hub may still be starting
            try:
                url = self.hub_url_fn()
                if url:
                    c = httpx.get(url.rstrip("/") + "/api/company", timeout=3).json()
                    biz = httpx.get(url.rstrip("/") + "/api/business", timeout=3).json().get("business_mode", True)
                    if c.get("role") or not biz:  # set up already, or business features switched off
                        self._seat_result.emit({"already": c})
                    return
            except Exception:  # noqa: BLE001
                pass
            time.sleep(1)

    def _code_typed(self, text: str):
        f = format_seat(text)
        if f != text:
            self.code.setText(f)
        if self.seat and f != self.seat.get("code"):  # changed the code after it was checked: check again
            self.seat = None
            for w in (self.pill, self.company, self.name, self.role):
                w.hide()
        self.code_msg.setStyleSheet("color: rgba(244,244,245,0.45); font-size: 12.5px;")
        self.code_msg.setText("Roxxe checks your code right here on this computer.")
        self._update_buttons()

    def _check_code(self):
        self.next.setEnabled(False)
        self.next.setText("Checking\u2026")
        code = self.code.text()

        def work():
            try:
                status, data = self._post("/api/company/check", {"code": code})
                self._seat_result.emit({"check": data} if status == 200 else
                                       {"error": data.get("detail") or "That code didn't work."})
            except Exception:  # noqa: BLE001
                self._seat_result.emit({"error": "Roxxe is still starting. Try again in a few seconds."})
        threading.Thread(target=work, daemon=True, name="roxxe-seat-check").start()

    def _activate(self):
        if self.company.isVisible() and not self.company.text().strip():
            self._say("Type your company's name first.", error=True)
            self.company.setFocus()
            return
        if not self.name.text().strip():
            self._say("Type your name first.", error=True)
            self.name.setFocus()
            return
        self.next.setEnabled(False)
        self.next.setText("Setting up\u2026")
        body = {"code": self.seat["code"], "your_name": self.name.text().strip(),
                "job_role": self.role.currentText() if self.role.isVisible() else "",
                "company_name": self.company.text().strip()}

        def work():
            try:
                status, data = self._post("/api/company/activate", body)
                self._seat_result.emit({"done": data} if status == 200 else
                                       {"error": data.get("detail") or "That didn't work. Try again."})
            except Exception:  # noqa: BLE001
                self._seat_result.emit({"error": "Roxxe is still starting. Try again in a few seconds."})
        threading.Thread(target=work, daemon=True, name="roxxe-seat-activate").start()

    def _say(self, text: str, error: bool = False):
        self.code_msg.setStyleSheet(("color: #f87171;" if error else "color: rgba(244,244,245,0.6);") + " font-size: 13px;")
        self.code_msg.setText(text)

    def _on_seat_result(self, r: dict):
        if "already" in r:
            self.seat_done = True
            self.who = r["already"]
            role = self.who.get("role")
            self.seat = {"seat": "manager" if role == "owner" else "employee"} if role else None
            self._fill_tips()
            if self.stack.currentIndex() == self.CODE:
                self._go(self.CODE + 1)
        elif "error" in r:
            self._say(r["error"], error=True)
            self._shake()
        elif "check" in r:
            self.seat = r["check"]
            mgr = self.seat["seat"] == "manager"
            if self.seat.get("known_name"):  # this Roxxe was set up before: keep everything, ask nothing
                self.name.setText(self.seat["known_name"])
                self._activate()
                return
            color = self.accent if mgr else "#4ade80"
            self.pill.setText(f"<span style='color:{color}; font-weight:600'>\u25cf  {'Manager' if mgr else 'Employee'} seat</span>")
            self.pill.setStyleSheet("font-size: 13.5px;")
            self.pill.show()
            self.company.setVisible(mgr)
            self.name.show()
            self.role.clear()
            if not mgr:
                self.role.addItems([x for x in self.seat.get("roles", []) if x != "Owner or manager"])
                self.role.show()
            self._say("You'll run Roxxe for your company: the team, the Company Brain and the Control Center." if mgr
                      else "Your manager sees your training progress, never your chats or files.")
            self._fade_in(self.pill)
            self._fade_in(self.name)
            (self.company if mgr else self.name).setFocus()
        elif "done" in r:
            self.who = r["done"]
            self.seat_done = True
            self._fill_tips()
            self._go(self.CODE + 1)
            return
        self._update_buttons()

    def _shake(self):
        x = self.code.x()
        anim = QPropertyAnimation(self.code, b"pos", self)
        anim.setDuration(360)
        for k, dx in enumerate((0, -7, 7, -5, 5, 0)):
            anim.setKeyValueAt(k / 5, self.code.pos().__class__(x + dx, self.code.y()))
        anim.start()
        self._shake_anim = anim

    def _fade_in(self, w: QWidget):
        eff = QGraphicsOpacityEffect(w)
        w.setGraphicsEffect(eff)
        a = QPropertyAnimation(eff, b"opacity", w)
        a.setDuration(260)
        a.setStartValue(0.0)
        a.setEndValue(1.0)
        a.setEasingCurve(QEasingCurve.OutCubic)
        a.finished.connect(lambda: w.setGraphicsEffect(None))
        a.start()
        w._fade = a

    # ------------------------------------------------------------------ moving between pages
    def set_setup_done(self, ok: bool):
        self.setup_done = ok
        self._update_buttons()

    def _go(self, i: int, animate: bool = True):
        i = max(0, min(self.pages - 1, i))
        if i == self.CODE and self.seat_done and self.stack.currentIndex() > self.CODE:
            i -= 1  # going back: the code is already in
        elif i == self.CODE and self.seat_done:
            i += 1
        self.stack.setCurrentIndex(i)
        page = self.stack.currentWidget()
        if animate:  # a short fade and slide up: calm, no flashing
            eff = QGraphicsOpacityEffect(page)
            page.setGraphicsEffect(eff)
            fade = QPropertyAnimation(eff, b"opacity", page)
            fade.setDuration(320)
            fade.setStartValue(0.0)
            fade.setEndValue(1.0)
            fade.setEasingCurve(QEasingCurve.OutCubic)
            fade.finished.connect(lambda p=page: p.setGraphicsEffect(None))
            end = page.pos()
            slide = QPropertyAnimation(page, b"pos", page)
            slide.setDuration(320)
            slide.setStartValue(end + end.__class__(0, 14))
            slide.setEndValue(end)
            slide.setEasingCurve(QEasingCurve.OutCubic)
            fade.start()
            slide.start()
            self._anims = (fade, slide)
        if i == self.CODE:
            QTimer.singleShot(80, self.code.setFocus)
        if i == 2:
            self._fill_permissions()
        self.bar.set_value((i + 1) / self.pages)
        self._update_buttons()

    def _update_buttons(self):
        i = self.stack.currentIndex()
        self.back.setVisible(i > 0)
        self.skip.setVisible(i not in (self.CODE, self.pages - 1))
        if i == self.CODE:
            if self.seat:
                mgr = self.seat.get("seat") == "manager"
                self.next.setText("Set up Roxxe" if mgr else "Join my team")
                self.next.setEnabled(True)
            else:
                self.next.setText("Continue")
                self.next.setEnabled(len(re.sub(r"[^A-Z0-9]", "", self.code.text())) == 15)
            return
        labels = {0: "Get started", 3: "Continue", 4: "Start using Roxxe"}
        self.next.setText(labels.get(i, "Next"))
        self.next.setEnabled(not (i == 3 and not self.setup_done))

    def _skip(self):
        if not self.seat_done:
            self._go(self.CODE)  # nothing works without a seat code
        elif self.setup_done:
            self.close()
            self.finished.emit()
        else:
            self._go(3)  # can't skip the download itself: jump to it

    def _next(self):
        i = self.stack.currentIndex()
        if i == self.CODE and not self.seat_done:
            if not self.next.isEnabled():
                return
            self._activate() if self.seat else self._check_code()
            return
        if i == self.pages - 1:
            self.close()
            self.finished.emit()
        else:
            self._go(i + 1)

    # ------------------------------------------------------------------ leaving
    def _ask_leave(self):
        if self.stack.currentWidget() is self.p_leave:
            return
        self._before_leave = self.stack.currentIndex()
        self.stack.setCurrentWidget(self.p_leave)
        for b in (self.leave, self.skip, self.back, self.next):
            b.hide()

    def _stay(self):
        self.leave.show()
        self.next.show()
        self._go(self._before_leave, animate=False)

    def _leave(self, fn):
        for b in self.leave_buttons:
            b.setEnabled(False)
        try:
            fn()
            self._leaving_ok = True
        except Exception as exc:  # noqa: BLE001
            self.leave_note.setText(str(exc))
            self.leave_note.show()
            for b in self.leave_buttons:
                b.setEnabled(True)

    def closeEvent(self, e):
        """Alt+F4 or the taskbar's Close: ask, instead of leaving Roxxe running with no window."""
        if e.spontaneous() and not self._leaving_ok and self.quit_fn is not None and not QApplication.instance().isSavingSession():
            e.ignore()
            self._ask_leave()
            return
        super().closeEvent(e)

    # ------------------------------------------------------------------ the window
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        path = QPainterPath()
        path.addRoundedRect(self.rect().adjusted(1, 1, -1, -1), 26, 26)
        p.fillPath(path, QColor(17, 17, 22, 248))
        edge = QColor(255, 255, 255, 26)
        p.setPen(edge)
        p.drawPath(path)
        p.end()

    def mousePressEvent(self, e):  # drag anywhere to move
        self._drag = e.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, e):
        if getattr(self, "_drag", None) is not None:
            self.move(e.globalPosition().toPoint() - self._drag)

    def mouseReleaseEvent(self, e):
        self._drag = None
