"""Playing exactly what was asked for, from the Music library on this Mac.

The chat part sends what the person meant ("song Blinding Lights by The Weeknd", "artist Drake", "album 1989",
"playlist workout", or just "drake"). Here it's matched against the real library, forgiving spelling and
"the"/"&"/featuring differences, and then:
  - a song plays that exact song,
  - an artist plays ONLY that artist's songs (shuffled), as a queue called "Roxxe Mix",
  - an album plays that album in order, a playlist plays that playlist, a genre plays that genre,
  - not in the library: Apple's public music search finds it and it's opened in Apple Music.
"""
from __future__ import annotations

import difflib
import logging
import re
import time

log = logging.getLogger("click.music")

GENRES = {"jazz", "rock", "pop", "hip hop", "hip-hop", "rap", "r&b", "country", "classical", "lofi", "lo-fi", "chill",
          "electronic", "edm", "house", "techno", "indie", "metal", "punk", "blues", "soul", "reggae", "latin",
          "k-pop", "kpop", "alternative", "folk", "gospel", "christian", "dance", "soundtrack", "ambient"}

_index: dict = {"at": 0.0}

INDEX_SCRIPT = r'''
tell application "Music"
    set L to library playlist 1
    set ns to name of every track of L
    set ars to artist of every track of L
    set als to album of every track of L
    set gs to genre of every track of L
    set ps to name of every user playlist
end tell
set AppleScript's text item delimiters to (ASCII character 31)
set out to (ns as text) & (ASCII character 30) & (ars as text) & (ASCII character 30) & (als as text) & ¬
    (ASCII character 30) & (gs as text) & (ASCII character 30) & (ps as text)
set AppleScript's text item delimiters to ""
return out
'''

PLAY_SCRIPT = r'''
on run argv
    set how to item 1 of argv
    set v to item 2 of argv
    set ar to item 3 of argv
    set shuf to (item 4 of argv is "1")
    tell application "Music"
        if how is "song" then
            if ar is "" then
                set t to first track of library playlist 1 whose name is v
            else
                set t to first track of library playlist 1 whose name is v and artist is ar
            end if
            play t
            return (name of t) & " by " & (artist of t)
        end if
        if how is "playlist" then
            set shuffle enabled to shuf
            play user playlist v
            return v
        end if
        if how is "library" then
            set shuffle enabled to true
            play library playlist 1
            return "your library"
        end if
        if not (exists user playlist "Roxxe Mix") then make new user playlist with properties {name:"Roxxe Mix"}
        set p to user playlist "Roxxe Mix"
        delete every track of p
        if how is "artist" then
            set ts to (every track of library playlist 1 whose artist contains v)
        else if how is "album" then
            if ar is "" then
                set ts to (every track of library playlist 1 whose album is v)
            else
                set ts to (every track of library playlist 1 whose album is v and artist contains ar)
            end if
        else if how is "genre" then
            set ts to (every track of library playlist 1 whose genre contains v)
        else if how is "favorites" then
            try
                set ts to (every track of library playlist 1 whose favorited is true)
            on error
                set ts to (every track of library playlist 1 whose loved is true)
            end try
        else
            return "NOTFOUND"
        end if
        if (count of ts) is 0 then return "NOTFOUND"
        -- one at a time: copying the whole list at once fails on Apple Music (subscription) songs
        set n to 0
        repeat with t in ts
            try
                duplicate t to p
                set n to n + 1
            end try
            if n is 150 then exit repeat
        end repeat
        if n is 0 then return "NOTFOUND"
        set shuffle enabled to shuf
        play p
        return (count of ts) as text
    end tell
end run
'''


def norm(t: str) -> str:
    t = (t or "").lower().replace("&", " and ").replace("’", "'")
    t = re.sub(r"\((?:feat|ft|with)[^)]*\)|\[[^\]]*\]", " ", t)  # (feat. X), [Remastered]
    t = re.sub(r"\s+-\s+(?:remaster(?:ed)?|live|single version|radio edit).*$", " ", t)
    t = re.sub(r"'", "", t)  # gods plan == God's Plan
    t = re.sub(r"[^a-z0-9 ]", " ", t)
    t = re.sub(r"^the\s+", "", t.strip())
    return re.sub(r"\s+", " ", t).strip()


def score(q: str, name: str) -> float:
    a, b = norm(q), norm(name)
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    if b.startswith(a + " ") or a.startswith(b + " "):
        return 0.9 if min(len(a), len(b)) >= 4 else 0.7
    toks = b.split(" and ") + re.split(r",\s*|\s+x\s+|\s+feat\s+|\s+ft\s+", b)  # "drake and future", "a, b"
    if any(norm(t) == a for t in toks if t):
        return 0.93
    return difflib.SequenceMatcher(None, a, b).ratio()


def _best(q: str, names, cutoff: float):
    best, s_best = None, 0.0
    for n in names:
        s = score(q, n)
        if s > s_best:
            best, s_best = n, s
    return (best, s_best) if s_best >= cutoff else (None, s_best)


def choose(req: dict, idx: dict) -> dict:
    """What to play from the library: {"how": song|artist|album|playlist|genre|favorites|library|catalog, ...}."""
    kind = req.get("kind") or "any"
    tracks = idx.get("tracks") or []
    artists = sorted({t[1] for t in tracks if t[1]})
    if kind in ("favorites", "library"):
        return {"how": kind}
    if kind == "playlist":
        p, _ = _best(req.get("playlist", ""), idx.get("playlists") or [], 0.7)
        return {"how": "playlist", "value": p} if p else {"how": "catalog", "term": req.get("playlist", "")}
    if kind == "album":
        pool = [t for t in tracks if not req.get("artist") or score(req["artist"], t[1]) >= 0.75]
        a, _ = _best(req.get("album", ""), {t[2] for t in pool}, 0.8)
        if a:
            return {"how": "album", "value": a, "artist": next((t[1] for t in pool if t[2] == a), "") if
                    req.get("artist") else ""}
        return {"how": "catalog", "term": f"{req.get('album', '')} {req.get('artist', '')}".strip(), "entity": "album"}
    if kind == "artist":
        a, _ = _best(req.get("artist", ""), artists, 0.78)
        return {"how": "artist", "value": a} if a else {"how": "catalog", "term": req.get("artist", ""),
                                                         "entity": "musicArtist", "want": req.get("artist", "")}
    if kind == "song":
        best, s_best = None, 0.0
        for t in tracks:
            s = score(req.get("song", ""), t[0])
            if s < 0.8:
                continue
            if req.get("artist"):
                sa = score(req["artist"], t[1])
                if sa < 0.7:
                    continue  # same name, different artist: not the one they asked for
                s = s * 0.6 + sa * 0.4
            if s > s_best:
                best, s_best = t, s
        if best:
            return {"how": "song", "value": best[0], "artist": best[1]}
        return {"how": "catalog", "term": f"{req.get('song', '')} {req.get('artist', '')}".strip(), "entity": "song",
                "want": req.get("song", ""), "by": req.get("artist", "")}
    # just a name: is it an artist, a song, an album, a playlist or a genre?
    q = req.get("name") or req.get("query") or ""
    cands = []
    a, sa = _best(q, artists, 0.82)
    if a:
        cands.append((sa + (0.06 if req.get("hint") == "artist" else 0.02), {"how": "artist", "value": a}))
    s, ss = _best(q, {t[0] for t in tracks}, 0.85)
    if s:
        art = next(t[1] for t in tracks if t[0] == s)
        cands.append((ss, {"how": "song", "value": s, "artist": art}))
    al, sal = _best(q, {t[2] for t in tracks if t[2]}, 0.88)
    if al:
        cands.append((sal - 0.01, {"how": "album", "value": al, "artist": ""}))
    p, sp = _best(q, idx.get("playlists") or [], 0.85)
    if p:
        cands.append((sp + 0.01, {"how": "playlist", "value": p}))
    if norm(q) in GENRES:
        g, sg = _best(q, {t[3] for t in tracks if len(t) > 3 and t[3]}, 0.7)
        cands.append((0.99, {"how": "genre", "value": g or q}))
    if cands:
        return max(cands, key=lambda c: c[0])[1]
    return {"how": "catalog", "term": q, "entity": "musicArtist" if req.get("hint") == "artist" else "song", "want": q}


SYSTEM_PLAYLISTS = {"Music", "Library", "Music Videos", "Recently Added", "Recently Played", "Top 25 Most Played",
                    "My Top Rated", "90’s Music", "90's Music", "Classical Music", "Favorite Songs", "Roxxe Mix",
                    "Clicky Mix"}


def closest(q: str, names, n: int = 2, cutoff: float = 0.55) -> list[str]:
    """Up to n names that are close to q ("workout" -> "Workout Mix"), best first."""
    scored = sorted(((score(q, x), x) for x in names), reverse=True)
    return [x for s, x in scored[:n] if s >= cutoff]


def parse_index(raw: str) -> dict:
    parts = raw.split("\x1e")
    while len(parts) < 5:
        parts.append("")
    cols = [p.split("\x1f") if p else [] for p in parts]
    n = len(cols[0])
    tracks = [(cols[0][i], cols[1][i] if i < len(cols[1]) else "", cols[2][i] if i < len(cols[2]) else "",
               cols[3][i] if i < len(cols[3]) else "") for i in range(n)]
    return {"tracks": tracks, "playlists": [p for p in cols[4] if p and p != "Roxxe Mix"], "at": time.time()}


def now_playing() -> tuple[str, str, str]:
    """(state, song, artist) from Music, e.g. ("playing", "God's Plan", "Drake")."""
    import subprocess

    r = subprocess.run(["osascript", "-e", 'tell application "Music" to get {player state as text, name of current '
                        'track, artist of current track}'], capture_output=True, text=True, timeout=10)
    parts = [p.strip() for p in r.stdout.strip().split(", ")]
    return (parts + ["", "", ""])[0], (parts + ["", "", ""])[1], (parts + ["", "", ""])[2]


def play_opened_page(want: str, is_song: bool, wait: float = 15.0, url: str = "") -> bool:
    """After a song/album/artist page was opened in Music (music:// link): start it, and check it really plays.
    An album or artist: the page's Play button (only once that page has loaded). A song (the page's big Play button
    would start the whole album from track 1), tried in order until Music really plays THAT song:
      1. it's already the current (paused) song: play;
      2. select its row and press Return (twice, letting the page settle; the link is opened again if needed);
      3. its row's More menu > Play Next, then skip to it.
    Uses the Accessibility interface directly (fast). Found by testing on a real Mac with Apple Music."""
    import subprocess

    from AppKit import NSWorkspace
    from ApplicationServices import (AXUIElementCopyAttributeValue, AXUIElementCreateApplication,
                                     AXUIElementPerformAction, AXUIElementSetAttributeValue, kAXChildrenAttribute,
                                     kAXDescriptionAttribute, kAXRoleAttribute, kAXTitleAttribute)

    def attr(e, a):
        err, v = AXUIElementCopyAttributeValue(e, a, None)
        return v if err == 0 else None

    def find(e, test, depth=0):
        if depth > 30:
            return None
        if test(attr(e, kAXRoleAttribute), attr(e, kAXDescriptionAttribute) or attr(e, kAXTitleAttribute) or ""):
            return e
        for c in attr(e, kAXChildrenAttribute) or []:
            hit = find(c, test, depth + 1)
            if hit is not None:
                return hit
        return None

    def root():
        apps = [a for a in NSWorkspace.sharedWorkspace().runningApplications()
                if a.bundleIdentifier() == "com.apple.Music"]
        return AXUIElementCreateApplication(apps[0].processIdentifier()) if apps else None

    def is_row(r, d):
        return r == "AXGroup" and bool(d) and score(want, d) >= 0.85

    def wait_for(test, seconds):
        end = time.time() + seconds
        while time.time() < end:
            r = root()
            hit = find(r, test) if r is not None else None
            if hit is not None:
                return hit
            time.sleep(0.3)
        return None

    def playing_it() -> bool:
        for _ in range(10):
            time.sleep(0.25)
            state, song, _ = now_playing()
            if state == "playing" and (not is_song or score(want, song) >= 0.8):
                return True
        return False

    def resume_if_current() -> bool:
        state, song, _ = now_playing()
        if is_song and song and score(want, song) >= 0.8:
            if state != "playing":
                subprocess.run(["osascript", "-e", 'tell application "Music" to play'], capture_output=True, timeout=10)
            time.sleep(0.5)
            return now_playing()[0] == "playing"
        return False

    if not is_song:
        # never press Play on the page that was open before: wait until the asked-for page is showing
        if wait_for(lambda r, d: r != "AXGroup" and bool(d) and score(want, d) >= 0.85, wait) is None:
            return False
        button = wait_for(lambda r, d: r == "AXButton" and d == "Play", 3)
        if button is None:
            return False
        AXUIElementPerformAction(button, "AXPress")
        return playing_it()

    if resume_if_current():
        return True
    row = wait_for(is_row, wait)
    if row is None and url:
        subprocess.run(["open", url], capture_output=True)  # Music sometimes ignores a link: open it again
        row = wait_for(is_row, 8)
    if row is None:
        return False
    # first way: the row's More menu > Play Next, then skip to it (the most reliable in testing)
    time.sleep(0.8)  # let the page finish scrolling to the song
    row = wait_for(is_row, 3) or row
    more = next((c for c in attr(row, kAXChildrenAttribute) or []
                 if attr(c, kAXRoleAttribute) == "AXButton" and attr(c, kAXDescriptionAttribute) == "More"), None)
    if more is not None:
        AXUIElementPerformAction(more, "AXPress")
        item = wait_for(lambda r, d: r == "AXMenuItem" and d == "Play Next", 2)
        if item is not None:
            AXUIElementPerformAction(item, "AXPress")
            time.sleep(0.4)
            subprocess.run(["osascript", "-e", 'tell application "Music"', "-e", "next track", "-e", "play", "-e",
                            "end tell"], capture_output=True, timeout=10)
            if playing_it():
                return True
        else:  # close the menu directly (an Escape key press would go to whatever app is in front)
            menu = wait_for(lambda r, d: r == "AXMenu", 1)
            if menu is not None:
                AXUIElementPerformAction(menu, "AXCancel")
    # then: select its row and press Return
    time.sleep(0.5)
    row = wait_for(is_row, 3) or row
    AXUIElementSetAttributeValue(row, "AXFocused", True)
    AXUIElementPerformAction(row, "AXPress")
    time.sleep(0.2)
    subprocess.run(["osascript", "-e", 'tell application "Music" to activate'], capture_output=True, timeout=10)
    time.sleep(0.4)
    from . import macinput  # Roxxe presses Return itself (a helper script isn't allowed to send keys)

    macinput.press("return")
    if playing_it() or resume_if_current():
        return True
    log.info("Music didn't start %r", want)
    return False


_CAT: dict[tuple, tuple[float, dict | None]] = {}


def catalog_search(term: str, entity: str = "song", want: str = "", by: str = "") -> dict | None:
    """Cached for 30 minutes: what was looked up while you typed "play ..." is ready when you press Enter."""
    key = (term.lower().strip(), entity, want.lower(), by.lower())
    hit = _CAT.get(key)
    if hit and time.time() - hit[0] < 1800 and hit[1]:
        return hit[1]
    out = _catalog_search(term, entity, want, by)
    if out:
        _CAT[key] = (time.time(), out)
    return out


def _catalog_search(term: str, entity: str = "song", want: str = "", by: str = "") -> dict | None:
    """Apple's public music search (only the words asked for are sent; no account needed). Picks the result
    that best matches the song (or album/artist) name AND the artist, not just the first one."""
    import httpx

    ent = {"song": "musicTrack"}.get(entity, entity)
    try:
        r = httpx.get("https://itunes.apple.com/search", params={"term": term, "media": "music", "entity": ent,
                                                                 "limit": 10}, timeout=8)
        results = r.json().get("results") or []
    except Exception:  # noqa: BLE001
        return None
    if not results:
        return None

    alt = (r"remix|karaoke|instrumental|cover|tribute|bossa nova|lullaby|piano|acoustic|8-bit|made famous|"
           r"in the style|originally performed|workout|cover version|for babies|for kids|baby|babies|kids|children|lullab|"
           r"sleep|study music|8 bit")

    def fit(i_res):
        i, res = i_res
        name = res.get("trackName") or res.get("collectionName") or res.get("artistName") or ""
        s = score(want, name) if want else 0.5
        if by:
            s += score(by, res.get("artistName", "")) * 0.8
        if re.search(alt, f"{name} {res.get('collectionName', '')} {res.get('artistName', '')}", re.I) \
                and not re.search(alt, f"{want} {term}", re.I):
            s -= 0.35  # the original, unless they asked for a remix or a cover
        return s - 0.015 * i  # Apple's own ranking breaks ties (the famous one is usually first)

    res = max(enumerate(results), key=fit)[1]
    url = res.get("trackViewUrl") or res.get("collectionViewUrl") or res.get("artistLinkUrl") or ""
    name = res.get("trackName") or res.get("collectionName") or res.get("artistName") or term
    artist = res.get("artistName") if (res.get("trackName") or res.get("collectionName")) else ""
    kind = "song" if res.get("trackName") else "album" if res.get("collectionName") else "artist"
    return {"url": re.sub(r"[?&]uo=\d+", "", url).replace("https://", "music://", 1) if url else "", "name": name,
            "by": artist, "kind": kind}


def play_artist_shuffled(want: str, url: str, wait: float = 15.0) -> bool:
    """An artist from Apple Music: their whole Top Songs list, shuffled (the artist page's own Play button only plays
    a few). Opens the artist page, then Top Songs, turns shuffle on and starts the list."""
    import subprocess

    from AppKit import NSWorkspace
    from ApplicationServices import (AXUIElementCopyAttributeValue, AXUIElementCreateApplication,
                                     AXUIElementPerformAction, AXUIElementSetAttributeValue)

    def attr(e, a):
        err, v = AXUIElementCopyAttributeValue(e, a, None)
        return v if err == 0 else None

    def root():
        apps = [a for a in NSWorkspace.sharedWorkspace().runningApplications()
                if a.bundleIdentifier() == "com.apple.Music"]
        return AXUIElementCreateApplication(apps[0].processIdentifier()) if apps else None

    def find_all(test, limit=40):
        out, r = [], root()
        if r is None:
            return out

        def walk(e, d=0):
            if d > 32 or len(out) >= limit:
                return
            role, desc = attr(e, "AXRole"), attr(e, "AXDescription") or attr(e, "AXTitle") or ""
            if test(role, desc):
                out.append((desc, e))
            for c in attr(e, "AXChildren") or []:
                walk(c, d + 1)

        walk(r)
        return out

    def wait_for(test, seconds, limit=1):
        end = time.time() + seconds
        while time.time() < end:
            got = find_all(test, limit)
            if got:
                return got
            time.sleep(0.4)
        return []

    _show_music()
    if not wait_for(lambda r, d: r != "AXGroup" and bool(d) and score(want, d) >= 0.85, wait):
        return False
    def song_rows():
        def is_song(r, d):
            return r == "AXGroup" and bool(d)
        got = []
        for desc, e in find_all(is_song, 80):
            kids = attr(e, "AXChildren") or []
            if any(attr(c, "AXDescription") == "More" for c in kids):
                got.append((desc, e))
        return got

    top = wait_for(lambda r, d: r == "AXButton" and d == "Top Songs", 4)
    before = {d for d, _ in song_rows()}
    if top:
        AXUIElementPerformAction(top[0][1], "AXPress")
    # wait for the full list (more songs than the artist page's short preview)
    end, rows = time.time() + 8, []
    while time.time() < end:
        rows = song_rows()
        if top is None or len(rows) > max(len(before), 5) or (rows and {d for d, _ in rows} - before):
            if len(rows) >= 3:
                break
        time.sleep(0.4)
    log.info("artist shuffle: top=%s rows=%s", bool(top), [d for d, _ in rows[:5]])
    if not rows:
        return False
    # start the list the way a person does (double-click its first song), then shuffle what's coming up
    from AppKit import NSApplicationActivateIgnoringOtherApps
    from ApplicationServices import AXValueGetValue, kAXValueCGPointType, kAXValueCGSizeType
    import Quartz

    apps = [x for x in NSWorkspace.sharedWorkspace().runningApplications() if x.bundleIdentifier() == "com.apple.Music"]
    if apps:
        apps[0].activateWithOptions_(NSApplicationActivateIgnoringOtherApps)
    time.sleep(0.6)
    rows = song_rows() or rows
    first = rows[0][1]
    _, pos = AXValueGetValue(attr(first, "AXPosition"), kAXValueCGPointType, None)
    _, size = AXValueGetValue(attr(first, "AXSize"), kAXValueCGSizeType, None)
    x, y = pos.x + size.width * 0.35, pos.y + size.height / 2

    def click(n):
        for t in (Quartz.kCGEventLeftMouseDown, Quartz.kCGEventLeftMouseUp):
            ev = Quartz.CGEventCreateMouseEvent(None, t, (x, y), Quartz.kCGMouseButtonLeft)
            Quartz.CGEventSetIntegerValueField(ev, Quartz.kCGMouseEventClickState, n)
            Quartz.CGEventPost(Quartz.kCGHIDEventTap, ev)

    click(1)
    time.sleep(0.05)
    click(2)
    for _ in range(15):
        time.sleep(0.3)
        if now_playing()[0] == "playing":
            break
    else:
        return False
    for on in ("false", "true"):  # switching shuffle on after it starts shuffles the whole list
        subprocess.run(["osascript", "-e", f'tell application "Music" to set shuffle enabled to {on}'],
                       capture_output=True, timeout=10)
        time.sleep(0.3)
    subprocess.run(["osascript", "-e", 'tell application "Music" to next track'], capture_output=True, timeout=10)
    return True


HOME_MIX = re.compile(r"\b(?:super\s?mix|heavy\s+rotation|replay|favorites?\s+mix|chill\s+mix|get\s+up!?\s+mix|"
                      r"new\s+music\s+mix|discovery\s+station|personal\s+station|my\s+station|friends\s+mix|"
                      r"top\s+picks|made\s+for\s+you|\w+\s+mix)\b", re.I)


def home_mix_name(q: str) -> str:
    """'my heavy rotation mix' -> 'heavy rotation'; 'supermix' -> 'supermix'."""
    t = norm(q)
    t = re.sub(r"^(?:my|the|apple\s+music)\s+", "", t)
    t = re.sub(r"\s+(?:playlist|on\s+apple\s+music)$", "", t)
    return re.sub(r"^heavy\s+rotation\s+mix$", "heavy rotation", t).strip()


def _show_music() -> None:
    """Music may be hidden (Roxxe tucks it away after playing): bring its window back before using it."""
    try:
        from AppKit import NSApplicationActivateIgnoringOtherApps, NSWorkspace

        for a in NSWorkspace.sharedWorkspace().runningApplications():
            if a.bundleIdentifier() == "com.apple.Music":
                a.unhide()
                a.activateWithOptions_(NSApplicationActivateIgnoringOtherApps)
        time.sleep(0.5)
    except Exception:  # noqa: BLE001
        pass


def play_home_mix(q: str, wait: float = 12.0) -> str:
    """Apple Music's personal mixes and stations on the Home page (Supermix, Heavy Rotation, Favorites Mix, your
    station...): open it and press its Shuffle button. Returns the mix's name, or "" if it isn't there."""
    import subprocess

    from AppKit import NSWorkspace
    from ApplicationServices import (AXUIElementCopyAttributeValue, AXUIElementCreateApplication,
                                     AXUIElementPerformAction, AXUIElementSetAttributeValue)

    want = home_mix_name(q)

    def attr(e, a):
        err, v = AXUIElementCopyAttributeValue(e, a, None)
        return v if err == 0 else None

    def window():
        apps = [a for a in NSWorkspace.sharedWorkspace().runningApplications()
                if a.bundleIdentifier() == "com.apple.Music"]
        if not apps:
            return None
        app_el = AXUIElementCreateApplication(apps[0].processIdentifier())
        # (a Music that isn't the active app has no "main window": use its first window)
        return attr(app_el, "AXMainWindow") or attr(app_el, "AXFocusedWindow") or (attr(app_el, "AXWindows") or [None])[0]

    def find(test, start, depth=42):
        hit = []

        def walk(e, d=0):
            if d > depth or hit:
                return
            if test(e):
                hit.append(e)
                return
            for c in attr(e, "AXChildren") or []:
                walk(c, d + 1)

        walk(start)
        return hit[0] if hit else None

    def exact(e) -> bool:
        if attr(e, "AXRole") != "AXGroup":
            return False
        d = norm(str(attr(e, "AXDescription") or ""))
        return bool(d) and (d == want or re.sub(r"\s+mix$", "", d) == re.sub(r"\s+mix$", "", want)
                            or d.rstrip("!") == want.rstrip("!"))

    def matches(e) -> bool:
        if attr(e, "AXRole") != "AXGroup":
            return False
        d = norm(str(attr(e, "AXDescription") or ""))
        d2 = re.sub(r"\s+mix$", "", d)
        w2 = re.sub(r"\s+mix$", "", want)
        return bool(d) and (score(want, d) >= 0.86 or score(w2, d2) >= 0.86 or d.replace(" ", "") == want.replace(" ", ""))

    subprocess.run(["open", "-a", "Music"], capture_output=True, timeout=10)
    _show_music()
    end = time.time() + 6
    win = None
    while time.time() < end and win is None:
        win = window()
        time.sleep(0.3)
    if win is None:
        return ""
    def row(label):
        return find(lambda e: attr(e, "AXRole") == "AXRow" and any(
            attr(c, "AXValue") == label for c in (attr((attr(e, "AXChildren") or [None])[0], "AXChildren") or [])),
            win, 20)

    for _ in range(5):  # a page opened inside Home (a mix, an album): go back to the top first
        back = find(lambda e: attr(e, "AXRole") == "AXButton" and attr(e, "AXDescription") == "Back", win)
        if back is None:
            break
        AXUIElementPerformAction(back, "AXPress")
        time.sleep(0.7)
        win = window() or win
    home = row("Home")
    if home is not None:
        AXUIElementSetAttributeValue(home, "AXSelected", True)
    log.info("home mix %r: home row %s", want, home is not None)
    seen: list[str] = []
    hit, end = None, time.time() + wait + 3
    time.sleep(1.2)
    bars = []
    for step in range(10):  # down the Home page, and along each row of mixes (they load as you go)
        if time.time() > end:
            break
        win = window() or win
        hit = find(exact, win) or find(matches, win)  # "Chill" (your mix) before "Chill Music" (an artist)
        if hit is not None:
            break
        rows = []

        def lists(e, d=0):
            if d > 30:
                return
            if attr(e, "AXRole") == "AXList" and attr(e, "AXDescription"):
                rows.append(e)
            for c in attr(e, "AXChildren") or []:
                lists(c, d + 1)

        lists(win)
        for lst in rows:
            for _ in range(3):
                got = find(exact, lst, 8) or find(matches, lst, 8)
                for g in _groups(lst, attr):
                    if g not in seen:
                        seen.append(g)
                if got is not None:
                    hit = got
                    break
                nxt = find(lambda e: attr(e, "AXRole") == "AXButton" and attr(e, "AXDescription") == "Next Page", lst, 8)
                if nxt is None:
                    break
                AXUIElementPerformAction(nxt, "AXPress")
                time.sleep(0.5)
            if hit is not None:
                break
        if hit is not None:
            break
        if not bars:
            def vbars(e, d=0):
                if d > 14:
                    return
                if attr(e, "AXRole") == "AXScrollBar" and attr(e, "AXOrientation") == "AXVerticalOrientation":
                    bars.append(e)
                for c in attr(e, "AXChildren") or []:
                    vbars(c, d + 1)
            vbars(win)
        if not bars:
            break
        AXUIElementSetAttributeValue(bars[-1], "AXValue", min(1.0, (step + 1) / 8))
        time.sleep(1.0)
    if hit is None:
        global last_mixes
        last_mixes = [g for g in seen if re.search(r"mix|station|rotation|replay|essentials|get up|chill|favorites", g, re.I)]
        return ""
    name = str(attr(hit, "AXDescription"))
    AXUIElementPerformAction(hit, "AXPress")
    shuffle, end = None, time.time() + 8
    while time.time() < end and shuffle is None:
        time.sleep(0.4)
        shuffle = find(lambda e: attr(e, "AXRole") == "AXButton" and attr(e, "AXDescription") == "Shuffle", window() or win)
    if shuffle is None:
        play = find(lambda e: attr(e, "AXRole") == "AXButton" and attr(e, "AXDescription") == "Play", window() or win)
        if play is None:
            return ""
        subprocess.run(["osascript", "-e", 'tell application "Music" to set shuffle enabled to true'], capture_output=True)
        shuffle = play
    AXUIElementPerformAction(shuffle, "AXPress")
    for _ in range(15):
        time.sleep(0.3)
        if now_playing()[0] == "playing":
            return name
    return ""


last_mixes: list[str] = []


def _groups(lst, attr) -> list[str]:
    out = []
    for c in attr(lst, "AXChildren") or []:
        stack = [(c, 0)]
        while stack:
            e, d = stack.pop()
            if attr(e, "AXRole") == "AXGroup" and attr(e, "AXDescription"):
                out.append(str(attr(e, "AXDescription")))
                continue
            if d < 5:
                stack.extend((k, d + 1) for k in attr(e, "AXChildren") or [])
    return out
