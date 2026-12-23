"""Show Roxxe's notification cards and photograph them while they slide in (looks for flicker, cut-off words, warnings)."""
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / p) for p in ("shared", "pi-hub", "pc-companion")]
out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
from PySide6.QtCore import QTimer, qInstallMessageHandler  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

said = []
qInstallMessageHandler(lambda kind, ctx, text: said.append(text))
app = QApplication([])
from companion.cards import SuggestionCard  # noqa: E402

card = SuggestionCard()
offers = [{"say": "Your meeting with Sam starts in 10 minutes. Want me to open your notes from last time?", "label": "Open notes"},
          {"say": "A new version of Roxxe is ready.", "label": "ok", "info": True},
          {"say": "You have 3 invoices that are more than two weeks late. I can write a friendly reminder for each one so you only "
                  "have to check them and press send.", "label": "Write them"}]
seen, shots = [], []


def snap():
    from PIL import ImageGrab

    g = card.frameGeometry()
    seen.append((round(time.time() - t0, 2), card.isVisible(), round(card.windowOpacity(), 2), g.x(), g.y(), g.width(), g.height()))
    if len(seen) % 4 == 0 and len(shots) < 12:
        img = ImageGrab.grab(xdisplay=None if sys.platform == "win32" else os.environ.get("DISPLAY"))
        shots.append(1)
        img.crop((max(0, img.width - 480), 0, img.width, 320)).save(out / f"card{len(shots):02d}.png")


t0 = time.time()
tick = QTimer()
tick.timeout.connect(snap)
tick.start(60)
card.show_offer(offers[0], None)
QTimer.singleShot(1500, lambda: card._close(False))
QTimer.singleShot(1600, lambda: card.show_offer(offers[1], None))  # the next one arrives while the first is leaving
QTimer.singleShot(3200, lambda: seen.append(("second card still there", card.isVisible())))
QTimer.singleShot(3300, lambda: card._close(False))
QTimer.singleShot(4300, lambda: card.show_offer(offers[2], None))
QTimer.singleShot(6200, app.quit)
app.exec()
(out / "cards.txt").write_text("\n".join(map(str, seen)) + "\n\nQt said:\n" + "\n".join(sorted(set(said))) + f"\n({len(said)} times)", encoding="utf-8")
print("second card stayed:", ("second card still there", True) in seen, "| warnings:", len(said))
