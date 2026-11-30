"""Tidying folders for you: Downloads or Desktop sorted into folders by kind, or "move the invoices into a folder".

Nothing is deleted, ever: files are only moved into folders inside the same place, and every move is remembered so
"undo that" puts each file back where it was. Files changed in the last two days are left alone (you're probably
still using them), and so are hidden files and folders.
"""
from __future__ import annotations

import re
import shutil
import time
from pathlib import Path

KINDS = {
    "Images": {".png", ".jpg", ".jpeg", ".gif", ".heic", ".webp", ".tif", ".tiff", ".bmp", ".svg", ".raw"},
    "Documents": {".pdf", ".doc", ".docx", ".pages", ".txt", ".rtf", ".md", ".odt", ".epub"},
    "Spreadsheets": {".xls", ".xlsx", ".numbers", ".csv", ".ods"},
    "Presentations": {".ppt", ".pptx", ".key", ".odp"},
    "Installers": {".dmg", ".pkg", ".app", ".mpkg"},
    "Archives": {".zip", ".rar", ".7z", ".tar", ".gz", ".tgz", ".bz2"},
    "Videos": {".mp4", ".mov", ".m4v", ".avi", ".mkv", ".webm"},
    "Audio": {".mp3", ".m4a", ".wav", ".aiff", ".flac", ".aac"},
}
PLACES = {"downloads": "Downloads", "desktop": "Desktop", "documents": "Documents"}


def place(name: str) -> Path:
    key = (name or "downloads").strip().lower().removeprefix("my ").removesuffix(" folder")
    return Path.home() / PLACES.get(key, "Downloads")


def kind_of(p: Path) -> str:
    ext = p.suffix.lower()
    return next((k for k, exts in KINDS.items() if ext in exts), "Other")


def plan(folder: Path, match: str = "", into: str = "", now: float | None = None,
         min_age_days: float = 2.0) -> list[tuple[Path, Path]]:
    """[(file, its new path)]. match: only files whose name has that word (into: the folder for them)."""
    now = now or time.time()
    out = []
    if not folder.is_dir():
        return out
    words = [w for w in re.findall(r"[a-z0-9]+", (match or "").lower()) if len(w) >= 3]
    stems = [w.rstrip("s") for w in words]  # "invoices" matches "Invoice_March.pdf"
    for p in sorted(folder.iterdir()):
        if p.name.startswith(".") or p.is_dir() or p.is_symlink():
            continue
        if words:
            if not all(s in p.name.lower() for s in stems):
                continue
            dest_dir = folder / (into or match.strip().title())
        else:
            try:
                if now - p.stat().st_mtime < min_age_days * 86400:
                    continue  # recent: probably still in use
            except OSError:
                continue
            dest_dir = folder / kind_of(p)
        out.append((p, dest_dir / p.name))
    return out


def apply(moves: list[tuple[Path, Path]]) -> list[tuple[str, str]]:
    """Make the moves (never overwriting anything). Returns [(new, old)] so they can be undone."""
    done = []
    for src, dst in moves:
        try:
            dst.parent.mkdir(exist_ok=True)
            final = dst
            n = 2
            while final.exists():
                final = dst.with_name(f"{dst.stem} ({n}){dst.suffix}")
                n += 1
            shutil.move(str(src), str(final))
            done.append((str(final), str(src)))
        except OSError:
            continue
    return done


def put_back(done: list[tuple[str, str]]) -> int:
    """Undo: every file goes back where it was (if that spot is still free). Empty new folders are removed."""
    back = 0
    folders = set()
    for new, old in reversed(done):
        try:
            if Path(new).exists() and not Path(old).exists():
                shutil.move(new, old)
                back += 1
                folders.add(Path(new).parent)
        except OSError:
            continue
    for f in folders:
        try:
            f.rmdir()  # only if it's empty now
        except OSError:
            pass
    return back


def describe_plan(moves: list[tuple[Path, Path]]) -> str:
    """'12 files into Images, 5 into Documents...' for the confirmation."""
    counts: dict[str, int] = {}
    for _src, dst in moves:
        counts[dst.parent.name] = counts.get(dst.parent.name, 0) + 1
    return ", ".join(f"{n} into {k}" for k, n in sorted(counts.items(), key=lambda kv: -kv[1]))


def clutter(folder: Path, now: float | None = None) -> int:
    """How many loose, older files a folder has (for 'want me to tidy it?')."""
    return len(plan(folder, now=now))
