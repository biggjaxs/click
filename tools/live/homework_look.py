"""What Roxxe sees on a homework page (nothing is typed). pc-companion/.venv/bin/python tools/live/homework_look.py page.html ... [--flat]
With no page: the window that's in front."""
import os
import subprocess
import sys
import time

R = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path[:0] = [os.path.join(R, "pc-companion"), os.path.join(R, "shared")]
from companion import docs, placeanswers as pa, quiz  # noqa: E402


def safari(page: str) -> int:
    subprocess.run(["open", "-a", "Safari", os.path.abspath(page)], check=True)
    time.sleep(3)
    return int(subprocess.run(["pgrep", "-x", "Safari"], capture_output=True, text=True).stdout.split()[0])


if __name__ == "__main__":
    pages = [a for a in sys.argv[1:] if not a.startswith("--")]
    for p in pages or [""]:
        pid = safari(p) if p else docs.front_window_owner()[0]
        t = time.time()
        flat = quiz._flatten(pid)
        print("\n==", p, f"{time.time() - t:.1f}s")
        if "--flat" in sys.argv:
            for f in flat:
                print("  ", {k: (round(v) if isinstance(v, float) else v) for k, v in f.items() if k != "el"})
        for q in quiz.group(flat):
            print(q["n"], q["kind"], "|", q["question"][:150], "|", [o["label"][:25] for o in q["options"]], len(q["fields"]))
