"""Writing with the pen: Roxxe draws text as real pen strokes (a single-stroke 'Hershey' font) in any drawing or
note app (GoodNotes, Notability, OneNote, Freeform, Preview markup, Paint-style apps), starting where the mouse
pointer is. Each stroke is a mouse press, a drag through the points, and a release, like writing by hand.

Choose the pen tool in the app first, put the pointer where the writing should start, then ask Roxxe to write.
Moving the mouse or pressing Stop ends it right away.
"""
from __future__ import annotations

import sys
import time


def strokes(text: str, x: float, y: float, height: float = 22.0, max_width: float = 560.0, font: str = "futural"):
    """The pen strokes for `text` (lists of (x, y) points), wrapped into lines, starting at (x, y) top-left."""
    from HersheyFonts import HersheyFonts

    f = HersheyFonts()
    f.load_default_font(font)
    f.normalize_rendering(height)
    out = []
    line_h = height * 1.6
    cx, cy = x, y
    for paragraph in str(text).split("\n"):
        words = paragraph.split(" ")
        line = ""
        lines = []
        for w in words:
            trial = (line + " " + w).strip()
            if _width(f, trial) > max_width and line:
                lines.append(line)
                line = w
            else:
                line = trial
        lines.append(line)
        for ln in lines:
            for stroke in f.strokes_for_text(ln):
                pts = [(cx + px, cy + height - py) for px, py in stroke]  # the font's y goes up; the screen's goes down
                if len(pts) >= 2:
                    out.append(pts)
            cy += line_h
        cx = x
    return out


def _width(f, text: str) -> float:
    xs = [px for stroke in f.strokes_for_text(text) for px, _py in stroke]
    return (max(xs) - min(xs)) if xs else 0.0


def draw(stroke_list, should_stop=lambda: False, step_s: float = 0.004) -> int:
    """Draw the strokes with the mouse (macOS). Returns how many strokes were drawn."""
    if sys.platform != "darwin":
        raise RuntimeError("Writing with the pen works on a Mac.")
    import Quartz

    def post(kind, x, y):
        ev = Quartz.CGEventCreateMouseEvent(None, kind, (x, y), Quartz.kCGMouseButtonLeft)
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, ev)

    def moved_away(last) -> bool:  # the person grabbed the mouse: stop
        loc = Quartz.CGEventGetLocation(Quartz.CGEventCreate(None))
        return last is not None and abs(loc.x - last[0]) + abs(loc.y - last[1]) > 40

    done = 0
    last = None
    for pts in stroke_list:
        if should_stop() or moved_away(last):
            break
        post(Quartz.kCGEventMouseMoved, *pts[0])
        time.sleep(0.01)
        post(Quartz.kCGEventLeftMouseDown, *pts[0])
        for p in pts[1:]:
            time.sleep(step_s)
            post(Quartz.kCGEventLeftMouseDragged, *p)
        time.sleep(0.005)
        post(Quartz.kCGEventLeftMouseUp, *pts[-1])
        last = pts[-1]
        done += 1
    return done
