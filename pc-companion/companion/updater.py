"""Software Update, inside Roxxe.

Roxxe looks for a newer build on its releases page (github.com/biggjaxs/click/releases) once a day, and whenever you
press "Check for updates" in Settings > Software Update. A build counts as newer when it was published after the one
you're running was made (local builds have no build number, so the date decides). It never downloads or installs on its
own: you press "Update now", it downloads Roxxe-Intel.dmg (Roxxe-AppleSilicon.dmg on M-series Macs), checks it, puts the new Roxxe in Applications and restarts.
The new Roxxe then signs itself with this Mac's own key, so your Mac permissions carry over (selfsign.py).

Windows and Linux have their own files on pre-releases ("windows-N", "linux-N"). The download must match the checksum on the
releases page. Windows runs Roxxe's own setup, which closes Roxxe, replaces it and opens it again. Linux asks for the
computer's password (the system's own window) and installs the package.

Only the address of the releases page is asked for: nothing about you or your Mac is sent.
"""
from __future__ import annotations

import hashlib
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
ALL = "https://api.github.com/repos/biggjaxs/click/releases?per_page=100"
APPLE_ASSET = "Roxxe-AppleSilicon.dmg"
EARLY = {"apple": APPLE_ASSET, "windows": "Roxxe-Windows-Setup.exe", "linux": "Roxxe-Linux.deb"}  # the start of the tag, and its file
STAMP = "roxxe-build.json"  # Windows and Linux: which build this is (written by packaging/*.spec)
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


def _certs():
    """The security certificates inside Roxxe. Python looks for them where it was on the computer that BUILT the app, which
    customers' computers don't have: the check then said "Couldn't reach the update page"."""
    import ssl

    import certifi

    return ssl.create_default_context(cafile=certifi.where())


def early_kind() -> str:
    """Whose files this Roxxe updates from: "apple", "windows" or "linux" ("" = an Intel Mac, the normal releases)."""
    return "windows" if sys.platform == "win32" else "linux" if sys.platform == "linux" else "apple" if m_series() else ""


def installed() -> bool:
    """This is an installed Roxxe that can be replaced by a newer one (not the source code, not a copy somewhere else)."""
    if sys.platform == "darwin":
        return bundle() is not None and str(bundle()).startswith("/Applications/")
    if not getattr(sys, "frozen", False):
        return False
    exe = Path(sys.executable).resolve()
    return (exe.parent / "unins000.exe").exists() if sys.platform == "win32" else exe.is_relative_to("/opt/roxxe")


def this_build() -> dict:
    """{"version", "build" (CI run number, 0 for a local build), "built" (when it was made)}."""
    from . import __version__

    out = {"version": __version__, "build": 0, "built": 0.0}
    b = bundle()
    if b is None:
        try:
            out.update({k: v for k, v in json.loads((Path(sys._MEIPASS) / STAMP).read_text()).items() if k in ("build", "built")})
        except Exception:  # noqa: BLE001 - the source code, or a build from before the stamp
            pass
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


def _tag(kind: str) -> str:
    # (the two Mac versions are numbered together, so an M-series Mac also takes a normal release that has its file)
    return r"(?:build|apple)-(\d+)$" if kind == "apple" else rf"{kind or 'build'}-(\d+)$"


def newest_early(releases: list, kind: str) -> dict:
    """The newest release that has this kind's file, or {}."""
    ok = [(int(m[1]), r) for r in releases if not r.get("draft") and (m := re.match(_tag(kind), r.get("tag_name") or ""))
          and any(a.get("name") == EARLY[kind] for a in r.get("assets") or [])]
    return max(ok, key=lambda x: x[0])[1] if ok else {}


def newer(release: dict, me: dict, kind: str = "") -> bool:
    m = re.match(_tag(kind), release.get("tag_name") or "")
    if not m or release.get("draft") or (release.get("prerelease") and not kind):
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
                "can_install": installed(), "os": {"win32": "windows", "darwin": "mac"}.get(sys.platform, "linux")}

    def maybe_check(self) -> None:
        """Daily, in the background (if Check automatically is on)."""
        if not self.auto() or not (installed() or bundle()):
            return
        if time.time() - float(self.settings.get("update_last_check") or 0) < CHECK_EVERY_S:
            return
        threading.Thread(target=self.check, name="roxxe-update-check", daemon=True).start()

    def check(self) -> dict:
        with self._lock:
            if self.state.get("state") in ("downloading", "installing"):
                return self.view()
            self.state = {"state": "checking"}
        try:
            kind = early_kind()
            req = urllib.request.Request(ALL if kind else LATEST, headers={"User-Agent": UA, "Accept": "application/vnd.github+json"})
            with urllib.request.urlopen(req, timeout=15, context=_certs()) as r:
                rel = json.loads(r.read())
            rel = newest_early(rel, kind) if kind else rel
        except Exception as exc:  # noqa: BLE001
            self.state = {"state": "error", "error": "Couldn't reach the update page. Are you online?"}
            log.info("update check failed: %s", exc)
            return self.view()
        self.settings.set("update_last_check", time.time())
        asset = next((a for a in rel.get("assets") or [] if a.get("name") == EARLY.get(kind, ASSET)), None)
        me = this_build()
        if asset and newer(rel, me, kind):
            self.state = {"state": "available", "tag": rel.get("tag_name"), "name": rel.get("name") or rel.get("tag_name"),
                          "published": _published(rel.get("published_at") or ""), "size": asset.get("size") or 0,
                          "url": asset.get("browser_download_url"),
                          "sha256": str(asset.get("digest") or "").removeprefix("sha256:"), "notes": (rel.get("body") or "")[:2000]}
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
        if not installed():
            return {**self.view(), "error": "Roxxe can only update itself when it's in your Applications folder." if sys.platform == "darwin"
                    else "This copy of Roxxe wasn't installed with its setup file, so it can't update itself."}
        self.state = {**st, "state": "downloading", "pct": 0}
        threading.Thread(target=self._install, args=(st, bundle(), quit_fn), name="roxxe-update", daemon=True).start()
        return self.view()

    def _install(self, st: dict, me: Path | None, quit_fn) -> None:
        work = Path(tempfile.mkdtemp(prefix="roxxe-update-"))
        dmg = work / EARLY.get(early_kind(), ASSET)
        mount = work / "mnt"
        try:
            req = urllib.request.Request(st["url"], headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=60, context=_certs()) as r, open(dmg, "wb") as f:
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
            if (st.get("sha256") or sys.platform != "darwin") and _sha256(dmg) != st.get("sha256"):
                raise RuntimeError("The download came out damaged. Try again.")
            self.state = {**st, "state": "installing", "pct": 100}
            if sys.platform != "darwin":
                (self._start_windows if sys.platform == "win32" else self._run_linux)(dmg)
                self.state = {**st, "state": "restarting"}
                self.settings.set("update_installed_from", this_build().get("version"))
                quit_fn()
                return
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
            self.state = {**st, "state": "available", "error": f"The update didn't install: {exc}"[:300]}
            shutil.rmtree(work, ignore_errors=True)

    def _start_windows(self, setup: Path) -> None:
        subprocess.Popen(windows_command(setup), env=fresh_env())  # (it closes this Roxxe, and opens the new one when it's done)

    def _run_linux(self, deb: Path) -> None:
        from .linsys import clean_env

        r = subprocess.run(["pkexec", *linux_command(deb)], env=clean_env(), capture_output=True, text=True)
        if r.returncode in (126, 127):  # the password window was closed, or this desktop has none
            raise RuntimeError("Linux didn't get your password. Try again, or get the new version from roxxe.online.")
        if r.returncode:
            log.warning("apt: %s", (r.stderr or r.stdout)[-800:])
            raise RuntimeError("Linux couldn't install it. Another update may be running: wait a minute, then try again.")
        subprocess.Popen(reopen_command(os.getpid(), Path(sys.executable), deb.parent), env=fresh_env(), start_new_session=True,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _sha256(file: Path) -> str:
    h = hashlib.sha256()
    with file.open("rb") as f:
        for part in iter(lambda: f.read(1 << 20), b""):
            h.update(part)
    return h.hexdigest()


def fresh_env() -> dict:
    """For starting the new Roxxe: nothing left over from this one."""
    from .linsys import clean_env

    env = clean_env() if sys.platform == "linux" else dict(os.environ)
    return {**env, "PYINSTALLER_RESET_ENVIRONMENT": "1"}


def windows_command(setup: Path) -> list[str]:
    """Shows only a progress bar. RELAUNCH is Roxxe's own (packaging/windows/Roxxe.iss): open it again afterwards."""
    return [str(setup), "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/RELAUNCH=1"]


def linux_command(deb: Path) -> list[str]:
    return ["apt-get", "install", "-y", "--reinstall", str(deb)]


def reopen_command(pid: int, exe: Path, work: Path) -> list[str]:
    """Wait until this Roxxe has closed, tidy up the download, open the new one (paths are passed along, never pasted in)."""
    return ["/bin/sh", "-c", 'while kill -0 "$1" 2>/dev/null; do sleep 0.3; done; rm -rf "$3"; exec "$2"', "sh", str(pid), str(exe), str(work)]
