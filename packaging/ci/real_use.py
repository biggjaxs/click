"""Use Roxxe the way a person does, with the real AI, and time it (Windows and Linux; .github/workflows/try-out.yml).

Starts Roxxe, says "hi" the moment the chat answers, then goes through a list of everyday requests. For each one: seconds to
the first word, seconds to the end, and what it said. Pictures of the screen go in the results folder.

    python packaging/ci/real_use.py --results results [--app path/to/Roxxe.exe]
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]
WIN = sys.platform == "win32"
# what to say, and what a right answer has in it ("" = just look at it)
ASK = [("hi", r"\w"), ("hi roxxe how are you", r"\w"), ("what is the capital of france", "Paris"), ("what's 15% of 240", "36"),
       ("why is the sky blue?", r"scatter|light"), ("open notepad" if WIN else "open the text editor", r"open|don't|couldn't|find"),
       ("set a timer for 1 minute", r"timer|1"), ("remind me tomorrow at 9am to call Sam", r"Sam|remind"),
       ("write a short email to a customer saying their order is two days late", r"order|late|delay|draft"),
       ("remember that my dog is called Biscuit", r"Biscuit|remember"), ("what is my dog's name?", "Biscuit"),
       ("set the volume to 30", r"30|volume|sound"), ("what are my reminders", r"Sam"), ("what is on my screen?", r"\w"), ("make a note that says buy milk", r"note|milk"),
       ("take a screenshot", r"screen|saved|picture"), ("open youtube.com", r"(?i)open (?:www\.)?youtube"),
       ("open youtube and play the first mrbeast video", r"(?i)play .+ on YouTube"), ("where is notepad" if WIN else "where is the text editor", r"(?i)start menu|list of apps|pointing"),
       ("open the app store and search for youtube", r"(?i)search (?:the )?(?:Microsoft|Software).+youtube|couldn't find this computer's app store"),
       ("how old am i", r"don't know"), ("tell me about myself", r"Biscuit"), ("turn on dark mode", r"dark"),
       ("show me how to connect to wifi", r"\w"), ("give me three ideas for a team lunch", r"\w"), ("thanks", r"\w")]


async def ask(ws, text: str, wait: float) -> dict:
    t0, first, got, err = time.time(), None, [], ""
    await ws.send(json.dumps({"type": "send", "text": text, "brief": False}))
    while time.time() - t0 < wait:
        try:
            m = json.loads(await asyncio.wait_for(ws.recv(), max(0.1, wait - (time.time() - t0))))
        except asyncio.TimeoutError:
            break
        k = m.get("type")
        if k == "token":
            first = first or time.time() - t0
            got.append(m.get("text", ""))
        elif k == "confirm":  # something that asks first: say no, it's only a test
            await ws.send(json.dumps({"type": "confirm", "id": m.get("id"), "decision": "deny"}))
            got.append("[asked first] ")
        elif k == "error":
            err = str(m.get("message"))
        elif k == "done":
            return {"first": round(first or time.time() - t0, 1), "all": round(time.time() - t0, 1), "said": "".join(got), "error": err}
    await ws.send(json.dumps({"type": "stop"}))
    t1, stopped = time.time(), False
    while time.time() - t1 < 15 and not stopped:  # "Stop" has to really stop it, and quickly
        try:
            stopped = json.loads(await asyncio.wait_for(ws.recv(), 15)).get("type") == "done"
        except asyncio.TimeoutError:
            break
    if not stopped:
        err = "Stop didn't stop it"
    elif re.match("show me how", text):  # a lesson waits for the person: stopping it is the right end
        return {"first": round(first, 1) if first else None, "all": None, "stop_s": round(time.time() - t1, 1), "said": "".join(got), "error": err}
    return {"first": round(first, 1) if first else None, "all": None, "said": "".join(got), "error": err or f"not finished after {wait:.0f} s"}


def picture(file: Path) -> None:
    try:
        from PIL import ImageGrab

        ImageGrab.grab(xdisplay=None if WIN else os.environ.get("DISPLAY")).save(file, optimize=True)
    except Exception as exc:  # noqa: BLE001
        print("no picture:", exc)


def busy(pid: int, seconds: float = 20) -> dict:
    """How much of the processor Roxxe uses while nobody asks it anything (100% = one whole core), and its memory."""
    import psutil

    me = psutil.Process(pid)
    ps = [me, *me.children(recursive=True)]
    for q in ps:
        q.cpu_percent()
    time.sleep(seconds)
    rows = []
    for q in ps:
        try:
            rows.append((round(q.cpu_percent(), 1), round(q.memory_info().rss / 1e6), q.name()))
        except psutil.Error:
            pass
    return {"asked": "(resting: % of a core, MB)", "ok": sum(r[0] for r in rows) < 25, "all": round(sum(r[0] for r in rows), 1),
            "said": str(sorted(rows, reverse=True)[:8])}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", required=True)
    ap.add_argument("--app", default="")
    ap.add_argument("--wait", type=float, default=90)
    ap.add_argument("--minutes", type=float, default=22)
    a = ap.parse_args()
    out = Path(a.results).resolve()
    out.mkdir(parents=True, exist_ok=True)
    home = Path(os.environ.get("RUNNER_TEMP") or out.parent) / "try-home"
    sd = home / "Roxxe" if WIN else home / ".config" / "Roxxe"
    sd.mkdir(parents=True, exist_ok=True)
    version = re.search(r'__version__ = .([\d.]+)', (ROOT / "pc-companion/companion/__init__.py").read_text())[1]
    (sd / "settings.json").write_text(json.dumps({"setup_done": True, "onboarded": True, "companion": True, "welcome_version": version,
                                                 "auto_approve": True}  # (its own pretend user: nobody is there to click Allow)
                                                ))
    env = dict(os.environ, ROXXE_NO_SEAT="1", CLICK_CI_REALSTART="1", ROXXE_OPEN_TILE="1", PYTHONUTF8="1")
    env.update({"APPDATA": str(home)} if WIN else {"HOME": str(home), "XDG_CONFIG_HOME": str(home / ".config"),
                                                   "OLLAMA_MODELS": os.environ.get("OLLAMA_MODELS", str(Path.home() / ".ollama/models"))})
    env["PYTHONPATH"] = os.pathsep.join(str(ROOT / p) for p in ("shared", "pi-hub", "pc-companion", "engine"))
    cmd = [a.app] if a.app else [sys.executable, str(ROOT / "pc-companion" / "click_app.py")]
    t0 = time.time()
    p = subprocess.Popen(cmd, env=env, cwd=ROOT / "pc-companion", stdout=(out / "output.txt").open("wb"), stderr=subprocess.STDOUT)
    log = sd / "companion.log"
    rows, url = [], None

    def note(row: dict) -> None:
        rows.append(row)
        print(json.dumps(row, ensure_ascii=False)[:400], flush=True)
        (out / "answers.json").write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding="utf-8")

    async def talk() -> None:
        import websockets

        async with websockets.connect(url.replace("http://", "ws://") + "/ws", open_timeout=20, max_size=None) as ws:
            for i, (text, want) in enumerate(ASK):
                if time.time() - t0 > a.minutes * 60:
                    return
                r = await ask(ws, text, 25 if text.startswith("show me how") else a.wait)
                note({"at": round(time.time() - t0), "asked": text, "ok": bool(re.search(want, r["said"], re.I)) and not r["error"]
                      and not re.search(r"couldn.t finish|said no|can.t see your screen", r["said"]),
                      **r, "said": r["said"][:500]})
                if text in ("hi", "what is the capital of france", "what is on my screen?", "show me how to connect to wifi", "thanks"):
                    await asyncio.to_thread(picture, out / f"screen{i}.png")
                await asyncio.sleep(1)

    try:
        while time.time() - t0 < 150 and p.poll() is None:
            m = re.findall(r"hub running at (http://[\d.:]+)", log.read_text(errors="replace")) if log.exists() else []
            if m:
                try:
                    if httpx.get(m[-1] + "/api/status", timeout=5).json()["pc"]["connected"]:
                        url = m[-1]
                        break
                except Exception:  # noqa: BLE001
                    pass
            time.sleep(0.5)
        note({"asked": "(start)", "ok": bool(url), "all": round(time.time() - t0, 1), "said": url or f"never ready, exit code {p.poll()}"})
        if url:
            asyncio.run(talk())
            note(busy(p.pid))
            rem = sd / "reminders.json"  # the 1-minute timer has to have gone off by now (and shown a card)
            while time.time() - t0 < 130:
                time.sleep(1)
            rows_ = json.loads(rem.read_text(encoding="utf-8")) if rem.exists() else []
            note({"asked": "(the timer went off)", "ok": any(r["done"] and r["text"] == "Timer done" for r in rows_), "said": str([(r["text"], r["done"]) for r in rows_])})
            picture(out / "screen-timer.png")
    except Exception as exc:  # noqa: BLE001
        note({"asked": "(test)", "ok": False, "said": f"{exc.__class__.__name__}: {exc}"})
    finally:
        alive = p.poll() is None
        note({"asked": "(still running at the end)", "ok": alive, "said": str(p.poll())})
        p.kill()
        for f in ("companion.log", "crash.log"):
            if (sd / f).exists():
                (out / f).write_bytes((sd / f).read_bytes()[-600000:])
    bad = [r["asked"] for r in rows if not r["ok"]]
    print("NOT RIGHT:", bad or "none")
    return 0


if __name__ == "__main__":
    sys.exit(main())
