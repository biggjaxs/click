"""Things Roxxe can look up on this Mac for features 22-24, 32, 36 and 40. All local, nothing sent anywhere.

- browser history (Chrome, Edge, Brave, Arc, and Safari if Roxxe has Full Disk Access): "that website I visited"
- Spotlight search (mdfind) with several wordings of what you mean: "the document about the project budget"
- the Trash and Time Machine: "I lost / deleted my resume"
- backup status: when Time Machine last backed up
- duplicate files (same size and same content)
"""
from __future__ import annotations

import hashlib
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HOME = Path.home()
_CHROMIUM = {
    "Chrome": HOME / "Library/Application Support/Google/Chrome",
    "Edge": HOME / "Library/Application Support/Microsoft Edge",
    "Brave": HOME / "Library/Application Support/BraveSoftware/Brave-Browser",
    "Arc": HOME / "Library/Application Support/Arc/User Data",
}
_SAFARI = HOME / "Library/Safari/History.db"
_CHROME_EPOCH = 11644473600  # seconds between 1601 and 1970
_MAC_EPOCH = 978307200       # seconds between 1970 and 2001


def _copy_db(path: Path) -> Path | None:
    """Browsers keep their history file locked: read a private copy (deleted right after)."""
    try:
        tmp = Path(tempfile.mkdtemp(prefix="roxxe-h-")) / "h.db"
        shutil.copy2(path, tmp)
        return tmp
    except OSError:
        return None


def _words(q: str) -> list[str]:
    stop = {"the", "a", "an", "that", "this", "with", "about", "for", "from", "was", "were", "website", "site", "page",
            "tab", "i", "my", "me", "on", "of", "to", "in", "and", "looked", "visited", "saw", "at", "it", "where",
            "what", "which", "last", "week", "yesterday", "today", "one", "had", "open", "opened",
            # "what tabs did I forget?" has no topic: it means "my recent pages", not pages with "forget" in them
            "tabs", "websites", "sites", "pages", "did", "do", "forget", "forgot", "forgotten", "close", "closed", "lose",
            "lost", "visit", "see", "seen", "look", "looking", "go", "went", "show", "list", "find", "my", "browser",
            "browsing", "history", "recent", "recently", "earlier", "ago", "morning", "afternoon", "night", "tonight",
            "can", "you", "please", "again", "reopen", "back", "get", "be", "been", "have", "i've", "ive"}
    return [w for w in re.findall(r"[a-z0-9]{2,}", (q or "").lower()) if w not in stop]


def browser_history(query: str, days: int = 60, limit: int = 8) -> list[dict]:
    """Pages from browser history matching the words (title or address), newest best first."""
    words = _words(query)
    since = time.time() - days * 86400
    rows: list[dict] = []
    for browser, base in _CHROMIUM.items():
        for hist in list(base.glob("*/History"))[:6] if base.exists() else []:
            tmp = _copy_db(hist)
            if not tmp:
                continue
            try:
                con = sqlite3.connect(str(tmp))
                for url, title, vt, n in con.execute(
                        "SELECT url, title, last_visit_time, visit_count FROM urls WHERE last_visit_time > ? "
                        "ORDER BY last_visit_time DESC LIMIT 5000", (int((since + _CHROME_EPOCH) * 1e6),)):
                    rows.append({"url": url, "title": title or "", "at": vt / 1e6 - _CHROME_EPOCH, "visits": n,
                                 "browser": browser})
                con.close()
            except sqlite3.Error:
                pass
            finally:
                shutil.rmtree(tmp.parent, ignore_errors=True)
    if _SAFARI.exists():
        tmp = _copy_db(_SAFARI)  # only works if Roxxe has Full Disk Access (System Settings > Privacy & Security)
        if tmp:
            try:
                con = sqlite3.connect(str(tmp))
                for url, title, vt in con.execute(
                        "SELECT i.url, v.title, v.visit_time FROM history_visits v JOIN history_items i "
                        "ON i.id = v.history_item WHERE v.visit_time > ? ORDER BY v.visit_time DESC LIMIT 5000",
                        (since - _MAC_EPOCH,)):
                    rows.append({"url": url, "title": title or "", "at": vt + _MAC_EPOCH, "visits": 1, "browser": "Safari"})
                con.close()
            except sqlite3.Error:
                pass
            finally:
                shutil.rmtree(tmp.parent, ignore_errors=True)
    scored = {}
    for r in rows:
        hay = (r["title"] + " " + r["url"]).lower()
        hits = sum(1 for w in words if w in hay)
        if words and not hits:
            continue
        key = r["url"].split("#")[0]
        best = scored.get(key)
        if best is None or r["at"] > best["at"]:
            scored[key] = {**r, "score": hits}
    out = sorted(scored.values(), key=lambda r: (-r["score"], -r["at"]))[:limit]
    return [{k: v for k, v in r.items() if k != "score"} for r in out]


def spotlight(queries: list[str], limit: int = 12, kinds: str = "") -> list[dict]:
    """Files matching any of the wordings (names AND contents, through Spotlight). A match in the file's NAME counts
    much more than a word somewhere inside it. All the searches run at the same time (fast)."""
    if sys.platform != "darwin":
        return []
    from concurrent.futures import ThreadPoolExecutor

    qs = [q.strip() for q in queries if q and q.strip()][:6]
    jobs = [(q, True) for q in qs] + [(q, False) for q in qs]

    def run(job):
        q, by_name = job
        cmd = ["mdfind", "-onlyin", str(HOME)] + (["-name", q] if by_name else [q])
        try:
            return job, subprocess.run(cmd, capture_output=True, text=True, timeout=12).stdout.splitlines()[:200]
        except Exception:  # noqa: BLE001
            return job, []

    found: dict[str, int] = {}
    named: set[str] = set()
    with ThreadPoolExecutor(max_workers=6) as pool:
        for (q, by_name), lines in pool.map(run, jobs):
            for line in lines:
                if "/Library/" in line or "/." in line or re.search(r"/(?:Caches?|Cache Data|User Data|node_modules|"
                                                                     r"\.venv|site-packages)/", line):
                    continue  # apps' own cache and program files, never what someone means
                if kinds and not re.search(kinds, line, re.I):
                    continue
                found[line] = found.get(line, 0) + (3 if by_name else 1)
                if by_name:
                    named.add(line)
    out = []
    for p, n in sorted(found.items(), key=lambda kv: (kv[0] not in named, -kv[1]))[: limit * 3]:
        try:
            st = os.stat(p)
        except OSError:
            continue
        out.append({"path": p, "name": os.path.basename(p), "modified": st.st_mtime, "matches": n,
                    "folder": os.path.dirname(p).replace(str(HOME), "~"), "by_name": p in named})
    out.sort(key=lambda r: (not r["by_name"], -r["matches"], -r["modified"]))  # name matches always first
    return out[:limit]


def in_trash(query: str, limit: int = 10) -> list[dict]:
    words = _words(query) or [query.lower()]
    out = []
    for p in (HOME / ".Trash").glob("*"):
        if any(w in p.name.lower() for w in words):
            try:
                out.append({"path": str(p), "name": p.name, "deleted": p.stat().st_mtime})
            except OSError:
                continue
    return sorted(out, key=lambda r: -r["deleted"])[:limit]


def restore_from_trash(path: str) -> str:
    """Put a file back out of the Trash (onto the Desktop: macOS doesn't tell apps where it came from)."""
    src = Path(path)
    if not str(src).startswith(str(HOME / ".Trash")) or not src.exists():
        raise FileNotFoundError("That isn't in the Trash any more.")
    dst = HOME / "Desktop" / src.name
    n = 2
    while dst.exists():
        dst = dst.with_name(f"{src.stem} ({n}){src.suffix}")
        n += 1
    shutil.move(str(src), str(dst))
    return str(dst)


def time_machine() -> dict:
    """{'configured', 'latest' (time), 'destination', 'snapshots'} - what Time Machine says (no changes made)."""
    out = {"configured": False, "latest": None, "destination": "", "snapshots": 0}
    if sys.platform != "darwin":
        return out
    try:
        d = subprocess.run(["tmutil", "destinationinfo"], capture_output=True, text=True, timeout=15).stdout
        out["configured"] = "Name" in d
        m = re.search(r"Name\s*:\s*(.+)", d)
        out["destination"] = m.group(1).strip() if m else ""
        latest = subprocess.run(["tmutil", "latestbackup"], capture_output=True, text=True, timeout=15).stdout.strip()
        m = re.search(r"(\d{4}-\d{2}-\d{2})-(\d{6})", latest)
        if m:
            out["latest"] = time.mktime(time.strptime(m.group(1) + m.group(2), "%Y-%m-%d%H%M%S"))
        snaps = subprocess.run(["tmutil", "listlocalsnapshots", "/"], capture_output=True, text=True, timeout=15).stdout
        out["snapshots"] = len(re.findall(r"com\.apple\.TimeMachine", snaps))
    except Exception:  # noqa: BLE001
        pass
    return out


def duplicates(folder: Path, limit: int = 200) -> list[list[str]]:
    """Groups of identical files (same size, then same content) in a folder, oldest copy first."""
    by_size: dict[int, list[Path]] = {}
    for p in folder.iterdir() if folder.is_dir() else []:
        if p.is_file() and not p.name.startswith("."):
            try:
                by_size.setdefault(p.stat().st_size, []).append(p)
            except OSError:
                continue
    groups = []
    for size, files in by_size.items():
        if len(files) < 2 or size == 0:
            continue
        by_hash: dict[str, list[Path]] = {}
        for f in files[:50]:
            try:
                h = hashlib.sha256(f.read_bytes()).hexdigest() if size < 200_000_000 else str(size)
            except OSError:
                continue
            by_hash.setdefault(h, []).append(f)
        for same in by_hash.values():
            if len(same) > 1:
                groups.append([str(p) for p in sorted(same, key=lambda p: p.stat().st_mtime)])
    return groups[:limit]


# ---- the data inside an app, for "take the emails from Mail and put them in a spreadsheet" ---------------------
_APP_SCRIPTS = {
    "mail": ("From\tSubject\tDate", """
set out to ""
tell application "Mail"
    set msgs to messages of inbox
    set n to count of msgs
    if n > {N} then set n to {N}
    repeat with i from 1 to n
        set m to item i of msgs
        set out to out & (sender of m) & tab & (subject of m) & tab & ((date received of m) as string) & linefeed
    end repeat
end tell
return out"""),
    "contacts": ("Name\tEmail\tPhone", """
set out to ""
tell application "Contacts"
    set ps to people
    set n to count of ps
    if n > {N} then set n to {N}
    repeat with i from 1 to n
        set p to item i of ps
        set e to ""
        set ph to ""
        try
            set e to value of first email of p
        end try
        try
            set ph to value of first phone of p
        end try
        set out to out & (name of p) & tab & e & tab & ph & linefeed
    end repeat
end tell
return out"""),
    "calendar": ("Event\tStarts\tCalendar", """
set out to ""
set t0 to current date
set t1 to t0 + 30 * days
tell application "Calendar"
    repeat with c in calendars
        repeat with ev in (every event of c whose start date >= t0 and start date <= t1)
            set out to out & (summary of ev) & tab & ((start date of ev) as string) & tab & (name of c) & linefeed
        end repeat
    end repeat
end tell
return out"""),
    "reminders": ("Reminder\tDue", """
set out to ""
tell application "Reminders"
    set nm to name of (every reminder whose completed is false)
    set dd to due date of (every reminder whose completed is false)
end tell
repeat with i from 1 to count of nm
    set d to item i of dd
    if d is missing value then
        set d to ""
    else
        set d to d as string
    end if
    set out to out & (item i of nm) & tab & d & linefeed
end repeat
return out"""),
    "notes": ("Note\tChanged", """
set out to ""
tell application "Notes"
    set ns to notes
    set n to count of ns
    if n > {N} then set n to {N}
    repeat with i from 1 to n
        set x to item i of ns
        set out to out & (name of x) & tab & ((modification date of x) as string) & linefeed
    end repeat
end tell
return out"""),
}


def app_data(app: str, limit: int = 40) -> dict:
    """Rows from an app's own data (no screen reading): Mail inbox, Contacts, Calendar (next 30 days), Reminders,
    Notes titles. {"columns": [...], "rows": [[...]]} or {"error": ...}."""
    import subprocess

    key = app.lower().strip()
    key = {"apple mail": "mail", "email": "mail", "inbox": "mail", "address book": "contacts", "ical": "calendar",
           "apple notes": "notes"}.get(key, key)
    if key not in _APP_SCRIPTS:
        return {"error": "not a data app"}
    head, script = _APP_SCRIPTS[key]
    try:
        r = subprocess.run(["osascript", "-e", script.replace("{N}", str(max(1, min(200, limit))))],
                           capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired:
        return {"error": f"{app} took too long to answer"}
    if r.returncode != 0:
        return {"error": (r.stderr or "").strip()[:200] or f"{app} didn't answer"}
    rows = [ln.split("\t") for ln in r.stdout.splitlines() if ln.strip()][: max(1, min(200, limit))]
    return {"columns": head.split("\t"), "rows": rows}
