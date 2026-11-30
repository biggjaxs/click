"""Speed + quality bench for Roxxe Engine: python tests/bench.py MODEL.gguf [threads]
Prints reading speed (a 600-token prompt), writing speed (greedy), and the first words (to check it's sane)."""
import sys
import time

import numpy as np

sys.path.insert(0, __file__.rsplit("/tests/", 1)[0])
from click_engine.model import Model  # noqa: E402

path = sys.argv[1]
th = int(sys.argv[2]) if len(sys.argv) > 2 else None
t = time.time()
m = Model(path, n_ctx=2048, threads=th)
print(f"load {time.time() - t:.1f}s")
long = ("The quick brown fox jumps over the lazy dog while the farmer counts his sheep in the meadow. " * 30)
toks = m.tok.encode(f"<|im_start|>user\n{long}\nSummarize that in one sentence.<|im_end|>\n<|im_start|>assistant\n")
m.prefill(toks[:8]); m.cached = []
t = time.time(); m.prefill(toks); pf = time.time() - t
print(f"read {len(toks)} tokens in {pf:.2f}s = {len(toks) / pf:.0f} tok/s")
q = m.tok.encode("<|im_start|>user\nWrite a short story about a robot who learns to paint.<|im_end|>\n<|im_start|>assistant\n")
lg = m.prefill(q)
out = []
t = time.time()
for _ in range(64):
    tid = int(np.argmax(lg))
    if tid in m.eos:
        break
    out.append(tid)
    lg = m.step(tid)
dt = time.time() - t
print(f"wrote {len(out)} tokens in {dt:.2f}s = {len(out) / dt:.1f} tok/s")
print(repr(m.tok.decode(out)[:160]))
