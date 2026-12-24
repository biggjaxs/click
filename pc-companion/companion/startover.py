"""Finish "Start over" (pi-hub/app/startover.py): runs first thing when Roxxe opens, before its log, settings or memory.

Deletes everything Roxxe saved about the person and their company. What stays is about this computer, not the person: the
speech files (big downloads), the certificate that keeps macOS permissions working, and the last version kept for updates.
"""
from __future__ import annotations

import shutil
import time
from pathlib import Path

MARK, ASIDE = "start-over", "being-deleted"
KEEP = {MARK, "goodbye.json", "click-signing-cert.pem", "click-signing.key", "click-signing.keychain-db", "permissions-reset-v2",
        "install-attempt", "old-app", "ollama"}


def _keeps(p: Path) -> bool:
    return p.name in KEEP or p.name.startswith("ggml-") or p.name.startswith(".fl")


def finish(folder: Path, tries: int = 12, wait: float = 0.5) -> bool:
    """True when it started over. Everything is first moved aside (at once, so a new start never sees half of the old one),
    then deleted. What can't be deleted yet is tried again at the next start, and never touches what was saved since."""
    aside, mark = folder / ASIDE, folder / MARK
    asked = mark.is_file()
    if asked:
        aside.mkdir(exist_ok=True)
        for n in range(tries):  # the old Roxxe may still be letting go of its files
            stuck = False
            for p in list(folder.iterdir()):
                if _keeps(p) or p.name == ASIDE:
                    continue
                try:
                    p.rename(aside / f"{n}-{time.time_ns()}-{p.name}"[:200])
                except OSError:
                    stuck = True
            if not stuck:
                mark.unlink(missing_ok=True)
                break
            time.sleep(wait)
    if aside.is_dir():
        shutil.rmtree(aside, ignore_errors=True)
    return asked
