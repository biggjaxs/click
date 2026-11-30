"""How close Click's 4-bit format stays to the 8-bit original: both read the same texts word by word and we
compare their next-word choices (top-1 agreement) and how different their probabilities are (KL)."""
import sys

import numpy as np

sys.path.insert(0, __file__.rsplit("/tests/", 1)[0])
from click_engine.model import Model  # noqa: E402

path = sys.argv[1]
TEXTS = [
    "<|im_start|>user\nopen safari and play some drake<|im_end|>\n<|im_start|>assistant\n{\"steps\":[{\"skill\":\"open_app\",\"app\":\"Safari\"},{\"skill\":\"play_music\",\"query\":\"drake\"}]}",
    "<|im_start|>user\nWhy is the sky blue?<|im_end|>\n<|im_start|>assistant\nThe sky looks blue because sunlight is scattered by the gases in the air. Blue light has a shorter wavelength, so it is scattered much more than red light.",
    "<|im_start|>user\nHow do I make a new folder on my Mac?<|im_end|>\n<|im_start|>assistant\nIn Finder, click File in the menu bar, then choose New Folder. You can also press Shift, Command and N together.",
    "The history of the printing press begins in the fifteenth century, when Johannes Gutenberg developed a system of movable metal type that made books far cheaper to produce.",
]


def logprobs(m, toks):
    out = []
    lg = m.prefill(toks[:1]).copy()
    for t in toks[1:]:
        z = lg - lg.max()
        out.append(z - np.log(np.exp(z).sum()))
        lg = m.step(t).copy()
    return out


ref = Model(path, n_ctx=1024, q4=0)
seqs = [ref.tok.encode(t) for t in TEXTS]
base = [logprobs(ref, s) for s in seqs]
ref.close()
for flags in (1, 3):
    m = Model(path, n_ctx=1024, q4=flags)
    agree, kl, nll_a, nll_b, n = 0, 0.0, 0.0, 0.0, 0
    for s, bs in zip(seqs, base):
        for i, (a, b) in enumerate(zip(logprobs(m, s), bs)):
            agree += int(np.argmax(a) == np.argmax(b))
            p = np.exp(b)
            kl += float((p * (b - a)).sum())
            nll_a -= a[s[i + 1]]
            nll_b -= b[s[i + 1]]
            n += 1
    m.close()
    print(f"q4={flags}: same top word {agree / n:.1%}, KL {kl / n:.4f}, "
          f"perplexity {np.exp(nll_a / n):.3f} vs 8-bit {np.exp(nll_b / n):.3f}")
