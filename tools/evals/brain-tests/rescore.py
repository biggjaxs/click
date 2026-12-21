"""Marks all saved answers again with the current rules, and prints one table."""
import glob, json
from smarts_test import GROUPS
out = []
for f in glob.glob("results/*.json"):
    d = json.load(open(f))
    checks = [(g, q, c) for g, _, items in GROUPS for q, c in items]
    for r, (g, q, c) in zip(d["rows"], checks):
        assert r["q"] == q
        r["ok"] = bool(r["a"]) and r["stop"] != "error" and bool(c(r["a"].replace("\u2019", "'")))
    json.dump(d, open(f, "w"), indent=1)
    n = {g: sum(r["ok"] for r in d["rows"] if r["group"] == g) for g, _, _ in GROUPS}
    t = sorted(r["total"] for r in d["rows"]); s = sorted(r["tps"] for r in d["rows"])
    cut = sum(r["stop"] in ("length", "error") for r in d["rows"])
    out.append((sum(n.values()), d["model"], n, t[len(t)//2], s[len(s)//2] * .75, cut))
for tot, m, n, t, s, cut in sorted(out, reverse=True, key=lambda x: x[0]):
    print(f"{m[:34]:34} {tot}/41", n, f"typical answer {t}s, ~{s:.1f} words/s, cut off/errors {cut}")
