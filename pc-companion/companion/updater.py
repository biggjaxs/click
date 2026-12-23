"""Software Update, inside Roxxe.

Roxxe looks for a newer build on its releases page (github.com/biggjaxs/click/releases) once a day, and whenever you
press "Check for updates" in Settings > Software Update. A build counts as newer when it was published after the one
you're running was made (local builds have no build number, so the date decides). It never downloads or installs on its
own: you press "Update now", it downloads Roxxe-Intel.dmg (Roxxe-AppleSilicon.dmg on M-series Macs), checks it, puts the new Roxxe in Applications and restarts.
The new Roxxe then signs itself with this Mac's own key, so your Mac permissions carry over (selfsign.py).

Only the address of the releases page is asked for: nothing about you or your Mac is sent.
"""
from __future__ import annotations

import json
import logging
import os
import plistlib
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from datetime import datetime
from pathlib import Path

log = logging.getLogger("click.update")
LATEST = "https://api.github.com/repos/biggjaxs/click/releases/latest"
ASSET = "Roxxe-Intel.dmg"
# M-series Macs have their own file. While that version is an early test it's on pre-releases ("apple-N"), so look through the list.
ALL = "https://api.github.com/repos/biggjaxs/click/releases?per_page=40"
APPLE_ASSET = "Roxxe-AppleSilicon.dmg"
CHECK_EVERY_S = 24 * 3600
UA = "Roxxe-updater"


def bundle() -> Path | None:
    if sys.platform != "darwin" or not getattr(sys, "frozen", False):
        return None
    exe = Path(sys.executable).resolve()
    for parent in exe.parents:
        if parent.suffix == ".app":
            return parent
    return None


def this_build() -> dict:
    """{"version", "build" (CI run number, 0 for a local build), "built" (when it was made)}."""
    from . import __version__

    out = {"version": __version__, "build": 0, "built": 0.0}
    b = bundle()
    if b is None:
        return out
    try:
        info = plistlib.loads((b / "Contents/Info.plist").read_bytes())
        out["build"] = int(str(info.get("CFBundleVersion", "0")).rsplit(".", 1)[-1] or 0)
        out["built"] = float(info.get("RoxxeBuilt") or 0)
    except Exception:  # noqa: BLE001
        pass
    if not out["built"]:
        try:  # older builds: when the app's resources were made
            out["built"] = (b / "Contents/Info.plist").stat().st_mtime
        except OSError:
            pass
    return out


def _published(s: str) -> float:
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()
    except Exception:  # noqa: BLE001
        return 0.0


def m_series() -> bool:
    """This Roxxe is the M-series one. (The Intel one never becomes it by itself, or the other way round.)"""
    import platform

    return sys.platform == "darwin" and platform.machine() == "arm64"


def newest_apple(releases: list) -> dict:
    """The newest release that has the M-series file, or {}."""
    ok = [(int(m[1]), r) for r in releases if not r.get("draft")
          and (m := re.match(r"(?:build|apple)-(\d+)$", r.get("tag_name") or ""))
          and any(a.get("name") == APPLE_ASSET for a in r.get("assets") or [])]
    return max(ok, key=lambda x: x[0])[1] if ok else {}


def newer(release: dict, me: dict, apple: bool = False) -> bool:
    m = re.match(r"(?:build|apple)-(\d+)$" if apple else r"build-(\d+)$", release.get("tag_name") or "")
    if not m or release.get("draft") or (release.get("prerelease") and not apple):
        return False
    n = int(m.group(1))
    if me.get("build"):
        return n > me["build"]
    return _published(release.get("published_at") or "") > (me.get("built") or 0) + 3600


class Updater:
    def __init__(self, settings, notify=None):
        self.settings = settings
        self.notify = notify or (lambda *_: None)
        self.state: dict = {"state": "idle"}
        self._lock = threading.Lock()

    # ------------------------------------------------------------------------------------------------- checking
    def auto(self) -> bool:
        return bool(self.settings.get("auto_update_check", True))

    def view(self) -> dict:
        me = this_build()
        last = self.settings.get("update_last_check") or 0
        return {**self.state, "current": me, "auto": self.auto(), "last_check": last,
                "can_install": bundle() is not None and str(bundle()).startswith("/Applications/")}

    def maybe_check(self) -> None:
        """Daily, in the background (if Check automatically is on)."""
        if not self.auto() or bundle() is None:
            return
        if time.time() - float(self.settings.get("update_last_check") or 0) < CHECK_EVERY_S:
            return
        threading.Thread(target=self.check, name="roxxe-update-check", daemon=True).start()

    def check(self) -> dict:
        with self._lock:
            if self.state.get("state") in ("downloading", "installing"):
                return self.view()
            if sys.platform in ("win32", "linux"):  # (the releases page's newest is the Mac app)
                self.state = {"state": "error", "error": "This early version doesn't update itself yet. The newest one is at roxxe.online."}
                return self.view()
            self.state = {"state": "checking"}
        try:
            apple = m_series()
            req = urllib.request.Request(ALL if apple else LATEST, headers={"User-Agent": UA, "Accept": "application/vnd.github+json"})
            with urllib.request.urlopen(req, timeout=15) as r:
                rel = json.loads(r.read())
            rel = newest_apple(rel) if apple else rel
        except Exception as exc:  # noqa: BLE001
            self.state = {"state": "error", "error": "Couldn't reach the update page. Are you online?"}
            log.info("update check failed: %s", exc)
            return self.view()
        self.settings.set("update_last_check", time.time())
        asset = next((a for a in rel.get("assets") or [] if a.get("name") == (APPLE_ASSET if apple else ASSET)), None)
        me = this_build()
        if asset and newer(rel, me, apple):
            self.state = {"state": "available", "tag": rel.get("tag_name"), "name": rel.get("name") or rel.get("tag_name"),
                          "published": _published(rel.get("published_at") or ""), "size": asset.get("size") or 0,
                          "url": asset.get("browser_download_url"), "notes": (rel.get("body") or "")[:2000]}
            if self.settings.get("update_told") != rel.get("tag_name"):
                self.settings.set("update_told", rel.get("tag_name"))
                self.notify("A new version of Roxxe is ready. Open Settings \u203a Software Update to install it.")
        else:
            self.state = {"state": "current"}
        return self.view()

    # ----------------------------------------------------------------------------------------------- installing
    def install(self, quit_fn) -> dict:
        """Download, check and swap in the new Roxxe, then restart. Runs in the background; view() shows progress."""
        st = dict(self.state)
        if st.get("state") != "available" or not st.get("url"):
            return {**self.view(), "error": "There's no update ready. Press Check for updates first."}
        me = bundle()
        if me is None or not str(me).startswith("/Applications/"):
            return {**self.view(), "error": "Roxxe can only update itself when it's in your Applications folder."}
        self.state = {**st, "state": "downloading", "pct": 0}
        threading.Thread(target=self._install, args=(st, me, quit_fn), name="roxxe-update", daemon=True).start()
        return self.view()

    def _install(self, st: dict, me: Path, quit_fn) -> None:
        work = Path(tempfile.mkdtemp(prefix="roxxe-update-"))
        dmg = work / ASSET
        mount = work / "mnt"
        try:
            req = urllib.request.Request(st["url"], headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=60) as r, open(dmg, "wb") as f:
                total = int(r.headers.get("Content-Length") or st.get("size") or 0)
                got = 0
                while True:
                    chunk = r.read(1 << 20)
                    if not chunk:
                        break
                    f.write(chunk)
                    got += len(chunk)
                    if total:
                        self.state = {**st, "state": "downloading", "pct": int(100 * got / total)}
            if st.get("size") and dmg.stat().st_size != st["size"]:
                raise RuntimeError("The download was incomplete. Try again.")
            self.state = {**st, "state": "installing", "pct": 100}
            mount.mkdir()
            subprocess.run(["hdiutil", "attach", "-nobrowse", "-readonly", "-noautoopen", "-mountpoint", str(mount), str(dmg)],
                           check=True, capture_output=True, timeout=180)
            try:
                src = next(mount.glob("*.app"), None)
                if src is None:
                    raise RuntimeError("The download didn't have Roxxe in it.")
                info = plistlib.loads((src / "Contents/Info.plist").read_bytes())
                if info.get("CFBundleIdentifier") != "app.roxxe.assistant":
                    raise RuntimeError("The download isn't Roxxe.")
                staged = me.parent / ".Roxxe-update.app"
                if staged.exists():
                    subprocess.run(["chmod", "-R", "u+w", str(staged)], capture_output=True)
                    shutil.rmtree(staged, ignore_errors=True)
                subprocess.run(["ditto", str(src), str(staged)], check=True, capture_output=True, timeout=600)
            finally:
                subprocess.run(["hdiutil", "detach", str(mount), "-force"], capture_output=True, timeout=60)
            # swap when this Roxxe has quit, then open the new one (it signs itself on first open)
            script = (f'while kill -0 {os.getpid()} 2>/dev/null; do sleep 0.3; done; '
                      f'chmod -R u+w "{me}" 2>/dev/null; rm -rf "{me}" && mv "{staged}" "{me}" && open "{me}"; '
                      f'rm -rf "{work}"')
            subprocess.Popen(["/bin/sh", "-c", script], start_new_session=True, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL)
            self.state = {**st, "state": "restarting"}
            self.settings.set("update_installed_from", this_build().get("version"))
            quit_fn()
        except Exception as exc:  # noqa: BLE001
            log.warning("update failed", exc_info=True)
            self.state = {**st, "state": "available", "error": f"The update didn't install: {exc}"[:200]}
            shutil.rmtree(work, ignore_errors=True)
