"""Screen-task report card: 20 real jobs on THIS Mac, each checked for real (not by what Roxxe says).

Run Roxxe from source first (tools/live/run-source.sh, then tools/live/wait-ready.sh), then:
    pc-companion/.venv/bin/python tools/live/screen_bench.py            # all of them
    pc-companion/.venv/bin/python tools/live/screen_bench.py 6 7 8      # just these numbers
It uses Safari, Finder, Notes, TextEdit, Calculator and System Settings only. Nothing is sent, bought or deleted
(the test folder goes to the Trash at the end). Results: tools/live/screen_bench_results.json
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

from ask import ask_one, find_port  # noqa: E402


def osa(script: str, timeout: int = 20) -> str:
    r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=timeout)
    return (r.stdout or "").strip()


def safari_url() -> str:
    return osa('tell application "Safari" to if (count of windows) > 0 then return URL of current tab of front window')


def safari_tabs() -> int:
    try:
        return int(osa('tell application "Safari" to if (count of windows) > 0 then return count of tabs of front window') or 0)
    except ValueError:
        return 0


def safari_open(url: str) -> None:
    osa(f'''tell application "Safari"
    activate
    if (count of windows) = 0 then make new document
    set URL of current tab of front window to "{url}"
end tell''')
    time.sleep(2)
    last, same = "", 0  # wait until the page has loaded (its tab name stops changing), up to 12 s more
    for _ in range(24):
        name = osa('tell application "Safari" to return name of current tab of front window')
        same = same + 1 if name and name == last and name.lower() not in ("untitled", "loading", "") else 0
        if same >= 3:
            break
        last = name
        time.sleep(0.5)
    time.sleep(0.8)


def front(app: str) -> None:
    osa(f'tell application "{app}" to activate')
    time.sleep(1.2)


def window_title(proc: str) -> str:
    return osa(f'tell application "System Events" to tell process "{proc}" to if (count of windows) > 0 then return name of front window')


def calc_display(app: str = "Calculator", role: str = "AXStaticText") -> str:
    """An app's texts of one kind (Calculator's display; Notes' search box), read through Accessibility."""
    from AppKit import NSWorkspace
    from ApplicationServices import AXUIElementCopyAttributeValue, AXUIElementCreateApplication

    pids = [a.processIdentifier() for a in NSWorkspace.sharedWorkspace().runningApplications()
            if a.localizedName() == app]
    if not pids:
        return ""

    def attr(e, k):
        err, v = AXUIElementCopyAttributeValue(e, k, None)
        return v if err == 0 else None

    stack, out = [(AXUIElementCreateApplication(pids[0]), 0)], []
    while stack:
        e, d = stack.pop()
        if attr(e, "AXRole") == role and attr(e, "AXValue"):
            out.append(str(attr(e, "AXValue")).replace("\u200e", ""))
        if d < 12:
            stack.extend((c, d + 1) for c in (attr(e, "AXChildren") or []))
    return " ".join(out)


def notes_search_value() -> str:
    return calc_display("Notes", "AXTextField")  # the search box (the note body is a text area, not counted)


def textedit_text() -> str:
    return osa('tell application "TextEdit" to if (count of documents) > 0 then return text of front document')


def textedit_docs() -> int:
    try:
        return int(osa('tell application "TextEdit" to return count of documents') or 0)
    except ValueError:
        return 0


DESK = Path.home() / "Desktop" / "Roxxe Test"
STATE: dict = {}

# (message, setup, check) - setup puts the screen in a known place, check looks at the real result
TASKS = [
    ("search wikipedia for plate tectonics", lambda: front("Safari"),
     lambda: "plate" in safari_url().lower() and "wikipedia" in safari_url().lower()),
    ("search youtube for lofi music", lambda: front("Safari"), lambda: "youtube.com/results" in safari_url()),
    ("go to nasa.gov", lambda: front("Safari"), lambda: "nasa.gov" in safari_url()),
    ("open a new tab", lambda: (front("Safari"), STATE.__setitem__("tabs", safari_tabs())),
     lambda: safari_tabs() == STATE["tabs"] + 1),
    ("go back", lambda: (safari_open("https://en.wikipedia.org/wiki/Volcano"), safari_open("https://en.wikipedia.org/wiki/Earthquake")),
     lambda: safari_url().endswith("/Volcano")),
    ("click the Random article link", lambda: safari_open("https://en.wikipedia.org/wiki/Main_Page"),
     lambda: "/wiki/" in safari_url() and not any(x in safari_url() for x in ("Main_Page", "?", "Special:", "Talk:"))),
    ("type plate tectonics in the search box", lambda: safari_open("https://en.wikipedia.org/wiki/Main_Page"),
     lambda: "plate" in safari_url().lower()),
    ("click the View history tab", lambda: safari_open("https://en.wikipedia.org/wiki/Plate_tectonics"),
     lambda: "action=history" in safari_url()),
    ("click the Talk tab", lambda: safari_open("https://en.wikipedia.org/wiki/Plate_tectonics"),
     lambda: "Talk:Plate_tectonics" in safari_url()),
    ("in Safari, open a new tab", lambda: (front("Finder"), STATE.__setitem__("tabs", safari_tabs())),
     lambda: safari_tabs() == STATE["tabs"] + 1),
    ("make a new folder on the desktop called Roxxe Test", lambda: front("Finder"), lambda: DESK.is_dir()),
    ("calculate 12*7 in calculator", lambda: front("Finder"), lambda: "84" in calc_display()),
    ("in system settings, go to Bluetooth", lambda: front("Finder"),
     lambda: "bluetooth" in window_title("System Settings").lower()),
    ("in system settings, open Displays", lambda: front("Finder"),
     lambda: "display" in window_title("System Settings").lower()),
    ("in Notes, search for roxxe bench", lambda: front("Finder"), lambda: "roxxe bench" in notes_search_value().lower()),
    ("click the Images tab", lambda: safari_open("https://www.google.com/search?q=volcano"),
     lambda: "udm=2" in safari_url() or "tbm=isch" in safari_url()),
    ("click on the first result", lambda: safari_open("https://en.wikipedia.org/w/index.php?search=igneous+rock+types&fulltext=1"),
     lambda: "search=" not in safari_url() and "wikipedia.org/wiki/" in safari_url()),
    ("in TextEdit, make a new document", lambda: (front("TextEdit"), STATE.__setitem__("docs", textedit_docs())),
     lambda: textedit_docs() >= STATE["docs"] + 1),
    ("type hello from roxxe in the text box", lambda: front("TextEdit"), lambda: "hello from roxxe" in textedit_text().lower()),
    ("in Finder, go to the Downloads folder", lambda: front("Finder"), lambda: "downloads" in window_title("Finder").lower()),
]


async def main() -> None:
    pick = {int(a) for a in sys.argv[1:] if a.isdigit()}
    import os
    port = int(os.environ.get("ROXXE_PORT") or 0) or find_port()
    results = []
    async with websockets.connect(f"ws://127.0.0.1:{port}/ws", max_size=None) as ws:
        for i, (msg, setup, check) in enumerate(TASKS, start=1):
            if pick and i not in pick:
                continue
            try:
                setup()
            except Exception as exc:  # noqa: BLE001
                print(f"{i}. setup failed: {exc}")
            r = await ask_one(ws, msg, None, False, 300)
            ok, t_end = False, time.time() + 8  # pages take a moment to load: keep checking for up to 8 s
            while not ok and time.time() < t_end:
                time.sleep(1)
                try:
                    ok = bool(check())
                except Exception:  # noqa: BLE001
                    ok = False
            results.append({"n": i, "task": msg, "pass": ok, "s": r["total_s"], "answer": r["answer"][-400:],
                            "errors": r["errors"]})
            print(f"{i:2}. {'PASS' if ok else 'FAIL'}  {r['total_s']:6.1f}s  {msg}\n      {r['answer'][-300:]!r}", flush=True)
    if DESK.exists():  # tidy up: the test folder goes to the Trash (never deleted outright)
        osa(f'tell application "Finder" to move (POSIX file "{DESK}" as alias) to trash')
    score = sum(r["pass"] for r in results)
    print(f"\nSCORE: {score}/{len(results)}")
    out = Path(__file__).with_name("screen_bench_results.json")
    out.write_text(json.dumps({"when": time.strftime("%Y-%m-%d %H:%M"), "score": score, "of": len(results),
                               "results": results}, indent=1))


if __name__ == "__main__":
    asyncio.run(main())
