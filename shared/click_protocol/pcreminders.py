"""Reminders, alarms and timers on Windows and Linux (a Mac uses Apple's Reminders app). They live in one small file on this
computer, so they survive a restart; the app looks every second for one that's due, and one missed while Roxxe was closed
shows when it opens."""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import sys
import threading
import uuid
from pathlib import Path

_lock = threading.RLock()
_KINDS = {"alarm": r"get up|wake up|alarm", "timer": r"timer done"}


def folder() -> Path:
    if sys.platform == "win32":
        return Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming")) / "Roxxe"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "Roxxe"
    return Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "Roxxe"


def _file() -> Path:
    return folder() / "reminders.json"


def _load() -> list[dict]:
    try:
        return [r for r in json.loads(_file().read_text(encoding="utf-8")) if isinstance(r, dict) and r.get("text")]
    except (OSError, ValueError):
        return []


def _save(rows: list[dict]) -> None:
    f = _file()
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(rows[-500:], ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, f)


def add(text: str, when: str | None = None) -> dict:
    row = {"id": uuid.uuid4().hex[:12], "text": text.strip()[:300] or "Reminder", "when": None, "done": False,
           "made": dt.datetime.now().isoformat(timespec="seconds")}
    if when:
        row["when"] = dt.datetime.fromisoformat(when).replace(tzinfo=None).isoformat(timespec="seconds")
    with _lock:
        _save([*[r for r in _load() if not (r["done"] and r["made"] < (dt.datetime.now() - dt.timedelta(days=30)).isoformat())], row])
    return row


def open_ones() -> list[dict]:
    """Not done yet: the ones with a time first, soonest first."""
    return sorted((r for r in _load() if not r["done"]), key=lambda r: (r.get("when") is None, r.get("when") or r["made"]))


def label(r: dict) -> str:
    """'call Sam (tomorrow at 9:00 AM)'"""
    if not r.get("when"):
        return r["text"]
    d = dt.datetime.fromisoformat(r["when"])
    days = (d.date() - dt.date.today()).days
    day = {0: "today", 1: "tomorrow", -1: "yesterday"}.get(days, f"{d:%A}, {d:%B} {d.day}")
    return f"{r['text']} ({day} at {d.hour % 12 or 12}:{d:%M %p})"


def due(now: dt.datetime | None = None) -> list[dict]:
    """The ones whose time has come, each given out once: then it's done."""
    t = (now or dt.datetime.now()).isoformat(timespec="seconds")
    with _lock:
        rows = _load()
        out = [r for r in rows if not r["done"] and r.get("when") and r["when"] <= t]
        for r in out:
            r["done"] = True
        if out:
            _save(rows)
    return out


def finish(ids: list[str]) -> None:
    with _lock:
        rows = _load()
        for r in rows:
            r["done"] = r["done"] or r["id"] in ids
        _save(rows)


def cancel(kind: str = "reminder", match: str = "", everything: bool = False) -> list[dict]:
    """The same choices as on a Mac: words or a time to match, or the newest of that kind."""
    match = match.strip().lower()
    t = re.fullmatch(r"(\d{1,2})(?::(\d\d))?\s*(a|p)?\.?(?:m\.?)?", match)
    if match in ("morning", "wake up", "wake-up", "last", "new"):
        match = ""

    def fits(r: dict) -> bool:
        if kind in _KINDS and not re.match(_KINDS[kind], r["text"], re.I):
            return False
        if t:
            if not r.get("when"):
                return False
            d = dt.datetime.fromisoformat(r["when"])
            return (d.hour % 12, d.minute) == (int(t[1]) % 12, int(t[2] or 0)) and (not t[3] or (d.hour >= 12) == (t[3] == "p"))
        return match in r["text"].lower()

    with _lock:
        hits = [r for r in _load() if not r["done"] and fits(r)]
        if hits and not everything:
            hits = [max(enumerate(hits), key=lambda x: (x[1]["made"], x[0]))[1]]
        finish([r["id"] for r in hits])
    return hits
