"""Start each 'show me how' request, wait, then report what Roxxe said and what is really under its pointer."""
import asyncio
import json
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import ask  # noqa: E402
import probe  # noqa: E402
import websockets  # noqa: E402

LOG = Path.home() / "Library/Application Support/Roxxe/companion.log"


async def one(text: str, wait: float) -> None:
    start = LOG.stat().st_size
    said = ""
    async with websockets.connect(f"ws://127.0.0.1:{ask.find_port()}/ws", max_size=None) as ws:
        await ws.recv()
        await ws.send(json.dumps({"type": "send", "text": text}))
        end = time.time() + wait
        while time.time() < end:
            try:
                ev = json.loads(await asyncio.wait_for(ws.recv(), max(0.1, end - time.time())))
            except asyncio.TimeoutError:
                break
            if ev.get("type") == "token":
                said += ev.get("text", "")
            if ev.get("type") == "done":
                break
        with LOG.open(errors="ignore") as f:
            f.seek(start)
            points = re.findall(r"Roxxe points at \((-?\d+), (-?\d+)\): (.*)", f.read())
        await ws.send(json.dumps({"type": "command", "text": "stop the lesson"}))
        await asyncio.sleep(2.5)
    print(f"\n>>> {text}\n    said: {said.strip()[:260]!r}")
    for x, y, label in points[-3:]:
        print(f"    pointed ({x},{y}) [{label[:50]}] -> {probe.at(float(x), float(y))}")
    if not points:
        print("    (didn't point)")


async def main():
    wait = float(sys.argv[1])
    for t in sys.argv[2:]:
        await one(t, wait)


asyncio.run(main())
