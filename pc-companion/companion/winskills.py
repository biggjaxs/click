"""What Roxxe can do on Windows and Linux (through winsys.py or linsys.py). Everything not listed here works the same as on a Mac (make a file, tidy folders, timers,
routines, lessons...) or says honestly that it only works on a Mac for now."""
from __future__ import annotations

import asyncio
import re
import urllib.parse
from pathlib import Path

from click_protocol import computer, pcreminders

from .pcsys import system as winsys
from .skills import SkillError, Skills, describe

HOME_FOLDERS = {"downloads": "Downloads", "documents": "Documents", "desktop": "Desktop", "pictures": "Pictures", "music": "Music",
                "movies": "Videos", "videos": "Videos", "home": ""}


def folder(name: str) -> Path:
    """Your real Desktop/Documents (OneDrive often moves them)."""
    sub = HOME_FOLDERS[name]
    if sub in ("Desktop", "Documents", "Pictures"):
        import os

        one = os.environ.get("OneDrive")
        if one and (Path(one) / sub).is_dir():
            return Path(one) / sub
    return Path.home() / sub if sub else Path.home()


def mailto(to: str, subject: str, text: str) -> str:
    q = urllib.parse.urlencode({"subject": subject or "", "body": (text or "").replace("\n", "\r\n")}, quote_via=urllib.parse.quote)
    return f"mailto:{urllib.parse.quote(to, safe='@,.+-_')}?{q}"


class WinSkills(Skills):
    # ---- opening and closing ------------------------------------------------------------------------------------------
    async def open_app(self, step: dict) -> str:
        name = winsys.app_name(step["app"])
        if name == "File Explorer":
            return await self.open_folder({"folder": "home"})
        opened = await asyncio.to_thread(winsys.open_app, step["app"])
        if not opened:
            f = await asyncio.to_thread(self._find_file, step["app"])
            if f:  # "open my resume": it's a file, not an app
                return await self.open_file({"query": step["app"], "path": f})
            raise SkillError(f"I couldn't find an app called {name} on this computer.")
        await asyncio.sleep(1.2)
        await self._point_at_front_window(f"{opened} is open")
        return f"opened {opened}"

    async def app_search(self, step: dict) -> str:
        q = str(step.get("query") or "").strip()[:80]
        if step.get("app") != "App Store" or not q:
            raise SkillError("I can only search the app store inside an app on this computer for now.")
        if not await asyncio.to_thread(winsys.search_store, q):
            raise SkillError("I couldn't find this computer's app store.")
        await asyncio.sleep(1.2)
        return describe(step).lower()

    async def keys(self, step: dict) -> str:
        """New tab, copy, save, minimize...: this computer's own keys for it, in the app that's in front."""
        from . import actions
        from .safety import is_blocked

        await asyncio.sleep(0.3)
        aw = await asyncio.to_thread(self.app.platform.active_window)
        if aw and is_blocked(aw.title, aw.app, self.app.settings.get("blocklist") or []):
            raise SkillError("That app is on the private list (passwords, banking), so I don't press keys there.")
        combo = computer.keys_here(step["keys"], aw.app if aw else "", step.get("what") or "")
        if not combo or (combo == "alt+f4" and not aw):  # (Alt + F4 with no window open asks to shut the computer down)
            raise SkillError("There's no shortcut for that here.")
        try:
            await asyncio.to_thread(actions.press_combo, combo)
        except (OSError, actions.ActionError) as exc:
            raise SkillError(f"{exc}.".replace("..", ".")) from exc
        self.app.bridge.narrate.emit(describe(step))
        return describe(step).lower()

    async def show_app(self, step: dict) -> str:
        from .skills import best_app

        path = best_app(step["app"], await asyncio.to_thread(winsys.installed_apps))
        if not path:
            raise SkillError(f"I couldn't find an app called {step['app']} on this computer.")
        await asyncio.to_thread(winsys.reveal, path)
        await asyncio.sleep(1.0)
        await self._point_at_front_window(f"{step['app']} is picked out here")
        return f"showed where {step['app']} is"

    async def quit_app(self, step: dict) -> str:
        name = winsys.app_name(step["app"])
        wins = winsys.windows_of(step["app"], await asyncio.to_thread(self.app.platform.list_windows))
        if not wins:
            raise SkillError(f"{name} doesn't look open.")
        await asyncio.to_thread(winsys.close_windows, wins)
        return f"closed {name}" + (" (it may ask about unsaved work)" if len(wins) == 1 else f" ({len(wins)} windows)")

    async def open_settings(self, step: dict) -> str:
        pane = step.get("pane") or ""
        try:
            known = await asyncio.to_thread(winsys.open_settings, pane)
        except OSError as exc:
            raise SkillError(f"{exc}.") from exc
        await asyncio.sleep(1.2)
        await self._point_at_front_window(f"Here's {pane}" if known else "Settings is open")
        return f"opened {pane} settings" if known else "opened Settings"

    async def open_url(self, step: dict) -> str:
        try:
            await asyncio.to_thread(winsys.open_url, step.get("url", ""))
        except ValueError as exc:
            raise SkillError("That doesn't look like a web address.") from exc
        await asyncio.sleep(1.0)
        return describe(step).lower()

    async def open_file(self, step: dict) -> str:
        q = step.get("query", "")
        path = step.get("path") or await asyncio.to_thread(self._find_file, q)
        if not path:
            raise SkillError(f"I couldn't find a file called \u201c{q}\u201d in your Documents, Desktop, Downloads or Pictures.")
        name = Path(path).name
        if winsys.runs_code(path) and not Path(path).is_dir():
            await asyncio.to_thread(winsys.reveal, path)
            return f"found {name}, but it's a program, not a document. I showed you where it is: open it yourself only if you trust it"
        try:
            await asyncio.to_thread(winsys.open_path, path)
        except (OSError, ValueError) as exc:
            raise SkillError(f"I couldn't open {name}: {exc}") from exc
        await asyncio.sleep(1.2)
        await self._point_at_front_window(f"Opened {name}")
        return f"opened {path}"

    async def open_folder(self, step: dict) -> str:
        key = str(step.get("folder") or "").lower().strip()
        if key not in HOME_FOLDERS:
            raise SkillError("I can open Downloads, Documents, Desktop, Pictures, Music, Videos or your home folder.")
        await asyncio.to_thread(winsys.open_path, str(folder(key)))
        return f"opened {HOME_FOLDERS[key] or 'your home folder'}"

    async def make_folder(self, step: dict) -> str:
        where = str(step.get("where") or "Desktop").lower()
        where = where if where in ("desktop", "documents", "downloads") else "desktop"
        name = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "-", str(step.get("name") or "New Folder")).strip(" .")[:80] or "New Folder"
        if re.fullmatch(r"(con|prn|aux|nul|com\d|lpt\d)", name.split(".")[0].strip(), re.I):  # names Windows keeps for itself
            name = "Folder " + name
        base, path, n = folder(where), folder(where) / name, 2
        while path.exists():
            path = base / f"{name} {n}"
            n += 1
        path.mkdir()
        await asyncio.to_thread(winsys.reveal, str(path))
        return f"made the folder \u201c{path.name}\u201d in {where.title()}"

    async def make_file(self, step: dict) -> str:
        said = await super().make_file({**step, "app": None})
        m = re.match(r"(?:made|saved) (.+?) in Documents/Roxxe", said)
        if step.get("open") is not False and m:
            path = Path.home() / "Documents" / "Roxxe" / m[1]
            if path.exists() and not winsys.runs_code(str(path)):
                await asyncio.to_thread(winsys.open_path, str(path))
        return said

    # ---- sound, looks, the computer itself --------------------------------------------------------------------------------
    async def _undo_for(self, step: dict) -> dict | None:
        k = step.get("skill")
        if k == "volume":
            level, muted = await asyncio.to_thread(winsys.get_volume)
            return {"skill": "volume", "action": "mute" if muted else "set", "level": level}
        if k == "dark_mode":
            return {"skill": "dark_mode", "on": await asyncio.to_thread(winsys.dark_mode_on)}
        if k in ("new_note", "email_draft"):
            return {"cant": "the note is a file in Documents/Roxxe: delete it there" if k == "new_note" else
                    "the email isn't sent: close it in your mail app"}
        return await super()._undo_for(step)

    async def volume(self, step: dict) -> str:
        a = step.get("action")
        try:
            if a in ("mute", "unmute"):
                await asyncio.to_thread(winsys.set_volume, None, a == "mute")
            else:
                cur, _ = await asyncio.to_thread(winsys.get_volume)
                level = {"up": cur + 15, "down": cur - 15}.get(a)
                if level is None:
                    level = int(step["level"]) if step.get("level") is not None else cur
                await asyncio.to_thread(winsys.set_volume, level, False)
        except Exception as exc:  # noqa: BLE001 - no speakers connected, usually
            raise SkillError("I couldn't change the volume. Are speakers or headphones connected?") from exc
        self.app.bridge.narrate.emit(describe(step))
        return describe(step).lower()

    async def music_control(self, step: dict) -> str:
        vk = winsys.MEDIA.get(step.get("action"))
        if not vk:
            raise SkillError("I can play, pause, or skip to the next or previous song here.")
        try:
            await asyncio.to_thread(winsys.tap, vk)  # the play/pause key: it goes to whatever is playing (Spotify, a browser...)
        except OSError as exc:
            raise SkillError("I couldn't find anything playing. Open your music first.") from exc
        self.app.bridge.narrate.emit(describe(step))
        return describe(step).lower()

    async def play_music(self, step: dict) -> str:
        what = " ".join(str(step.get(k) or "") for k in ("query", "song", "album", "playlist", "artist")).strip()
        if not what:
            return await self.music_control({"skill": "music_control", "action": "play"})
        await asyncio.to_thread(winsys.open_url, "https://open.spotify.com/search/" + urllib.parse.quote(what))
        return f"opened Spotify's results for {what}: press play on the one you want"

    async def dark_mode(self, step: dict) -> str:
        try:
            await asyncio.to_thread(winsys.set_dark_mode, bool(step.get("on")))
        except OSError as exc:
            raise SkillError(f"I couldn't change that: {exc}.") from exc
        self.app.bridge.narrate.emit(describe(step))
        return describe(step).lower()

    async def lock_screen(self, step: dict) -> str:
        await asyncio.to_thread(winsys.lock)
        return "locked the screen"

    async def sleep(self, step: dict) -> str:
        self.app.bridge.narrate.emit("Good night!")
        await asyncio.sleep(1.0)
        await asyncio.to_thread(winsys.sleep)
        return "put the computer to sleep"

    async def empty_trash(self, step: dict) -> str:
        try:
            await asyncio.to_thread(winsys.empty_bin)
        except OSError as exc:
            raise SkillError(str(exc)) from exc
        return "emptied the Trash" if winsys.NAME == "Linux" else "emptied the Recycle Bin"

    async def screenshot(self, step: dict) -> str:
        import datetime as dt

        if not winsys.can_see_screen():
            raise SkillError("This Linux session (Wayland) doesn't let apps take screenshots. Press the Print Screen key instead.")
        folder("desktop").mkdir(parents=True, exist_ok=True)
        path = folder("desktop") / f"Screenshot {dt.datetime.now():%Y-%m-%d at %H.%M.%S}.png"

        def grab():
            import mss
            import mss.tools

            with mss.mss() as m:
                shot = m.grab(m.monitors[1])
                mss.tools.to_png(shot.rgb, shot.size, output=str(path))
        await asyncio.to_thread(grab)
        self.app.bridge.narrate.emit("Screenshot saved to your Desktop")
        return f"saved a screenshot to {path}"

    # ---- notes and email ----------------------------------------------------------------------------------------------------
    async def new_note(self, step: dict) -> str:
        title, text = (step.get("title") or "").strip(), (step.get("text") or "").strip()
        name = re.sub(r"[^\w\s-]", "", title or " ".join(text.split()[:6])).strip()[:60] or "Note"
        await self.make_file({"name": f"{name}.txt", "text": (title + "\n\n" if title else "") + text})
        return f"made a note{f' titled {title}' if title else ''} and opened it (it's in Documents/Roxxe)"

    async def email_draft(self, step: dict) -> str:
        to = step.get("to", "")
        addr = to.strip() if re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", to.strip()) else ""
        url = mailto(addr, step.get("subject", ""), step.get("text", ""))
        if len(url) > 2000:  # Windows cuts long ones off: hand the words over on the clipboard instead
            await asyncio.to_thread(winsys.set_clipboard, step.get("text", ""))
            url = mailto(addr, step.get("subject", ""), "")
            more = " The words are copied: press Ctrl+V in the email."
        else:
            more = ""
        await asyncio.to_thread(winsys.open_mail, url)
        return (f"opened an email draft{f' to {addr}' if addr else ''} (not sent)." + more
                + ("" if addr or not to else f" I don't have {to}'s address, so type it in the To: box."))

    async def reminder(self, step: dict) -> str:
        await asyncio.to_thread(pcreminders.add, step.get("text", ""), step.get("when"))
        self.app.bridge.narrate.emit(describe(step))
        return describe(step).lower()

    async def reminder_cancel(self, step: dict) -> str:
        kind = step.get("kind") or "reminder"
        what = kind if kind in ("alarm", "timer") else "reminder"
        hits = await asyncio.to_thread(pcreminders.cancel, kind, step.get("match") or "", bool(step.get("all")))
        if not hits:
            return f"I couldn't find {'an' if what == 'alarm' else 'a'} {what} to cancel"
        if len(hits) > 1:
            return f"cancelled {len(hits)} {what}s"
        return f"cancelled your {what}" + (f" \u201c{hits[0]['text']}\u201d" if what == "reminder" else "")

    async def briefing(self, payload: dict) -> dict:
        rows = await asyncio.to_thread(pcreminders.open_ones)
        return {"reminders": [pcreminders.label(r) for r in rows][:12], "no_calendar": True}

    async def send_message(self, step: dict) -> str:
        raise SkillError("Text messages work through Apple's Messages app, so they only work on a Mac.")
