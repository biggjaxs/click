"""Roxxe learns your habits from which app is in front (never what you type) and offers to automate them:

- the same apps opened when you sit down, day after day ("Mail, Slack, Calendar") -> a shortcut ("start my day")
- flipping back and forth between two apps again and again (copying things across) -> "want me to move that for you?"

Only app names and times are kept (the last 3000 switches), on this Mac.
"""
from __future__ import annotations

import time
from collections import Counter

SESSION_GAP = 90 * 60   # this long without switching apps = a new sitting
FIRST_MIN = 30 * 60     # the apps opened in the first half hour of a sitting
SKIP = {"Finder", "Roxxe", "Click", "System Settings", "loginwindow", "Python", "ScreenSaverEngine"}


class Habits:
    def __init__(self, settings):
        self.settings = settings
        self.log: list[list] = list(settings.get("habit_log") or [])  # [[time, app], ...]
        self._dirty = 0
        self.offered: set[str] = set(settings.get("habit_offered") or [])

    def saw(self, app_name: str, now: float | None = None) -> None:
        """An app came to the front."""
        if not app_name or app_name in SKIP:
            return
        now = now or time.time()
        if self.log and self.log[-1][1] == app_name:
            return
        self.log.append([now, app_name])
        del self.log[:-3000]
        self._dirty += 1
        if self._dirty >= 20:
            self.save()

    def save(self) -> None:
        self._dirty = 0
        self.settings.set("habit_log", self.log)

    # ---- what it learns ----------------------------------------------------------------------------------------
    def sittings(self) -> list[list[str]]:
        """For each day: the apps opened in the first half hour of its first sitting, in order."""
        out, cur, start, last, day = [], [], None, None, None
        for t, a in self.log:
            d = time.strftime("%Y-%m-%d", time.localtime(t))
            if last is None or (t - last > SESSION_GAP and d != day):
                if cur:
                    out.append(cur)
                cur, start, day = [], t, d
            if t - start <= FIRST_MIN and a not in cur:
                cur.append(a)
            last = t
        if cur:
            out.append(cur)
        return out

    def start_routine(self) -> list[str] | None:
        """Apps you open together when you sit down, on most of the last 10 sittings (at least 3)."""
        recent = self.sittings()[-10:]
        if len(recent) < 3:
            return None
        counts = Counter(a for s in recent for a in s[:5])
        common = [a for a, n in counts.most_common() if n >= max(3, int(len(recent) * 0.6))]
        if len(common) < 2:
            return None
        first = {a: min(s.index(a) for s in recent if a in s[:5]) for a in common}
        return sorted(common[:4], key=lambda a: first[a])

    def flipping(self, now: float | None = None, window: float = 600) -> tuple[str, str] | None:
        """Two apps you've been flipping between a lot in the last 10 minutes (copying things across?)."""
        now = now or time.time()
        recent = [a for t, a in self.log if now - t <= window]
        if len(recent) < 10:
            return None
        pairs = Counter(tuple(sorted((x, y))) for x, y in zip(recent, recent[1:]) if x != y)
        if not pairs:
            return None
        (a, b), n = pairs.most_common(1)[0]
        return (a, b) if n >= 8 else None

    def idea(self, now: float | None = None) -> dict | None:
        """One offer worth making now (or None)."""
        now = now or time.time()
        flip = self.flipping(now)
        if flip:
            key = "flip:" + "|".join(flip)
            if key not in self.offered:
                self._mark(key)
                a, b = flip
                return {"say": f"You've been going back and forth between {a} and {b}. Copying things across? Tell "
                               f"me what to move and I'll do it, like “take the email addresses from {a} and "
                               f"put them in {b}”.",
                        "question": f"help me move information from {a} to {b}"}
        apps = self.start_routine()
        if apps:
            key = "start:" + "|".join(apps)
            if key not in self.offered:
                self._mark(key)
                names = ", ".join(apps[:-1]) + " and " + apps[-1]
                return {"say": f"When you sit down you usually open {names}. Want a shortcut, so “start my day” "
                               "opens them all at once?",
                        "question": f"when i say start my day, open {names.lower()}"}
        return None

    def _mark(self, key: str) -> None:
        self.offered.add(key)
        self.settings.set("habit_offered", sorted(self.offered)[-200:])
