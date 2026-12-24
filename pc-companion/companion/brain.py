"""Roxxe's companion brain: always quietly watching what's in front of you, learning how you use your computer,
and stepping in when it can actually help (without being asked).

What it notices (every few seconds): only the app in front and its window title (never keystrokes, never
screenshots - screen memory is a separate opt-in). That's enough to learn which apps and projects you use and
when, and to judge moments where help is welcome:
  * a long video or an article you've been on for a while -> "Want a quick summary?"
  * 90 minutes of non-stop work -> "Stretch break?"
  * battery low, a meeting in 10 minutes, disk nearly full
  * drifting to distractions for 20+ minutes -> "Want a focus timer?"
  * the first time you sit down in the morning -> "Want your briefing?"
  * plugged in at 100% for hours -> the battery-saving setting; Downloads/desktop cluttered -> "tidy them?";
    low memory with many apps open -> "quit the ones you're not using?"; a big trash on a full disk
  * the same apps opened in the same order day after day -> "want a shortcut for that?" (habits.py)
  * late at night it turns on Night Shift by itself (a small, safe thing) and says so; "undo that" reverses it
How it stays polite: a few offers a day at most (about one an hour; battery-almost-empty and meeting reminders
always come through), never during a call or focus time, and it learns from you: offers you ignore or turn down
get rarer and then stop. A minute-by-minute
summary (app + title) goes to Roxxe's encrypted memory so the chat knows you better over time.
"""
from __future__ import annotations

import logging
import re
import subprocess
import sys
import threading
import time

from . import callmode

log = logging.getLogger("click.brain")

BROWSERS = ("Safari", "Google Chrome", "Arc", "Brave Browser", "Microsoft Edge", "Firefox", "Opera", "Chromium", "Vivaldi")
NEVER_SUMMARIZE = re.compile(
    r"tiktok|instagram|facebook|\bx\b|twitter|reddit|snapchat|threads|messages|imessage|whatsapp|messenger|slack|"
    r"discord|telegram|mail|gmail|outlook|inbox|google search|bing|duckduckgo|search results|login|log in|sign in|"
    r"checkout|cart|bank|password|\bshorts\b|#shorts|new tab|start page|favorites", re.I)
READING = re.compile(
    r"wikipedia|medium|substack|news|times|post|guardian|bbc|cnn|npr|reuters|bloomberg|forbes|verge|wired|"
    r"atlantic|vox|axios|blog|article|docs|documentation|guide|tutorial|how to|review|explained|history of|"
    r"magazine|journal|research|paper|arxiv|stack overflow|learn", re.I)


_HOWTO = re.compile(r"\bhow\s+(?:to|i|we)\b|tutorial|guide|step[- ]by[- ]step|for beginners|beginner'?s?|learn|"
                    r"\bmake\b|\bbuild\b|\bstart(?:ing)?\b|\bcreate\b|\bdiy\b|recipe|\bcook|\bfix\b|\bset ?up\b|"
                    r"course|explained|masterclass|tips|\bways? to\b|\bgrow\b|\bearn\b|business|side hustle", re.I)
_NOT_HOWTO = re.compile(r"official (?:music )?video|lyrics?|\btrailer\b|\bmv\b|\bft\.|\bfeat\.|reaction|prank|"
                        r"highlights|#shorts|\blive stream\b|asmr", re.I)


def video_title(title: str) -> str:
    return re.sub(r"^\(\d+\)\s*", "", re.sub(r"\s[-–|]\s*YouTube$", "", title or "")).strip()


def howto_video(app: str, title: str) -> bool:
    """A YouTube video that teaches how to do something (any topic), not music, trailers or entertainment."""
    if app not in BROWSERS or not re.search(r"\s[-–|]\s*YouTube$", title or ""):
        return False
    t = video_title(title)
    return len(t.split()) >= 3 and bool(_HOWTO.search(t)) and not _NOT_HOWTO.search(t)


def judge_content(app: str, title: str) -> str | None:
    """Is this worth offering a summary for? 'video', 'article' or None.
    Long YouTube videos and real articles: yes. Shorts, social feeds, messages, email, search, shopping: no."""
    if app not in BROWSERS or not title:
        return None
    t = title.strip()
    if NEVER_SUMMARIZE.search(t):
        return None
    if re.search(r"\s[-–|]\s*YouTube$", t) and len(re.sub(r"\s[-–|]\s*YouTube$", "", t).split()) >= 3:
        return "video"
    if re.search(r"vimeo|ted\.com|\bted\b|lecture|course|webinar", t, re.I):
        return "video"
    words = len(re.split(r"\s+", re.split(r"\s[-–|•]\s", t)[0]))
    if words >= 5 and (READING.search(t) or re.search(r"\s[-–|•]\s\S", t)):
        return "article"
    return None


def battery() -> tuple[int, bool] | None:
    """(percent, charging) on a laptop, or None."""
    try:
        out = subprocess.run(["pmset", "-g", "batt"], capture_output=True, text=True, timeout=5).stdout
    except Exception:  # noqa: BLE001
        return None
    m = re.search(r"(\d+)%;\s*(\w+)", out)
    if not m:
        return None
    return int(m.group(1)), m.group(2).lower() in ("charging", "charged", "finishing")


def idle_seconds() -> float:
    """How long since the last mouse/keyboard input (no permission needed)."""
    if sys.platform != "darwin":
        try:
            from .pcsys import system

            return system.idle_seconds()
        except Exception:  # noqa: BLE001 - can't tell: somebody's there
            return 0.0
    try:
        import Quartz

        return float(Quartz.CGEventSourceSecondsSinceLastEventType(Quartz.kCGEventSourceStateCombinedSessionState,
                                                                    Quartz.kCGAnyInputEventType))
    except Exception:  # noqa: BLE001
        return 0.0


def free_disk_gb() -> float:
    import shutil

    try:
        return shutil.disk_usage("/").free / 1e9
    except OSError:
        return 999.0


def memory_pressure() -> tuple[float, int]:
    """(free memory in GB, how many regular apps are open) on a Mac."""
    if sys.platform != "darwin":
        return 99.0, 0
    try:
        out = subprocess.run(["vm_stat"], capture_output=True, text=True, timeout=5).stdout
        page = int(re.search(r"page size of (\d+)", out).group(1))
        free = sum(int(re.search(rf"{k}:\s+(\d+)", out).group(1)) for k in ("Pages free", "Pages inactive",
                                                                                 "Pages speculative"))
        from AppKit import NSApplicationActivationPolicyRegular, NSWorkspace

        n = sum(1 for a in NSWorkspace.sharedWorkspace().runningApplications()
                if a.activationPolicy() == NSApplicationActivationPolicyRegular)
        return free * page / 1e9, n
    except Exception:  # noqa: BLE001
        return 99.0, 0


def this_mac() -> dict:
    """What this computer is (so answers fit it): model, macOS, memory, graphics, battery health, storage, devices."""
    if sys.platform in ("win32", "linux"):
        import platform as _p

        import psutil

        b = psutil.sensors_battery()
        return {"model": f"Windows {_p.release()} PC" if sys.platform == "win32" else "Linux computer", "memory_gb": round(psutil.virtual_memory().total / 2**30), "cpu": _p.processor(),
                "free_disk_gb": round(free_disk_gb()), **({"battery": {"condition": f"{b.percent:.0f}% charged"}} if b else {})}
    if sys.platform != "darwin":
        return {}
    import json as _json
    import platform as _pf

    def run(cmd, timeout=40):
        try:
            return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout).stdout
        except Exception:  # noqa: BLE001
            return ""

    out = {"macos": _pf.mac_ver()[0], "model": run(["sysctl", "-n", "hw.model"]).strip(),
           "memory_gb": round(int(run(["sysctl", "-n", "hw.memsize"]).strip() or 0) / 1e9),
           "cpu": run(["sysctl", "-n", "machdep.cpu.brand_string"]).strip(), "free_disk_gb": round(free_disk_gb())}
    try:
        d = _json.loads(run(["system_profiler", "-json", "SPDisplaysDataType", "SPPowerDataType",
                             "SPBluetoothDataType"], 90) or "{}")
        out["graphics"] = [g.get("sppci_model", "") for g in d.get("SPDisplaysDataType", [])]
        out["screens"] = sum(len(g.get("spdisplays_ndrvs", [])) for g in d.get("SPDisplaysDataType", []))
        for p in d.get("SPPowerDataType", []):
            h = p.get("sppower_battery_health_info") or {}
            if h:
                out["battery"] = {"cycles": h.get("sppower_battery_cycle_count"),
                                  "condition": h.get("sppower_battery_health"),
                                  "max_capacity": h.get("sppower_battery_health_maximum_capacity")}
        bt = d.get("SPBluetoothDataType", [{}])[0] if d.get("SPBluetoothDataType") else {}
        connected = bt.get("device_connected") or []
        out["bluetooth"] = [list(x.keys())[0] for x in connected if isinstance(x, dict)][:8]
    except Exception:  # noqa: BLE001
        pass
    return out


def trash_gb() -> float:
    from pathlib import Path

    total = 0
    try:
        for p in (Path.home() / ".Trash").rglob("*"):
            if p.is_file():
                total += p.stat().st_size
    except OSError:
        pass
    return total / 1e9


class Brain:
    # Roxxe speaks up when it's useful: at most about every 30 minutes and DAILY_MAX times a day by default
    # ("more" / "less" in the menu bar change that; battery almost empty and meetings always get through)
    GAP = 10 * 60      # at most one suggestion every 10 minutes (only when there's something worth saying)
    DAILY_MAX = 40
    URGENT = {"battery", "meeting"}
    TIMELY = {"video_do", "homework"}  # right after the moment, or it's pointless: skips the gap between offers

    def __init__(self, app, tick: float = 4.0):
        self.app = app
        self.tick = tick
        self._stop = threading.Event()
        self.front = ("", "")
        self.since = time.time()          # on this app+title since
        self.minute: dict[tuple[str, str], float] = {}
        self.minute_start = time.time()
        self.active_since = time.time()   # continuous use without a 5-minute break
        self.distracted: list[tuple[float, float]] = []  # (when, seconds) on distractions
        self.offered_titles: set[str] = set()
        self.last_offer = 0.0
        self.cooldown: dict[str, float] = {}
        self.pending: dict | None = None
        self.day_seen = ""
        self.fortune_day = ""
        self.video_done: dict | None = None   # a how-to video they just finished watching
        self.video_url = ""
        self.last_calendar = 0.0
        self.last_inventory = 0.0
        self.last_used: dict[str, float] = {}   # app -> when it was last in front (for "quit the apps I'm not using")
        self.started_at = time.time()
        self.full_since: float | None = None    # plugged in and fully charged since
        self.slow_checks = 0.0                  # the heavier checks (folders, trash, memory) run every 10 minutes
        self.slow: dict = {}
        self.offers_today: tuple[str, int] = ("", 0)
        self.auto_done: dict[str, str] = {}     # small safe things done on its own (kind -> day)
        self.held: list = []                    # ideas kept back during focus time or a call
        self._idea_cool: dict[str, float] = {}
        self._info_kinds: set[str] = set()
        self.known_apps: set[str] = set(app.settings.get("known_apps") or [])

    # ---- learning from you -----------------------------------------------------------------------------------
    def _stats(self) -> dict:
        return dict(self.app.settings.get("suggest_stats") or {})

    def muted(self, kind: str) -> bool:
        st = self._stats().get(kind, {})
        no, yes = st.get("no", 0), st.get("yes", 0)
        if kind in self.URGENT:
            return st.get("muted", False)  # battery almost empty and meetings: only if you turned them off
        # never wanted (3 no's), or mostly turned down (4+ no's, three times more than yes'): stop offering it
        return (no >= 3 and yes == 0) or (no >= 4 and no >= 3 * yes) or st.get("muted", False)

    def feedback(self, kind: str, accepted: bool, mute: bool = False) -> None:
        stats = self._stats()
        st = dict(stats.get(kind, {}))
        st["yes" if accepted else "no"] = st.get("yes" if accepted else "no", 0) + 1
        if mute:
            st["muted"] = True
        stats[kind] = st
        self.app.settings.set("suggest_stats", stats)

    def accepted(self, offer: dict) -> None:
        offer["answered"] = True
        self.feedback(offer["kind"], True)
        if self.pending is offer:
            self.pending = None

    def answer_pending(self, text: str) -> str | None:
        """'no thanks' / 'not now' / 'stop suggesting that' right after an offer."""
        p = self.pending
        if not p or time.time() - p["at"] > 180:
            return None
        t = text.lower().strip(" .!")
        if re.fullmatch(r"(?:no|nope|nah|no thanks|no thank you|not now|maybe later|later|skip|i'?m good|all good)", t):
            self.feedback(p["kind"], False)
            p["answered"] = True
            self.pending = None
            return "No problem."
        if re.search(r"(?:stop|don'?t|never)\s+(?:suggesting|asking|offering|reminding)|stop\s+asking", t):
            self.feedback(p["kind"], False, mute=True)
            p["answered"] = True
            self.pending = None
            return "Got it, I won't suggest that again. (You can turn suggestions off in the menu bar menu.)"
        return None

    # ---- the loop ----------------------------------------------------------------------------------------------
    def start(self) -> None:
        threading.Thread(target=self._loop, name="click-brain", daemon=True).start()

    def stop(self) -> None:
        self._stop.set()

    def _loop(self) -> None:
        time.sleep(20)
        while not self._stop.is_set():
            try:
                self.step(time.time())
            except Exception:  # noqa: BLE001 - a helper; never break anything
                log.debug("brain step failed", exc_info=True)
            self._stop.wait(self.tick)

    def step(self, now: float) -> dict | None:
        """One look. Returns the offer it made (for tests), if any."""
        app = self.app
        if not getattr(self, "_began", False):  # the clocks start when the brain first looks, not at launch
            self._began = True
            self._began_at = now
            self.active_since = self.since = self.minute_start = now
        if app.paused or not app.settings.get("companion", True):
            return None
        w = app.platform.active_window()
        name, title = (w.app or "", w.title or "") if w else ("", "")
        if name in ("Roxxe", "Python", "loginwindow", "ScreenSaverEngine"):
            return None
        from .safety import is_blocked

        if is_blocked(title, name, app.settings["blocklist"]):
            title = ""  # learn the app, never a blocked window's title
        idle = idle_seconds()
        if name:
            self.last_used[name] = now
            if getattr(app, "habits", None) is not None and (name, title) != self.front and name != self.front[0]:
                app.habits.saw(name, now)
        if (name, title) != self.front:
            prev, watched = self.front, now - self.since
            if howto_video(*prev) and watched >= 180:
                self.video_done = {"title": video_title(prev[1]), "url": self.video_url, "at": now}
            self.video_url = ""
            self.front, self.since = (name, title), now
        elif howto_video(name, title) and not self.video_url and now - self.since >= 60:
            try:
                from .screenmem import browser_url

                self.video_url = browser_url(name) or "-"
            except Exception:  # noqa: BLE001
                self.video_url = "-"
        if idle < 120:
            key = (name, title[:120])
            self.minute[key] = self.minute.get(key, 0.0) + self.tick
        if idle > 300:
            self.active_since = now  # a real break resets the clock
        from .focus import distracting

        if distracting(name, title) and idle < 120:
            self.distracted.append((now, self.tick))
        self.distracted = [(t, s) for t, s in self.distracted if now - t < 1800]
        if now - self.minute_start >= 60:
            self._send_minute(now)
        if now - self.last_inventory > 6 * 3600:
            self.last_inventory = now
            threading.Thread(target=self._send_inventory, daemon=True).start()
        if idle > 120:
            return None  # they're away: no offers
        return self._maybe_offer(now, name, title, w)

    def _send_minute(self, now: float) -> None:
        items = sorted(self.minute.items(), key=lambda kv: -kv[1])[:6]
        self.minute, self.minute_start = {}, now
        if items:
            self.app.server.send_event_threadsafe("system", "activity", {
                "at": now, "items": [{"app": a, "title": t, "seconds": round(s)} for (a, t), s in items]})

    def _send_inventory(self) -> None:
        try:
            if sys.platform == "darwin":
                from .skills import installed_apps

                apps = sorted({p.rsplit("/", 1)[-1].removesuffix(".app") for p in installed_apps().values()})
            else:  # the Start menu, or Linux's list of apps
                if sys.platform == "win32":
                    from .winsys import installed_apps
                else:
                    from .linsys import installed_apps
                apps = sorted({" ".join(w[:1].upper() + w[1:] for w in n.split()) for n in installed_apps()})
            self.app.server.send_event_threadsafe("system", "inventory", {"apps": apps[:400], "mac": this_mac()})
        except Exception:  # noqa: BLE001
            pass

    # ---- deciding when to help ----------------------------------------------------------------------------------
    def _maybe_offer(self, now: float, name: str, title: str, w) -> dict | None:
        level = self.app.settings.get("suggestions", "normal")
        if level == "off":
            return None
        focus = getattr(self.app, "focus", None)
        calls = getattr(self.app, "calls", None)
        if (focus is not None and focus.active) or (calls is not None and calls.call) or callmode.calm():
            # focus time or a call: nothing interrupts; non-urgent ideas wait and come together afterwards
            for c in self._candidates(now, name, title):
                if c[0] in self.URGENT and not self.muted(c[0]) and now - self.cooldown.get(c[0], float("-inf")) >= self._cool(c[0]):
                    self.cooldown[c[0]] = now
                    offer = {"kind": c[0], "label": c[1], "question": c[2], "say": c[3], "at": now, "rect": None,
                             "info": True}
                    self.app.bridge.companionOffer.emit(offer)
                    return offer
                if c[0] not in self.URGENT and c[0] not in {h[0] for h in self.held} and not self.muted(c[0]):
                    self.held.append(c)
            return None
        day = time.strftime("%Y-%m-%d", time.localtime(now))
        if self.offers_today[0] != day:
            self.offers_today = (day, 0)
        self._auto(now)  # small, safe things it just does (and says so)
        gap = self.GAP * {"low": 3, "more": 0.4, "lots": 0.1}.get(level, 1)  # "lots": every few minutes
        daily = {"low": 6, "more": 30, "lots": 200}.get(level, self.DAILY_MAX)
        card_open = getattr(self.app, "_card_showing", lambda: False)()  # the last card still waits for an answer
        relaxed = now - self.last_offer >= gap and self.offers_today[1] < daily
        cands = self._candidates(now, name, title)
        for kind_, label, question, say in cands:
            if kind_ not in self.URGENT and kind_ not in self.TIMELY and not relaxed:
                continue
            if card_open and kind_ not in self.URGENT:
                continue  # never stack a new idea on a card they haven't answered (a dying battery still gets through)
            if self.muted(kind_) or now - self.cooldown.get(kind_, float("-inf")) < self._cool(kind_):
                continue
            if self._shown_today(kind_, say, day):
                continue  # never the same suggestion twice in one day (kept even if Roxxe restarts)
            self.cooldown[kind_] = now
            self._mark_shown(kind_, say, day)
            self.last_offer = now
            self.offers_today = (day, self.offers_today[1] + 1)
            if kind_ == "summary":
                self.offered_titles.add(title)
            if self.pending and not self.pending.get("answered"):
                self.feedback(self.pending["kind"], False)  # the last offer was ignored: a little less of those
            offer = {"kind": kind_, "label": label, "question": question, "say": say, "at": now,
                     "rect": w.rect.as_list() if w else None,
                     "info": kind_ in ("battery", "meeting") or kind_ in self._info_kinds}
            self.pending = offer
            self.app.bridge.companionOffer.emit(offer)
            return offer
        return None

    def _candidates(self, now: float, name: str, title: str) -> list[tuple[str, str, str, str]]:
        """Everything worth offering right now, most useful first: (kind, button, what it asks Roxxe, what it says)."""
        dwell = now - self.since
        hour = time.localtime(now).tm_hour
        today = time.strftime("%Y-%m-%d", time.localtime(now))
        cands = []
        # urgent first
        b = battery()  # None where there is no battery (or not a Mac)
        if b and b[0] <= 15 and not b[1] and (b[0] <= getattr(self, "_battery_warned_at", 101) - 7
                                             or now - self.cooldown.get("battery", 0) > 3 * 3600):
            # once at 15% or less, again only if it drops further (8%, then 1%), not every half hour
            self._battery_warned_at = b[0]
            cands.append(("battery", "Got it", "ok", f"Battery's at {b[0]}%. Plug in soon?"))
        elif b and b[1]:
            self._battery_warned_at = 101  # plugged in: warn again next time it runs low
        if sys.platform == "darwin" and now - self.last_calendar > 300:
            self.last_calendar = now
            ev = self._meeting_soon()
            if ev:
                cands.append(("meeting", "Thanks", "ok", f"\u201c{ev}\u201d starts in about 10 minutes."))
        # battery care: plugged in at 100% for hours wears the battery out over time
        if b and b[0] >= 98 and b[1]:
            self.full_since = self.full_since or now
        elif b:
            self.full_since = None
        if self.full_since and now - self.full_since > 3 * 3600:
            cands.append(("battery_care", "Show me", "show me how to turn on battery health management",
                          "Your Mac has been plugged in at 100% for hours. Keeping it full wears the battery out "
                          "faster. Want me to show you the setting that stops charging early (or unplug for a bit)?"))
        n = self._homework(now, name, title, dwell)
        if n:
            cands.append(("homework", "Do it", "do my homework",
                          f"Looks like homework: \u201c{title[:50]}\u201d" + (f" has {n} questions to answer" if n > 1 else "")
                          + ". Want me to fill in the answers? You check them before you hand it in."))
        kind = judge_content(name, title)
        if kind and title not in self.offered_titles and dwell >= (90 if kind == "video" else 150):
            what = "video" if kind == "video" else "article"
            cands.append(("summary", f"Summarize this {what}",
                          f"Summarize what I'm {'watching' if kind == 'video' else 'reading'}: {title[:120]}",
                          f"Want a quick summary of this {what}?"))
        if name in BROWSERS and dwell >= 20 and title not in self.offered_titles and re.search(
                r"\b(?:checkout|check\s+out|shopping\s+(?:cart|bag)|your\s+(?:cart|bag|basket)|cart|basket|"
                r"place\s+(?:your\s+)?order|review\s+(?:your\s+)?order)\b", title or "", re.I):
            cands.append(("coupon", "Find a coupon", "find me a coupon for this",
                          "Checking out? Want me to look for a coupon code and try it for you (up to 5)?"))
        if now - self.active_since > 90 * 60:
            cands.append(("break", "Take a 5-minute break", "remind me to take a break in 5 minutes",
                          "You've been going for 90 minutes. Stretch break?"))
        drift = sum(s for _, s in self.distracted)
        if drift > 20 * 60 and 8 <= hour < 22:
            cands.append(("focus", "Focus for 25 minutes", "help me focus for 25 minutes",
                          "Lots of scrolling lately. Want a 25-minute focus timer?"))
        vd = self.video_done
        if vd and now - vd["at"] < 15 * 60:
            self.video_done = None
            url = vd["url"] if vd["url"].startswith("http") else ""
            cands.append(("video_do", "Yes, let's do it",
                          f"help me do what this video shows: \u201c{vd['title']}\u201d {url}".strip(),
                          f"That video on \u201c{vd['title'][:70]}\u201d sounded good. Want me to help you actually "
                          "do it? I'll make a step-by-step plan and do the parts I can."))
        if today != self.fortune_day and 5 <= hour < 12 and now - getattr(self, "_began_at", now) >= 60:
            self.fortune_day = today
            cands.append(("fortune", "Crack it open", "open my fortune cookie",
                          "Good morning! Your fortune cookie is ready \U0001F960"))
        if today != self.day_seen and 5 <= hour < 12:
            self.day_seen = today
            cands.append(("briefing", "Good morning briefing", "good morning", "Good morning! Want your briefing?"))
        habits = getattr(self.app, "habits", None)
        if habits is not None:
            idea = habits.idea(now)
            if idea:
                cands.append(("habit", "Make the shortcut", idea["question"], idea["say"]))
        # the heavier looks (folders, trash, memory) every 10 minutes
        if now - self.slow_checks > 600:
            self.slow_checks = now
            self.slow = self._slow_look(now)
        sl = self.slow
        if free_disk_gb() < 10:
            if sl.get("trash_gb", 0) > 2:
                cands.append(("trash", "Empty the trash", "empty the trash",
                              f"Your disk is nearly full and the trash holds {sl['trash_gb']:.0f} GB. Empty it?"))
            cands.append(("disk", "Show me how to free up space", "show me how to free up disk space on my mac",
                          "Your disk is nearly full. Want me to show you how to free up space?"))
        tm = sl.get("backup") or {}
        if tm and not tm.get("configured"):
            cands.append(("backup", "Show me how", "show me how to set up time machine",
                          "Your Mac isn't backed up: if it broke today, your files would be gone. Want me to show you "
                          "how to turn on Time Machine (you need an external drive)?"))
        elif tm.get("latest") and now - tm["latest"] > 7 * 86400:
            cands.append(("backup", "Check my backups", "are my backups working",
                          f"Your last backup was {int((now - tm['latest']) / 86400)} days ago. Plug in your backup drive "
                          "so Time Machine can catch up?"))
        if sl.get("downloads", 0) >= 40:
            cands.append(("tidy_downloads", "Tidy my Downloads", "tidy my downloads folder",
                          f"Your Downloads folder has {sl['downloads']} loose files. Want me to sort them into folders "
                          "(Images, Documents, Installers...)? Nothing gets deleted."))
        if sl.get("desktop", 0) >= 25:
            cands.append(("tidy_desktop", "Tidy my desktop", "tidy my desktop",
                          f"There are {sl['desktop']} files on your desktop. Want me to sort them into folders?"))
        if sl.get("free_gb", 99) < 1.5 and sl.get("apps", 0) >= 10:
            cands.append(("apps", "Quit the unused ones", "quit the apps i haven't used in an hour",
                          f"Your Mac is low on memory with {sl['apps']} apps open. Want me to quit the ones you "
                          "haven't used in the last hour?"))
        # the idea catalog (ideas.py): 300+ ways to help, matched to what's in front of you right now
        # (only once it has watched for a minute, so ideas fit what you're really doing)
        try:
            if now - getattr(self, "_began_at", now) < 60:
                raise StopIteration
            from . import ideas

            extra = {"battery": b[0] if b else None, "charging": b[1] if b else None, "disk": free_disk_gb(),
                     "downloads": sl.get("downloads"), "desktop": sl.get("desktop"), "apps": sl.get("apps"),
                     "uptime": sl.get("uptime"), "volume": sl.get("volume"),
                     "newapp": bool(name) and name not in self.known_apps}
            ctx = ideas.context(name, title, dwell, now - self.active_since, now, extra)
            for idea in ideas.candidates(ctx, limit=4):
                cands.append((f"idea:{idea.id}", idea.label, idea.request, idea.say))
                self._idea_cool[f"idea:{idea.id}"] = idea.cool_h * 3600
                if idea.info:
                    self._info_kinds.add(f"idea:{idea.id}")
        except StopIteration:
            pass
        except Exception:  # noqa: BLE001
            log.debug("ideas failed", exc_info=True)
        if name:
            self.known_apps.add(name)
        return [c for c in cands if not hidden_request(self.app, c[2])]

    def _homework(self, now: float, name: str, title: str, dwell: float) -> int:
        """Homework in front: how many questions are waiting (0 = none). Each page is looked at twice at most (once more
        in case it was still loading); a worksheet in another app goes by its name."""
        seen = self.__dict__.setdefault("_hw_seen", {})
        if not title or dwell < 5:
            return 0
        if name not in BROWSERS:
            return 1 if name in ("Preview", "Pages", "TextEdit", "Notes", "Microsoft Word") and re.search(
                r"\b(?:homework|worksheet|hw\s*\d|quiz|assignment|study\s+guide)\b", title, re.I) else 0
        looks, n = seen.get(title, (0, 0))
        if n or looks >= 2 or (looks == 1 and dwell < 20):
            return n
        try:
            from . import docs, quiz

            owner = docs.front_window_owner()
            n = quiz.homework_count(owner[0]) if owner and owner[1] == name else 0
        except Exception:  # noqa: BLE001
            log.debug("homework look failed", exc_info=True)
            n = 0
        if len(seen) > 300:
            seen.clear()
        seen[title] = (looks + 1, n if n >= 2 else 0)
        return seen[title][1]

    def release_held(self) -> None:
        """After focus (or a call): the ideas it kept quiet about, together in one card."""
        held, self.held = self.held[:4], []
        if not held:
            return
        first = held[0]
        more = f" (and {len(held) - 1} more idea{'s' if len(held) > 2 else ''} for later)" if len(held) > 1 else ""
        self.app.bridge.companionOffer.emit({"kind": first[0], "label": first[1], "question": first[2],
                                             "say": "While you were focused: " + first[3] + more, "at": time.time(),
                                             "rect": None, "info": False})

    def _slow_look(self, now: float) -> dict:
        from . import tidy

        out = {}
        try:
            out["downloads"] = tidy.clutter(tidy.place("downloads"), now)
            out["desktop"] = tidy.clutter(tidy.place("desktop"), now)
        except Exception:  # noqa: BLE001
            pass
        out["free_gb"], out["apps"] = memory_pressure()
        if sys.platform == "darwin":
            try:
                boot = subprocess.run(["sysctl", "-n", "kern.boottime"], capture_output=True, text=True, timeout=5).stdout
                m = re.search(r"sec\s*=\s*(\d+)", boot)
                out["uptime"] = (now - int(m.group(1))) / 86400 if m else None
                vol = subprocess.run(["osascript", "-e", "output volume of (get volume settings)"], capture_output=True,
                                     text=True, timeout=5).stdout.strip()
                out["volume"] = int(vol) if vol.isdigit() else None
                self.app.settings.set("known_apps", sorted(self.known_apps)[-400:])
            except Exception:  # noqa: BLE001
                pass
        if sys.platform == "darwin" and now - getattr(self, "_backup_checked", 0) > 20 * 3600:  # once a day: backups OK?
            self._backup_checked = now
            try:
                from . import macdata

                out["backup"] = macdata.time_machine()
            except Exception:  # noqa: BLE001
                pass
        if free_disk_gb() < 10:
            out["trash_gb"] = trash_gb()
        return out

    def _auto(self, now: float) -> None:
        """Small, safe things Roxxe just does (it says so, and "undo that" reverses them). Only if allowed."""
        if not self.app.settings.get("auto_small", True) or sys.platform != "darwin":
            return
        lt = time.localtime(now)
        day = time.strftime("%Y-%m-%d", lt)
        # late at night: warmer screen colours (easier on the eyes and on sleep)
        if (lt.tm_hour >= 22 or lt.tm_hour < 4) and self.auto_done.get("night_shift") != day \
                and not self.muted("auto_night_shift"):
            self.auto_done["night_shift"] = day
            self.app.bridge.autoAction.emit({"kind": "auto_night_shift", "plan": [{"skill": "night_shift", "on": True}],
                                             "say": "It's late, so I turned on Night Shift (warmer colours, easier "
                                                    "on your eyes). Say \u201cundo that\u201d to turn it off."})

    @staticmethod
    def _sig(kind: str, say: str) -> str:
        """The same suggestion, even when a number in it changes ("12 files" / "14 files")."""
        import re as _re

        return kind + "|" + _re.sub(r"\d+", "#", (say or "").lower())[:80]

    def _shown_today(self, kind: str, say: str, day: str) -> bool:
        if kind in self.URGENT:  # a nearly empty battery or a meeting about to start always gets through
            return False
        seen = self.app.settings.get("suggested_today") or {}
        if seen.get("day") != day:
            return False
        sigs = set(seen.get("sigs") or [])
        # a suggestion of the same kind about the same thing, or the exact same words
        return self._sig(kind, say) in sigs or (not kind.startswith("idea:") and kind not in ("summary", "coupon", "video_do")
                                               and kind in set(seen.get("kinds") or []))

    def _mark_shown(self, kind: str, say: str, day: str) -> None:
        seen = self.app.settings.get("suggested_today") or {}
        if seen.get("day") != day:
            seen = {"day": day, "sigs": [], "kinds": []}
        seen["sigs"] = (list(seen.get("sigs") or []) + [self._sig(kind, say)])[-300:]
        seen["kinds"] = sorted(set(seen.get("kinds") or []) | {kind})
        self.app.settings.set("suggested_today", seen)

    def _cool(self, kind: str) -> float:
        if kind.startswith("idea:"):
            return self._idea_cool.get(kind, 24 * 3600)
        return {"summary": 600, "break": 3600, "battery": 1800, "focus": 3600, "briefing": 20 * 3600,
                "disk": 24 * 3600, "meeting": 900, "battery_care": 3 * 86400, "trash": 2 * 86400,
                "tidy_downloads": 7 * 86400, "tidy_desktop": 7 * 86400, "apps": 6 * 3600,
                "habit": 86400, "backup": 3 * 86400, "coupon": 4 * 3600, "homework": 120}.get(kind, 1800)

    def _meeting_soon(self) -> str | None:
        """A calendar event starting in 5-15 minutes (only if Calendar is already running)."""
        script = """
if application "Calendar" is not running then return ""
set s to (current date) + 5 * minutes
set e to (current date) + 15 * minutes
tell application "Calendar"
    repeat with c in calendars
        try
            set evs to (every event of c whose start date >= s and start date <= e)
            if evs is not {} then return summary of item 1 of evs
        end try
    end repeat
end tell
return \"\""""
        try:
            r = subprocess.run(["osascript", "-"], input=script, capture_output=True, text=True, timeout=15)
            return r.stdout.strip() or None
        except Exception:  # noqa: BLE001
            return None


def hidden_request(app, request: str) -> bool:
    """Roxxe for Business hides personal features (music, homework, fortune cookie...): don't suggest those."""
    import re as _re

    try:
        pats = app.settings.get("hidden_requests", []) or []
    except Exception:  # noqa: BLE001
        return False
    for p in pats:
        try:
            if _re.search(p, request or "", _re.I):
                return True
        except _re.error:
            continue
    return False
