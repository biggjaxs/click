"""Screen report card, part 2: multi-step jobs, "show me where X is", and "show me how" lessons, on THIS Mac.
Every result is checked for real (the page, the file, the app; where Roxxe's pointer actually is), never by what
Roxxe says.

Run Roxxe from source first (tools/live/run-source.sh, then tools/live/wait-ready.sh), then:
    pc-companion/.venv/bin/python tools/live/screen_bench2.py            # all of them
    pc-companion/.venv/bin/python tools/live/screen_bench2.py 3 12       # just these numbers
Uses Safari, Finder, Notes, TextEdit, Calculator and System Settings only. Nothing is sent, bought or deleted (the
test folder goes to the Trash at the end). A screenshot of each pointing test is saved next to the results.
Results: tools/live/screen_bench2_results.json
"""
from __future__ import annotations

import asyncio
import json
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import websockets  # noqa: E402

from ask import find_port  # noqa: E402
from screen_bench import (calc_display, front, osa, safari_open, safari_tabs, safari_url, textedit_docs,  # noqa: E402
                          textedit_text, window_title)

DESK = Path.home() / "Desktop" / "Roxxe Multi"
SHOTS = Path(__file__).with_name("screen_bench2_shots")
STATE: dict = {}


def frontmost() -> str:
    return osa('tell application "System Events" to return name of first process whose frontmost is true')


def quit_app(app: str) -> None:
    osa(f'if application "{app}" is running then tell application "{app}" to quit')
    time.sleep(1.5)


def finder_window() -> str:
    return osa('tell application "Finder" to if (count of Finder windows) > 0 then return name of front Finder window')


# ---- where things really are on screen (Accessibility), for checking where Roxxe points --------------------------

def frames(apps: list[str], words: list[str]) -> list[tuple[float, float, float, float]]:
    """Screen rectangles of elements in these apps whose name/description/value contains any of the words."""
    from AppKit import NSWorkspace
    from ApplicationServices import AXUIElementCopyAttributeValue, AXUIElementCreateApplication, AXValueGetValue

    def attr(e, k):
        err, v = AXUIElementCopyAttributeValue(e, k, None)
        return v if err == 0 else None

    def xy(v, kind):
        ok, val = AXValueGetValue(v, kind, None)
        return val if ok else None

    out = []
    for app in apps:
        pids = [a.processIdentifier() for a in NSWorkspace.sharedWorkspace().runningApplications()
                if a.localizedName() == app]
        if not pids:
            continue
        stack, seen = [(AXUIElementCreateApplication(pids[0]), 0)], 0
        while stack and seen < 6000:
            e, d = stack.pop()
            seen += 1
            text = " ".join(str(attr(e, k) or "") for k in ("AXTitle", "AXDescription", "AXValue", "AXHelp",
                                                            "AXPlaceholderValue")).lower()
            if any(w in text for w in words):
                p, s = attr(e, "AXPosition"), attr(e, "AXSize")
                if p is not None and s is not None:
                    pt, sz = xy(p, 1), xy(s, 2)
                    if pt is not None and sz is not None and 0 < sz.width < 2000 and 0 < sz.height < 400:
                        out.append((pt.x, pt.y, sz.width, sz.height))
            if d < 30:
                stack.extend((c, d + 1) for c in (attr(e, "AXChildren") or []))
    return out


def pointed_at(apps: list[str], words: list[str]):
    """A check: Roxxe's pointer ('at') is on (or within 20 points of) one of the matching elements."""
    def check(r: dict) -> bool:
        at = next((t.get("result", {}).get("at") for t in r["tools"]
                   if t.get("name") == "ghost_move" and isinstance(t.get("result"), dict)), None)
        if not at:
            return False
        x, y = at
        return any(fx - 20 <= x <= fx + fw + 20 and fy - 20 <= y <= fy + fh + 20 for fx, fy, fw, fh in frames(apps, words))
    return check


def lesson_started(no_change):
    """A check: a lesson began ('follow Roxxe'), and nothing was done for them."""
    def check(r: dict) -> bool:
        began = any(t.get("name") == "click" and "follow roxxe" in str(t.get("caption", "")).lower() for t in r["tools"])
        return began and no_change()
    return check


def state(fn):
    """A check that looks only at the computer (not at Roxxe's reply)."""
    return lambda r: bool(fn())


# (message, setup, check, kind)
TASKS = [
    # ---- several steps in one request ----
    ("open Safari and go to wikipedia.org", lambda: front("Finder"), state(lambda: "wikipedia.org" in safari_url()), "multi"),
    ("go to wikipedia.org and search for volcano", lambda: front("Safari"),
     state(lambda: "volcano" in safari_url().lower()), "multi"),
    ("open a new tab in Safari, then go to nasa.gov", lambda: (front("Finder"), STATE.__setitem__("tabs", safari_tabs())),
     state(lambda: safari_tabs() == STATE["tabs"] + 1 and "nasa.gov" in safari_url()), "multi"),
    ("open TextEdit, make a new document and type roxxe was here", lambda: front("Finder"),
     state(lambda: "roxxe was here" in textedit_text().lower()), "multi"),
    ("open calculator and work out 25 times 4", lambda: quit_app("Calculator"), state(lambda: "100" in calc_display()), "multi"),
    ("make a new folder on the desktop called Roxxe Multi, then open it", lambda: front("Finder"),
     state(lambda: DESK.is_dir() and "roxxe multi" in finder_window().lower()), "multi"),
    ("open System Settings and go to Sound", lambda: quit_app("System Settings"),
     state(lambda: "sound" in window_title("System Settings").lower()), "multi"),
    ("go to wikipedia.org, search for Mount Everest, then click the Talk tab", lambda: front("Safari"),
     state(lambda: "talk:mount_everest" in safari_url().lower()), "multi"),
    ("search youtube for cat videos and click the first video", lambda: front("Safari"),
     state(lambda: "youtube.com/watch" in safari_url()), "multi"),
    ("open Notes, then open Calculator", lambda: (quit_app("Notes"), front("Finder")),
     state(lambda: frontmost() == "Calculator" and osa('return application "Notes" is running') == "true"), "multi"),
    # ---- show me where something is (Roxxe points; checked against where it really is) ----
    ("show me where the address bar is", lambda: safari_open("https://en.wikipedia.org/wiki/Volcano"),
     pointed_at(["Safari"], ["address", "smart search", "search or enter"]), "point"),
    ("where is the View history tab?", lambda: safari_open("https://en.wikipedia.org/wiki/Volcano"),
     pointed_at(["Safari"], ["view history"]), "point"),
    ("point to the search box", lambda: safari_open("https://en.wikipedia.org/wiki/Main_Page"),
     pointed_at(["Safari"], ["search wikipedia", "search"]), "point"),  # the box, or its magnifier on narrow pages
    ("show me the Random article link", lambda: safari_open("https://en.wikipedia.org/wiki/Main_Page"),
     pointed_at(["Safari"], ["random article"]), "point"),
    ("where is the trash?", lambda: front("Finder"), pointed_at(["Dock"], ["trash"]), "point"),
    ("show me where Finder is in the dock", lambda: front("Safari"), pointed_at(["Dock"], ["finder"]), "point"),
    ("where's the new tab button?", lambda: front("Safari"), pointed_at(["Safari"], ["new tab", "create a new tab"]), "point"),
    ("show me where the Downloads folder is", lambda: (front("Finder"), osa('tell application "Finder" to make new Finder window')),
     pointed_at(["Finder", "Dock"], ["downloads"]), "point"),
    # ---- show me how (a lesson: Roxxe guides, never does it for you) ----
    ("show me how to make a new folder", lambda: (front("Finder"), STATE.__setitem__("desk", sorted(p.name for p in (Path.home() / "Desktop").iterdir()))),
     lesson_started(lambda: sorted(p.name for p in (Path.home() / "Desktop").iterdir()) == STATE["desk"]), "lesson"),
    ("teach me how to open a new tab in Safari", lambda: (front("Safari"), STATE.__setitem__("tabs", safari_tabs())),
     lesson_started(lambda: safari_tabs() == STATE["tabs"]), "lesson"),
    ("walk me through making a new document in TextEdit", lambda: (front("TextEdit"), STATE.__setitem__("docs", textedit_docs())),
     lesson_started(lambda: textedit_docs() == STATE["docs"]), "lesson"),
]


async def ask(ws, text: str, timeout: float, stop_on_lesson: bool) -> dict:
    """Send one message; collect the answer and tool events. A lesson waits for the user, so it's stopped once begun."""
    await ws.send(json.dumps({"type": "send", "text": text, "conversation_id": None}))
    t0, answer, tools = time.monotonic(), "", []
    stop_at = None
    while True:
        left = timeout - (time.monotonic() - t0)
        if stop_at and time.monotonic() >= stop_at:
            await ws.send(json.dumps({"type": "stop"}))
            stop_at = None
            timeout = time.monotonic() - t0 + 30
        try:
            raw = await asyncio.wait_for(ws.recv(), timeout=max(1.0, min(left, 2.0)))
        except asyncio.TimeoutError:
            if left <= 0:
                break
            continue
        ev = json.loads(raw)
        if ev.get("type") == "token":
            answer += ev.get("text", "")
        elif ev.get("type") == "tool":
            tools.append({k: ev.get(k) for k in ("name", "status", "caption", "result") if ev.get(k)})
            if stop_on_lesson and "follow roxxe" in str(ev.get("caption", "")).lower() and stop_at is None:
                stop_at = time.monotonic() + 12  # let the first step show, then stop the lesson
        elif ev.get("type") == "done":
            if ev.get("final_text"):
                answer = ev["final_text"]
            break
    return {"answer": answer.strip(), "tools": tools, "s": round(time.monotonic() - t0, 1)}


async def main() -> None:
    import os
    pick = {int(a) for a in sys.argv[1:] if a.isdigit()}
    port = int(os.environ.get("ROXXE_PORT") or 0) or find_port()
    SHOTS.mkdir(exist_ok=True)
    results = []
    async with websockets.connect(f"ws://127.0.0.1:{port}/ws", max_size=None) as ws:
        for i, (msg, setup, check, kind) in enumerate(TASKS, start=1):
            if pick and i not in pick:
                continue
            try:
                setup()
                time.sleep(1)
            except Exception as exc:  # noqa: BLE001
                print(f"{i}. setup failed: {exc}")
            r = await ask(ws, msg, 300, kind == "lesson")
            if kind == "point":
                subprocess.run(["screencapture", "-x", str(SHOTS / f"{i:02}.png")], timeout=20)
            ok, t_end = False, time.time() + (2 if kind != "multi" else 10)
            while not ok and time.time() < t_end:
                time.sleep(1)
                try:
                    ok = bool(check(r))
                except Exception:  # noqa: BLE001
                    ok = False
            results.append({"n": i, "kind": kind, "task": msg, "pass": ok, "s": r["s"], "answer": r["answer"][-400:],
                            "tools": [f"{t.get('name')}:{t.get('status')}" for t in r["tools"]][-12:],
                            "pointed": next((t.get("result") for t in r["tools"] if t.get("name") == "ghost_move"), None)})
            print(f"{i:2}. {'PASS' if ok else 'FAIL'} {kind:6} {r['s']:6.1f}s  {msg}\n      {r['answer'][-220:]!r}", flush=True)
    if DESK.exists():  # tidy up: the test folder goes to the Trash (never deleted outright; Finder can hang here)
        import shutil
        shutil.move(str(DESK), str(Path.home() / ".Trash" / f"Roxxe Multi {time.strftime('%H%M%S')}"))
    for kind in ("multi", "point", "lesson"):
        part = [r for r in results if r["kind"] == kind]
        if part:
            print(f"{kind:7} {sum(r['pass'] for r in part)}/{len(part)}")
    score = sum(r["pass"] for r in results)
    print(f"\nSCORE: {score}/{len(results)}")
    Path(__file__).with_name("screen_bench2_results.json").write_text(json.dumps(
        {"when": time.strftime("%Y-%m-%d %H:%M"), "score": score, "of": len(results), "results": results}, indent=1))


if __name__ == "__main__":
    asyncio.run(main())
