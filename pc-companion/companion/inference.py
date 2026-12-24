"""Inference proxy: forwards chat and vision requests to Ollama, which listens on localhost only."""
from __future__ import annotations

import asyncio
import base64
import io
import json
import logging
import time
from typing import Awaitable, Callable

import httpx


from . import callmode

log = logging.getLogger("click.inference")
_WORDS = ("paper river table green window letter summer market train garden music bottle winter school doctor kitchen "
          "mountain coffee ticket yellow office bridge picture island basket camera engine flower hammer jacket").split()
SLOW_PC = 80.0  # pieces a second; the owner's 2018 MacBook reads about 120
SMART_NEEDS_GB = 9.0  # the 9B takes about 7 GB: leave room, so the Mac never has to squeeze


def free_gb() -> float:
    try:
        import psutil

        return psutil.virtual_memory().available / 1e9
    except Exception:  # noqa: BLE001
        return 99.0


POLITE_S = 30  # background downloads wait until nobody has asked anything for this long
KEEP_ALIVE = "45m"  # rest.py unloads unused models sooner; this is only the backstop if Roxxe itself stops
def _physical_cores() -> int:
    """The AI engine runs fastest with one thread per REAL core. Intel chips report twice as many
    (hyper-threading); using those extra threads makes answers slower, not faster. A 2018 i9 = 6."""
    import os
    import subprocess
    import sys

    if sys.platform == "darwin":
        try:
            return int(subprocess.run(["sysctl", "-n", "hw.physicalcpu"], capture_output=True, text=True,
                                      timeout=3).stdout.strip())
        except Exception:  # noqa: BLE001
            pass
    try:
        import psutil

        n = psutil.cpu_count(logical=False)
        if n:
            return n
    except Exception:  # noqa: BLE001
        pass
    return max(2, (os.cpu_count() or 4) // 2)


THREADS = max(2, _physical_cores())


class InferenceError(RuntimeError):
    pass


def to_jpeg_b64(image_b64: str) -> str:
    """Ollama reliably accepts PNG/JPEG; screenshots arrive as WebP."""
    from PIL import Image

    img = Image.open(io.BytesIO(base64.b64decode(image_b64))).convert("RGB")
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=88)
    return base64.b64encode(buf.getvalue()).decode()


class Inference:
    def __init__(self, settings, models: dict):
        self.settings = settings
        self.models = models

    @property
    def url(self) -> str:
        return self.settings["ollama_url"].rstrip("/")

    async def loaded_models(self) -> list[str]:
        try:
            async with httpx.AsyncClient(timeout=3) as c:
                r = await c.get(f"{self.url}/api/ps")
                return [m["name"] for m in r.json().get("models", [])]
        except Exception:  # noqa: BLE001
            return []

    async def installed_models(self) -> list[str]:
        try:
            async with httpx.AsyncClient(timeout=3) as c:
                r = await c.get(f"{self.url}/api/tags")
                return [m["name"] for m in r.json().get("models", [])]
        except Exception:  # noqa: BLE001
            return []

    def big_brain(self) -> str | None:
        """The one big model that does every job, if it's switched on and downloaded (else None: the usual models).
        ROXXE_BIG_BRAIN=1 switches it on for one run without changing the saved settings."""
        import os

        from .hardware import BIG_BRAIN

        on = os.environ.get("ROXXE_BIG_BRAIN") == "1" or self.settings.get("big_brain", False)
        return BIG_BRAIN if on and BIG_BRAIN in getattr(self, "_installed", set()) else None

    @property
    def patience(self) -> float:
        """How many times longer than usual to wait for an answer: the big brain is slow without a graphics chip."""
        return 8.0 if self.big_brain() and self.models.get("image_device") == "cpu" else 1.0

    @property
    def num_ctx(self) -> int:
        """Smaller working memory on processor-only computers = faster answers."""
        if self.big_brain():
            return 8192  # it reads pictures too, and they need the room (always the same size: changing it reloads)
        return 3072 if self.models.get("image_device") == "cpu" else 8192

    @property
    def vision_in_chat(self) -> bool:
        """True when the chat model can see images itself (no separate vision step needed)."""
        if self.big_brain():
            return True
        chat = self.models["chat"].lower()
        return chat == self.models["vision"].lower() or "-vl" in chat or "vl:" in chat

    def call_mode(self, light: bool) -> None:
        """A call started: every brain leaves memory (the small ones come back, on fewer cores, when they're needed).
        A call ended: get the usual ones ready again. Blocking: run in a thread."""
        if not light:
            asyncio.run(self.warm_up())
            return
        mine = set(getattr(self, "_installed", set())) & ({str(v) for v in self.models.values()} | {
            "qwen2.5-coder:3b", "qwen2.5:3b", "qwen3.5:4b", str(self.settings.get("code_model")), str(self.settings.get("big_model"))})
        try:
            for m in httpx.get(f"{self.url}/api/ps", timeout=5).json().get("models", []):
                if m["name"] in mine:  # only Roxxe's own; one that's answering right now leaves when it's done
                    httpx.post(f"{self.url}/api/generate", json={"model": m["name"], "keep_alive": 0}, timeout=120)
        except Exception:  # noqa: BLE001
            log.debug("couldn't free the brains for the call", exc_info=True)

    def _fit(self, model: str) -> str:
        """The model that's safe to use right now: during a call, or when memory is short, the 3B instead of a big one."""
        small = self.medium_model() or self.models["chat"]
        if model in (self.models["chat"], small):
            return model
        if callmode.active():
            return small
        if model == self.models.get("smart") and free_gb() < SMART_NEEDS_GB and model not in self._loaded_now():
            log.info("not enough free memory for %s: using %s", model, small)
            return small
        return model

    def _loaded_now(self) -> list[str]:
        try:
            return [m["name"] for m in httpx.get(f"{self.url}/api/ps", timeout=2).json().get("models", [])]
        except Exception:  # noqa: BLE001
            return []

    async def warm_up(self) -> None:
        """Load the model into memory right away so the first question is fast."""
        if callmode.active():
            return  # not in the middle of a call
        try:
            await self.refresh_installed()
            if self.models.get("image_device") == "cpu" and not self.speed():
                await asyncio.to_thread(self.measure_speed)  # (before loading a second brain that a slow computer shouldn't have)
            brain = self.big_brain()
            async with httpx.AsyncClient(timeout=900 if brain else 300) as c:
                same = {"num_ctx": self.num_ctx, "num_thread": THREADS}  # exactly what questions use: no reload later
                if brain:  # it does every job, so the small models aren't loaded next to it (there's no room)
                    await c.post(f"{self.url}/api/generate", json={"model": brain, "keep_alive": KEEP_ALIVE, "options": same})
                    return
                await c.post(f"{self.url}/api/generate", json={"model": self.models["chat"], "keep_alive": KEEP_ALIVE,
                                                                "options": same})
                med = self.medium_model()
                if med and not callmode.active():  # the mid-size model for facts and puzzles stays ready too
                    await c.post(f"{self.url}/api/generate", json={"model": med, "keep_alive": KEEP_ALIVE, "options": same})
                # the Smart model (about 6 GB) is no longer loaded ahead of time: it loads on its first question and
                # leaves memory after 10 minutes without one (rest.py), so an idle Roxxe doesn't hold it all day
            if callmode.active():  # a call started while they were loading: out again
                await asyncio.to_thread(self.call_mode, True)
        except Exception:  # noqa: BLE001 - Ollama not running yet; the first question will load it
            pass

    def smart_model(self) -> str | None:
        """The smart model, if Smart mode is on and it's downloaded (else None: the fast model answers)."""
        smart = self.models.get("smart")
        if not smart or smart == self.models["chat"] or not self.settings.get("smart_mode", False):
            return None
        return smart if smart in getattr(self, "_installed", set()) or \
            smart.removesuffix(":latest") in getattr(self, "_installed", set()) else None

    # ---- how quick is this computer? ---------------------------------------------------------------------------------
    def measure_speed(self) -> None:
        """How many pieces of text a second the everyday model reads here. Fresh text each time (what it remembers from before
        would look a hundred times quicker), the best of three when it's close (other programs slow it down). Blocking: run in a thread."""
        import random

        best = 0.0
        for _ in range(3):
            words = " ".join(random.choice(_WORDS) for _ in range(60))
            try:
                d = httpx.post(f"{self.url}/api/generate", timeout=120, json={
                    "model": self.models["chat"], "prompt": words, "stream": False, "keep_alive": KEEP_ALIVE,
                    "options": {"num_predict": 1, "num_ctx": self.num_ctx, "num_thread": THREADS}}).json()
                best = max(best, (d.get("prompt_eval_count") or 0) / max(1e-6, (d.get("prompt_eval_duration") or 0) / 1e9))
            except Exception:  # noqa: BLE001
                return
            if best >= SLOW_PC or best < SLOW_PC * 0.6:
                break  # clear enough: don't hold up the first question
        if best:
            self.settings.set("read_speed", {"model": self.models["chat"], "per_s": round(best, 1)})
            log.info("this computer reads %.0f pieces a second%s", best, ": one small brain does everything" if self.slow_pc() else "")
        callmode.set_slow_pc(self.slow_pc())

    def speed(self) -> float | None:
        s = self.settings.get("read_speed") or {}
        return s.get("per_s") if s.get("model") == self.models["chat"] else None

    def slow_pc(self) -> bool:
        """An older laptop without a graphics card: one small brain does everything, or people wait half a minute."""
        return self.models.get("image_device") == "cpu" and (self.speed() or SLOW_PC) < SLOW_PC

    def has(self, which: str) -> bool:
        m, inst = self.models.get(which), getattr(self, "_installed", set())
        return not m or m == self.models["chat"] or m in inst or m.removesuffix(":latest") in inst or f"{m}:latest" in inst

    def medium_model(self) -> str | None:
        """The mid-size model for facts and puzzles, once it's downloaded (else None: the fast model answers)."""
        if self.slow_pc():
            return None
        m = self.models.get("medium")
        inst = getattr(self, "_installed", set())
        if not m or m == self.models["chat"]:
            return None
        return m if m in inst or m.removesuffix(":latest") in inst or f"{m}:latest" in inst else None

    def planner_model(self) -> str | None:
        """A model trained for Roxxe's requests (tools/training), if one was added and it's installed."""
        p = self.settings.get("planner_model") or ""
        inst = getattr(self, "_installed", set())
        return p if p and (p in inst or f"{p}:latest" in inst) else None

    async def refresh_installed(self) -> None:
        try:
            self._installed = set(await self.installed_models())
        except Exception:  # noqa: BLE001
            pass

    def download_smart(self, progress=lambda pct: None, which: str = "smart", polite: bool = False) -> bool:
        """Get the smart (or medium) model once, quietly in the background. Blocking: run in a thread. polite: it stops while
        somebody is using Roxxe and carries on (where it was) once they haven't asked anything for half a minute."""
        from . import rest

        while polite:
            while rest.idle_s() < POLITE_S:
                time.sleep(2)
            done = self._download(progress, which, lambda: rest.idle_s() < POLITE_S)
            if done is not None:
                return done
        return bool(self._download(progress, which, lambda: False))

    def _download(self, progress, which: str, busy) -> bool | None:
        """None: it stepped aside."""
        smart = self.models.get(which)
        if not smart or smart == self.models["chat"]:
            return False
        import httpx as _h

        try:
            with _h.stream("POST", f"{self.url}/api/pull", json={"model": smart, "stream": True},
                           timeout=_h.Timeout(3600, connect=10)) as r:
                last = -1
                for line in r.iter_lines():
                    if not line.strip():
                        continue
                    if busy():
                        return None
                    d = json.loads(line)
                    if d.get("total") and d.get("completed"):
                        pct = int(d["completed"] * 100 / d["total"])
                        if pct != last and d["total"] > 100_000_000:
                            last = pct
                            progress(pct)
                    if d.get("status") == "success":
                        self._installed = set(getattr(self, "_installed", set())) | {smart}
                        return True
        except Exception as exc:  # noqa: BLE001
            log.warning("couldn't download the smart model: %s", exc)
        return False

    async def chat(self, payload: dict, emit: Callable[[dict], Awaitable[None]]) -> dict:
        if not callmode.active():
            return await self._chat(payload, emit)
        if self.__dict__.get("_turn") is None:
            self._turn = asyncio.Lock()
        async with self._turn:  # light mode: one brain at a time, so it never takes more than its few cores
            return await self._chat(payload, emit)

    def unload(self, models: list[str] | None = None) -> None:
        """Take Roxxe's own models (or just these) out of memory. Blocking: run in a thread."""
        mine = set(getattr(self, "_installed", set())) & ({str(v) for v in self.models.values()} | {
            "qwen2.5-coder:3b", "qwen2.5:3b", "qwen3.5:4b", str(self.settings.get("code_model")), str(self.settings.get("big_model"))})
        want = set(models) if models else mine
        try:
            for m in httpx.get(f"{self.url}/api/ps", timeout=5).json().get("models", []):
                if m["name"] in want and (models or m["name"] in mine):
                    httpx.post(f"{self.url}/api/generate", json={"model": m["name"], "keep_alive": 0}, timeout=120)
        except Exception:  # noqa: BLE001
            log.debug("couldn't unload", exc_info=True)

    async def _chat(self, payload: dict, emit: Callable[[dict], Awaitable[None]]) -> dict:
        from . import rest

        role = payload.get("role")
        warm = (payload.get("options") or {}).get("num_predict") == 1  # a warm-up read, not a question
        if warm and rest.resting():
            return {"model": "", "tool_calls": []}  # resting: don't load models back just to pre-read
        if not warm:
            rest.note_used(role)
        inst = getattr(self, "_installed", set())
        # code: a fast model, so programs and pages finish quickly. Measured on this Mac, a one-page app: Qwen2.5 3B
        # finished in 35 s; Qwen3.5 4B took 116 s and still hadn't finished. The coder version of the 3B is used when
        # it's installed. The "code_model" setting picks another (e.g. "qwen3.5:4b" for slower, more careful code).
        code_model = next((m for m in (self.settings.get("code_model"), "qwen2.5-coder:3b", "qwen2.5:3b", "qwen3.5:4b")
                           if m and (m in inst or f"{m}:latest" in inst)), None)
        # big: the smartest model that still answers in seconds (Qwen3.5 4B, it can also see pictures) for screen steps
        # the quick model got stuck on and for homework explanations. The "big_model" setting picks another.
        big_model = next((m for m in (self.settings.get("big_model"), "qwen3.5:4b") if m and (m in inst or f"{m}:latest" in inst)),
                         None)
        if role in ("big", "big_vision"):
            role, code_model = "code", big_model  # same model choice path as code (falls back to the 3B)
        model = (code_model or self.medium_model() or self.models["chat"]) if role == "code" else \
            self.models["vision"] if role == "vision" else (
            (self.smart_model() or self.models["chat"]) if role == "smart" else
            (self.planner_model() or self.medium_model() or self.models["chat"]) if role == "planner" else
            (self.medium_model() or self.models["chat"]) if role in ("medium", "reason") else self.models["chat"])
        brain = self.big_brain()
        model = self._fit(brain or model)
        light = callmode.active()
        engine = getattr(self, "engine", None)
        base = engine.url if engine is not None and engine.serves(model) else self.url  # Roxxe Engine or Ollama
        body = {"model": model, "messages": payload.get("messages", []), "stream": True, "keep_alive": "10m" if light else KEEP_ALIVE,
                # the SAME memory size and thread count every time: Ollama reloads the model (and forgets everything it
                # had already read) whenever these change, which cost many seconds per question
                "options": {**{k: v for k, v in (payload.get("options") or {}).items() if k not in ("num_ctx", "num_thread")},
                            "num_ctx": 3072 if light else self.num_ctx, "num_thread": callmode.THREADS if light else THREADS}}
        if payload.get("tools"):
            body["tools"] = payload["tools"]
        if payload.get("format"):
            body["format"] = payload["format"]
        if not self.settings.get("think", False):
            body["think"] = False
        calls: list = []
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(900 if brain else 300, connect=5)) as client:
                async with client.stream("POST", f"{base}/api/chat", json=body) as resp:
                    if resp.status_code == 400 and "think" in body:
                        raise _RetryWithoutThink()
                    if resp.status_code != 200:
                        text = (await resp.aread()).decode(errors="replace")[:300]
                        raise InferenceError(f"The AI model on this computer returned an error: {text}")
                    async for line in resp.aiter_lines():
                        if not line.strip():
                            continue
                        chunk = json.loads(line)
                        msg = chunk.get("message", {})
                        if msg.get("content"):
                            await emit({"token": msg["content"]})
                        if msg.get("tool_calls"):
                            calls.extend(msg["tool_calls"])
                        if chunk.get("done"):
                            log.info("AI %s read %s new pieces in %.2fs, wrote %s in %.2fs", model,
                                     chunk.get("prompt_eval_count"), (chunk.get("prompt_eval_duration") or 0) / 1e9,
                                     chunk.get("eval_count"), (chunk.get("eval_duration") or 0) / 1e9)
                            break
        except _RetryWithoutThink:
            self.settings.data["think"] = True  # this model doesn't support turning thinking off
            payload = {**payload}
            return await self._chat(payload, emit)
        except httpx.ConnectError as exc:
            raise InferenceError("Ollama isn't running on this computer. Start Ollama and try again.") from exc
        return {"model": model, "tool_calls": calls}

    async def describe(self, payload: dict) -> dict:
        image = to_jpeg_b64(payload["image_b64"])
        brain = None if callmode.active() else self.big_brain()
        model = brain or self.models["vision"]
        body = {"model": model, "stream": False, "keep_alive": KEEP_ALIVE,
                "messages": [{"role": "user", "content": payload.get("prompt") or "Describe this image.", "images": [image]}],
                "options": {"num_ctx": 8192, "temperature": 0.2}}
        if brain:
            body["think"] = False
            body["options"]["num_thread"] = THREADS  # the same as every other question, so it isn't loaded again
        if callmode.active():
            body["options"]["num_thread"], body["keep_alive"] = callmode.THREADS, "1m"
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(900 if brain else 300, connect=5)) as client:
                r = await client.post(f"{self.url}/api/chat", json=body)
        except httpx.ConnectError as exc:
            raise InferenceError("Ollama isn't running on this computer.") from exc
        if r.status_code == 404:
            raise InferenceError("Roxxe is still getting the part of its brain that looks at pictures. It downloads by itself while you're "
                                 "not using Roxxe. Try again a little later.")
        if r.status_code != 200:
            raise InferenceError(f"The vision model returned an error: {r.text[:300]}")
        return {"text": r.json().get("message", {}).get("content", ""), "model": model}


class _RetryWithoutThink(Exception):
    pass
