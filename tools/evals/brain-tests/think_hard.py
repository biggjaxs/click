"""Does thinking longer make the local brains smarter? 12 harder questions, each with one right answer.
Ways: quick = answer straight away; steps = told to work step by step; think = the model's own thinking mode.
Usage: python3 think_hard.py quick:qwen3.5:9b steps:qwen3.5:9b think:gpt-oss:20b"""
import json, re, statistics as st, sys, time, urllib.request
from pathlib import Path

Q = [("How many positive integers less than 100 are divisible by 3 or by 5, but not by both?", r"\b40\b"),
     ("Two trains start 300 miles apart and drive toward each other at 40 mph and 60 mph. A bird flies back and forth between them at 90 mph until they meet. How many miles does the bird fly?", r"\b270\b"),
     ("Solve for x: 2x^2 - 7x + 3 = 0. Give both answers.", r"(?=.*\b3\b)(?=.*(?:1/2|0?\.5|\\frac\{1\}\{2\}|½))"),
     ("You roll two normal dice. What is the probability that the total is at least 10?", r"1/6|6/36|\\frac\{1\}\{6\}|16\.[67]|one[- ]sixth"),
     ("You have 50 liters of water that is 12% salt. How many liters of pure water must you add to make it 8% salt?", r"\b25\b"),
     ("On an island, everyone either always tells the truth or always lies. A says: 'B is a liar.' B says: 'We both tell the truth.' Who is the liar?", r"(?:^|\W)B(?:\W|$)(?!.*\bA\b[^.]*\bliar)"),
     ("How many grams of water form when 4 grams of hydrogen gas burn completely in plenty of oxygen?", r"\b3(?:6|5\.[6-9]\d*)\b"),
     ("Five people stand in a line. Eve is first. Cal is last. Ana is somewhere in front of Ben. Dee is directly behind Ben. What is the order from first to last?", r"Eve.*Ana.*Ben.*Dee.*Cal"),
     ("How many zeros are at the end of 100! (100 factorial)?", r"\b24\b"),
     ("How many times does the letter r appear in 'strawberry raspberry'?", r"\b6\b|\bsix\b"),
     ("A snail is at the bottom of a 10 meter well. Each day it climbs 3 meters and each night it slips back 2 meters. On which day does it get out?", r"\b8(?:th)?\b|eighth"),
     ("What is the area of a triangle with sides 13, 14 and 15?", r"\b84\b")]
# harder still: run with --hard
HARD = [Q[0],
        ("What is the remainder when 7^100 is divided by 5?", r"\b1\b"),
        ("In how many ways can 5 people sit around a round table if two of them, Al and Bo, refuse to sit next to each other? (Turning the table doesn't make a new way.)", r"\b12\b|twelve"),
        ("If x + 1/x = 3, what is x^3 + 1/x^3?", r"\b18\b"),
        ("A bag has 5 red and 3 blue marbles. You take out 2 without putting any back. What is the chance they are the same color?", r"13/28|\\frac\{13\}\{28\}|46\.4"),
        ("What is the smallest positive number that leaves remainder 2 when divided by 3, remainder 3 when divided by 5, and remainder 2 when divided by 7?", r"\b23\b"),
        ("How many times does the letter e appear in 'The quick brown fox jumps over the lazy dog'?", r"\b3\b|three"),
        ("Anna is 24. She is twice as old as Ben was when Anna was as old as Ben is now. How old is Ben now?", r"\b18\b"),
        ("A 5 kg box is pushed with 20 N along a floor. The friction coefficient is 0.2 and g is 10 m/s^2. What is its acceleration?", r"\b2(?:\.0+)?\b\s*(?:m|\\)"),
        ("What is the smaller angle between the hands of a clock at 3:40?", r"\b130\b")]
END = " End with 'Answer:' and the answer in one short sentence."
SYS = {"quick": "Answer correctly. Think in at most 3 short lines." + END,
       "steps": "Work the problem out step by step, then check your result against the question a second way. If the check "
                "fails, fix it. Keep every step short." + END,
       "think": "Solve the problem." + END}
LIMIT = {"quick": 250, "steps": 900, "think": 3000}


def ask(way, model, q):
    body = {"model": model, "stream": False, "think": way == "think", "keep_alive": "10m",
            "messages": [{"role": "system", "content": SYS[way]}, {"role": "user", "content": q}],
            "options": {"num_ctx": 6144, "num_thread": 6, "temperature": 0, "num_predict": LIMIT[way]}}
    t = time.time()
    d = json.load(urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:11434/api/chat", json.dumps(body).encode()), timeout=1800))
    return d["message"].get("content", ""), time.time() - t, d.get("eval_count"), d.get("done_reason")


if __name__ == "__main__":
    out = Path(__file__).parent / "results" / "think_hard.jsonl"
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if "--hard" in sys.argv:
        Q = HARD
    only = next((set(map(int, a[7:].split(","))) for a in sys.argv if a.startswith("--only=")), None)
    for spec in args:
        way, model = spec.split(":", 1)
        right, secs = 0, []
        for i, (q, good) in enumerate(Q, 1):
            if only and i not in only:
                continue
            o, s, n, why = ask(way, model, q)
            final = re.split(r"answer\W*:", o, flags=re.I)[-1].strip() if re.search(r"answer\W*:", o, re.I) else ""
            ok = bool(re.search(good, final, re.S))
            right += ok
            secs.append(s)
            with out.open("a") as f:
                f.write(json.dumps({"way": way, "model": model, "n": i, "ok": ok, "s": round(s, 1), "tokens": n, "end": why, "final": final[:300], "full": o[-1500:]}) + "\n")
            print(way, model, i, "ok" if ok else "WRONG", f"{s:.0f}s", n, why, final[:110].replace("\n", " "), flush=True)
        print(f"== {way:6} {model:16} {right}/{len(secs)}  typical {st.median(secs):.0f}s  longest {max(secs):.0f}s", flush=True)
