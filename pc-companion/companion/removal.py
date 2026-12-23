"""Take Roxxe off this computer from inside Roxxe (the setup window's "Leave" page).

Windows runs Roxxe's own uninstaller, a Mac moves the app to the Trash, Linux asks for the password and removes the package.
What Roxxe saved goes too only if setup was never finished (then there's nothing of yours in it yet). Ollama, the free AI engine,
is its own program and stays: other programs may use it.
"""
from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

MARK = "remove-my-data"  # the Windows uninstaller deletes Roxxe's folder when this file is in it


def can_remove() -> bool:
    if not getattr(sys, "frozen", False):
        return False
    if sys.platform == "win32":
        return (Path(sys.executable).parent / "unins000.exe").exists()
    if sys.platform == "darwin":
        from .updater import bundle

        b = bundle()
        return b is not None and os.access(b.parent, os.W_OK)
    return Path(sys.executable).resolve().is_relative_to("/opt/roxxe")


def mac_script(pid: int, app: Path, data: Path | None, trash: Path) -> list[str]:
    """Waits until Roxxe has closed, then moves things to the Trash (paths are passed along, never pasted into the script)."""
    stamp = time.strftime("%H.%M.%S")
    sh = ('while kill -0 "$1" 2>/dev/null; do sleep 0.3; done; mv "$2" "$4/Roxxe $5.app"; '
          'if [ -n "$3" ]; then mv "$3" "$4/Roxxe data $5"; fi')
    return ["/bin/sh", "-c", sh, "sh", str(pid), str(app), str(data or ""), str(trash), stamp]


def start(data_dir: Path, with_data: bool) -> None:
    """Start the removal; Roxxe must close right after."""
    if sys.platform == "win32":
        if with_data:
            (data_dir / MARK).write_text("")
        subprocess.Popen([str(Path(sys.executable).parent / "unins000.exe"), "/SILENT", "/NORESTART"],
                         cwd=os.environ.get("TEMP") or None)
    elif sys.platform == "darwin":
        from .updater import bundle

        subprocess.Popen(mac_script(os.getpid(), bundle(), data_dir if with_data else None, Path.home() / ".Trash"),
                         start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        from . import linsys

        if subprocess.run(["pkexec", "apt-get", "remove", "-y", "roxxe"], env=linsys.clean_env(), capture_output=True).returncode:
            raise RuntimeError("Roxxe wasn't removed. You can also remove it in your software app.")
        if with_data:
            subprocess.run(["gio", "trash", str(data_dir)], env=linsys.clean_env(), capture_output=True)
