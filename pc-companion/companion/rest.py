"""Roxxe rests when nobody is using it: it gives the Mac its memory and processor back, and wakes up the moment you
come back.

- While you use Roxxe: answers come first (the models stay loaded and nothing else competes with them).
- 10 minutes without a question: the big Smart model (about 6 GB of memory) leaves memory.
- 30 minutes without a question, or 10 minutes with you away from the Mac (no mouse or keyboard): every Roxxe model
  leaves memory. Background extras (suggestions, news checks, screen notes) rest while you're away
  (callmode.calm()), and the orb nearly stops drawing.
- You come back to Roxxe (open the chat or the mini chat, click the orb, say "Hey Roxxe", start typing) or back to the
  Mac after a break: the everyday models load again in the background, so the first answer is quick. They stay ready
  for 10 minutes even without a question.

Only Roxxe's own models are unloaded (other apps using Ollama keep theirs). Measured on this 2018 MacBook Pro
(Dec 21): idle, Roxxe held three models (about 10 GB) and redrew the orb 30 times a second (about 40% of a core).
"""
from __future__ import annotations

import logging
import threading
import time

log = logging.getLogger("click.rest")

SMART_IDLE_S = 10 * 60    # the Smart model leaves after this long without being used
ALL_IDLE_S = 30 * 60      # every model leaves after this long without a question
AWAY_IDLE_S = 10 * 60     # ...or after this long without a question while you're away from the Mac
AWAY_S = 5 * 60           # no mouse or keyboard for this long: you're away
WOKEN_GRACE_S = 10 * 60   # woken without a question (you opened the chat, came back to the Mac): ready this long

_inf = None               # the Inference (set by the app)
last_used = time.time()   # the last question / request to Roxxe's models
_smart_at = 0.0           # the last time the Smart model was asked
_resting = False          # every model unloaded
_smart_out = False
_lock = threading.Lock()
_bg = 0                   # background AI work going on right now


after_wake = None         # set by the hub: re-read Roxxe's instructions once the models are back


def background(on: bool) -> None:
    global _bg
    _bg = max(0, _bg + (1 if on else -1))


def touch() -> None:
    """The person sent Roxxe a message."""
    global last_used
    last_used = time.time()


def attach(inference) -> None:
    global _inf
    _inf = inference


def note_used(role: str | None = None) -> None:
    """A real request (not a warm-up) is going to a model."""
    global last_used, _smart_at, _resting, _smart_out
    if _bg:
        return  # Roxxe's own background work isn't somebody using it: it never keeps the models in memory
    last_used = time.time()
    if role == "smart":
        _smart_at, _smart_out = last_used, False
    _resting = False


def resting() -> bool:
    return _resting


def idle_s(now: float | None = None) -> float:
    return (now or time.time()) - last_used


def wake(reason: str = "") -> None:
    """You came back to Roxxe: load the everyday models in the background (no-op when they're already loaded)."""
    global _resting, last_used
    inf = _inf
    if inf is None:
        return
    with _lock:
        was = _resting
        _resting = False
        # Count the wake as a use, so the idle timer doesn't send the models straight back out. (It did: you opened
        # the chat after a night away, the models started loading, and a second later "no questions for 633 min"
        # unloaded them again, so the first question had to load everything from scratch.) Without a question
        # they rest again WOKEN_GRACE_S later.
        last_used = max(last_used, time.time() - (ALL_IDLE_S - WOKEN_GRACE_S))
    if not was and time.time() - getattr(wake, "_at", 0) < 120:
        return  # already awake (and checked recently)
    wake._at = time.time()
    if was:
        log.info("waking up (%s): loading the everyday models", reason or "you're back")

    def run():
        import asyncio

        try:
            asyncio.run(inf.warm_up())
            if was and after_wake:
                after_wake()
        except Exception:  # noqa: BLE001
            log.debug("wake failed", exc_info=True)
    threading.Thread(target=run, name="roxxe-wake", daemon=True).start()


_was_away = False


def check(away_s: float, now: float | None = None) -> str | None:
    """Called every few seconds (calls.py loop). Unloads what nobody is using. Returns what it did, for the log/tests."""
    global _resting, _smart_out, _was_away
    inf = _inf
    now = now or time.time()
    idle = now - last_used
    away = away_s >= AWAY_S
    came_back, _was_away = _was_away and away_s < 5, away
    if inf is None:
        return None
    if _resting:
        if came_back:  # you're back at the Mac after a break: get ready before you even open Roxxe
            wake("you're back at the Mac")
            return "wake"
        return None
    if idle >= ALL_IDLE_S or (away and idle >= AWAY_IDLE_S):
        _resting, _smart_out = True, True
        log.info("resting: no questions for %d min%s: Roxxe's models leave memory", idle // 60, " and you're away" if away else "")
        threading.Thread(target=inf.unload, args=(None,), name="roxxe-rest", daemon=True).start()
        return "all"
    smart = inf.smart_model() if hasattr(inf, "smart_model") else None
    if smart and not _smart_out and now - _smart_at >= SMART_IDLE_S:
        _smart_out = True
        log.info("the Smart model hasn't been used for 10 minutes: it leaves memory")
        threading.Thread(target=inf.unload, args=([smart],), name="roxxe-rest", daemon=True).start()
        return "smart"
    return None
