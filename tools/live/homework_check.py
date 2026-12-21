"""Do a practice homework page for real and mark it. Opens it in Safari, asks the running Roxxe, then reads what's in each box.
pc-companion/.venv/bin/python tools/live/homework_check.py "do my homework" page.html ..."""
import html
import os
import re
import subprocess
import sys
import time

R = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from homework_look import quiz, safari  # noqa: E402

now = "--now" in sys.argv  # don't wait for the Mac to be idle
sys.argv = [a for a in sys.argv if a != "--now"]
ask, total, right = sys.argv[1], 0, 0
def idle() -> float:
    out = subprocess.run(["ioreg", "-c", "IOHIDSystem"], capture_output=True, text=True).stdout
    return int(re.search(r'"HIDIdleTime" = (\d+)', out).group(1)) / 1e9


for page in sys.argv[2:]:
    until = time.time() + 1500
    while not now and idle() < 45 and time.time() < until:  # don't take the screen from someone who's using it
        time.sleep(5)
    want = [html.unescape(w) for w in re.findall(r'<(?:input|textarea|select|div)[^>]*?data-a="([^"]*)"', open(page).read())]
    pid = safari(page)
    t = time.time()
    out = subprocess.run([sys.executable, R + "/tools/live/ask.py", "--timeout", "400", ask], capture_output=True, text=True).stdout
    took = time.time() - t
    everything = quiz._flatten(pid)
    flat = [f for f in everything if f["kind"] in ("field", "select")]
    picked = [f["label"] for f in everything if f["kind"] in ("single", "multi") and f["on"]]
    print(f"\n== {os.path.basename(page)}: {took:.0f}s\n   {out.strip().splitlines()[-1].strip()[:300] if out.strip() else '(no reply)'}")
    if picked:
        print("   picked:", picked)
    for i, w in enumerate(want):
        v = flat[i]["value"] if i < len(flat) else "(no such box)"
        ok = bool(re.search(rf"(?:{w})", v, re.I))
        total, right = total + 1, right + ok
        print("  ", "ok" if ok else "X ", f"{w!r:28} <- {v[:150]!r}")
print(f"\n{right} of {total} boxes right")
