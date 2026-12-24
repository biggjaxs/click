"""First-launch welcome: a short, calm setup, one thing per screen.

1. Welcome           (animated orb)
2. How you start     (a manager types an early access code; everyone else opens their manager's invite; required)
3. Permissions       (Mac only; buttons open the right settings)
4. Getting ready     (downloads with progress; runs in the background from the first page)
5. You're ready      (how to use it) -> the orb and chat appear

Pages glide in (a short fade and slide), the progress bar at the top grows, nothing on the screen gets highlighted.
"""
from __future__ import annotations

import math
import re
import sys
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

    CODE = 1  # the page with the early access code, or the invite

    def __init__(self, accent: str, setup_view, permission_rows_fn, hub_url_fn=None,
                 quit_fn=None, remove_fn=None, removes_data: bool = True, invite_fn=None):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Window)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setWindowTitle("Welcome to Roxxe")
        self.accent = accent
        self.permission_rows_fn = permission_rows_fn
        self.hub_url_fn = hub_url_fn
        self.setup_done = False
        self.seat_done = hub_url_fn is None  # no hub to ask (older callers, tests): no code step
        self.seat: dict | None = None
        self.invited = False  # False: a manager with an early access code; True: someone with an invite
        self.invite_fn, self._invite_seen = invite_fn, ""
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
        # 2 how you start
        self.p2 = self._page("Set up your company", " ", center=True, icon=("\u2318", "#ff9f0a"))
        self.early = QLineEdit()
        self.early.setPlaceholderText("Early access code")
        self.early.setMaxLength(60)
        self.early.setMinimumHeight(46)
        self.early.setStyleSheet(FIELD % (accent, accent))
        self.early.textEdited.connect(lambda _t: self._update_buttons())
        self.early.returnPressed.connect(self._next)
        self.code = QLineEdit()
        self.code.setPlaceholderText("RXM-XXXX-XXXX-XXXX")
        self.code.setMinimumHeight(56)
        self.code.setAlignment(Qt.AlignCenter)
        self.code.setStyleSheet(FIELD % (accent, accent) + "QLineEdit { font: 600 20px 'Menlo'; letter-spacing: 2px; }")
        self.code.textEdited.connect(self._code_typed)
        self.code.returnPressed.connect(self._next)
        self.teams = QComboBox()  # the companies nearby, for Ask to join
        self.teams.setMinimumHeight(46)
        self.teams.setStyleSheet(FIELD % (accent, accent))
        self.teams.hide()
        self.asking, self.waiting = False, None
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
        self.code_msg = QLabel("")
        self.code_msg.setWordWrap(True)
        self.code_msg.setAlignment(Qt.AlignHCenter)
        self.pill.setAlignment(Qt.AlignHCenter)
        self.code_msg.setStyleSheet("color: rgba(244,244,245,0.45); font-size: 12.5px;")
        lay2 = self.p2.layout()
        at = lay2.count() - 1  # before the stretch
        for w in (self.early, self.code, self.teams, self.pill, self.company, self.name, self.role, self.code_msg):
            lay2.insertWidget(at, w)
            at += 1
        self.other = _button("", False, accent)
        self.other.clicked.connect(self._other_way)
        lay2.insertWidget(at, self.other, 0, Qt.AlignHCenter)
        self._start_as(False)
        if invite_fn is not None:
            self._invite_timer = QTimer(self)
            self._invite_timer.timeout.connect(self._look_for_invite)
            self._invite_timer.start(1200)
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
        mgr = self._leads()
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
                    ("2", "#34c759", "Invite your team", "Press Invite people in the Control Center and send each person their link.")]
        elif (self.seat or {}).get("seat") == "manager":
            rows = [("1", "#5e5ce6", "Ask about your company", "Roxxe knows what your company taught it, and says where each answer came from."),
                    ("2", "#34c759", "Invite people", "Open Training and press Invite people to add someone to the team.")]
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

    def _leads(self) -> bool:
        """The manager who starts the company (an invited manager joins the team instead)."""
        return (self.seat or {}).get("seat") == "manager" and not (self.seat or {}).get("member")

    def _other_way(self):
        """Set up a company -> ask to join one nearby -> use an invite -> and around again."""
        if self.waiting:
            self._stop_asking()
        elif self.asking:
            self._start_as(True)
        elif self.invited:
            self._start_as(False)
        else:
            self._start_asking()

    def _start_asking(self):
        """Ask to join: pick the company on this Wi-Fi; the manager says yes and the code comes by itself."""
        self._start_as(True)
        self.asking = True
        self.p2.body.setText("Your manager gets your request and adds you. There's nothing to type or copy.")
        self.other.setText("I have an invite")
        self.code.hide()
        self.name.show()
        self._look_nearby()

    def _look_nearby(self):
        self.teams.clear()
        self.teams.hide()
        self._say("Looking for your team on this Wi-Fi\u2026" + (" If Windows asks, press Allow access." if sys.platform == "win32" else ""))
        self._update_buttons()

        def work():
            try:
                status, data = self._post("/api/nearby", {"action": "look"})
                self._seat_result.emit({"near": data.get("companies") or [], "roles": data.get("roles") or []} if status == 200 else
                                       {"near": [], "why": data.get("detail") or ""})
            except Exception:  # noqa: BLE001
                self._seat_result.emit({"near": [], "why": "Roxxe is still starting. Try again in a few seconds."})
        threading.Thread(target=work, daemon=True, name="roxxe-nearby").start()

    def _ask_to_join(self):
        if not self.name.text().strip():
            self._say("Type your name first.", error=True)
            self.name.setFocus()
            return
        body = {"action": "ask", "where": self.teams.currentData(), "name": self.name.text().strip(), "job_role": self.role.currentText()}
        self.waiting = stop = threading.Event()
        self.next.setEnabled(False)
        self.next.setText("Asking\u2026")

        def work():
            import httpx

            try:
                status, st = self._post("/api/nearby", body)
                if status != 200:
                    self._seat_result.emit({"asked": {"state": "gone", "message": st.get("detail") or "That didn't work. Try again."}, "of": stop})
                    return
                last = None
                while not stop.is_set():
                    if st["state"] == "joined":
                        base = self.hub_url_fn().rstrip("/")
                        self._seat_result.emit({"asked": st, "of": stop, "company": httpx.get(base + "/api/company", timeout=10).json()})
                        return
                    if st["state"] != last:
                        last = st["state"]
                        self._seat_result.emit({"asked": st, "of": stop})
                    if last in ("declined", "gone", "none"):
                        return
                    stop.wait(1.5)
                    st = httpx.get(self.hub_url_fn().rstrip("/") + "/api/nearby", timeout=10).json()
            except Exception:  # noqa: BLE001
                self._seat_result.emit({"asked": {"state": "gone", "message": "That didn't work. Try again in a few seconds."}, "of": stop})
        threading.Thread(target=work, daemon=True, name="roxxe-ask").start()

    def _stop_asking(self):
        self.waiting.set()
        self.waiting = None
        threading.Thread(target=lambda: self._quietly({"action": "cancel"}), daemon=True, name="roxxe-ask-stop").start()
        self._start_asking()

    def _quietly(self, body: dict):
        try:
            self._post("/api/nearby", body)
        except Exception:  # noqa: BLE001
            pass

    def _on_near(self, r: dict):
        if not self.asking or self.waiting:
            return
        for x in r["near"]:
            self.teams.addItem(f"{x['name']} ({x['by']}'s team)" if x.get("by") else x["name"], x["id"])
        if not self.role.count():
            self.role.addItems([x for x in r.get("roles", []) if x != "Owner or manager"])
        self.teams.setVisible(bool(r["near"]))
        self.role.setVisible(bool(r["near"]) and self.role.count() > 0)
        self._say("Your manager sees your training progress, never your chats or files." if r["near"] else r.get("why") or
                  "I can't find a team here. Ask your manager to open Roxxe on the same Wi-Fi, or use their invite link."
                  + (" On Windows, Roxxe also needs to be allowed through the firewall." if sys.platform == "win32" else ""))
        self._update_buttons()

    def _on_asked(self, r: dict):
        if r["of"] is not self.waiting:
            return  # they stopped asking meanwhile
        st = r["asked"]
        if "company" in r:
            self.waiting, self.asking, self.who = None, False, r["company"]
            self.seat = {"seat": self.who.get("seat") or "employee", "member": True}
            self.seat_done = True
            self._fill_tips()
            self._go(self.CODE + 1)
        elif st["state"] in ("waiting", "joining"):
            for w in (self.teams, self.name, self.role):
                w.hide()
            self.p2.title.setText("Waiting for your manager" if st["state"] == "waiting" else "You're in")
            self.p2.body.setText(f"Your manager at {st['company']} can see your request now. This number shows on their screen too."
                                 if st["state"] == "waiting" else f"Connecting to {st['company']}\u2026")
            self.pill.setText(f"<span style='color:#f4f4f5; font-size:30px; font-weight:600'>{st['number']}</span>")
            self.pill.setVisible(st["state"] == "waiting")
            self.other.setVisible(st["state"] == "waiting")
            self.other.setText("Stop asking")
            self._say("Your chats and files never leave this computer.")
            self._update_buttons()
        else:
            self.waiting = None
            self._start_as(True)
            self.asking = True
            self.p2.body.setText("Your manager gets your request and adds you. There's nothing to type or copy.")
            self.other.setText("I have an invite")
            self.other.show()
            self.code.hide()
            for w in (self.teams, self.name, self.role):
                w.show()
            self._say(st.get("message") or "Ask again.", error=True)
            self._update_buttons()

    def _start_as(self, invited: bool):
        self.invited, self.seat, self.asking = invited, None, False
        self.teams.hide()
        self.p2.title.setText("Join your team" if invited else "Set up your company")
        self.p2.body.setText("Open the invite link from your manager and this fills itself in. Or paste the code from it here."
                             if invited else "Type the early access code you got from Roxxe. You'll invite your team next.")
        self.other.setText("I run the team" if invited else "I'm joining a team")
        self.code.setVisible(invited)
        self.early.setVisible(not invited)
        self.company.setVisible(not invited)
        self.name.setVisible(not invited)
        self.pill.hide()
        self.role.hide()
        self.code_msg.setStyleSheet("color: rgba(244,244,245,0.45); font-size: 12.5px;")
        self.code_msg.setText("Your chats and files never leave this computer.")
        if self.stack.currentIndex() == self.CODE:
            (self.code if invited else self.early).setFocus()
            self._update_buttons()

    def _look_for_invite(self):
        """The invite link was opened: go to its page with the code filled in and check it. Joining is still a press."""
        if self.seat_done:
            self._invite_timer.stop()
            return
        code = self.invite_fn() or ""
        busy = self.stack.currentIndex() == self.CODE and self.next.text().endswith("\u2026")
        if not code or code == self._invite_seen or busy or self.stack.currentWidget() is self.p_leave:
            return
        self._invite_seen = code
        if self.stack.currentIndex() != self.CODE:
            self._go(self.CODE)
        self._start_as(True)
        self.code.setText(format_seat(code))
        self._check_code()

    def _start_early(self):
        for box, what in ((self.early, "Type your early access code first."), (self.company, "Type your company's name first."),
                          (self.name, "Type your name first.")):
            if not box.text().strip():
                self._say(what, error=True)
                box.setFocus()
                return
        self.next.setEnabled(False)
        self.next.setText("Setting up\u2026")
        body = {"early_code": self.early.text().strip(), "company_name": self.company.text().strip(), "your_name": self.name.text().strip()}

        def work():
            try:
                status, data = self._post("/api/company/early", body)
                self._seat_result.emit({"done": data, "early": True} if status == 200 else
                                       {"error": data.get("detail") or "That didn't work. Try again."})
            except Exception:  # noqa: BLE001
                self._seat_result.emit({"error": "Roxxe is still starting. Try again in a few seconds."})
        threading.Thread(target=work, daemon=True, name="roxxe-early").start()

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
        m = re.search(r"RX[ME](?:-?[A-Z0-9]{4}){3}", text, re.I)  # a whole invite link was pasted
        f = format_seat(m.group(0) if m else text)
        if f != text:
            self.code.setText(f)
        if self.seat and f != self.seat.get("code"):  # changed the code after it was checked: check again
            self.seat = None
            for w in (self.pill, self.company, self.name, self.role):
                w.hide()
        self.code_msg.setStyleSheet("color: rgba(244,244,245,0.45); font-size: 12.5px;")
        self.code_msg.setText("Your chats and files never leave this computer.")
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
        if "near" in r:
            self._on_near(r)
            return
        if "asked" in r:
            self._on_asked(r)
            return
        if "already" in r:
            self.seat_done = True
            self.who = r["already"]
            role = self.who.get("role")
            self.seat = {"seat": "manager" if role == "owner" or self.who.get("seat") == "manager" else "employee",
                         "member": role != "owner"} if role else None
            self._fill_tips()
            if self.stack.currentIndex() == self.CODE:
                self._go(self.CODE + 1)
        elif "error" in r:
            self._say(r["error"], error=True)
            self._shake()
        elif "check" in r:
            self.seat = r["check"]
            mgr, lead = self._leads(), self.seat["seat"] == "manager"
            if self.seat.get("known_name"):  # this Roxxe was set up before: keep everything, ask nothing
                self.name.setText(self.seat["known_name"])
                self._activate()
                return
            color = self.accent if lead else "#4ade80"
            if not mgr and self.seat.get("company"):
                self.p2.title.setText(f"Join {self.seat['company']}")
            self.p2.body.setText("")
            self.other.hide()
            self.name.setText(self.seat.get("name") or self.name.text())
            self.pill.setText(f"<span style='color:{color}; font-weight:600'>\u25cf  {'Manager' if lead else 'Employee'}</span>")
            self.pill.setStyleSheet("font-size: 13.5px;")
            self.pill.show()
            self.company.setVisible(mgr)
            self.name.show()
            self.role.clear()
            if not lead:
                self.role.addItems([x for x in self.seat.get("roles", []) if x != "Owner or manager"])
                self.role.show()
            self._say("You'll run Roxxe for your company: the team, the Company Brain and the Control Center." if mgr
                      else "You'll be on the team as a manager, and you can invite people too. Nobody sees your chats or files." if lead else "Your manager sees your training progress, never your chats or files.")
            self._fade_in(self.pill)
            self._fade_in(self.name)
            (self.company if mgr else self.name).setFocus()
        elif "done" in r:
            self.who = r["done"]
            if r.get("early"):
                self.seat = {"seat": "manager", "member": False}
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
            QTimer.singleShot(80, (self.code if self.invited else self.early).setFocus)
        if i == 2:
            self._fill_permissions()
        self.bar.set_value((i + 1) / self.pages)
        self._update_buttons()

    def _update_buttons(self):
        i = self.stack.currentIndex()
        self.back.setVisible(i > 0)
        self.skip.setVisible(i not in (self.CODE, self.pages - 1))
        if i == self.CODE:
            if self.waiting:
                self.next.setText("Waiting\u2026")
                self.next.setEnabled(False)
                self.back.hide()
            elif self.asking:
                self.next.setText("Ask to join" if self.teams.count() else "Look again")
                self.next.setEnabled(not self.code_msg.text().startswith("Looking"))
            elif self.seat:
                self.next.setText("Set up Roxxe" if self._leads() else "Join my team")
                self.next.setEnabled(True)
            elif not self.invited:
                self.next.setText("Set up my company")
                self.next.setEnabled(bool(self.early.text().strip()))
            else:
                self.other.show()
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
            if self.asking:
                self._ask_to_join() if self.teams.count() else self._look_nearby()
                return
            self._activate() if self.seat else self._check_code() if self.invited else self._start_early()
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
