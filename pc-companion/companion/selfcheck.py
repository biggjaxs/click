"""Menu bar > Check everything: runs each part of Click for real on this Mac and writes a short report you can send.

Every check is a real test, not a guess: Clicky reads Finder's buttons (what lessons use), the Music library is
counted, a spoken sentence (made with macOS's own voice) is turned back into text by the speech engine and by the
"Hey Clicky" listener, a picture of words is read with on-screen text reading, and the AI model is timed.

The report holds no personal things: no window titles, file names, song names or anything typed. Only counts,
timings and versions (your home folder is written as ~).
"""
from __future__ import annotations

import json
import platform as _pf
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

GOOD, BAD, INFO = "✅", "❌", "ℹ️"


def _run(cmd, timeout=30, **kw) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, **kw)


def gpu_info() -> list[str]:
    """The graphics chips in this Mac and whether they support Metal (what a GPU engine would need)."""
    if sys.platform != "darwin":
        return []
    try:
        data = json.loads(_run(["system_profiler", "-json", "SPDisplaysDataType"], timeout=40).stdout or "{}")
    except Exception:  # noqa: BLE001
        return []
    out = []
    for g in data.get("SPDisplaysDataType", []):
        name = g.get("sppci_model") or g.get("_name", "GPU")
        vram = g.get("spdisplays_vram") or g.get("spdisplays_vram_shared") or g.get("_spdisplays_vram") or ""
        metal = g.get("spdisplays_mtlgpufamilysupport") or g.get("spdisplays_metal") or ""
        out.append(f"{name}" + (f", {vram}" if vram else "") + (f", Metal: {metal.replace('spdisplays_', '')}" if metal else ""))
    return out


def _say_wav(text: str, folder: Path) -> Path | None:
    """macOS's own voice saying `text`, as the 16 kHz sound file the speech engine reads."""
    aiff, wav = folder / "say.aiff", folder / "say.wav"
    try:
        _run(["say", "-o", str(aiff), text], timeout=30)
        _run(["afconvert", "-f", "WAVE", "-d", "LEI16@16000", "-c", "1", str(aiff), str(wav)], timeout=30)
        return wav if wav.exists() else None
    except Exception:  # noqa: BLE001
        return None


def _transcribe(exe: Path, model: Path, wav: Path) -> tuple[str, float]:
    from .voice import clean_transcript

    t = time.time()
    r = _run([str(exe), "-m", str(model), "-f", str(wav), "-nt", "-np", "-l", "en", "-t", "4"], timeout=60)
    return clean_transcript(r.stdout), time.time() - t


def model_speed(url: str, model: str, num_ctx: int, threads: int) -> dict:
    """Time a short real answer: how long until the first word, and words per second after that."""
    import httpx

    body = {"model": model, "stream": True, "keep_alive": "24h", "think": False,
            "messages": [{"role": "user", "content": "Count from 1 to 20, separated by spaces."}],
            "options": {"temperature": 0, "num_predict": 40, "num_ctx": num_ctx, "num_thread": threads}}
    t0, first, done = time.time(), None, {}
    with httpx.Client(timeout=httpx.Timeout(180, connect=5)) as c:
        with c.stream("POST", f"{url}/api/chat", json=body) as r:
            for line in r.iter_lines():
                if not line.strip():
                    continue
                ch = json.loads(line)
                if ch.get("message", {}).get("content") and first is None:
                    first = time.time() - t0
                if ch.get("done"):
                    done = ch
                    break
    ev, evd = done.get("eval_count") or 0, (done.get("eval_duration") or 0) / 1e9
    pe, ped = done.get("prompt_eval_count") or 0, (done.get("prompt_eval_duration") or 0) / 1e9
    return {"first": first, "total": time.time() - t0, "gen_tps": ev / evd if evd else 0.0,
            "read_tps": pe / ped if ped else 0.0, "load": (done.get("load_duration") or 0) / 1e9}


def run(app) -> tuple[list[str], Path]:
    """All the checks (blocking: call it in a thread). Returns (report lines, where the report was saved)."""
    from . import __version__, config
    from .inference import THREADS

    lines: list[str] = []

    def add(ok, text):
        lines.append(f"{GOOD if ok is True else BAD if ok is False else INFO} {text}")

    def guard(label, fn):
        try:
            fn()
        except Exception as exc:  # noqa: BLE001
            add(False, f"{label}: error {type(exc).__name__}: {str(exc)[:160]}")

    add(None, f"Click {__version__} on macOS {_pf.mac_ver()[0] or _pf.release()} ({_pf.machine()}), "
              f"{getattr(app, 'hardware', {}).get('ram_gb', '?')} GB memory, {THREADS} processor cores used")
    for g in gpu_info():
        add(None, f"Graphics: {g}")

    def perms():
        problems = app.platform.check_permissions()
        add(not problems, "Permissions: Screen Recording and Accessibility are on" if not problems
            else "Permissions: " + " ".join(problems))
    guard("Permissions", perms)

    def lessons():
        # what lessons need: read the buttons of the app in front (Finder, which every Mac has)
        from .tutor import collect

        _run(["open", "-a", "Finder"], timeout=10)
        time.sleep(1.5)
        t = time.time()
        snap = collect(app.platform, app.screen, app.settings, "make a new folder", use_ocr=False)
        n = len([c for c in snap.get("controls", []) if c.get("role") != "MenuBarItem"])
        menus = len([c for c in snap.get("controls", []) if c.get("role") == "MenuBarItem"])
        add(n >= 5 and menus >= 3, f"Lessons: read {n} buttons and {menus} menus in {snap.get('app') or 'the front app'} "
                                   f"in {time.time() - t:.1f}s")
        for label, getter in (("Dock icons", app.platform.dock_items), ("Menu bar icons", app.platform.menu_bar_items)):
            k = len(getter())
            add(k > 0, f"{label}: sees {k}")
    guard("Lessons", lessons)

    def ocr():
        from PIL import Image, ImageDraw, ImageFont

        from .ocr import lines_to_text, recognize

        img = Image.new("RGB", (900, 160), "white")
        try:
            font = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 54)
        except Exception:  # noqa: BLE001
            font = ImageFont.load_default()
        ImageDraw.Draw(img).text((30, 45), "Export Settings 2048", fill="black", font=font)
        t = time.time()
        text = lines_to_text(recognize(img))
        good = "export" in text.lower() and "2048" in text.replace(" ", "")
        add(good, f"Reading text on screen (for apps without labels, games): read “{text.strip()[:40]}” "
                  f"in {time.time() - t:.1f}s")
    guard("Reading text on screen", ocr)

    def screenshot():
        img, _, _, _ = app.screen.capture_image("monitor:1", None)
        add(img.getbbox() is not None, f"Screenshots: {img.width}x{img.height}")
    guard("Screenshots", screenshot)

    def music():
        r = _run(["osascript", "-e", 'tell application "Music" to count tracks of library playlist 1'], timeout=40)
        n = int((r.stdout or "0").strip() or 0) if r.returncode == 0 else -1
        add(n >= 0, f"Music library: {n} songs Clicky can play exactly" if n >= 0
            else "Music library: couldn't read it (allow Click to control Music in System Settings > Privacy > Automation)")
        sp = Path("/Applications/Spotify.app").exists()
        add(None, "Spotify: installed (“play ... on spotify” works)" if sp else "Spotify: not installed")
    guard("Music", music)

    def voice():
        from .voice import engine_path
        from .wakeword import TINY_NAME, heard_wake

        exe = engine_path()
        if not exe:
            add(False, "Voice: the speech engine isn't in this build")
            return
        with tempfile.TemporaryDirectory() as d:
            wav = _say_wav("Hey Clicky, open Safari.", Path(d))
            if not wav:
                add(False, "Voice: couldn't make a test sentence with macOS's voice")
                return
            v = getattr(app, "voice", None)
            if v is not None and v.model_ready():
                text, secs = _transcribe(exe, v.model, wav)
                add("safari" in text.lower(), f"Voice: heard “{text[:50]}” in {secs:.1f}s")
            else:
                add(None, "Voice: speech model not downloaded yet (it downloads the first time you talk)")
            tiny = config.config_dir() / TINY_NAME
            if tiny.exists():
                text, secs = _transcribe(exe, tiny, wav)
                woke, rest = heard_wake(text)
                add(woke and "safari" in rest.lower(), f"“Hey Clicky”: heard “{text[:50]}” in {secs:.1f}s")
            else:
                add(None, "“Hey Clicky”: off (turn it on in the menu bar to test it)")
    guard("Voice", voice)

    def ai():
        inf = app.inference
        for role, model in (("Quick answers", app.models.get("chat")), ("Smart answers", inf.smart_model()),
                            ("Understanding requests", inf.planner_model())):
            if not model or (role != "Quick answers" and model == app.models.get("chat")):
                continue
            s = model_speed(inf.url, model, inf.num_ctx, THREADS)
            add(s["first"] is not None and s["first"] < 2.5,
                f"AI {role} ({model}): first word in {s['first'] or 0:.1f}s, writes {s['gen_tps']:.0f} words/s, "
                f"reads {s['read_tps']:.0f}/s" + (f" (had to load: {s['load']:.0f}s)" if s["load"] > 1 else ""))
        eng = getattr(app, "engine", None)
        if eng is not None and getattr(eng, "url", None) and app.settings.get("click_engine", False):
            import httpx

            for m in (app.models.get("chat"),):
                try:
                    s = model_speed(eng.url, m, inf.num_ctx, THREADS)
                    add(True, f"Click Engine ({m}): first word in {s['first'] or 0:.1f}s, {s['gen_tps']:.0f} words/s")
                    ps = httpx.get(f"{eng.url}/api/ps", timeout=5).json()
                    for row in ps.get("models", []):
                        if row.get("click_gpu"):
                            add(None, f"Click Engine graphics chip ({row['name']}): {row['click_gpu']}")
                    if ps.get("click_speed"):
                        add(None, f"Click Engine guess-ahead writing (words/s): {ps['click_speed']}")
                except Exception as exc:  # noqa: BLE001
                    add(False, f"Click Engine: {exc}")
        else:
            add(None, "Click Engine (beta, uses the graphics chip): off. Turn it on in the menu bar to test it")
    guard("AI", ai)

    def parts():
        add(bool(app.hub and app.hub.alive()) or app.mode == "box", "Chat part running" if (app.hub and app.hub.alive())
            or app.mode == "box" else "Chat part not running: " + (app.hub.last_error if app.hub else ""))
        add(bool(app.server.pi_connected), "Clicky is connected to the chat" if app.server.pi_connected
            else "Clicky isn't connected to the chat")
        add(not app.paused, "Not paused" if not app.paused else "Everything is paused (menu bar > Resume)")
        prev = config.config_dir() / "crash-previous.log"
        if prev.exists():
            add(False, "Click closed unexpectedly before (crash-previous.log is in Click's folder)")
    guard("Click", parts)

    home = str(Path.home())
    lines = [ln.replace(home, "~") for ln in lines]
    out = config.config_dir() / "Click check.txt"
    out.write_text("Click check " + time.strftime("%Y-%m-%d %H:%M") + "\n\n" + "\n".join(lines) + "\n")
    return lines, out


def summary(lines: list[str]) -> str:
    bad = [ln for ln in lines if ln.startswith(BAD)]
    return ("Everything works." if not bad else f"{len(bad)} thing{'s' if len(bad) > 1 else ''} need attention.")


def redact_ok(text: str) -> bool:
    """True if a report line looks free of personal paths (used by the tests)."""
    return not re.search(r"/Users/[^/\s]+", text)
