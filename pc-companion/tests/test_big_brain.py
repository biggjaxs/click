"""The big brain: one model for every job when it's on and downloaded; otherwise Roxxe works exactly as before."""
import asyncio
import json

import httpx
import pytest

from companion.hardware import BIG_BRAIN, pick_models
from companion.inference import Inference

INTEL = {"tier": "intel_mac", "device": "cpu", "ram_gb": 32, "vram_gb": 0}
SMALL = {"qwen2.5:1.5b", "qwen2.5:3b", "qwen3-vl:2b-instruct", "qwen3.5:4b"}
ROLES = ["chat", "medium", "reason", "smart", "planner", "vision", "code", "big", "big_vision"]


class S(dict):
    data = property(lambda self: self)


def make(on, installed, monkeypatch):
    """An Inference whose requests are caught instead of sent to Ollama. Returns it and the caught requests."""
    monkeypatch.delenv("ROXXE_BIG_BRAIN", raising=False)
    s = S(ollama_url="http://ollama.test", big_brain=on, models={}, image={"enabled": None})
    inf = Inference(s, pick_models(INTEL, s))
    inf._installed = set(installed)
    sent = []

    def answer(req):
        if req.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": n} for n in installed]})
        sent.append(json.loads(req.content))
        return httpx.Response(200, text=json.dumps({"message": {"content": "hi"}, "done": True}) + "\n")

    real = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **k: real(transport=httpx.MockTransport(answer), **k))
    return inf, sent


async def _emit(_chunk):
    pass


def ask_every_role(inf):
    for r in ROLES:
        asyncio.run(inf.chat({"role": r, "messages": []}, _emit))


def test_on_every_job_uses_it_with_the_same_settings(monkeypatch):
    inf, sent = make(True, SMALL | {BIG_BRAIN}, monkeypatch)
    ask_every_role(inf)
    asyncio.run(inf.warm_up())
    assert {b["model"] for b in sent} == {BIG_BRAIN}  # warming up doesn't load the small models next to it
    assert len({(b["options"]["num_ctx"], b["options"]["num_thread"]) for b in sent}) == 1  # or Ollama reloads it
    assert inf.vision_in_chat and inf.patience > 1


@pytest.mark.parametrize("on,extra", [(False, {BIG_BRAIN}), (True, set())])
def test_off_or_not_downloaded_changes_nothing(on, extra, monkeypatch):
    inf, sent = make(on, SMALL | extra, monkeypatch)
    ask_every_role(inf)
    assert [b["model"] for b in sent] == ["qwen2.5:1.5b", "qwen2.5:3b", "qwen2.5:3b", "qwen2.5:1.5b", "qwen2.5:3b",
                                          "qwen3-vl:2b-instruct", "qwen2.5:3b", "qwen3.5:4b", "qwen3.5:4b"]
    assert inf.num_ctx == 3072 and inf.patience == 1 and not inf.vision_in_chat


def test_one_run_switch(monkeypatch):
    inf, _ = make(False, {BIG_BRAIN}, monkeypatch)
    monkeypatch.setenv("ROXXE_BIG_BRAIN", "1")
    assert inf.big_brain() == BIG_BRAIN
