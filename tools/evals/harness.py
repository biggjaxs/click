"""Run requests through Roxxe's REAL pipeline with real AI models, for the benches in this folder.

The hub (pi-hub: rules, planner, memory, routing, prompts) and the companion's model settings (pc-companion
inference.py: which model for which role, memory size, threads) are the real code. Only the network link between
them is replaced by a direct call, and the Mac-only actions are stood in for.

    from harness import Roxxe
    click = Click()                      # Intel-Mac settings (cpu_only: the fast path), qwen2.5:1.5b
    r = await click.ask("why is the sky blue")   # -> {"answer", "first", "done", "words"}
"""
from __future__ import annotations

import asyncio
import os
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..")
sys.path.insert(0, os.path.join(ROOT, "pi-hub"))
sys.path.insert(0, os.path.join(ROOT, "shared"))
sys.path.insert(0, os.path.join(ROOT, "pc-companion"))
sys.path.insert(0, os.path.join(ROOT, "pi-hub", "tests"))


class _Settings(dict):
    def set(self, k, v):
        self[k] = v

    @property
    def data(self):
        return self


class _Link:
    """Stands in for the network link: inference requests go straight to the companion's real Inference."""

    def __init__(self, inference, models):
        self.inference = inference
        self.connected = True
        self.capabilities = {"cpu_only": True, "models": models, "vision_in_chat": False, "skills": [],
                             "protocol": 1, "patience": inference.patience}
        self.last_error = ""
        self.actions: list = []

    async def stream(self, service, method, payload):
        q: asyncio.Queue = asyncio.Queue()

        async def emit(chunk):
            await q.put(chunk)

        async def run():
            try:
                res = await self.inference.chat(payload, emit)
                await q.put({"tool_calls": res.get("tool_calls")} if res.get("tool_calls") else {})
                await q.put({"model": res.get("model")})
            finally:
                await q.put(None)

        task = asyncio.create_task(run())
        while True:
            c = await q.get()
            if c is None:
                break
            yield c
        await task

    async def send_event(self, *a, **k):
        return None

    async def request(self, service, method, payload=None, timeout=None, **kw):
        """A Mac action (open an app, set a timer...): recorded and reported as done, like the Mac would."""
        self.actions.append((service, method, payload))
        if service == "skills" and method == "run":
            return {"ok": True, "steps": [{"skill": s.get("skill"), "result": "done"} for s in payload.get("plan", [])]}
        return {"ok": True}

    async def call(self, service, method, payload=None, timeout=None):
        return {"ok": False, "error": "not on a Mac here"}

    def status(self):
        return {"connected": True, "capabilities": self.capabilities, "last_error": ""}


class Roxxe:
    def __init__(self, chat="qwen2.5:1.5b", smart=None, planner=None, fast=True, medium="qwen2.5:3b"):
        os.environ.setdefault("CLICK_DATA_DIR", tempfile.mkdtemp(prefix="clickbench-"))
        os.environ.setdefault("CLICK_DB_KEY", "cd" * 32)
        from app.config import load_config
        from app.main import Services
        from companion.inference import Inference
        from hub_fakes import fake_embed

        self.models = {"chat": chat, "smart": smart or chat, "vision": chat, "medium": medium or chat,
                       "image_device": "cpu"}  # an Intel Mac: processor only (same memory size as on the Mac)
        from companion.config import DEFAULTS

        settings = _Settings({**DEFAULTS, "smart_mode": bool(smart), "smart_model": smart or "",
                              "planner_model": planner or ""})
        self.inference = Inference(settings, self.models)
        import httpx

        try:  # which models are downloaded (as the companion checks at start-up)
            tags = httpx.get(f"{settings['ollama_url']}/api/tags", timeout=10).json().get("models", [])
            self.inference._installed = {t["name"] for t in tags} | {t["name"].removesuffix(":latest") for t in tags}
        except Exception:  # noqa: BLE001
            pass
        self.s = Services(load_config())
        self.s.memory.embedder = fake_embed
        self.s.link = _Link(self.inference, self.models)
        self.s.pc_backend.link = self.s.link
        self.s.orchestrator.pre_read = os.environ.get("PRE_READ", "1") == "1"
        if not fast:
            self.s.link.capabilities["cpu_only"] = False
        self.conv = None

    def new_conversation(self):
        self.conv = None

    async def ask(self, text: str, keep_conversation: bool = True) -> dict:
        events = []
        t0 = time.perf_counter()
        first = None

        async def send(ev):
            nonlocal first
            events.append(ev)
            if ev.get("type") in ("token", "reply") and first is None:
                first = time.perf_counter() - t0

        from app.orchestrator import TurnState

        if not keep_conversation:
            self.conv = None
        res = await self.s.orchestrator.handle(send=send, text=text, conversation_id=self.conv, upload_ids=[],
                                               incognito_key=None, state=TurnState())
        done = time.perf_counter() - t0
        answer = res.get("answer") or ""
        conv = next((e.get("id") for e in events if e.get("type") == "conversation"), None)
        self.conv = conv or self.conv
        # let background work (memory notes, pre-reading the next turn) finish like it would between messages
        await asyncio.sleep(0)
        return {"answer": answer.strip(), "first": first if first is not None else done, "done": done,
                "words": len(answer.split()), "events": events}

    async def settle(self, seconds: float = 0.0):
        """Wait for the background work after a reply (as happens while the person reads the answer)."""
        tasks = [t for t in asyncio.all_tasks() if t is not asyncio.current_task()]
        if tasks:
            await asyncio.wait(tasks, timeout=max(seconds, 15))
