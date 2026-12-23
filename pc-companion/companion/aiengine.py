"""Roxxe's AI engine (Ollama) on Windows and Linux: Roxxe brings its own small copy, starts it and closes it.

The full Ollama download is about 2 GB, nearly all of it for NVIDIA graphics cards. The part that runs on the processor is about
30 MB, so the build puts that inside Roxxe (packaging/ci/add_engine.sh, next to the program in "ai") and setup has nothing to
download for it. It has its own port, so it never gets in the way of an Ollama the person installed themselves; both use the same
folder of downloaded models. Computers with an NVIDIA card keep the full Ollama (setup.py), and so do Macs.
"""
from __future__ import annotations

import logging
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import httpx

log = logging.getLogger("click.aiengine")
DEFAULT_URL = "http://127.0.0.1:11434"
OWN_URL = "http://127.0.0.1:11436"
NAME = "RoxxeBrain.exe" if sys.platform == "win32" else "roxxe-brain"


def bundled() -> Path | None:
    if sys.platform == "darwin" or not getattr(sys, "frozen", False):
        return None
    exe = Path(sys.executable).resolve().parent / "ai" / ("" if sys.platform == "win32" else "bin") / NAME
    return exe if exe.exists() else None


def pick_url(settings, hardware: dict) -> None:
    """Use Roxxe's own engine for this run, unless there's an NVIDIA card or the person chose another address themselves."""
    if settings["ollama_url"].rstrip("/") in (DEFAULT_URL, OWN_URL):
        settings.data["ollama_url"] = OWN_URL if bundled() and hardware.get("device") != "cuda" else DEFAULT_URL


def up(url: str, timeout: float = 2) -> bool:
    try:
        return bool(httpx.get(f"{url.rstrip('/')}/api/version", timeout=timeout).json().get("version"))
    except Exception:  # noqa: BLE001
        return False


def installed() -> str | None:
    """An Ollama that's installed on this computer."""
    if sys.platform == "linux":
        from . import linsys

        return linsys.ollama_exe()
    exe = shutil.which("ollama")
    if not exe and sys.platform == "win32":  # just installed: this Roxxe doesn't know the new path yet
        p = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama" / "ollama.exe"
        exe = str(p) if p.exists() else None
    return exe


def engine_env(url: str) -> dict:
    env = dict(os.environ)
    if sys.platform == "linux":
        from .linsys import clean_env

        env = clean_env()
    # one question at a time gets the whole processor, and models stay until Roxxe rests (rest.py)
    env.update(OLLAMA_HOST=url.split("//", 1)[-1], OLLAMA_NUM_PARALLEL="1", OLLAMA_KEEP_ALIVE="45m", OLLAMA_NO_CLOUD="1")
    return env


def start(url: str) -> bool:
    """Start the engine if it isn't running. False: there's none on this computer."""
    if up(url):
        return True
    if sys.platform == "darwin":
        for app in (Path("/Applications/Ollama.app"), Path.home() / "Applications" / "Ollama.app"):
            if app.exists():
                subprocess.run(["open", "-ga", str(app)], check=False)
                return True
    own = url.rstrip("/") == OWN_URL and bundled()
    exe = str(own) if own else installed()
    if not exe:
        return False
    log.info("starting the AI engine: %s", exe)
    extra = {"creationflags": 0x08000000} if sys.platform == "win32" else {"start_new_session": True}
    subprocess.Popen([exe, "serve"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     env=engine_env(url), **extra)
    return True


def wait(url: str, seconds: float) -> bool:
    end = time.time() + seconds
    while time.time() < end:
        if up(url):
            return True
        time.sleep(0.3)
    return False


def stop() -> None:
    """Close Roxxe's own engine (never an Ollama the person installed)."""
    exe = bundled()
    if not exe:
        return
    import psutil

    folder = exe.parent if sys.platform == "win32" else exe.parent.parent
    for p in psutil.process_iter(["exe"]):
        try:
            if p.info["exe"] and Path(p.info["exe"]).resolve().is_relative_to(folder):
                p.kill()
        except (psutil.Error, OSError):
            pass
