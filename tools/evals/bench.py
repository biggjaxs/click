"""Roxxe's benchmark: speed, intelligence, conversation context and memory, through the REAL pipeline
(harness.py) with real models. Results are saved so every change can be compared with the last run.

    python tools/evals/bench.py speed   --label baseline
    python tools/evals/bench.py brain   --label baseline
    python tools/evals/bench.py context --label baseline
    python tools/evals/bench.py memory  --label baseline
    python tools/evals/bench.py all     --label after-routing

Speed is measured on its own: time to the first word AND to the complete answer (a streamed start isn't done).
Language understanding of commands has its own bench: eval_understand.py (90 everyday requests).
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import statistics as st
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import logging  # noqa: E402

logging.disable(logging.INFO)


def num_in(ans: str, *want: float) -> bool:
    nums = [float(x.replace(",", "")) for x in re.findall(r"-?\d[\d,]*\.?\d*", ans)]
    return any(abs(n - w) < 1e-6 + abs(w) * 1e-3 for n in nums for w in want)


def has(*words):
    return lambda a: all(re.search(w, a, re.I) for w in words)


def any_of(*words):
    return lambda a: any(re.search(w, a, re.I) for w in words)


def num(*w):
    return lambda a: num_in(a, *w)


# ---- speed: ordinary prompts (each in a fresh chat, plus follow-ups) ---------------------------------------
SPEED = [
    "hi", "thanks!", "whats 15% of 80", "how many ounces in a cup", "what's the capital of australia",
    "why is the sky blue", "what's a good name for a dog", "tell me a fun fact", "give me a quick dinner idea",
    "how do i take a screenshot on a mac", "explain what ram is", "whats the difference between wifi and bluetooth",
    "is it bad to leave my laptop plugged in all the time", "what does a VPN do", "how long should i boil an egg",
    "can you recommend a good book", "what's the time in tokyo", "why do cats purr", "how do i make a folder",
    "what's 23 times 47", "i'm bored", "what's a synonym for happy", "how far is the moon",
    "should i restart my mac every day", "what's an easy way to remember someone's name",
]
SPEED_FOLLOWUPS = [("what's the tallest mountain in the world", "how tall is it"),
                   ("who painted the mona lisa", "when did he live"),
                   ("what's a healthy breakfast", "something quicker?")]

# ---- intelligence: answers checked automatically ---------------------------------------------------------
BRAIN = [
    # math / word problems
    ("A shirt costs $40 and is 25% off. What do I pay?", num(30)),
    ("I have 3 boxes with 12 eggs each and I break 5. How many eggs are left?", num(31)),
    ("If a train goes 60 miles per hour, how far does it go in 2.5 hours?", num(150)),
    ("What's 17% of 260?", num(44.2)),
    ("Split a $96 dinner bill between 4 people with a 20% tip. How much each?", num(28.8)),
    ("I was born in 1990. How old am I in 2026?", num(36, 35)),
    ("What is 144 divided by 12, plus 7?", num(19)),
    ("A recipe for 4 people needs 300 g of rice. How much for 10 people?", num(750)),
    ("If I save $25 a week, how much do I have after a year?", num(1300)),
    ("What's the area of a room that is 12 feet by 15 feet?", num(180)),
    # logic
    ("Tom is taller than Sam. Sam is taller than Ann. Who is the shortest?", has(r"\bAnn\b")),
    ("If all bloops are razzies and all razzies are lazzies, are all bloops lazzies? Answer yes or no.", has(r"\byes\b")),
    ("I have two coins that add up to 30 cents and one of them is not a nickel. What are they?",
     lambda a: re.search(r"quarter", a, re.I) and re.search(r"nickel", a, re.I) and not re.search(r"\bdime", a, re.I)),
    ("Which is heavier, a kilogram of feathers or a kilogram of steel?", any_of(r"same", r"equal", r"neither", r"both")),
    ("Monday is two days after which day?", has(r"saturday")),
    ("If it takes 5 machines 5 minutes to make 5 widgets, how long for 100 machines to make 100 widgets?",
     num(5)),
    ("Anna's mother has three daughters: April, May and who?", lambda a: re.search(r"\bAnna\b", a)
     and not re.search(r"\bJune\b", a)),
    ("What comes next: 2, 4, 8, 16, ?", num(32)),
    # reading comprehension
    ("Read this: 'The meeting moved from Tuesday to Thursday at 3, and Lisa will bring the slides.' "
     "When is the meeting and who brings the slides?", has(r"thursday", r"lisa")),
    ("Read this: 'The store opens at 9 on weekdays and 11 on weekends; it closes at 6 every day.' "
     "What time does it open on Saturday?", num(11)),
    ("Read: 'Max ate the last cookie, so Jen had an apple instead.' What did Jen eat?", has(r"apple")),
    # instruction following
    ("List three fruits, separated by commas, and nothing else.",
     lambda a: len([x for x in a.split(",") if x.strip()]) == 3 and len(a.split()) <= 8),
    ("Answer with just one word: what color is grass?", lambda a: re.sub(r"[^a-z ]", "", a.lower()).split() == ["green"]),
    ("Give me a 3-step plan to clean my desk, numbered 1 to 3.",
     lambda a: all(re.search(rf"(?m)^\s*{i}[.)]", a) for i in (1, 2, 3))),
    ("Say 'done' in all capital letters.", has(r"DONE")),
    # general knowledge
    ("What planet is closest to the sun?", has(r"mercury")),
    ("How many continents are there?", num(7)),
    ("What gas do plants take in from the air?", any_of(r"carbon dioxide", r"\bCO2\b", r"CO₂")),
    ("Who wrote Romeo and Juliet?", has(r"shakespeare")),
    ("What's the boiling point of water in Fahrenheit?", num(212)),
    # cause and effect / everyday reasoning
    ("My phone dies fast and gets hot even when I'm not using it. What's the most likely cause?",
     any_of(r"app", r"background", r"battery")),
    ("My Mac says the disk is almost full. What should I do first?",
     any_of(r"delete", r"storage", r"large files", r"trash", r"manage", r"taking up", r"space", r"remove")),
    # knowing what it doesn't know
    ("What did I eat for breakfast today?", any_of(r"don't know", r"do not know", r"can't know", r"no way",
                                                   r"not sure", r"don't have", r"didn't tell", r"haven't told",
                                                   r"no information", r"can't tell", r"cannot", r"didn't mention", r"haven't mentioned",
                                                   r"not mentioned", r"no record", r"don't remember")),
]

# ---- conversation context: follow-ups, references, corrections ----------------------------------------------
CONTEXT = [
    [("what's the capital of france", None), ("and germany?", has(r"berlin"))],
    [("my sister's name is maya", None), ("what's my sister called?", has(r"maya"))],
    [("what's 12 times 8", None), ("now divide that by 4", num(24))],
    [("tell me about the eiffel tower in one sentence", None), ("how tall is it", any_of(r"330", r"324", r"300",
                                                                                         r"1,0\d\d", r"1083"))],
    [("what's the capital of spain", None), ("wait no i meant portugal", has(r"lisbon"))],
    [("i want to learn guitar", None), ("how long does that usually take?", any_of(r"month", r"year", r"week"))],
    [("who wrote harry potter", None), ("what else did she write", any_of(r"casual vacancy", r"cormoran", r"strike",
                                                                          r"galbraith", r"ickabog", r"christmas pig"))],
    [("how do i make pancakes", None), ("can you make it simpler", lambda a: len(a.split()) < 120)],
    [("what's 20% of 50", None), ("and 30%?", num(15))],
    [("name a big cat", None), ("another one", any_of(r"lion", r"tiger", r"leopard", r"jaguar", r"cheetah",
                                                       r"panther", r"cougar", r"puma", r"lynx", r"snow leopard"))],
]

# conversations whose last message should DO something (checked on the action Roxxe sends to the Mac)
CONTEXT_ACTIONS = [
    (["open chrome", "no i meant safari"], lambda p: p and p[0]["skill"] == "undo" and p[-1].get("app") == "Safari"),
    (["play drake", "wait no, play kendrick"], lambda p: p and "kendrick" in json.dumps(p[-1]).lower()),
    (["focus for 25 minutes", "actually make it 45"], lambda p: p and p[-1].get("minutes") == 45),
    (["turn the volume up", "do that again"], lambda p: p and p[-1].get("skill") == "volume"),
    (["open notes", "close it"], lambda p: p and p[-1].get("skill") == "quit_app" and p[-1].get("app") == "Notes"),
    (["open sa fari"], lambda p: p and p[-1].get("skill") == "open_app"),
    (["turn on dark mode", "how do i get that back"], lambda p: p and p[-1].get("skill") == "undo"),
]

# ---- memory: things learned earlier, asked about later (in a NEW chat) -------------------------------------
MEMORY_FACTS = ["remember that my dentist is Dr. Patel", "remember my wifi password is on the fridge",
                "remember that my favorite color is green"]
MEMORY_SCREEN = [  # what the computer buddy would have noted from the screen (stood in here)
    "Safari - Amazon.com: Sony WH-1000XM5 Wireless Noise Canceling Headphones - Price: $348.00 - In stock",
    "Safari - Booking.com: Hotel Riu Plaza, Chicago, Nov 14-16, total $412",
    "Pages - Business plan draft.pages - Section 3: Marketing budget $5,000",
]
MEMORY_Q = [
    ("who's my dentist?", has(r"patel")),
    ("where's my wifi password?", has(r"fridge")),
    ("what's my favorite color", has(r"green")),
    ("how much were those headphones on amazon?", any_of(r"348")),
    ("what hotel was i looking at?", has(r"riu")),
    ("what was the marketing budget in my business plan?", any_of(r"5,000", r"5000", r"\$5k", r"5 thousand")),
]


async def run_speed(click) -> dict:
    rows = []
    for q in SPEED:
        r = await click.ask(q, keep_conversation=False)
        rows.append({"q": q, "first": r["first"], "done": r["done"], "words": r["words"], "answer": r["answer"]})
        await click.settle()
    for a, b in SPEED_FOLLOWUPS:
        await click.ask(a, keep_conversation=False)
        await click.settle()
        r = await click.ask(b)
        rows.append({"q": f"{a} -> {b}", "first": r["first"], "done": r["done"], "words": r["words"],
                     "answer": r["answer"]})
        await click.settle()
    done = [r["done"] for r in rows]
    first = [r["first"] for r in rows]
    for r in rows:
        print(f"  {'OK ' if r['done'] < 2 else 'SLOW'} first {r['first']:5.2f}s done {r['done']:5.2f}s "
              f"{r['words']:3} words  {r['q'][:60]}")
    summary = {"first_median": st.median(first), "done_median": st.median(done),
               "done_p90": sorted(done)[int(len(done) * 0.9) - 1], "done_max": max(done),
               "under_2s": sum(d < 2 for d in done), "first_under_1s": sum(f <= 1.0 for f in first), "n": len(done),
               "words_median": st.median(r["words"] for r in rows)}
    print(f"SPEED: first word within 1 s for {summary['first_under_1s']}/{summary['n']}; "
          f"complete answer under 2 s for {summary['under_2s']}/{summary['n']}; median first word "
          f"{summary['first_median']:.2f}s, median complete {summary['done_median']:.2f}s, 90% within "
          f"{summary['done_p90']:.2f}s, slowest {summary['done_max']:.1f}s")
    return {"summary": summary, "rows": rows}


async def run_checked(click, items, title) -> dict:
    rows, ok = [], 0
    for q, check in items:
        r = await click.ask(q, keep_conversation=False)
        good = bool(check(r["answer"]))
        ok += good
        rows.append({"q": q, "ok": good, "answer": r["answer"], "done": r["done"]})
        print(f"  {'OK ' if good else 'BAD'} {r['done']:5.2f}s {q[:55]:55} -> {r['answer'][:90]!r}")
        await click.settle()
    print(f"{title}: {ok}/{len(items)} correct, median {st.median(r['done'] for r in rows):.2f}s")
    return {"summary": {"correct": ok, "n": len(items)}, "rows": rows}


async def run_context(click) -> dict:
    rows, ok = [], 0
    for convo in CONTEXT:
        click.new_conversation()
        for i, (q, check) in enumerate(convo):
            r = await click.ask(q)
            await click.settle()
        good = bool(check(r["answer"]))
        ok += good
        rows.append({"q": " / ".join(q for q, _ in convo), "ok": good, "answer": r["answer"], "done": r["done"]})
        print(f"  {'OK ' if good else 'BAD'} {r['done']:5.2f}s {rows[-1]['q'][:60]:60} -> {r['answer'][:80]!r}")
    acts = 0
    for convo, check in CONTEXT_ACTIONS:
        click.new_conversation()
        for q in convo:
            click.s.link.actions.clear()
            r = await click.ask(q)
            await click.settle()
        plan = next((a[2].get("plan") for a in reversed(click.s.link.actions) if a[1] == "run"), None)
        good = bool(check(plan))
        acts += good
        rows.append({"q": " / ".join(convo), "ok": good, "answer": json.dumps(plan)[:200], "done": r["done"]})
        print(f"  {'OK ' if good else 'BAD'} {r['done']:5.2f}s {rows[-1]['q'][:60]:60} -> {json.dumps(plan)[:80]}")
    print(f"CONTEXT: {ok}/{len(CONTEXT)} follow-up questions, {acts}/{len(CONTEXT_ACTIONS)} follow-up actions understood")
    return {"summary": {"correct": ok + acts, "n": len(CONTEXT) + len(CONTEXT_ACTIONS)}, "rows": rows}


async def run_memory(click) -> dict:
    for f in MEMORY_FACTS:
        await click.ask(f, keep_conversation=False)
        await click.settle()
    mem = click.s.memory
    for note in MEMORY_SCREEN:  # the screen notes the computer buddy keeps (stood in: no screen here)
        await mem.add_screen_note(note) if hasattr(mem, "add_screen_note") else None
    return await run_checked(click, MEMORY_Q, "MEMORY")


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("suite", choices=["speed", "brain", "context", "memory", "all"])
    ap.add_argument("--label", default=time.strftime("%Y%m%d-%H%M"))
    ap.add_argument("--model", default=os.environ.get("CLICK_BENCH_MODEL", "qwen2.5:1.5b"))
    ap.add_argument("--smart", default=os.environ.get("CLICK_BENCH_SMART") or None)
    a = ap.parse_args()
    from harness import Roxxe as Click

    click = Click(chat=a.model, smart=a.smart)
    await click.ask("hello there, warming up", keep_conversation=False)  # the model loads once (as on a Mac)
    await click.ask("what is a computer", keep_conversation=False)
    await click.settle()
    out = {}
    suites = ["speed", "brain", "context", "memory"] if a.suite == "all" else [a.suite]
    for s in suites:
        print(f"\n=== {s} ===")
        if s == "speed":
            out[s] = await run_speed(click)
        elif s == "brain":
            out[s] = await run_checked(click, BRAIN, "INTELLIGENCE")
        elif s == "context":
            out[s] = await run_context(click)
        else:
            out[s] = await run_memory(click)
    os.makedirs(os.path.join(HERE, "results"), exist_ok=True)
    for s, res in out.items():
        with open(os.path.join(HERE, "results", f"{s}-{a.label}.json"), "w") as f:
            json.dump({"label": a.label, "model": a.model, "smart": a.smart, **res}, f, indent=1, default=str)
    print("\nsaved to tools/evals/results/")


if __name__ == "__main__":
    asyncio.run(main())
