"""Skills: real things Roxxe can do on the computer, reliably, with one OK from the user.

A task is a short plan of steps, e.g. "open Notes and type today's date":
    [{"skill": "open_app", "app": "Notes"}, {"skill": "new_note", "text": "Tuesday 25 November 2026, 3:41 PM"}]

The user sees ONE confirmation listing every step; then Roxxe's cursor goes to each place and the
step runs. On macOS the steps use the official app automation (AppleScript), which is far more
reliable than clicking pixels. The first time, macOS asks "Roxxe wants to control Notes/Music":
that's expected, click OK.
"""
from __future__ import annotations

import asyncio
import logging
import re
import subprocess
import time
import sys

log = logging.getLogger("click.skills")

APP_ALIASES = {"settings": "System Settings", "system preferences": "System Settings", "music": "Music",
               "apple music": "Music", "notes": "Notes", "safari": "Safari", "mail": "Mail", "messages": "Messages",
               "calendar": "Calendar", "photos": "Photos", "finder": "Finder", "maps": "Maps", "reminders": "Reminders",
               "chrome": "Google Chrome", "google chrome": "Google Chrome", "spotify": "Spotify", "calculator": "Calculator",
               "app store": "App Store", "terminal": "Terminal", "facetime": "FaceTime", "tv": "TV", "podcasts": "Podcasts"}


# System Settings sections, opened directly (macOS 13 and later)
_PANE = "x-apple.systempreferences:"
SETTINGS_URLS = {
    "Wi-Fi": "com.apple.wifi-settings-extension", "Bluetooth": "com.apple.BluetoothSettings",
    "Network": "com.apple.Network-Settings.extension", "Displays": "com.apple.Displays-Settings.extension",
    "Sound": "com.apple.Sound-Settings.extension", "Battery": "com.apple.Battery-Settings.extension",
    "Wallpaper": "com.apple.Wallpaper-Settings.extension",
    "Privacy & Security": "com.apple.settings.PrivacySecurity.extension",
    "Screen Recording": "com.apple.preference.security?Privacy_ScreenCapture",
    "Accessibility": "com.apple.preference.security?Privacy_Accessibility",
    "Notifications": "com.apple.Notifications-Settings.extension",
    "Software Update": "com.apple.Software-Update-Settings.extension",
    "Keyboard": "com.apple.Keyboard-Settings.extension", "Trackpad": "com.apple.Trackpad-Settings.extension",
    "Mouse": "com.apple.Mouse-Settings.extension", "Appearance": "com.apple.Appearance-Settings.extension",
    "Desktop & Dock": "com.apple.Desktop-Settings.extension", "Users & Groups": "com.apple.Users-Groups-Settings.extension",
    "Lock Screen": "com.apple.Lock-Screen-Settings.extension", "Touch ID & Password": "com.apple.Touch-ID-Settings.extension",
    "Storage": "com.apple.settings.Storage", "Date & Time": "com.apple.Date-Time-Settings.extension",
    "Focus": "com.apple.Focus-Settings.extension", "Screen Time": "com.apple.Screen-Time-Settings.extension",
    "Printers & Scanners": "com.apple.Print-Scanner-Settings.extension", "General": "com.apple.systempreferences.GeneralSettings",
    "Control Center": "com.apple.ControlCenter-Settings.extension", "Siri": "com.apple.Siri-Settings.extension",
    "Apple Account": "com.apple.systempreferences.AppleIDSettings",
}


def installed_apps() -> dict[str, str]:
    """Every app on this Mac: lower-case name -> path (Applications folders, System apps, Utilities)."""
    from pathlib import Path

    out: dict[str, str] = {}
    for base in ("/Applications", "/System/Applications", "/System/Applications/Utilities",
                 "/Applications/Utilities", str(Path.home() / "Applications"),
                 "/System/Library/CoreServices/Applications"):
        try:
            for p in Path(base).glob("*.app"):
                out.setdefault(p.stem.lower(), str(p))
            for p in Path(base).glob("*/*.app"):  # an app in its own folder ("Adobe .../Photoshop.app"), Chrome's web apps
                if not p.parent.name.endswith(".app"):
                    out.setdefault(p.stem.lower(), str(p))
        except OSError:
            continue
    return out


def _store_name() -> str:
    return "the Microsoft Store" if sys.platform == "win32" else "the Software app" if sys.platform != "darwin" else "the App Store"


def best_app(name: str, apps: dict[str, str]) -> str | None:
    """Fuzzy match like Spotlight/Raycast: 'spotfy' -> Spotify, 'msg' -> Messages, 'chrome' -> Google Chrome."""
    import difflib

    n = name.lower().strip()
    n = n.removesuffix(" app").removesuffix(" application").removeprefix("the ").strip()
    if not n:
        return None
    if n in apps:
        return apps[n]
    squashed = {a.replace(" ", ""): a for a in apps}  # speech-to-text splits names: "sa fari", "spot if i"
    if n.replace(" ", "") in squashed:
        return apps[squashed[n.replace(" ", "")]]
    starts = [a for a in apps if a.startswith(n)]
    if starts:
        return apps[min(starts, key=len)]
    words = [a for a in apps if n in a.split() or a.endswith(" " + n)]
    if words:
        return apps[min(words, key=len)]

    def subseq(q, a):
        it = iter(a)
        return all(ch in it for ch in q)

    if len(n) >= 3:
        sub = [a for a in apps if a[0] == n[0] and subseq(n, a)]
        if sub:
            return apps[min(sub, key=len)]
    close = difflib.get_close_matches(n, list(apps), n=1, cutoff=0.72)
    return apps[close[0]] if close else None


def _window_words(step: dict) -> str:
    w = step.get("where") or "other"
    if w == "side_by_side":
        return f"Put {step.get('app') or 'this window'} and {step.get('with') or 'the next window'} side by side"
    what = f"the {step['app']} window" if step.get("app") else "this window"
    return {"left": f"Move {what} to the left half", "right": f"Move {what} to the right half",
            "full": f"Make {what} fill the screen", "center": f"Center {what}"}.get(w, f"Move {what} to the other screen")


SKILL_NAMES = ("app_search", "show_app", "open_app", "play_music", "new_note", "type_text", "open_settings", "quit_app", "music_control",
               "open_url", "open_file", "append_note", "make_folder", "open_folder", "send_message", "email_draft", "reminder", "volume",
               "dark_mode", "wifi", "screenshot", "keys", "lock_screen", "empty_trash", "focus", "fill_form", "brightness",
               "night_shift", "undo", "routine", "sleep", "organize_files", "unmove", "quit_apps", "move_window", "make_file", "listen", "move_duplicates", "handwrite", "call_alerts", "save_drafts", "suggest_level", "reminder_cancel")
LOW_RISK = {"focus", "undo", "listen", "call_alerts", "suggest_level"}  # nothing to approve: it only watches which app is in front and nudges
HIGH_RISK = {"send_message", "empty_trash", "organize_files", "move_duplicates"}  # always ask first, even with "Always allow"


RUNS_CODE = (".command", ".sh", ".tool", ".terminal", ".scpt", ".scptd", ".applescript", ".workflow", ".pkg", ".mpkg",
             ".app", ".jar", ".py", ".exe", ".bat", ".action", ".inetloc", ".fileloc")


class SkillError(RuntimeError):
    pass


def _frontmost_app() -> str:
    try:
        from AppKit import NSWorkspace

        a = NSWorkspace.sharedWorkspace().frontmostApplication()
        return str(a.localizedName() or "") if a else ""
    except Exception:  # noqa: BLE001
        return ""


def _tuck_away(player: str, back_to: str) -> None:
    """Hide the music app (it keeps playing) and bring back the app the person was using."""
    import time as _t

    try:
        from AppKit import NSApplicationActivateIgnoringOtherApps, NSWorkspace

        _t.sleep(0.6)
        apps = NSWorkspace.sharedWorkspace().runningApplications()
        for a in apps:
            if str(a.localizedName() or "") == player:
                a.hide()
        for a in apps:
            if str(a.localizedName() or "") == back_to:
                a.activateWithOptions_(NSApplicationActivateIgnoringOtherApps)
                break
    except Exception:  # noqa: BLE001
        pass


def app_name(name: str) -> str:
    n = name.strip().strip(".").lower()
    return APP_ALIASES.get(n, " ".join(w.capitalize() if w.islower() else w for w in name.strip().split()))


def _as_text(s: str) -> str:
    """Make text safe to put inside an AppleScript string."""
    return s.replace("\\", "\\\\").replace('"', '\\"')


def _osascript(script: str, timeout: int = 30) -> str:
    r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=timeout)
    if r.returncode != 0:
        err = r.stderr.strip()
        if "-1743" in err or "Not authorized" in err:
            raise SkillError("macOS hasn't allowed Roxxe to control that app yet. Open System Settings > "
                             "Privacy & Security > Automation and turn on the app under Roxxe, then try again.")
        raise SkillError(err or "The app didn't respond.")
    return r.stdout.strip()


def _ampm(hhmm: str) -> str:
    h, m = (int(x) for x in (hhmm or "09:00").split(":"))
    return f"{(h % 12) or 12}{':%02d' % m if m else ''} {'am' if h < 12 else 'pm'}"


def _active_player() -> str:
    """Which music app to control: Spotify when it's the one playing (or the only one open), else Music."""
    try:
        out = _osascript('''
set sp to ""
if application "Spotify" is running then
    tell application "Spotify" to set sp to (player state as text)
end if
set mu to ""
if application "Music" is running then
    tell application "Music" to set mu to (player state as text)
end if
return sp & "|" & mu''', timeout=5)
        sp, _, mu = out.partition("|")
        if sp == "playing" or (sp and mu != "playing"):
            return "Spotify"
    except Exception:  # noqa: BLE001
        pass
    return "Music"


def describe(step: dict) -> str:
    k = step.get("skill")
    if k == "open_folder":
        return f"Open your {str(step.get('folder', '')).title()} folder"
    if k == "make_folder":
        return f"Make a folder called \u201c{step.get('name', '')}\u201d in {step.get('where') or 'Desktop'}"
    if k == "organize_files":
        from . import tidy

        where = tidy.place(step.get("folder", "downloads")).name
        moves = tidy.plan(tidy.place(step.get("folder", "downloads")), step.get("match", ""), step.get("into", ""))
        what = f"the {step['match']} files" if step.get("match") else "loose files"
        return f"Tidy {where}: move {what} into folders ({tidy.describe_plan(moves) or 'nothing to move'})"
    if k == "unmove":
        return "Put the tidied files back"
    if k == "quit_apps":
        return "Quit " + (", ".join(step["apps"]) if step.get("apps") else "the apps you haven't used for an hour")
    if k == "move_window":
        return _window_words(step)
    if k == "handwrite":
        return "Write with the pen where your pointer is: " + str(step.get("text", ""))[:60]
    if k == "call_alerts":
        return "Listen for " + ", ".join(step.get("words", [])) + " in calls" if step.get("op") == "add" else "Call alerts"
    if k == "move_duplicates":
        return f"Move the extra copies of identical files in {step.get('folder', 'downloads').title()} into a Duplicates folder"
    if k == "listen":
        return "Stop taking notes" if step.get("op") == "stop" else "Listen and take notes"
    if k == "make_file":
        return f"Make {step.get('name', 'a file')} in Documents/Roxxe" + (f" and open it in {step['app']}"
                                                                          if step.get("app") else "")
    if k == "open_app":
        return f"Open {app_name(step['app'])}"
    if k == "play_music":
        return f"Play “{step['query']}” in Music"
    if k == "new_note":
        t = step.get("title")
        return "Make a note" + (f" titled “{t[:40]}”" if t else "") + (f": “{step['text'][:50]}”" if step.get("text") else "")
    if k == "type_text":
        return f"Type “{step['text'][:60]}”"
    if k == "open_settings":
        return f"Open {step['pane']} in System Settings"
    if k == "quit_app":
        return f"Close {app_name(step['app'])}"
    if k == "music_control":
        return {"pause": "Pause the music", "play": "Play music", "next": "Next song",
                "previous": "Previous song", "restart": "Start this song over"}.get(step.get("action"), "Control the music")
    if k == "app_search":
        return f"Search {_store_name() if step.get('app') == 'App Store' else step.get('app')} for “{step.get('query', '')[:60]}”"
    if k == "show_app":
        return f"Show where {step.get('app')} is"
    if k == "open_url" and step.get("title"):
        return f"Play “{step['title'][:60]}” on YouTube"
    if k == "open_url":
        u = step.get("url", "")
        return "Search Google" if "google.com/search" in u else f"Open {u.split('//')[-1].split('/')[0]}"
    if k == "open_file":
        return f"Open the file “{step.get('query', '')}”"
    if k == "append_note":
        return f"Add to your note “{step.get('title', '')}”: “{step.get('text', '')[:40]}”"
    if k == "send_message":
        return f"Send a message to {step.get('to', '?')}: “{step.get('text', '')[:60]}”"
    if k == "email_draft":
        return f"Write an email to {step.get('to') or 'someone'}" + (f" about {step['subject']}" if step.get("subject") else "")
    if k == "suggest_level":
        return f"Suggestions: {step.get('level', 'normal')}"
    if k == "save_drafts":
        n = len(step.get("drafts") or [])
        return f"Save {n} email draft{'s' if n != 1 else ''} in Mail's Drafts (nothing is sent)"
    if k == "reminder_cancel":
        what = {"alarm": "alarm", "timer": "timer"}.get(step.get("kind"), "reminder")
        return f"Cancel your {step['match'] + ' ' if step.get('match') else ''}{what}"
    if k == "reminder":
        return f"Remind you to {step.get('text', '')}" + (f" ({step['when_text']})" if step.get("when_text") else "")
    if k == "volume":
        return {"up": "Turn the volume up", "down": "Turn the volume down", "mute": "Mute", "unmute": "Unmute"}.get(
            step.get("action"), f"Set the volume to {step.get('level')}%")
    if k == "dark_mode":
        return "Turn on dark mode" if step.get("on") else "Turn on light mode"
    if k == "undo":
        return "Undo the last thing Roxxe did"
    if k == "sleep":
        return "Put the Mac to sleep"
    if k == "routine":
        op = step.get("op")
        if op == "add":
            return f"Every {step.get('when_text') or 'day'}: {step.get('text', '')}"
        return {"list": "Show your routines", "delete": f"Stop the routine “{step.get('match') or 'all'}”"}.get(op, "Routines")
    if k == "brightness":
        return {"up": "Make the screen brighter", "down": "Dim the screen", "max": "Full brightness",
                "min": "Dim the screen all the way"}.get(step.get("action"), f"Set the brightness to {step.get('level')}%")
    if k == "night_shift":
        return "Turn on Night Shift" if step.get("on") else "Turn off Night Shift"
    if k == "wifi":
        return "Turn Wi-Fi on" if step.get("on") else "Turn Wi-Fi off"
    if k == "screenshot":
        return "Take a screenshot"
    if k == "keys":
        return step.get("what") or f"Press {step.get('keys')}"
    if k == "lock_screen":
        return "Lock the screen"
    if k == "fill_form":
        return "Fill in this form from your Contacts card (you check it and press Submit)"
    if k == "focus":
        if step.get("action") == "extend":
            return f"Add {step.get('minutes')} minutes to focus time"
        return "Stop focus time" if step.get("action") == "stop" else f"Focus for {step.get('minutes', 25)} minutes"
    if k == "empty_trash":
        return "Empty the Trash (can't be undone)"
    return k or "?"


class Skills:
    def __init__(self, app):
        self.app = app

    async def run(self, payload: dict) -> dict:
        plan = payload.get("plan") or []
        if not plan or len(plan) > 8:
            raise SkillError("Nothing to do.")
        for step in plan:
            if step.get("skill") not in SKILL_NAMES:
                raise SkillError(f"Unknown step {step.get('skill')}")
        # you use Spotify: "play X" opens Spotify instead of Music (unless you said "on apple music")
        if self.app.settings.get("music_app") == "spotify" and any(
                s.get("skill") == "play_music" and not s.get("player") for s in plan):
            plan = [dict(s, app="Spotify") if s.get("skill") == "open_app" and s.get("app") == "Music" else s
                    for s in plan]
        summary = payload.get("summary") or " then ".join(describe(s) for s in plan)
        # one confirmation for the whole task, next to the orb (sending things always asks)
        hx, hy = self.app.ghost.home or (400, 300)
        from .safety import risky_shortcut

        risk = "high" if any(s.get("skill") in HIGH_RISK or (s.get("skill") == "keys" and risky_shortcut(s.get("keys")))
                             for s in plan) else "change"
        if all(s.get("skill") in LOW_RISK or (s.get("skill") == "routine" and s.get("op") != "add") for s in plan):
            risk = None
        if risk == "change" and payload.get("preapproved"):
            risk = None  # a routine you approved when you made it (sending things still asks)
        if risk:
            await self.app.actions._confirm("task", summary, "\n".join(f"{i + 1}. {describe(s)}" for i, s in enumerate(plan)),
                                            hx, hy, {"risk": risk, "task_id": ""})
        done = []
        undo_group = []
        # "open Music, then play X": Music opens by itself when it's told to play, so skip the slow open step
        plan = [s for i, s in enumerate(plan)
                if not (s.get("skill") == "open_app" and str(s.get("app", "")).lower() in ("music", "spotify")
                        and i + 1 < len(plan) and plan[i + 1].get("skill") in ("play_music", "music_control"))]
        for step in plan:
            if self.app.actions.killed.is_set():
                raise SkillError("Stopped by the kill switch.")
            before = None
            if step["skill"] not in ("undo", "routine"):
                try:
                    before = await self._undo_for(step)  # how to put it back, captured before changing anything
                except Exception:  # noqa: BLE001
                    before = None
            result = await getattr(self, step["skill"])(step)
            if before is not None:
                undo_group.append(before)
            done.append({"step": describe(step), "result": result})
            await asyncio.sleep(0.4)
        if undo_group:
            stack = self.__dict__.setdefault("undo_stack", [])
            stack.append({"summary": summary, "undo": undo_group, "at": time.time()})
            del stack[:-10]
        return {"status": "done", "steps": done}

    # ---- undo: "undo that", "put it back" ---------------------------------------------------------------------------
    async def _undo_for(self, step: dict) -> dict | None:
        """The step that reverses `step` (or {"cant": why}), worked out BEFORE the change is made."""
        k = step.get("skill")
        if k == "organize_files":
            return {"skill": "unmove", "ref": step}  # filled in with the moves once they're made
        if k == "quit_apps":
            return {"cant": "quit apps aren't reopened automatically (say \u201copen ...\u201d to reopen one)"}
        if k == "move_window":
            return None
        if k == "listen":
            return None
        if k == "move_duplicates":
            return {"skill": "unmove", "ref": step}
        if k == "handwrite":
            return {"cant": "pen writing can be undone in the app (Command+Z)"}
        if k == "call_alerts":
            return None
        if k == "make_file":
            return {"cant": "the new file stays in Documents/Roxxe (delete it there if you don't want it)"}
        if k == "open_app":
            if sys.platform == "darwin":
                from AppKit import NSWorkspace

                name = app_name(step["app"]).lower()
                running = {str(a.localizedName() or "").lower() for a in NSWorkspace.sharedWorkspace().runningApplications()}
                if name in running:
                    return None  # it was already open: nothing to undo
            return {"skill": "quit_app", "app": app_name(step["app"])}
        if k == "quit_app":
            return {"skill": "open_app", "app": step["app"]}
        if k == "volume" and sys.platform == "darwin":
            cur = int(await self._script("output volume of (get volume settings)") or 50)
            muted = (await self._script("output muted of (get volume settings)")).strip() == "true"
            return {"skill": "volume", "action": "mute" if muted else "set", "level": cur}
        if k == "brightness":
            back = {"up": "down", "down": "up"}.get(step.get("action"))
            return {"skill": "brightness", "action": back} if back else {"cant": "I don't know the exact brightness it had."}
        if k == "dark_mode" and sys.platform == "darwin":
            was = (await self._script('tell application "System Events" to tell appearance preferences to get dark mode')).strip()
            return {"skill": "dark_mode", "on": was == "true"}
        if k == "night_shift":
            return {"skill": "night_shift", "on": not step.get("on")}
        if k == "wifi" and sys.platform == "darwin":
            out = (await asyncio.to_thread(subprocess.run, ["networksetup", "-getairportpower", "en0"],
                                           capture_output=True, text=True)).stdout
            return {"skill": "wifi", "on": out.strip().endswith("On")}
        if k == "play_music":
            return {"skill": "music_control", "action": "pause"}
        if k == "music_control":
            back = {"play": "pause", "pause": "play", "next": "previous", "previous": "next"}.get(step.get("action"))
            return {"skill": "music_control", "action": back} if back else None
        if k == "focus":
            return {"skill": "focus", "action": "stop"} if not step.get("action") else {"cant": "the focus timer can't be undone"}
        reasons = {"send_message": "a message can't be unsent", "email_draft": "the email draft is in Mail: delete it there",
                   "save_drafts": "the drafts are in Mail's Drafts folder: delete them there",
                   "empty_trash": "an emptied Trash can't be brought back", "new_note": "the note is in Notes: delete it there",
                   "append_note": "the added text is in your note: remove it there",
                   "reminder": "the reminder is in Reminders: delete it there", "type_text": "press Command+Z to undo typing",
                   "screenshot": "the screenshot is on your Desktop: delete it there"}
        return {"cant": reasons[k]} if k in reasons else None

    async def undo(self, step: dict) -> str:
        stack = self.__dict__.setdefault("undo_stack", [])
        if not stack or time.time() - stack[-1]["at"] > 300:
            # Roxxe hasn't done anything lately: "undo" means the app you're in (Command+Z)
            await self.keys({"keys": "cmd+z", "what": "Undo"})
            return "pressed Command+Z (undo) in the app in front"
        group = stack.pop()
        did, cant = [], []
        for inv in reversed(group["undo"]):
            if "cant" in inv:
                cant.append(inv["cant"])
                continue
            try:
                await getattr(self, inv["skill"])(inv)
                did.append(describe(inv).lower())
            except Exception as exc:  # noqa: BLE001
                cant.append(str(exc))
        msg = f"undid “{group['summary']}”" + (f" ({', '.join(did)})" if did else "")
        if cant:
            msg += ". Couldn't undo everything: " + "; ".join(cant)
        self.app.bridge.narrate.emit("Undone")
        return msg

    # ---- tidying, quitting idle apps, moving windows ----------------------------------------------------------------
    async def organize_files(self, step: dict) -> str:
        """Downloads/Desktop into folders by kind, or 'move the invoices into a folder'. Nothing is ever deleted."""
        from . import tidy

        folder = tidy.place(step.get("folder", "downloads"))
        moves = tidy.plan(folder, step.get("match", ""), step.get("into", ""))
        if not moves:
            return f"nothing to tidy in {folder.name}"
        done = await asyncio.to_thread(tidy.apply, moves)
        step["_done"] = done
        return f"moved {len(done)} files in {folder.name} ({tidy.describe_plan(moves)})"

    async def unmove(self, step: dict) -> str:
        from . import tidy

        done = (step.get("ref") or {}).get("_done") or step.get("_done") or []
        n = await asyncio.to_thread(tidy.put_back, done)
        return f"put {n} files back"

    async def quit_apps(self, step: dict) -> str:
        """Quit the named apps, or the ones not used for an hour (apps ask to save unsaved work themselves)."""
        names = list(step.get("apps") or [])
        if not names:
            names = idle_apps(self.app, minutes=int(step.get("minutes") or 60))
        if not names:
            return "every open app was used in the last hour"
        quit_ = []
        for n in names[:15]:
            try:
                await self.quit_app({"app": n})
                quit_.append(n)
            except Exception:  # noqa: BLE001
                continue
        return "quit " + ", ".join(quit_) if quit_ else "couldn't quit those apps"

    async def move_window(self, step: dict) -> str:
        """Put a window where you say: the other screen, the left or right half, full screen, the middle, or two apps
        side by side. Asked from Roxxe's own chat, it moves the window just behind Roxxe."""
        if sys.platform != "darwin":
            raise SkillError("Moving windows works on a Mac.")
        from AppKit import NSScreen

        plat = self.app.platform
        where = step.get("where") or "other"
        main_h = NSScreen.screens()[0].frame().size.height
        areas = []  # each screen's usable area (no menu bar / Dock), top-left points
        for sc in NSScreen.screens():
            f = sc.visibleFrame()
            areas.append((int(f.origin.x), int(main_h - f.origin.y - f.size.height), int(f.size.width), int(f.size.height)))

        def window_of(app_name: str | None):
            wins = plat.list_windows()
            if app_name:
                low = app_name.lower()
                return next((w for w in wins if w.app.lower() == low), None) or \
                    next((w for w in wins if low in w.app.lower()), None)
            return next((w for w in wins if w.focused), wins[0] if wins else None)

        def screen_of(w) -> int:
            cx = w.rect.x + w.rect.w / 2
            return next((i for i, (x, y, ww, hh) in enumerate(areas) if x <= cx < x + ww), 0)

        def place(w, frac_x: float, frac_w: float, i: int | None = None) -> bool:
            x, y, ww, hh = areas[screen_of(w) if i is None else i]
            return plat.set_window_frame(w, x + int(ww * frac_x), y, int(ww * frac_w), hh)

        first = window_of(step.get("app"))
        if not first:
            raise SkillError(f"I couldn't find a {step['app']} window." if step.get("app") else "No window is open.")
        if where == "side_by_side":
            second = window_of(step.get("with")) if step.get("with") else next(
                (w for w in plat.list_windows() if w.app != first.app), None)
            if not second:
                raise SkillError("I need a second window to put beside it.")
            ok = place(first, 0, 0.5) and place(second, 0.5, 0.5, screen_of(first))
            if not ok:
                raise SkillError("macOS didn't let me move those windows (Accessibility permission).")
            return f"put {first.app} and {second.app} side by side"
        if where == "other":
            if len(areas) < 2:
                raise SkillError("Only one screen is connected. Try “move it to the left half”.")
            i = (screen_of(first) + 1) % len(areas)
            x, y, ww, hh = areas[i]
            nw, nh = min(first.rect.w, ww), min(first.rect.h, hh)
            ok = plat.set_window_frame(first, x + (ww - nw) // 2, y + (hh - nh) // 2, nw, nh)
            said = "moved the window to the other screen"
        else:
            spots = {"left": (0, 0.5), "right": (0.5, 0.5), "full": (0, 1.0)}
            if where in spots:
                ok = place(first, *spots[where])
            else:  # center
                x, y, ww, hh = areas[screen_of(first)]
                nw, nh = int(ww * 0.7), int(hh * 0.8)
                ok = plat.set_window_frame(first, x + (ww - nw) // 2, y + (hh - nh) // 2, nw, nh)
            said = {"left": "moved the window to the left half", "right": "moved the window to the right half",
                    "full": "made the window fill the screen", "center": "centered the window"}[where]
        if not ok:
            raise SkillError("macOS didn't let me move that window (Roxxe needs the Accessibility permission).")
        return said.replace("the window", f"the {first.app} window")

    async def move_duplicates(self, step: dict) -> str:
        """Identical files: the oldest stays, the extra copies go into a Duplicates folder (nothing deleted)."""
        from pathlib import Path

        from . import macdata, tidy

        folder = tidy.place(step.get("folder", "downloads"))
        groups = await asyncio.to_thread(macdata.duplicates, folder)
        moves = [(Path(p), folder / "Duplicates" / Path(p).name) for g in groups for p in g[1:]]
        if not moves:
            return f"no identical files in {folder.name}"
        step["_done"] = await asyncio.to_thread(tidy.apply, moves)
        return f"moved {len(step['_done'])} extra copies into {folder.name}/Duplicates (the originals stayed)"

    async def handwrite(self, step: dict) -> str:
        """Write with the pen (handwrite.py), starting where the mouse pointer is. Moving the mouse stops it."""
        from . import handwrite

        if sys.platform != "darwin":
            raise SkillError("Writing with the pen works on a Mac.")
        import Quartz

        wait = float(step.get("wait_s", 0) or 0)
        if wait:
            self.app.bridge.voiceStatus.emit(f"Put your pointer where the writing should start: writing in {int(wait)} "
                                             "seconds\u2026")
            for _ in range(int(wait * 10)):
                if self.app.actions.killed.is_set():
                    return "stopped before writing"
                await asyncio.sleep(0.1)
        pos = Quartz.CGEventGetLocation(Quartz.CGEventCreate(None))
        strokes = handwrite.strokes(str(step.get("text", "")), pos.x, pos.y, float(step.get("size", 22)))
        start = (pos.x, pos.y)

        def stop():
            return self.app.actions.killed.is_set()

        n = await asyncio.to_thread(handwrite.draw, strokes, stop)
        return f"wrote it with the pen ({n} strokes, starting at {int(start[0])}, {int(start[1])})"

    async def call_alerts(self, step: dict) -> str:
        """Words to ding for in calls (your name, a project...): add, list, or clear."""
        words = list(self.app.settings.get("call_keywords") or [])
        op = step.get("op")
        if op == "add":
            for w in step.get("words", []):
                w = str(w).strip().lower()
                if w and w not in words:
                    words.append(w)
            self.app.settings.set("call_keywords", words[-60:])
            return "I'll ding you in calls when I hear: " + ", ".join(words)
        if op == "clear":
            self.app.settings.set("call_keywords", [])
            return "Call alerts are off (no keywords)."
        if op == "remove":
            left = [w for w in words if w not in {str(x).lower() for x in step.get("words", [])}]
            self.app.settings.set("call_keywords", left)
            return "Now listening for: " + (", ".join(left) or "nothing")
        return "In calls I ding you for: " + (", ".join(words) or "nothing yet (say \u201calert me when someone says my name\u201d)")

    async def listen(self, step: dict) -> str:
        """Listen & take notes (listen.py): start, or stop and write the notes."""
        lst = getattr(self.app, "listener", None)
        if lst is None:
            raise SkillError("Listening isn't available here.")
        if step.get("op") == "stop":
            return await asyncio.to_thread(lst.stop)
        return lst.start(step.get("topic", ""))

    async def make_file(self, step: dict) -> str:
        """A new file (a spreadsheet as CSV, or text) in Documents/Roxxe, never overwriting anything, then opened."""
        from pathlib import Path

        folder = Path.home() / "Documents" / "Roxxe"
        folder.mkdir(parents=True, exist_ok=True)
        name = re.sub(r"[^\w .()-]+", "", str(step.get("name") or "Roxxe file")).strip()[:80] or "Roxxe file"
        if "." not in name:
            name += ".csv" if step.get("kind") == "table" else ".txt"
        path = folder / name
        n = 2
        while path.exists():
            path = folder / f"{Path(name).stem} ({n}){Path(name).suffix}"
            n += 1
        path.write_text(str(step.get("text") or ""), encoding="utf-8")
        app = step.get("app")
        if step.get("open") is False:  # saved quietly (e.g. flashcards: the page you're studying stays in front)
            return f"saved {path.name} in Documents/Roxxe"
        if sys.platform == "darwin":
            cmd = ["open", "-a", app_name(app), str(path)] if app else ["open", str(path)]
            r = await asyncio.to_thread(subprocess.run, cmd, capture_output=True, timeout=20)
            if app and r.returncode != 0:  # e.g. Numbers isn't installed: open it with whatever app can
                await asyncio.to_thread(subprocess.run, ["open", str(path)], capture_output=True, timeout=20)
                return f"made {path.name} in Documents/Roxxe ({app} isn't installed, so I opened it in your default app)"
        return f"made {path.name} in Documents/Roxxe" + (f" and opened it in {app}" if app else "")

    async def open_folder(self, step: dict) -> str:
        """One of your main folders (Downloads, Documents, Desktop...) in a Finder window."""
        from pathlib import Path

        names = {"downloads": "Downloads", "documents": "Documents", "desktop": "Desktop", "pictures": "Pictures",
                 "music": "Music", "movies": "Movies", "home": "", "applications": "/Applications"}
        key = str(step.get("folder") or "").lower().strip()
        if key not in names:
            raise SkillError("I can open Downloads, Documents, Desktop, Pictures, Music, Movies, Applications or Home.")
        sub = names[key]
        path = Path(sub) if sub.startswith("/") else Path.home() / sub
        if sys.platform == "darwin":
            await asyncio.to_thread(subprocess.run, ["open", str(path)], capture_output=True, timeout=20)
        return f"opened {path.name or 'your home folder'}"

    async def make_folder(self, step: dict) -> str:
        """A new, named folder on the Desktop (or Documents/Downloads), never replacing one, then shown in Finder."""
        from pathlib import Path

        where = str(step.get("where") or "Desktop").title()
        if where not in ("Desktop", "Documents", "Downloads"):
            where = "Desktop"
        name = re.sub(r"[/:\\]+", "-", str(step.get("name") or "New Folder")).strip(" .")[:80] or "New Folder"
        path = Path.home() / where / name
        n = 2
        while path.exists():
            path = Path.home() / where / f"{name} {n}"
            n += 1
        path.mkdir()
        if sys.platform == "darwin":
            await asyncio.to_thread(subprocess.run, ["open", "-R", str(path)], capture_output=True, timeout=20)
        return f"made the folder “{path.name}” in {where}"

    # ---- routines: "every morning at 8 open mail and calendar" ---------------------------------------------------
    async def routine(self, step: dict) -> str:
        routines = list(self.app.settings.get("routines") or [])
        op = step.get("op")
        if op == "add":
            r = {"id": int(time.time()), "days": step.get("days") or list(range(7)), "time": step.get("time") or "09:00",
                 "text": step.get("text", ""), "when_text": step.get("when_text") or "day", "last": ""}
            routines.append(r)
            self.app.settings.set("routines", routines[-20:])
            return f"saved: every {r['when_text']} at {_ampm(r['time'])} I'll {r['text']}"
        if op == "list":
            if not routines:
                return "you don't have any routines yet. Try: every morning at 8 open mail and calendar"
            return "your routines: " + "; ".join(f"{i + 1}. every {r['when_text']} at {_ampm(r['time'])}: {r['text']}"
                                                 for i, r in enumerate(routines))
        if op == "delete":
            match = (step.get("match") or "").lower().strip()
            if match in ("", "all", "every", "all of them"):
                keep = []
            elif match.isdigit():
                keep = [r for i, r in enumerate(routines) if i + 1 != int(match)]
            elif re.fullmatch(r"(?:that|this|it|the\s+)?(?:last|latest|newest|new|recent)?\s*(?:one)?(?:\s+(?:i|you)\s+"
                              r"(?:just\s+)?(?:made|set|set\s+up|added|created))?|that|this|it", match):
                keep = routines[:-1]  # "delete that routine" right after making one: the newest
            else:
                keep = [r for r in routines if match not in (r["when_text"] + " " + r["text"]).lower()]
            self.app.settings.set("routines", keep)
            gone = len(routines) - len(keep)
            return f"stopped {gone} routine{'s' if gone != 1 else ''}" if gone else "I couldn't find that routine"
        raise SkillError("Unknown routine request.")

    # ---- doing a saved skill for you ----------------------------------------------------------------------------
    async def replay(self, payload: dict) -> dict:
        """Do a recorded skill: open each app and click each named button (one OK for the whole thing).
        Where you typed when recording, Roxxe stops and lets you type."""
        skill = payload.get("skill") or {}
        steps = (skill.get("steps") or [])[:30]
        if not steps:
            raise SkillError("That skill has no steps.")
        name = skill.get("name", "that")
        hx, hy = self.app.ghost.home or (400, 300)
        await self.app.actions._confirm("task", f"Do “{name}”", "\n".join(
            f"{i + 1}. {s.get('say') or s.get('target') or s.get('app')}" for i, s in enumerate(steps)),
            hx, hy, {"risk": "change", "task_id": ""})
        task = f"replay-{__import__('time').time()}"
        self.app.actions.task_allow.setdefault(task, set()).add("click")  # approved once, above
        done = 0
        for st in steps:
            if self.app.actions.killed.is_set():
                raise SkillError("Stopped by the kill switch.")
            if st.get("app"):
                await self.open_app({"app": st["app"]})
            elif st.get("target"):
                found = None
                for _ in range(4):
                    found = await asyncio.to_thread(self.app.screen.find_ui_element, st["target"], None, True)
                    if found.get("matches"):
                        break
                    await asyncio.sleep(0.8)
                if not found or not found.get("matches"):
                    raise SkillError(f"I couldn't find “{st['target']}” on screen (step {done + 1}).")
                el = found["matches"][0]
                if st.get("type_here"):
                    await self.app.actions.teach_step({"element_id": el["id"], "timeout": 25,
                                                       "instruction": "Type what you need here (then I'll carry on)"})
                    await asyncio.sleep(6)
                else:
                    await self.app.actions.click({"element_id": el["id"], "description": st.get("say", ""),
                                                  "risk": "change", "task_id": task})
            done += 1
            await asyncio.sleep(0.6)
        self.app.bridge.narrate.emit(f"Done: {name}")
        return {"status": "done", "steps_done": done}

    # ---- morning briefing: gathered from your own apps, nothing uploaded -------------------------------------
    async def briefing(self, payload: dict) -> dict:
        """Today's reminders and events, unread email (only if Mail is open), notes you've been working on."""
        if sys.platform != "darwin":
            return {"note": "The briefing reads Mac apps; this computer isn't a Mac."}
        out: dict = {}

        async def grab(key, script, timeout=20):
            try:
                r = await asyncio.to_thread(subprocess.run, ["osascript", "-"], input=script, capture_output=True,
                                            text=True, timeout=timeout)
                if r.returncode == 0:
                    out[key] = [ln.strip() for ln in r.stdout.splitlines() if ln.strip()][:12]
                elif "-1743" in r.stderr:
                    out.setdefault("needs_permission", []).append(key)
            except Exception:  # noqa: BLE001
                pass

        await asyncio.gather(
            grab("reminders", """
set out to ""
set tmr to (current date) + 1 * days
set time of tmr to 0
tell application "Reminders"
    try
        repeat with r in (reminders whose completed is false and due date < tmr)
            set out to out & name of r & linefeed
        end repeat
    end try
end tell
return out"""),
            grab("events", """
set out to ""
set s to current date
set time of s to 0
set e to s + 1 * days
tell application "Calendar"
    repeat with c in calendars
        try
            repeat with ev in (every event of c whose start date >= s and start date < e)
                set out to out & (time string of (start date of ev)) & " - " & (summary of ev) & linefeed
            end repeat
        end try
    end repeat
end tell
return out""", timeout=30),
            grab("mail", """
if application "Mail" is not running then return ""
set out to ""
tell application "Mail"
    set out to "UNREAD " & (unread count of inbox) & linefeed
    try
        repeat with m in (messages 1 thru 4 of inbox whose read status is false)
            set out to out & (sender of m) & ": " & (subject of m) & linefeed
        end repeat
    end try
end tell
return out"""),
            grab("notes", """
set out to ""
tell application "Notes"
    try
        repeat with f in (every folder)
            if name of f is not "Recently Deleted" then
                repeat with n in (notes of f whose modification date > ((current date) - 2 * days))
                    set out to out & (name of n) & linefeed
                end repeat
            end if
        end repeat
    end try
end tell
return out"""),
        )
        return out

    # ---- guided lessons: "show me how to send an email" ---------------------------------------------------------
    async def guide(self, payload: dict) -> dict:
        """Walk the user through a task: Roxxe goes to each button with the step written beside it, says it out
        loud, and waits for them to click it. They can say (or type) "next", "repeat", "go back", "stop", or ask
        a question about the step at any time. Nothing is clicked FOR them (except opening the app)."""
        import threading
        import time as _time

        from .voice import speak

        steps = (payload.get("steps") or [])[:12]
        title = payload.get("title") or "Here's how"
        if not steps:
            raise SkillError("No steps to show.")
        app, ghost = self.app, self.app.ghost
        lesson = getattr(app, "lesson", None)
        if lesson is None:
            lesson = app.lesson = {}
        lesson.update(active=True, title=title, total=len(steps), step=0, say="", cmd=None,
                      interrupt=threading.Event())
        talk = app.settings.get("lesson_voice", True)
        ghost.hold = True  # stay on screen during the lesson (no auto-hide)
        done, i = 0, 0
        try:
            app.bridge.narrate.emit(title)
            if talk:
                speak(f"{title}. Say next, repeat, go back, or ask me anything as we go.")
            while 0 <= i < len(steps):
                if app.actions.killed.is_set():
                    break
                st = steps[i]
                say = f"Step {i + 1} of {len(steps)}: {st.get('say', '')}"
                lesson.update(step=i + 1, say=st.get("say", ""), cmd=None)
                lesson["interrupt"].clear()
                if talk:
                    speak(f"Step {i + 1}. {st.get('say', '')}")
                if st.get("app") or st.get("url"):
                    if st.get("app"):
                        name = app_name(st["app"])
                        await self._point(name, say, fallback_center=False)
                        opener = ["open", "-a", name]
                    else:
                        name = None
                        opener = ["open", st["url"]]
                    if sys.platform in ("win32", "linux"):
                        from .pcsys import system as winsys

                        try:
                            await asyncio.to_thread(winsys.open_app if st.get("app") else winsys.open_url, st.get("app") or st["url"])
                        except (OSError, ValueError):
                            log.info("lesson couldn't open %s", st.get("app") or st.get("url"))
                    elif sys.platform == "darwin":
                        await asyncio.to_thread(subprocess.run, opener, capture_output=True)
                    await asyncio.sleep(1.5)
                    await self._point_at_front_window(say, name)
                    await self._lesson_pause(lesson, 2.5)
                else:
                    el = None
                    if st.get("target"):
                        for _ in range(3):  # the window may still be drawing: look a few times
                            found = await asyncio.to_thread(self.app.screen.find_ui_element, st["target"], None, True)
                            if found.get("matches"):
                                el = found["matches"][0]
                                break
                            await asyncio.sleep(0.8)
                    if el:
                        res = await self.app.actions.teach_step({"element_id": el["id"], "instruction": say,
                                                                 "timeout": st.get("wait", 120),
                                                                 "interrupt": lesson["interrupt"]})
                        if res.get("status") == "stopped":
                            break
                    else:  # can't see it: explain beside the front window and give time to do it
                        await self._point_at_front_window(say)
                        await self._lesson_pause(lesson, float(st.get("wait_text", 9)))
                ghost.last_active = _time.time()
                cmd = lesson.get("cmd")
                if cmd == "stop":
                    break
                if cmd == "repeat":
                    continue
                if cmd == "back":
                    i = max(0, i - 1)
                    continue
                done = max(done, i + 1)
                i += 1
            finished = done == len(steps)
            app.bridge.narrate.emit("That's it! You did it." if finished else "Lesson stopped.")
            if talk:
                speak("That's it! You did it." if finished else "Okay, stopping the lesson.")
        finally:
            ghost.hold = False
            lesson["active"] = False
        return {"status": "done", "steps_done": done, "steps": len(steps)}

    async def _lesson_pause(self, lesson: dict, seconds: float) -> None:
        """Wait while they do the step (ends early if they say next/back/repeat/stop)."""
        end = __import__("time").time() + seconds
        while __import__("time").time() < end and not lesson["interrupt"].is_set():
            await asyncio.sleep(0.1)

    # ---- helpers ------------------------------------------------------------------------------------------
    async def _point(self, query: str, label: str, fallback_center: bool = True) -> bool:
        """Roxxe glides to the thing (its Dock icon, its window, a menu bar icon...). Returns False if it
        couldn't be found (then Roxxe waits by the front window with the label, never in the middle of
        nowhere)."""
        try:
            found = await asyncio.to_thread(self.app.screen.find_ui_element, query, None, False)
            if found.get("matches"):
                await self.app.actions.move({"element_id": found["matches"][0]["id"], "label": label})
                return True
        except Exception:  # noqa: BLE001
            log.exception("finding %s failed", query)
        if fallback_center:
            await self._point_at_front_window(label)
        return False

    async def _point_at_front_window(self, label: str, app: str | None = None) -> None:
        """Point at the title bar of the front window (of `app` if given): where the user is looking."""
        w = None
        for _ in range(6):
            w = await asyncio.to_thread(self.app.platform.active_window)
            if w and (not app or app.lower() in (w.app or "").lower()):
                break
            await asyncio.sleep(0.25)
        if w and w.rect.w > 60:
            x, y = w.rect.x + min(w.rect.w / 2, 220), w.rect.y + 14
        else:
            x, y = self.app.ghost.primary_center()
        self.app.bridge.ghostMove.emit(float(x), float(y), label)
        await asyncio.sleep(0.7)

    # ---- the skills -------------------------------------------------------------------------------------------
    async def open_app(self, step: dict) -> str:
        name = app_name(step["app"])
        pointed = await self._point(name, f"Opening {name}", fallback_center=False)
        if sys.platform == "darwin":
            r = await asyncio.to_thread(subprocess.run, ["open", "-a", name], capture_output=True, text=True)
            if r.returncode != 0:
                path = best_app(step["app"], await asyncio.to_thread(installed_apps))  # a near-miss name
                if not path:
                    f = await asyncio.to_thread(self._find_file, step["app"])
                    if f:  # "open my resume": it's a file, not an app
                        return await self.open_file({"query": step["app"], "path": f})
                    raise SkillError(f"Couldn't find an app called {name} on this Mac.")
                await asyncio.to_thread(subprocess.run, ["open", path], capture_output=True)
                name = path.rsplit("/", 1)[-1].removesuffix(".app")
        else:  # (Windows has its own: winskills.py)
            raise SkillError("Opening apps isn't supported on this computer yet.")
        await asyncio.sleep(1.2)  # give the app a moment to come to the front
        # now point at the app's window, so you can see where it opened
        await self._point_at_front_window(f"{name} is open" if pointed else f"Here's {name}", name)
        return f"opened {name}"

    async def open_settings(self, step: dict) -> str:
        pane = step.get("pane") or ""
        if sys.platform != "darwin":
            raise SkillError("Opening Settings sections is Mac-only for now.")
        await self._point("System Settings", f"Opening {pane} settings")
        url = SETTINGS_URLS.get(pane)
        cmd = ["open", _PANE + url] if url else ["open", "-a", "System Settings"]
        r = await asyncio.to_thread(subprocess.run, cmd, capture_output=True, text=True)
        if r.returncode != 0 and url:
            await asyncio.to_thread(subprocess.run, ["open", "-a", "System Settings"], capture_output=True)
            self.app.bridge.narrate.emit(f"Opened System Settings: pick {pane} in the list on the left")
            return f"opened System Settings (pick {pane} on the left)"
        await asyncio.sleep(1.2)
        self.app.bridge.narrate.emit(f"Here's {pane} in System Settings")
        return f"opened {pane} settings"

    async def quit_app(self, step: dict) -> str:
        name = app_name(step["app"])
        if sys.platform != "darwin":
            raise SkillError("Closing apps is Mac-only for now.")
        await self._point(name, f"Closing {name}")
        r = await asyncio.to_thread(subprocess.run, ["osascript", "-e", f'tell application "{_as_text(name)}" to quit'],
                                    capture_output=True, text=True, timeout=20)
        if r.returncode != 0:
            path = best_app(step["app"], await asyncio.to_thread(installed_apps))
            if not path:
                raise SkillError(f"Couldn't find an app called {name}.")
            name = path.rsplit("/", 1)[-1].removesuffix(".app")
            await asyncio.to_thread(subprocess.run, ["osascript", "-e", f'tell application "{_as_text(name)}" to quit'],
                                    capture_output=True, text=True, timeout=20)
        return f"closed {name}"

    async def music_control(self, step: dict) -> str:
        if sys.platform != "darwin":
            raise SkillError("Music controls are Mac-only for now.")
        cmd = {"pause": "pause", "play": "play", "next": "next track", "previous": "previous track",
               "restart": "set player position to 0"}.get(step.get("action"))
        if not cmd:
            raise SkillError("Unknown music control.")
        player = await asyncio.to_thread(_active_player)  # Spotify if that's what's playing, else Music
        await asyncio.to_thread(_osascript, f'tell application "{player}" to {cmd}')
        self.app.bridge.narrate.emit(describe(step))
        return describe(step).lower()

    async def open_url(self, step: dict) -> str:
        url = step.get("url", "")
        if not url.startswith(("http://", "https://")):
            raise SkillError("That doesn't look like a web address.")
        w = self.app.ghost.primary_center()
        self.app.bridge.ghostMove.emit(float(w[0]), float(w[1]), describe(step))
        await asyncio.to_thread(subprocess.run, ["open", url], capture_output=True)
        await asyncio.sleep(1.0)
        return describe(step).lower()

    async def app_search(self, step: dict) -> str:
        """Search inside an app: with the app's own search address, or its own Find shortcut."""
        from urllib.parse import quote

        app, q = step.get("app") or "", str(step.get("query") or "").strip()[:80]
        if not q:
            raise SkillError("I didn't catch what to search for.")
        url = {"App Store": "macappstore://search.itunes.apple.com/WebObjects/MZSearch.woa/wa/search?q=",
               "Maps": "maps://?q=", "Music": "music://music.apple.com/search?term=", "Podcasts": "podcasts://podcasts.apple.com/search?term="}.get(app)
        if url:
            self.app.bridge.narrate.emit(describe(step))
            r = await asyncio.to_thread(subprocess.run, ["open", url + quote(q)], capture_output=True, text=True)
            if r.returncode != 0:
                raise SkillError(f"{app} didn't open.")
            await asyncio.sleep(1.2)
            return f"searched {app} for {q}"
        keys = {"Notes": "cmd+alt+f", "Mail": "cmd+alt+f"}.get(app, "cmd+f")
        await self.open_app({"skill": "open_app", "app": app})
        aw = await asyncio.to_thread(self.app.platform.active_window)
        if not aw or app.lower() not in (aw.app or "").lower():
            raise SkillError(f"{app} opened, but it isn't in front, so I didn't type anything.")
        await self.keys({"skill": "keys", "keys": keys})
        await asyncio.sleep(0.5)
        from . import macinput

        await asyncio.to_thread(macinput.type_unicode, q)
        return f"searched {app} for {q}"

    async def show_app(self, step: dict) -> str:
        """Where an app lives, shown among all the others (Finder, with the app picked out). Doesn't open the app."""
        path = best_app(step["app"], await asyncio.to_thread(installed_apps))
        if not path:
            raise SkillError(f"Couldn't find an app called {step['app']} on this Mac.")
        await asyncio.to_thread(subprocess.run, ["open", "-R", path], capture_output=True)
        await asyncio.sleep(1.0)
        await self._point_at_front_window(f"{step['app']} is picked out here", "Finder")
        return f"showed where {step['app']} is"

    # ---- files ------------------------------------------------------------------------------------------------
    def _find_file(self, query: str) -> str | None:
        """Find a file by (part of) its name in your folders, newest first, like Spotlight."""
        import os
        from pathlib import Path

        q = query.strip().strip('"“”').removeprefix("my ").removeprefix("the ").strip()
        q = re.sub(r"\s+(?:file|document|doc|pdf|spreadsheet|presentation|folder)$", "", q, flags=re.I).strip()
        if len(q) < 2:
            return None
        folders = [f for f in (self.app.settings.get("approved_folders") or []) if os.path.isdir(f)]
        icloud = Path.home() / "Library" / "Mobile Documents" / "com~apple~CloudDocs"
        if icloud.is_dir():
            folders.append(str(icloud))
        hits: list[str] = []
        if sys.platform == "darwin":
            for folder in folders:
                r = subprocess.run(["mdfind", "-onlyin", folder, "-name", q], capture_output=True, text=True, timeout=10)
                hits += [h for h in r.stdout.splitlines() if h and "/." not in h and "/Library/" not in h]
        else:
            for folder in folders:
                for root, dirs, files in os.walk(folder):
                    dirs[:] = [d for d in dirs if not d.startswith(".")]
                    hits += [os.path.join(root, f) for f in files + dirs if q.lower() in f.lower()]
                    if len(hits) > 200:
                        break
        if not hits:
            return None
        ql = q.lower()

        def rank(p):
            stem = Path(p).stem.lower()
            exact = 0 if stem == ql else 1 if stem.startswith(ql) else 2
            try:
                age = -os.path.getmtime(p)
            except OSError:
                age = 0
            return (exact, age)

        return sorted(set(hits), key=rank)[0]

    async def open_file(self, step: dict) -> str:
        import os

        q = step.get("query", "")
        path = step.get("path") or (os.path.expanduser(q) if q.startswith("~") else None) \
            or await asyncio.to_thread(self._find_file, q)
        if not path:
            raise SkillError(f"I couldn't find a file called “{step.get('query', '')}” in your Documents, Desktop, "
                             "Downloads or Pictures.")
        from pathlib import Path

        name = "the Trash" if Path(path).name == ".Trash" else Path(path).name
        opener = ["open", path]
        if path.lower().rstrip("/").endswith(RUNS_CODE):  # opening it would run it: show where it is instead
            await asyncio.to_thread(subprocess.run, ["open", "-R", path], capture_output=True)
            return f"found {name}, but it's a program, not a document. I showed you where it is: open it yourself only if you trust it"
        await asyncio.to_thread(subprocess.run, opener, capture_output=True)
        await asyncio.sleep(1.2)
        await self._point_at_front_window(f"Opened {name}")
        return f"opened {path}"

    # ---- notes, messages, email, reminders ---------------------------------------------------------------------
    async def _script(self, script: str, *args: str, timeout: int = 40) -> str:
        """Run AppleScript with values passed as data (never pasted into the script)."""
        r = await asyncio.to_thread(subprocess.run, ["osascript", "-", *args], input=script, capture_output=True,
                                    text=True, timeout=timeout)
        if r.returncode != 0:
            err = r.stderr.strip()
            if "-1743" in err or "Not authorized" in err:
                raise SkillError("macOS hasn't let Roxxe control that app yet. Open System Settings > Privacy & "
                                 "Security > Automation, turn it on under Roxxe, then try again.")
            raise SkillError(err.split("execution error:")[-1].strip()[:200] or "The app didn't respond.")
        return r.stdout.strip()

    async def append_note(self, step: dict) -> str:
        if sys.platform != "darwin":
            raise SkillError("Notes is Mac-only.")
        import html

        title, text = step.get("title", "").strip(), step.get("text", "").strip()
        await self._point("Notes", f"Adding to “{title}”")
        add = "".join(f"<div>{html.escape(p)}</div>" for p in text.split("\n") if p.strip())
        res = await self._script("""
on run argv
    set t to item 1 of argv
    set addition to item 2 of argv
    tell application "Notes"
        activate
        set found to (every note whose name contains t)
        if found is {} then return "NOTFOUND"
        set n to item 1 of found
        set body of n to (body of n) & addition
        show n
        return name of n
    end tell
end run""", title, add)
        if res == "NOTFOUND":
            raise SkillError(f"I couldn't find a note called “{title}”. Say “make a note titled {title}” to start one.")
        self.app.bridge.narrate.emit(f"Added to your note “{res}”")
        return f"added to the note {res}"

    async def _contact(self, who: str, kind: str) -> str:
        """A phone number or email for a name in Contacts (or the value itself if it already is one)."""
        who = who.strip()
        if re.fullmatch(r"[+\d][\d\s().-]{5,}", who) or "@" in who:
            return who
        prop = "phones" if kind == "phone" else "emails"
        try:
            res = await asyncio.wait_for(self._script(f"""
on run argv
    set q to item 1 of argv
    tell application "Contacts"
        set ppl to (every person whose name contains q)
        if ppl is {{}} then return ""
        set p to item 1 of ppl
        if (count of {prop} of p) is 0 then return ""
        return value of item 1 of {prop} of p
    end tell
end run""", who), 8)
        except Exception:  # noqa: BLE001 - Contacts didn't answer (e.g. still asking for permission): treat as not found
            res = ""
        if not res:
            raise SkillError(f"I couldn't find {who} in your Contacts" + (" with a phone number." if kind == "phone"
                                                                          else " with an email address."))
        return res

    async def send_message(self, step: dict) -> str:
        if sys.platform != "darwin":
            raise SkillError("Messages is Mac-only.")
        to, text = step.get("to", ""), step.get("text", "")
        if not to or not text:
            raise SkillError("Who should I message, and what should it say?")
        await self._point("Messages", f"Messaging {to}")
        handle = await self._contact(to, "phone") if "@" not in to else to
        await self._script("""
on run argv
    set h to item 1 of argv
    set m to item 2 of argv
    tell application "Messages"
        set svc to 1st account whose service type = iMessage
        try
            send m to participant h of svc
        on error
            send m to buddy h of svc
        end try
    end tell
end run""", handle, text)
        self.app.bridge.narrate.emit(f"Sent to {to}")
        return f"sent a message to {to}"

    async def email_draft(self, step: dict) -> str:
        """Opens a ready-to-send email in Mail. YOU press Send (Roxxe never sends email by itself)."""
        if sys.platform != "darwin":
            raise SkillError("Mail is Mac-only for now.")
        to = step.get("to", "")
        missing = False
        if "@" in to:
            addr = to.strip()
        else:
            try:
                addr = await self._contact(to, "email") if to else ""
            except SkillError:  # "my teacher" isn't in Contacts: still write it; they fill in the address
                addr, missing = "", True
        await self._point("Mail", "Writing your email")
        await self._script("""
on run argv
    set a to item 1 of argv
    set s to item 2 of argv
    set c to item 3 of argv
    tell application "Mail"
        set m to make new outgoing message with properties {subject:s, content:c, visible:true}
        if a is not "" then
            tell m to make new to recipient at end of to recipients with properties {address:a}
        end if
        activate
    end tell
end run""", addr, step.get("subject", ""), step.get("text", ""))
        await self._point_at_front_window("Type their address in To:, then press Send" if missing else
                                          "Check it, then press Send", "Mail")
        if missing:
            return (f"wrote the email draft (not sent). I couldn't find {to} in your Contacts, so type their email "
                    "address in the To: box")
        return f"wrote an email draft to {to or 'nobody yet'} (not sent)"

    async def save_drafts(self, step: dict) -> str:
        """Many emails at once, each saved straight into Mail's Drafts without opening windows. Never sent."""
        if sys.platform != "darwin":
            raise SkillError("Mail is Mac-only for now.")
        drafts = [d for d in (step.get("drafts") or []) if isinstance(d, dict)][:60]
        if not drafts:
            raise SkillError("No emails to save.")
        await self._point("Mail", f"Saving {len(drafts)} email drafts")
        saved = 0
        for d in drafts:
            if self.app.actions.killed.is_set():
                break
            to = str(d.get("to") or "").strip()
            await self._script("""
on run argv
    set a to item 1 of argv
    set s to item 2 of argv
    set c to item 3 of argv
    tell application "Mail"
        set m to make new outgoing message with properties {subject:s, content:c, visible:false}
        if a is not "" then
            tell m to make new to recipient at end of to recipients with properties {address:a}
        end if
        save m
    end tell
end run""", to if "@" in to else "", str(d.get("subject") or "")[:200], str(d.get("text") or "")[:6000])
            saved += 1
        return f"saved {saved} email draft{'s' if saved != 1 else ''} in Mail's Drafts folder (none sent)"

    async def reminder(self, step: dict) -> str:
        if sys.platform != "darwin":
            raise SkillError("Reminders is Mac-only for now.")
        import datetime as dt

        when = step.get("when")
        parts = ["", "", "", "", ""]
        if when:
            d = dt.datetime.fromisoformat(when)
            parts = [str(d.year), str(d.month), str(d.day), str(d.hour * 3600 + d.minute * 60), "1"]
        await self._point("Reminders", "Adding your reminder")
        await self._script("""
on run argv
    set t to item 1 of argv
    tell application "Reminders"
        if item 6 of argv is "1" then
            set d to current date
            set day of d to 1
            set year of d to (item 2 of argv as integer)
            set month of d to (item 3 of argv as integer)
            set day of d to (item 4 of argv as integer)
            set time of d to (item 5 of argv as integer)
            make new reminder with properties {name:t, due date:d, remind me date:d}
        else
            make new reminder with properties {name:t}
        end if
    end tell
end run""", step.get("text", ""), *parts)
        self.app.bridge.narrate.emit(describe(step))
        return describe(step).lower()

    async def reminder_cancel(self, step: dict) -> str:
        """Cancel an alarm, timer or reminder: marks it done in Reminders (still there under Completed, so nothing is
        lost). With no words to match, the newest one of that kind that isn't done yet."""
        if sys.platform != "darwin":
            raise SkillError("Reminders is Mac-only for now.")
        kind = step.get("kind") or "reminder"
        match = (step.get("match") or "").strip().lower()
        # alarms are saved as "get up" / "wake up" reminders at a time; timers as "Timer done"
        names = {"alarm": "get up|wake up|alarm", "timer": "Timer done"}.get(kind, "")
        t = re.fullmatch(r"(\d{1,2})(?::(\d\d))?\s*(?:a\.?m\.?|p\.?m\.?)?", match)
        if t:  # "the 7 am alarm": match the time it goes off ("7:00:00 AM")
            match = f"{int(t.group(1))}:{t.group(2) or '00'}:"
        elif match in ("morning", "wake up", "wake-up", "last", "new"):
            match = ""
        out = await self._script("""
on run argv
    set want to item 1 of argv
    set kinds to item 2 of argv
    set doAll to item 3 of argv
    set AppleScript's text item delimiters to "|"
    set kindList to text items of kinds
    set AppleScript's text item delimiters to ""
    set hits to {}
    tell application "Reminders"
        repeat with r in (every reminder whose completed is false)
            set n to name of r
            set ok to false
            if want is not "" then
                if n contains want then set ok to true
                try
                    set dd to due date of r
                    if (time string of dd) contains want then set ok to true
                end try
            end if
            if kinds is not "" then
                repeat with k in kindList
                    if n starts with (k as text) then
                        if want is "" then set ok to true
                    end if
                end repeat
            else if want is "" then
                set ok to true
            end if
            if ok then set end of hits to r
        end repeat
        if (count of hits) is 0 then return "0|"
        if doAll is "1" then
            repeat with r in hits
                set completed of r to true
            end repeat
            return ((count of hits) as text) & "|"
        end if
        set best to item 1 of hits
        repeat with r in hits
            if creation date of r > creation date of best then set best to r
        end repeat
        set nm to name of best
        set completed of best to true
        return "1|" & nm
    end tell
end run""", match, names, "1" if step.get("all") else "0")
        n, _, name = (out or "0|").strip().partition("|")
        what = {"alarm": "alarm", "timer": "timer"}.get(kind, "reminder")
        if n in ("", "0"):
            return f"I couldn't find {('a ' + what + ' matching ' + chr(8220) + match + chr(8221)) if match else 'an ' + what if what == 'alarm' else 'a ' + what} to cancel"
        if n != "1":
            return f"cancelled {n} {what}s"
        return f"cancelled your {what}" + (f" \u201c{name}\u201d" if name and kind == "reminder" else "")

    # ---- settings you can change directly -------------------------------------------------------------------------
    async def volume(self, step: dict) -> str:
        if sys.platform != "darwin":
            raise SkillError("Volume control is Mac-only for now.")
        a = step.get("action")
        if a == "mute":
            await self._script("set volume output muted true")
        elif a == "unmute":
            await self._script("set volume output muted false")
        else:
            cur = int(await self._script("output volume of (get volume settings)") or 50)
            level = {"up": min(100, cur + 15), "down": max(0, cur - 15)}.get(a, int(step.get("level") or cur))
            await self._script(f"set volume output volume {max(0, min(100, level))} --100%")
            await self._script("set volume output muted false")
        self.app.bridge.narrate.emit(describe(step))
        return describe(step).lower()

    async def sleep(self, step: dict) -> str:
        if sys.platform != "darwin":
            raise SkillError("Sleep is Mac-only.")
        self.app.bridge.narrate.emit("Good night!")
        await asyncio.sleep(1.0)
        await asyncio.to_thread(subprocess.run, ["pmset", "sleepnow"], capture_output=True)
        return "put the Mac to sleep"

    async def brightness(self, step: dict) -> str:
        """The brightness keys, pressed for you (16 steps from darkest to brightest)."""
        if sys.platform != "darwin":
            raise SkillError("Brightness control is Mac-only.")
        from . import brightness as br

        a = step.get("action")
        try:
            if a == "up":
                await asyncio.to_thread(br.change, 0.19)
            elif a == "down":
                await asyncio.to_thread(br.change, -0.19)
            elif a in ("max", "min"):
                await asyncio.to_thread(br.set_level, 1.0 if a == "max" else 0.0)
            else:
                await asyncio.to_thread(br.set_level, max(0, min(100, int(step.get("level") or 50))) / 100)
        except Exception as exc:  # noqa: BLE001
            raise SkillError(f"I couldn't change the brightness ({exc}).") from exc
        self.app.bridge.narrate.emit(describe(step))
        return describe(step).lower()

    async def night_shift(self, step: dict) -> str:
        """Night Shift (warmer colours) on or off, the same switch as in System Settings > Displays."""
        if sys.platform != "darwin":
            raise SkillError("Night Shift is Mac-only.")

        def toggle(on: bool) -> None:
            import objc
            from Foundation import NSBundle

            NSBundle.bundleWithPath_("/System/Library/PrivateFrameworks/CoreBrightness.framework").load()
            client = objc.lookUpClass("CBBlueLightClient").alloc().init()
            client.setEnabled_(bool(on))

        try:
            await asyncio.to_thread(toggle, bool(step.get("on")))
        except Exception as exc:  # noqa: BLE001
            raise SkillError(f"Couldn't switch Night Shift ({exc}). It's in System Settings > Displays > Night Shift.") from exc
        self.app.bridge.narrate.emit(describe(step))
        return describe(step).lower()

    async def dark_mode(self, step: dict) -> str:
        if sys.platform != "darwin":
            raise SkillError("Dark mode is Mac-only here.")
        on = "true" if step.get("on") else "false"
        await self._script(f'tell application "System Events" to tell appearance preferences to set dark mode to {on}')
        self.app.bridge.narrate.emit(describe(step))
        return describe(step).lower()

    async def wifi(self, step: dict) -> str:
        if sys.platform != "darwin":
            raise SkillError("Wi-Fi control is Mac-only here.")
        ports = (await asyncio.to_thread(subprocess.run, ["networksetup", "-listallhardwareports"], capture_output=True,
                                         text=True)).stdout
        m = re.search(r"Hardware Port: (?:Wi-Fi|AirPort)\s*\nDevice: (\w+)", ports)
        dev = m.group(1) if m else "en0"
        r = await asyncio.to_thread(subprocess.run, ["networksetup", "-setairportpower", dev, "on" if step.get("on") else "off"],
                                    capture_output=True, text=True)
        if r.returncode != 0:
            raise SkillError(r.stderr.strip() or "Couldn't change Wi-Fi.")
        self.app.bridge.narrate.emit(describe(step))
        return describe(step).lower()

    async def screenshot(self, step: dict) -> str:
        if sys.platform != "darwin":
            raise SkillError("Screenshots are Mac-only here.")
        import datetime as dt
        from pathlib import Path

        path = Path.home() / "Desktop" / f"Screenshot {dt.datetime.now():%Y-%m-%d at %H.%M.%S}.png"
        await asyncio.to_thread(subprocess.run, ["screencapture", "-x", str(path)])
        self.app.bridge.narrate.emit("Screenshot saved to your Desktop")
        return f"saved a screenshot to {path}"

    async def fill_form(self, step: dict) -> str:
        """Fill the form in front from your Contacts card; highlight what it couldn't fill. Never submits."""
        if sys.platform != "darwin":
            raise SkillError("Form filling is Mac-only for now.")
        from . import forms

        fields = await asyncio.to_thread(self.app.platform.form_fields)
        if not fields:
            raise SkillError("I couldn't find any boxes to fill in the window in front. Click into the form first.")
        me = forms.parse_me(await self._script(forms.ME_SCRIPT))
        if not me:
            raise SkillError("Your card in Contacts is empty. Open Contacts > Card > Go to My Card and add your "
                             "details, then try again.")
        fill, unsure = forms.plan_fill(fields, me)
        if not fill:
            raise SkillError("I didn't find boxes I could safely fill from your Contacts card.")
        done = 0
        for f, value in fill:
            ok = await asyncio.to_thread(self.app.platform.set_field, f, value)
            if not ok:  # some web forms only notice typing: click into it and type like a person
                from . import macinput

                await asyncio.to_thread(macinput.press, "cmd+a")
                await asyncio.to_thread(macinput.put_text, value)
            done += 1
            r = f["rect"]
            self.app.bridge.ghostMove.emit(float(r.x + r.w - 8), float(r.y + r.h / 2), f"{f['label'] or 'Filled'}")
            await asyncio.sleep(0.35)
        for f in unsure[:8]:
            r = f["rect"]
            self.app.bridge.ghostHighlight.emit(float(r.x), float(r.y), float(r.w), float(r.h), "Please check")
        tip = f" Please check the {len(unsure)} highlighted box{'es' if len(unsure) != 1 else ''}." if unsure else ""
        self.app.bridge.narrate.emit(f"Filled {done} boxes.{tip} I didn't press Submit.")
        return f"filled {done} boxes ({', '.join(f['label'] for f, _ in fill)[:200]}); {len(unsure)} left for you"

    async def focus(self, step: dict) -> str:
        f = getattr(self.app, "focus", None)
        if f is None:
            from .focus import Focus

            f = self.app.focus = Focus(self.app)
        if step.get("action") == "stop":
            return f.stop()
        if step.get("action") == "extend":
            return f.extend(int(step.get("minutes") or 10))
        return await asyncio.to_thread(f.start, int(step.get("minutes") or 25), str(step.get("goal") or ""))

    async def suggest_level(self, step: dict) -> str:
        """How often Roxxe offers ideas: off, low, normal, more or lots (no daily limit)."""
        level = step.get("level") if step.get("level") in ("off", "low", "normal", "more", "lots") else "normal"
        self.app.settings.set("suggestions", level)
        return {"off": "suggestions are off", "low": "fewer suggestions (about once an hour)",
                "normal": "suggestions back to normal", "more": "more suggestions (lots of ideas)",
                "lots": "as many suggestions as are useful: every few minutes, no daily limit"}[level]

    async def keys(self, step: dict) -> str:
        """Everyday shortcuts in the app you're using: new tab, undo, copy, paste, save..."""
        if sys.platform != "darwin":
            raise SkillError("Shortcuts are Mac-only here.")
        from . import macinput
        from .safety import is_blocked

        await asyncio.sleep(0.3)
        aw = await asyncio.to_thread(self.app.platform.active_window)
        if aw and is_blocked(aw.title, aw.app, self.app.settings.get("blocklist") or []):
            raise SkillError("That app is on the private list (passwords, banking), so I don't press keys there.")
        await asyncio.to_thread(macinput.press, step["keys"])
        self.app.bridge.narrate.emit(describe(step))
        return describe(step).lower()

    async def lock_screen(self, step: dict) -> str:
        if sys.platform != "darwin":
            raise SkillError("Locking is Mac-only here.")
        await asyncio.to_thread(subprocess.run, ["pmset", "displaysleepnow"], capture_output=True)
        return "locked the screen"

    async def empty_trash(self, step: dict) -> str:
        if sys.platform != "darwin":
            raise SkillError("Mac-only.")
        await self._point("Trash", "Emptying the Trash")
        await self._script('tell application "Finder" to empty trash')
        return "emptied the Trash"

    async def play_music(self, step: dict) -> str:
        """Play it, then get out of the way: Music is hidden again and the app you were using comes back to the
        front, so the music plays in the background (setting "music_background", on by default)."""
        before = await asyncio.to_thread(_frontmost_app)
        try:
            return await self._play_music(step)
        finally:
            if self.app.settings.get("music_background", True) and before and before not in ("Music", "Spotify"):
                await asyncio.to_thread(_tuck_away, "Spotify" if self.app.settings.get("music_app") == "spotify"
                                        else "Music", before)

    async def _play_music(self, step: dict) -> str:
        """Play exactly what was asked for (see music.py): that song, only that artist, that album..."""
        if sys.platform != "darwin":
            raise SkillError("Playing music is Mac-only for now.")
        from . import music

        if step.get("player") == "music":
            self.app.settings.set("music_app", "music")  # "on apple music": back to Music from now on
        if step.get("player") == "spotify" or (self.app.settings.get("music_app") == "spotify" and not step.get("player")):
            return await self._play_spotify(step)
        req = {k: step[k] for k in ("kind", "song", "artist", "album", "playlist", "name", "hint", "shuffle")
               if step.get(k)}
        if not req:
            req = {"kind": "any", "name": step["query"]}
        self.app.bridge.narrate.emit(f"Finding \u201c{step['query']}\u201d")
        idx = music._index
        if time.time() - idx.get("at", 0) > 600:  # read the library at most every 10 minutes
            try:
                raw = await self._script(music.INDEX_SCRIPT, timeout=60)
                idx = music._index = music.parse_index(raw)
            except SkillError:
                raise
            except Exception as exc:  # noqa: BLE001
                log.warning("couldn't read the Music library: %s", exc)
                idx = {"tracks": [], "playlists": []}
        q = step.get("playlist") or step.get("name") or step["query"]
        mood = re.sub(r"^(?:some|a\s+little|a\s+bit\s+of)\s+", "", music.norm(q))
        mood = re.sub(r"\s+(?:music|songs?|tunes|vibes|beats|playlist|mix|stuff)$", "", mood).strip()
        MOODS = {"chill": "Chill", "relaxing": "Chill", "calm": "Chill", "lofi": "Chill", "lo-fi": "Chill",
                 "study": "Chill", "sleep": "Chill", "upbeat": "Get Up!", "workout": "Get Up!", "gym": "Get Up!",
                 "hype": "Get Up!", "energy": "Get Up!", "party": "Get Up!", "happy": "Get Up!", "pump up": "Get Up!",
                 "favorite": "Your Essentials", "favorites": "Your Essentials", "my favorite": "Your Essentials"}
        if mood in MOODS and req.get("kind") in ("any", "genre"):  # a mood: your Apple Music mix for it
            name = await asyncio.to_thread(music.play_home_mix, MOODS[mood])
            if name:
                self.app.bridge.narrate.emit(f"Shuffling {name}")
                return f"shuffling your {name} mix from Apple Music"
        own = music._best(music.home_mix_name(q), idx.get("playlists") or [], 0.85)[0]
        if music.HOME_MIX.search(q) and not own and req.get("kind") in ("any", "playlist"):
            # Apple Music's mixes for you (Heavy Rotation, Supermix, Get Up!, your station...) live on Home
            self.app.bridge.narrate.emit(f"Finding {music.home_mix_name(q)} in Apple Music")
            name = await asyncio.to_thread(music.play_home_mix, q)
            if name:
                self.app.bridge.narrate.emit(f"Shuffling {name}")
                return f"shuffling your {name} mix from Apple Music"
            mixes = music.last_mixes[:8]
            if re.search(r"super\s?mix|heavy\s+rotation|replay|get\s+up|chill|favorites|station|essentials", q, re.I):
                return (f"I couldn't find “{music.home_mix_name(q)}” in your Apple Music Home"
                        + (f". The mixes you have: {', '.join(mixes)}" if mixes else "") + ".")
        pick = music.choose(req, idx)
        if req.get("kind") == "playlist" and pick["how"] == "catalog":
            # a playlist is always one of YOURS: searching the store for songs with that word in them is wrong
            mine = [p for p in idx.get("playlists") or [] if p not in music.SYSTEM_PLAYLISTS]
            close = music.closest(req.get("playlist", ""), mine)
            if close:
                return (f"you don't have a playlist called “{req.get('playlist')}”. Did you mean "
                        + " or ".join(f"“{p}”" for p in close) + "?")
            return (f"you don't have a playlist called “{req.get('playlist')}”. Your playlists: "
                    + (", ".join(mine[:12]) or "none yet") + ".")
        if pick["how"] == "artist":
            # ALL their songs from Apple Music, shuffled (the library may only have a few); the library if that fails
            played = await self._artist_from_apple_music(pick.get("value") or step["query"])
            if played:
                return played
        if pick["how"] != "catalog":
            shuffle = "1" if (req.get("shuffle") or pick["how"] in ("artist", "genre", "favorites", "playlist", "library")) else "0"
            res = await self._script(music.PLAY_SCRIPT, pick["how"], pick.get("value") or "", pick.get("artist") or "",
                                     shuffle)
            if res != "NOTFOUND":
                what = {"song": res, "artist": f"songs by {pick.get('value')} (shuffled)",
                        "album": f"the album {pick.get('value')}", "playlist": f"your playlist {res}",
                        "genre": f"{pick.get('value')} music", "favorites": "your favorite songs",
                        "library": "your music, shuffled"}.get(pick["how"], res)
                self.app.bridge.narrate.emit(f"Playing {what}")
                return f"playing {what}"
        # not in the library: find it in Apple Music and open it there
        found = None
        genre = music.norm(step["query"]).removeprefix("some ").strip()
        if req.get("kind") == "any" and genre in music.GENRES:  # "play some jazz" with no jazz in the library
            found = await asyncio.to_thread(music.catalog_search, f"best of {genre}", "album")
        if not found and req.get("kind") in ("any", "artist") and not re.search(
                r"\b(?:chill|relaxing|calm|lofi|study|sleep|workout|gym|hype|party|happy|sad|upbeat|music|songs|vibes)\b",
                step["query"], re.I):  # "play Drake": an artist's name -> all their songs
            who = req.get("artist") or step["query"]
            art = await asyncio.to_thread(music.catalog_search, who, "musicArtist", who)
            if art and music.score(who, art["name"]) >= 0.92:
                played = await self._artist_from_apple_music(art["name"], art)
                if played:
                    return played
                found = art
        if not found:
            found = await asyncio.to_thread(music.catalog_search, pick.get("term") or step["query"],
                                            pick.get("entity", "song"), pick.get("want", ""), pick.get("by", ""))
        if found and found["url"]:
            await asyncio.to_thread(subprocess.run, ["open", found["url"]])
            try:
                pressed = await asyncio.to_thread(music.play_opened_page, found["name"], found.get("kind") == "song",
                                                    15.0, found["url"])
            except Exception as exc:  # noqa: BLE001
                log.warning("couldn't start it in Music: %s", exc)
                pressed = False
            label = found["name"] + (f" by {found['by']}" if found.get("by") else "")
            if pressed:
                self.app.bridge.narrate.emit(f"Playing {label} from Apple Music")
                return f"{label} wasn't in the library, so it's playing from Apple Music"
            await self._point("Play", f"{label} is open in Apple Music: press Play", fallback_center=False)
            return f"{label} isn't in the library; opened it in Apple Music (press Play there)"
        import urllib.parse

        url = "music://music.apple.com/search?term=" + urllib.parse.quote(step["query"])
        await asyncio.to_thread(subprocess.run, ["open", url])
        self.app.bridge.narrate.emit(f"Couldn't find \u201c{step['query']}\u201d in your library. I searched Apple Music.")
        return "not in the library; opened Apple Music search for it"

    async def _artist_from_apple_music(self, name: str, art: dict | None = None) -> str | None:
        """All of an artist's top songs from Apple Music, shuffled (not just the few the artist page's Play button
        plays). None if it couldn't start."""
        from . import music

        if art is None:
            art = await asyncio.to_thread(music.catalog_search, name, "musicArtist", name)
            if not art or music.score(name, art["name"]) < 0.85:
                return None
        await asyncio.to_thread(subprocess.run, ["open", art["url"]])
        try:
            ok = await asyncio.to_thread(music.play_artist_shuffled, art["name"], art["url"])
        except Exception as exc:  # noqa: BLE001
            log.warning("artist shuffle failed: %s", exc)
            ok = False
        if not ok:
            return None
        self.app.bridge.narrate.emit(f"Shuffling {art['name']}")
        return f"shuffling all of {art['name']}'s top songs from Apple Music"

    async def _play_spotify(self, step: dict) -> str:
        """Spotify: open its search for what was asked and press Play on the top result (Spotify doesn't let other
        apps search and play directly). If pressing Play doesn't work, Roxxe points at it."""
        import urllib.parse

        what = step.get("query") or ""
        term = " ".join(x for x in (step.get("song"), step.get("artist")) if x) or step.get("name") or what
        self.app.settings.set("music_app", "spotify")  # "play X" uses Spotify from now on (say "on apple music" to switch)
        await asyncio.to_thread(subprocess.run, ["open", "spotify:search:" + urllib.parse.quote(term)])
        script = r'''
tell application "System Events"
    tell process "Spotify"
        repeat 10 times
            try
                set bs to (every button of entire contents of front window whose description contains "Play")
                if bs is not {} then
                    click item 1 of bs
                    return "ok"
                end if
            end try
            delay 0.5
        end repeat
    end tell
end tell
return "no"'''
        try:
            pressed = (await self._script(script, timeout=25)) == "ok"
        except Exception:  # noqa: BLE001
            pressed = False
        if pressed:
            self.app.bridge.narrate.emit(f"Playing {what} on Spotify")
            return f"playing {what} on Spotify"
        await self._point("Play", f"{what} is ready in Spotify: press Play", fallback_center=False)
        return f"opened {what} in Spotify (press Play there)"

    async def new_note(self, step: dict) -> str:
        """A new note in Apple Notes with an optional title and text. The words are handed to Notes as
        data (never pasted into the script), so any quotes, symbols or long paragraphs work. If Notes
        won't take it, Roxxe makes a new note and pastes the text in instead."""
        if sys.platform != "darwin":
            raise SkillError("Notes is Mac-only.")
        import html

        title = (step.get("title") or "").strip()
        text = (step.get("text") or "").strip()
        await self._point("Notes", "Writing your note", fallback_center=True)
        parts = []
        if title:
            parts.append(f"<div><h1>{html.escape(title)}</h1></div>")
        for para in [p.strip() for p in text.split("\n") if p.strip()]:
            parts.append(f"<div>{html.escape(para)}</div>")
            parts.append("<div><br></div>")
        body = "".join(parts) or "<div><br></div>"
        script = """
on run argv
    set b to item 1 of argv
    tell application "Notes"
        activate
        try
            set n to make new note at folder 1 of default account with properties {body:b}
        on error
            set n to make new note with properties {body:b}
        end try
        show n
        return id of n
    end tell
end run"""
        try:
            r = await asyncio.to_thread(subprocess.run, ["osascript", "-", body], input=script,
                                        capture_output=True, text=True, timeout=40)
            if r.returncode != 0:
                err = r.stderr.strip()
                if "-1743" in err or "Not authorized" in err:
                    raise SkillError("macOS hasn't let Roxxe control Notes yet. Open System Settings > Privacy & "
                                     "Security > Automation, turn on Notes under Roxxe, then try again.")
                raise SkillError(err or "Notes didn't respond.")
        except (SkillError, subprocess.TimeoutExpired) as exc:
            if "Automation" in str(exc):
                raise
            log.warning("Notes scripting failed (%s); making the note by hand", exc)
            await self._note_by_hand(title, text)
        self.app.bridge.narrate.emit("Done: your note is open in Notes")
        return f"made a note{f' titled {title}' if title else ''}" + (f": {text[:80]}" if text else "")

    async def _note_by_hand(self, title: str, text: str) -> None:
        """Fallback: open Notes, press Cmd+N, paste the words (like a person would)."""
        from . import macinput

        await asyncio.to_thread(subprocess.run, ["open", "-a", "Notes"], capture_output=True)
        await asyncio.sleep(1.5)
        await asyncio.to_thread(macinput.press, "cmd+n")
        await asyncio.sleep(0.8)
        words = (title + "\n\n" if title else "") + text
        if words.strip():
            await asyncio.to_thread(macinput.paste_text, words)

    async def type_text(self, step: dict) -> str:
        if step.get("doc_pid"):  # homework: the document's app in front, cursor after "Answers:" (or at the end)
            from . import docs

            await asyncio.to_thread(docs.bring_forward_and_place, int(step["doc_pid"]))
        res = await self.app.actions.type_text({"text": step["text"], "risk": "change", "task_id": "skill-task"},
                                               confirmed=True)
        return res.get("status", "typed")


NEVER_QUIT = {"finder", "roxxe", "click", "python", "zoom.us", "facetime", "microsoft teams", "webex", "loginwindow",
              "system settings", "activity monitor", "terminal"}


def idle_apps(app, minutes: int = 60) -> list[str]:
    """Open apps not in front for `minutes` (from the brain's notes), never system/call apps or what's playing music."""
    if sys.platform != "darwin":
        return []
    from AppKit import NSApplicationActivationPolicyRegular, NSWorkspace

    last = getattr(getattr(app, "brain", None), "last_used", {}) or {}
    started = getattr(getattr(app, "brain", None), "started_at", time.time())
    now = time.time()
    out = []
    for a in NSWorkspace.sharedWorkspace().runningApplications():
        if a.activationPolicy() != NSApplicationActivationPolicyRegular:
            continue
        name = str(a.localizedName() or "")
        if not name or name.lower() in NEVER_QUIT:
            continue
        seen = last.get(name, started)
        if now - seen >= minutes * 60:
            out.append(name)
    playing = getattr(app, "music_app_playing", None)
    return [n for n in out if n != playing]
