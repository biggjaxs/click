"""Which brain fixes a broken page best? The pages Roxxe made earlier that don't work; each brain gets one go.
Uses Roxxe's own instructions and its page tester. python3 page_fix.py folder model..."""
import asyncio, glob, json, os, sys, time, urllib.request
R = os.path.expanduser("~/click")
sys.path[:0] = [R + "/pi-hub", R + "/pc-companion"]
from app import coding
from companion import pagecheck


def ask(m, prompt):
    b = {"model": m, "stream": False, "think": False, "keep_alive": "10m", "messages": [{"role": "user", "content": prompt}],
         "options": {"num_ctx": 8192, "num_thread": 6, "num_predict": 2200, "temperature": .2, "repeat_penalty": 1.12, "repeat_last_n": 256}}
    return json.load(urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:11434/api/chat", json.dumps(b).encode()), timeout=1800))["message"]["content"]


for m in sys.argv[2:]:
    fixed = n = 0
    for f in sorted(glob.glob(sys.argv[1] + "/*.html")):
        code = open(f).read()
        was = asyncio.run(pagecheck.check(code))["problems"]
        if not was:
            continue
        n += 1
        t = time.time()
        new = coding.fix_consts(coding.code_block(ask(m, coding.PAGE_FIX_PROMPT.format(code=code, problems="\n".join("- " + p for p in was))))[1])
        now = asyncio.run(pagecheck.check(new)) if new and coding.has_script(new) else {"problems": ["no page came back"], "buttons": 0}
        ok = not now["problems"] and now["buttons"] > 0
        fixed += ok
        print(m, os.path.basename(f), f"{len(was)} -> {len(now['problems'])} problems", "FIXED" if ok else now["problems"][:1], f"{time.time() - t:.0f}s", flush=True)
    print(f"== {m} fixed {fixed}/{n}", flush=True)
