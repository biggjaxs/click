"""Same 8 questions to each brain, one at a time, nothing downloading. Gives the middle time."""
import json, statistics as st, subprocess
from smarts_test import *
pick = [(SCREEN_SYS, SCREEN[i][0]) for i in (1, 4, 9)] + [(TOOLS_SYS, TOOLS[i][0]) for i in (1, 3, 8)] + [(HONEST_SYS, HONEST[3][0]), (READ_SYS, READ[1][0])]
out = {}
for m in ["hf.co/Hcompany/Holo4-35B-A3B-GGUF:Q4_K_M", "gpt-oss:20b", "qwen3.5:9b", "qwen3.5:4b", "gemma4:12b", "qwen2.5:3b"]:
    think = None if m.startswith("qwen2.5") else False
    ask(m, "Be brief.", "hi", think)
    r = [ask(m, s, q, think) for s, q in pick]
    out[m] = {"first": st.median(x[1] for x in r), "total": st.median(x[2] for x in r), "wps": st.median(x[3] for x in r) * .75}
    print(m[:34], {k: round(v, 1) for k, v in out[m].items()}, flush=True)
    if not m.startswith("qwen2.5:"): subprocess.run(["ollama", "stop", m], capture_output=True)
json.dump(out, open("speed.json", "w"), indent=1)
