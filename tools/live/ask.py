"""Talk to the running Roxxe like the chat window does, and print what happens.

Usage (from the click folder):
    pc-companion/.venv/bin/python tools/live/ask.py "play Drake" ["next message" ...]
Options:
    --port 47391     the chat part's port (the Mac app prints it in companion.log: "Chat part using port")
    --brief          ask like the small Ask box (short answers)
    --timeout 90     seconds to wait for each answer
    --json           print one JSON line per message (for scripts)

Each message is sent in the same conversation, one after another. For each one it prints how long the
first words took, the whole answer, any actions (tools) Roxxe ran, and errors.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import time

import websockets


async def ask_one(ws, text: str, conv: int | None, brief: bool, timeout: float) -> dict:
    await ws.send(json.dumps({"type": "send", "text": text, "conversation_id": conv, "brief": brief}))
    t0 = time.monotonic()
    first = None
    answer, tools, errors, others = "", [], [], []
    side = None  # asked during a lesson: the answer comes in its own "side" bubble
    while True:
        try:
            raw = await asyncio.wait_for(ws.recv(), timeout=max(1.0, timeout - (time.monotonic() - t0)))
        except asyncio.TimeoutError:
            errors.append(f"no 'done' after {timeout:.0f}s")
            break
        ev = json.loads(raw)
        kind = ev.get("type")
        if kind == "side_start" and ev.get("question", "").strip() == text.strip() and side is None:
            side = ev.get("side")
            continue
        if kind == "side_done" and side and ev.get("side") == side:
            break
        if side is not None and ev.get("side") != side:
            continue  # the lesson still going on: not this answer
        if side is None and ev.get("side"):
            continue  # someone else's side answer
        if kind == "token":
            if first is None and ev.get("text", "").strip():
                first = time.monotonic() - t0
            answer += ev.get("text", "")
        elif kind == "conversation":
            conv = ev.get("id")
        elif kind == "tool":
            tools.append({k: ev.get(k) for k in ("name", "status", "caption", "summary", "label", "detail", "result") if ev.get(k)})
        elif kind == "error":
            errors.append(ev.get("message"))
        elif kind == "done":
            if ev.get("final_text"):
                answer = ev["final_text"]  # the app replaces the streamed words with this tidied answer
            break
        elif kind not in ("status",):
            others.append({k: (str(v)[:200]) for k, v in ev.items()})
    return {"text": text, "conv": conv, "first_s": None if first is None else round(first, 2),
            "total_s": round(time.monotonic() - t0, 2), "answer": answer.strip(), "tools": tools,
            "errors": errors, "events": others[:12]}


def find_port() -> int:
    """The chat part's port, from the newest start line in Roxxe's log."""
    import re
    from pathlib import Path

    log = Path.home() / "Library/Application Support/Roxxe/companion.log"
    hits = re.findall(r"Embedded Roxxe hub running at http://127\.0\.0\.1:(\d+)", log.read_text(errors="ignore")[-3_000_000:])
    return int(hits[-1]) if hits else 47391


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("messages", nargs="+")
    ap.add_argument("--port", type=int, default=0, help="default: read it from Roxxe's log")
    ap.add_argument("--brief", action="store_true")
    ap.add_argument("--timeout", type=float, default=90)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    if not a.port:
        a.port = find_port()
    async with websockets.connect(f"ws://127.0.0.1:{a.port}/ws", max_size=None) as ws:
        conv = None
        for m in a.messages:
            r = await ask_one(ws, m, conv, a.brief, a.timeout)
            conv = r["conv"]
            if a.json:
                print(json.dumps(r), flush=True)
                continue
            print(f"\n>>> {m}\n    first words: {r['first_s']}s   done: {r['total_s']}s")
            for t in r["tools"]:
                print(f"    [action] {t}")
            for e in r["errors"]:
                print(f"    [ERROR] {e}")
            for e in r["events"]:
                print(f"    [event] {e}")
            print("    " + r["answer"].replace("\n", "\n    ")[:3000], flush=True)


if __name__ == "__main__":
    asyncio.run(main())
