"""Which brain gets homework boxes right? Short questions the way Roxxe reads them off a page; the answer is checked.
pc-companion/.venv/bin/python tools/evals/brain-tests/homework_answers.py qwen2.5:3b qwen3.5:4b qwen3.5:9b [--web]"""
import asyncio, json, os, re, sys, time, urllib.request
R = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path[:0] = [R + "/pi-hub", R + "/shared"]
from app import imagine

Q = [  # (instructions above it, question, right answer, wrong if it has this)
    ("", "What is the powerhouse of the cell?", "mitochondri"), ("", "What gas do plants take in during photosynthesis?", "carbon dioxide|co2"),
    ("", "What green pigment in leaves captures sunlight?", "chlorophyll"), ("", "How many chromosomes are in a normal human body cell?", r"\b46\b"),
    ("", "The Declaration of Independence was signed in the year ____.", "1776"),
    ("", "The first president of the United States was (blank) and the general who lost at Yorktown was ____.", "cornwallis"),
    ("", "____ was the country in Europe that helped the Americans with ships and soldiers.", "france"),
    ("", "Colonists dumped ____ into the harbor of the city of (blank) in 1773.", r"\btea\b"),
    ("", "Colonists dumped (blank) into the harbor of the city of ____ in 1773.", "boston"),
    ("", "Who wrote most of the Declaration of Independence?", "jefferson"),
    ("", "Planet: Jupiter. Number in order from the Sun: ____", r"\b5|fifth"), ("", "Planet: Mars. Rocky or gas? ____", "rocky"),
    ("", "Which planet has the Great Red Spot?", "jupiter"),
    ("Translate into Spanish", "1. the dog ____", r"\bel perro"), ("Translate into Spanish", "I eat breakfast. ____", "desayun"),
    ("Conjugate the verb in the present tense", "Yo (hablar) ____ español.", r"\bhablo\b"),
    ("Conjugate the verb in the present tense", "Nosotros (comer) ____ pizza.", r"\bcomemos\b"),
    ("", "The layer of Earth between the crust and the core is the ____.", "mantle"),
    ("", "Water changing from a liquid to a gas is called ____.", "evaporat|vapori"),
    ("", "What is the chemical symbol for sodium?", r"\bna\b"), ("", "How many protons does carbon have?", r"\b6\b|six"),
    ("", "Force equals mass times ____.", "accelerat"), ("", "What is the capital of Australia?", "canberra"),
    ("", "The longest river in South America is the ____.", "amazon"), ("", "Who wrote Romeo and Juliet?", "shakespeare"),
    ("Write the correct form", "The past tense of 'go' is ____.", r"\bwent\b"), ("", "A word that means the opposite of 'ancient' is ____.", "modern|new|recent|young|contemporary"),
    ("", "The three branches of the U.S. government are legislative, judicial, and ____.", "executive"),
    ("", "In what year did World War II end?", "1945"), ("", "Which amendment to the U.S. Constitution ended slavery?", r"13|thirteenth"),
    ("", "Find the area of a triangle with base 10 cm and height 6 cm.", r"\b30\b"), ("", "What is the next number in the pattern: 2, 6, 18, 54, ____", r"\b162\b"),
    ("", "Write 0.75 as a fraction in simplest form.", r"\b3/4\b"), ("", "A shirt costs $25 and is 20% off. What is the sale price?", r"\b20\b"),
    ("", "Evaluate 2a + b when a = 4 and b = 5.", r"\b13\b"), ("", "A pizza is cut in 8 slices. Sam eats 3. What fraction is left?", "5/8"),
    ("", "Find the slope of the line through (2, 3) and (6, 11).", r"\b2\b"), ("", "Round 3,476 to the nearest hundred.", r"3,?500"),
    ("", "Simplify: 3(x + 4) - 2x", r"x\s*\+\s*12"), ("", "What is the perimeter of a rectangle that is 7 m by 4 m?", r"\b22\b"),
]
from app import homework_boxes as hb

TITLES = {"cornwallis": "American Revolution Worksheet", "france": "American Revolution Worksheet", "boston": "American Revolution Worksheet",
          r"\btea\b": "American Revolution Worksheet", "1776": "American Revolution Worksheet"}
EARLIER = [("The first president of the United States was ____ and the general who lost at Yorktown was (blank).", "George Washington"),
           ("Colonists dumped ____ into the harbor of the city of (blank) in 1773.", "tea")]


def ask(m, prompt, n=40):
    b = {"model": m, "stream": False, "think": False, "keep_alive": "10m", "messages": [{"role": "user", "content": prompt}], "options": {"num_ctx": 4096, "num_predict": n, "temperature": 0}}
    return json.load(urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:11434/api/chat", json.dumps(b).encode()), timeout=600))["message"]["content"].strip()


if __name__ == "__main__":
    web, all_ = "--web" in sys.argv, {}
    for m in [a for a in sys.argv[1:] if not a.startswith("--")]:
        ok, ts = 0, []; all_[m] = []
        for told, q, want in Q:
            t = time.time()
            if web:
                from app.websearch import web_search
                try:
                    res = asyncio.run(asyncio.wait_for(web_search(q), 8))
                except Exception:
                    res = []
                src = "\n".join(f"- {r.get('title', '')}: {r.get('snippet', '')}" for r in (res or [])[:4])[:1800]
                p = imagine.SHORT_ANSWER_WEB_PROMPT.format(q=f"{told}: {q}" if told else q, sources=src)
            else:
                asked = hb.in_sentence(q, EARLIER)
                p = hb.prompt(asked, TITLES.get(want, ""), told, "", False)
            a = ask(m, p)
            a = a if web else hb.tidy(a, asked, False)
            all_[m].append(a)
            ts.append(time.time() - t)
            good = bool(re.search(want, a, re.I)) and len(a) < 120
            ok += good
            if not good:
                print("  X", q[:70], "=>", a[:100].replace("\n", " "), flush=True)
        print(f"== {m}{' + web' if web else ''}: {ok}/{len(Q)}  typical {sorted(ts)[len(ts)//2]:.1f}s", flush=True)
    if len(all_) == 2:
        a, b = all_.values()
        for (t, q, want), x, y in zip(Q, a, b):
            nx, ny = (re.sub(r"[^a-z0-9/]+", " ", v.lower()).strip() for v in (x, y))
            if not (nx in ny or ny in nx):
                print("  differ:", q[:60], "|", x[:40], "|", y[:40], "| right:", want)
