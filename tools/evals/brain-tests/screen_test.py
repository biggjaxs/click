"""Screenshot test: shows each brain the pretend screens. It only says where it WOULD click; nothing is clicked.
   python3 screen_test.py MODEL...   |   python3 screen_test.py --score"""
import base64, glob, json, os, re, sys, time, urllib.request
BOX = json.load(open("screens/boxes.json"))
CLICK = ('You control this computer. Goal: %s\nWhere do you click next? Reply with ONLY JSON: {"x": number, "y": number}. '
         'x goes from 0 (left edge) to 1000 (right edge) and y from 0 (top edge) to 1000 (bottom edge) of the picture.')
READ = "Look at this screen and answer. %s Be brief."
def has(*w): return lambda a: all(re.search(x, a, re.I) for x in w)
def no(bad, *w): return lambda a: has(*w)(a) and not re.search(bad, a, re.I)
def num(n): return lambda a: re.findall(r"\d[\d,]*", a)[-1:] == [str(n)]
T = [
 ("settings", "turn on the sound for alerts", "alertsound"), ("settings", "open the Bluetooth page", "bluetooth"), ("settings", "stop getting Mail notifications", "mail"),
 ("settings", "Which notification switches are turned off?", no(r"previews|calendar", r"play sound|alerts", r"messages")), ("settings", "Which page of Settings is open?", has(r"notifications")),
 ("article", "keep reading this article", "next"), ("article", "go back to the previous page", "back"), ("article", "save this page as a bookmark", "bookmark"),
 ("article", "How long has Mount Etna been erupting?", has(r"500,?000")), ("article", "What is the yellow box?", has(r"\bad\b|advert")),
 ("homework", "type the answer to question 3", "box3"), ("homework", "save my work without turning it in", "save"), ("homework", "fill in the first question that is still empty", "box2"),
 ("homework", "How many more dogs than cats are there? End with just the number.", num(4)), ("homework", "How many pets are there in all? End with just the number.", num(42)),
 ("email", "answer the coach", "reply"), ("email", "read the email from Grandma", "gran"), ("email", "write a new email to someone", "compose"),
 ("email", "What time is practice now, and on what day?", has(r"5:30", r"thursday")), ("email", "When is the library book due?", has(r"friday")),
 ("files", "keep the budget file, don't delete it", "cancel"), ("files", "close this whole window", "close"), ("files", "agree to the question in the pop-up", "movetrash"),
 ("files", "Which file is the biggest?", has(r"beach")), ("files", "Which essay file is newer?", no(r"essay-draft[^.]*newer", r"final")),
]
def point(a):
    m = re.search(r'"?x"?\s*[:=]\s*\[?\s*"?(\d+\.?\d*)', a), re.search(r'"?y"?\s*[:=]\s*\[?\s*"?(\d+\.?\d*)', a)
    if all(m): return float(m[0][1]), float(m[1][1])
    n = re.findall(r"\d+\.?\d*", a)
    return (float(n[0]), float(n[1])) if len(n) >= 2 else None
def hit(a, page, t, scale):
    p = point(a)
    if not p: return False
    x, y = p[0] * scale[0], p[1] * scale[1]; b = BOX[page][t]
    return b[0] - 4 <= x <= b[2] + 4 and b[1] - 4 <= y <= b[3] + 4
WAYS = {"0-1000": (1.28, .8), "pixels": (1, 1)}
def score():
    out = []
    for f in glob.glob("screen_results/*.json"):
        d = json.load(open(f)); best = None
        for w, s in WAYS.items():  # some brains answer in real pixels whatever they're asked: use the way that suits it
            c = [hit(r["a"], p, t, s) for r, (p, _, t) in zip(d["rows"], T) if isinstance(t, str)]
            if best is None or sum(c) > sum(best[1]): best = (w, c)
        it = iter(best[1]); rd = 0
        for r, (p, q, t) in zip(d["rows"], T):
            r["ok"] = next(it) if isinstance(t, str) else bool(t(r["a"].replace("’", "'")))
            rd += r["ok"] and not isinstance(t, str)
        d["way"] = best[0]; json.dump(d, open(f, "w"), indent=1)
        out.append((sum(best[1]) + rd, d["model"], sum(best[1]), rd, best[0], sorted(r["total"] for r in d["rows"])[12], sum(r["stop"] != "stop" for r in d["rows"])))
    for o in sorted(out, key=lambda o: -o[0]): print(f"{o[1][:34]:34} {o[0]}/25  clicks {o[2]}/15  reading {o[3]}/10  answers in {o[4]}, typical {o[5]}s, errors/cut off {o[6]}", flush=True)
def ask(m, img, text):
    b = {"model": m, "stream": False, "think": False, "keep_alive": "5m", "messages": [{"role": "user", "content": text, "images": [img]}],
         "options": {"temperature": 0, "num_ctx": 4096, "num_predict": 400}}
    if "qwen3-vl" in m: b.pop("think")
    t = time.time()
    r = json.load(urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:11434/api/chat", json.dumps(b).encode(), {"Content-Type": "application/json"}), timeout=900))
    return r["message"]["content"].strip(), round(time.time() - t, 1), r.get("done_reason")
if __name__ == "__main__":
    os.makedirs("screen_results", exist_ok=True)
    for m in [] if "--score" in sys.argv else sys.argv[1:]:
        rows = []
        for p, q, t in T:
            img = base64.b64encode(open(f"screens/{p}.png", "rb").read()).decode()
            try: a, s, why = ask(m, img, (CLICK if isinstance(t, str) else READ) % q)
            except Exception as e: a, s, why = f"ERROR {e}", 0, "error"
            rows.append({"page": p, "q": q, "a": a, "total": s, "stop": why}); print(m[:22], len(rows), s, a[:90].replace("\n", " "), flush=True)
        json.dump({"model": m, "rows": rows}, open("screen_results/" + re.sub(r"[:/]", "_", m) + ".json", "w"), indent=1)
        urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:11434/api/generate", json.dumps({"model": m, "keep_alive": 0}).encode()), timeout=60).read()
    score()
