"""Is Roxxe light during a call? Pretends to be one: 3 cores busy, like Zoom with video. Start Roxxe with
ROXXE_PRETEND_CALL=/tmp/roxxe-call (that file stands for the call). Prints what Roxxe uses before, during and after. Usage: call_check.py [minutes] (Roxxe must be running).
With a real call already going, add --real and it only measures."""
import multiprocessing as mp
import os
import re
import subprocess
import sys
import time

import httpx
import psutil

HERE = os.path.dirname(os.path.abspath(__file__))
FLAG = "/tmp/roxxe-call"
LOG = os.path.expanduser("~/Library/Application Support/Roxxe/companion.log")


def burn():
    while True:
        sum(i * i for i in range(100000))


def procs(pat):
    out = []
    for p in psutil.process_iter(["cmdline"]):
        if re.search(pat, " ".join(p.info["cmdline"] or [])):
            out.append(p)
    return out


def measure(name, secs=12):
    rox, llm = procs(r"click_app\.py|Roxxe\.app/Contents/MacOS"), procs(r"llama-server")
    peak_r = peak_l = tot_r = tot_l = n = 0.0
    for p in rox + llm:
        p.cpu_percent()
    for _ in range(secs):
        time.sleep(1)
        r = l = 0.0
        for p in rox + llm:
            try:
                v = p.cpu_percent()
            except psutil.Error:
                continue
            if p in rox:
                r += v
            else:
                l += v
        tot_r, tot_l, n = tot_r + r, tot_l + l, n + 1
        peak_r, peak_l = max(peak_r, r), max(peak_l, l)
    vm = psutil.virtual_memory()
    therm = re.search(r"CPU_Speed_Limit\s*=\s*(\d+)", subprocess.run(["pmset", "-g", "therm"], capture_output=True, text=True).stdout)
    brains = [(m["name"], f"{m['size'] / 1e9:.1f} GB") for m in httpx.get("http://127.0.0.1:11434/api/ps").json()["models"]]
    print(f"{name}: Roxxe {tot_r / n:.0f}% of one core (peak {peak_r:.0f}), brains {tot_l / n:.0f}% (peak {peak_l:.0f}), "
          f"whole Mac {psutil.cpu_percent(1):.0f}%, free memory {vm.available / 1e9:.1f} GB, swap {psutil.swap_memory().used / 1e9:.1f} GB, "
          f"speed limit {therm[1] if therm else '?'}%, loaded {brains}", flush=True)


def ask(q):
    t = time.time()
    p = subprocess.Popen([sys.executable, os.path.join(HERE, "ask.py"), q], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    measure("   while answering", 8)
    out = p.communicate(timeout=400)[0].strip()
    print(f"   {q!r} ({time.time() - t:.0f}s): {out.splitlines()[-1][-200:] if out else ""!r}", flush=True)


def mode():
    lines = [x for x in open(LOG, errors="replace").read()[-400000:].splitlines() if "light mode" in x]
    print("   Roxxe's log:", lines[-1] if lines else "nothing about light mode", flush=True)


if __name__ == "__main__":
    real = "--real" in sys.argv
    mins = float(next((a for a in sys.argv[1:] if not a.startswith("-")), 3))
    measure("before")
    helpers = []
    if not real:
        helpers = [mp.Process(target=burn, daemon=True) for _ in range(3)]
        open(FLAG, "w").close()
        for h in helpers:
            h.start()
        time.sleep(15)
    mode()
    try:
        measure("call, resting")
        end, i = time.time() + mins * 60, 0
        qs = ["what's the capital of Canada", "explain why the sky is blue", "what is 15% of 80", "write a short story about a robot dog"]
        while time.time() < end:
            ask(qs[i % len(qs)])
            i += 1
        measure("call, end")
    finally:
        if not real and os.path.exists(FLAG):
            os.remove(FLAG)
        for h in helpers:
            h.terminate()
    if not real:
        time.sleep(50)
        mode()
        measure("after the call")
