"""Speed check (only when ROXXE_PROFILE=1): logs every step that takes longer than 0.15 s while answering."""
from __future__ import annotations

import functools
import inspect
import logging
import os
import time

log = logging.getLogger("click.profile")


def install() -> None:
    if os.environ.get("ROXXE_PROFILE") != "1":
        return
    from . import agent, assist, connect_chat, extras, guides, imagine, language, orchestrator, think

    def wrap_async(owner, name, fn):
        @functools.wraps(fn)
        async def w(*a, **k):
            t0 = time.perf_counter()
            try:
                return await fn(*a, **k)
            finally:
                dt = time.perf_counter() - t0
                if dt > 0.15:
                    log.info("SLOW %.2fs %s.%s", dt, owner, name)
        return w

    def wrap_sync(owner, name, fn):
        @functools.wraps(fn)
        def w(*a, **k):
            t0 = time.perf_counter()
            try:
                return fn(*a, **k)
            finally:
                dt = time.perf_counter() - t0
                if dt > 0.05:
                    log.info("SLOW %.2fs %s.%s (blocks)", dt, owner, name)
        return w

    cls = orchestrator.Orchestrator
    for name, fn in list(vars(cls).items()):
        if name in ("handle",) or name.startswith("__"):
            continue
        if inspect.iscoroutinefunction(fn):
            setattr(cls, name, wrap_async("orch", name, fn))
        elif inspect.isfunction(fn):
            setattr(cls, name, wrap_sync("orch", name, fn))
    for mod in (agent, assist, connect_chat, extras, guides, imagine, language, think):
        for name, fn in list(vars(mod).items()):
            if inspect.isfunction(fn) and fn.__module__ == mod.__name__ and not name.startswith("__"):
                w = wrap_async(mod.__name__.split(".")[-1], name, fn) if inspect.iscoroutinefunction(fn) else \
                    wrap_sync(mod.__name__.split(".")[-1], name, fn)
                setattr(mod, name, w)
                # names imported into the orchestrator module directly
                if getattr(orchestrator, name, None) is fn:
                    setattr(orchestrator, name, w)
    log.info("speed check on")
