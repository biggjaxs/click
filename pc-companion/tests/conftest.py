import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parent / "shared"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(autouse=True)
def _somebody_at_a_cool_mac(monkeypatch):
    """Tests don't depend on whether somebody is at this Mac, or how hot it is, while they run."""
    from companion import brain, callmode

    monkeypatch.setattr(brain, "idle_seconds", lambda: 0.0)
    callmode.set_away(False)
    callmode.set_hot(False)
    callmode.set_speed(100)
    yield
