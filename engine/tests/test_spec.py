"""Speculative decoding must give exactly the same answer as writing word by word (greedy), JSON shape included."""
import os
from pathlib import Path

import pytest

MODELS = Path(os.environ.get("CLICK_ENGINE_MODELS", "/opt/cke"))
pytestmark = pytest.mark.skipif(not (MODELS / "qwen2.5-0.5b-instruct-q8_0.gguf").exists(), reason="no models here")


def test_speculative_is_identical(monkeypatch):
    from click_engine import server
    from click_engine.chat import render

    eng = server.Engine(MODELS, n_ctx=1024, threads=4)
    name = "qwen2.5:1.5b" if eng.path_for("qwen2.5:1.5b") else "qwen2.5:0.5b"
    m = eng.model(name)
    from click_engine.model import Model

    d = Model(str(eng.path_for("qwen2.5:0.5b")), n_ctx=1024, q4=3)
    prompts = [("Write two sentences about the ocean.", None),
               ("open safari and play drake", {"type": "object", "properties": {"steps": {"type": "array", "items": {
                   "type": "object", "properties": {"skill": {"type": "string"}, "app": {"type": "string"}},
                   "required": ["skill"]}}}, "required": ["steps"]})]
    for q, fmt in prompts:
        prompt = render([{"role": "user", "content": q}], None)
        opts = {"temperature": 0, "num_predict": 40}
        plain = server.generate(m, prompt, opts, fmt)["content"]
        monkeypatch.setenv("CLICK_ENGINE_SPECULATE", "on")
        spec = server.generate(m, prompt, opts, fmt, draft=d, engine=eng)["content"]
        monkeypatch.delenv("CLICK_ENGINE_SPECULATE")
        assert spec == plain, (q, plain, spec)
    # with sampling it still writes sensible text and stops
    monkeypatch.setenv("CLICK_ENGINE_SPECULATE", "on")
    r = server.generate(m, render([{"role": "user", "content": "Say hello in five words."}], None),
                        {"temperature": 0.7, "num_predict": 30}, None, draft=d, engine=eng)
    assert r["eval_count"] > 0 and r["content"].strip()
