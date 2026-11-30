"""Turn a fine-tuned Qwen2 model (Hugging Face safetensors) into a GGUF model file that Ollama and Roxxe Engine run.

It uses the ORIGINAL model's GGUF file as a template: the header (settings, word list, chat format) is copied
exactly, and each weight table is replaced with the fine-tuned values, stored the same way (8-bit Q8_0 blocks for
weight matrices, 32-bit floats for norms and biases). So nothing but the weights changes.

    python -m click_engine.to_gguf --template qwen2.5-1.5b-instruct-q8_0.gguf --model click-planner --out click-planner.gguf
"""
from __future__ import annotations

import argparse
import json
import struct
from pathlib import Path

import numpy as np

from .gguf import F32, GGUF, Q8_0


def _hf_name(gguf_name: str) -> str | None:
    if gguf_name == "token_embd.weight":
        return "model.embed_tokens.weight"
    if gguf_name == "output_norm.weight":
        return "model.norm.weight"
    if gguf_name == "output.weight":
        return "lm_head.weight"
    if not gguf_name.startswith("blk."):
        return None
    _, n, rest = gguf_name.split(".", 2)
    m = {"attn_norm.weight": "input_layernorm.weight", "ffn_norm.weight": "post_attention_layernorm.weight",
         "attn_q.weight": "self_attn.q_proj.weight", "attn_q.bias": "self_attn.q_proj.bias",
         "attn_k.weight": "self_attn.k_proj.weight", "attn_k.bias": "self_attn.k_proj.bias",
         "attn_v.weight": "self_attn.v_proj.weight", "attn_v.bias": "self_attn.v_proj.bias",
         "attn_output.weight": "self_attn.o_proj.weight", "ffn_gate.weight": "mlp.gate_proj.weight",
         "ffn_up.weight": "mlp.up_proj.weight", "ffn_down.weight": "mlp.down_proj.weight"}.get(rest)
    return f"model.layers.{n}.{m}" if m else None


def _load_safetensors(folder: Path) -> dict:
    """Read every tensor from *.safetensors (no extra libraries: the format is a JSON header + raw arrays)."""
    out = {}
    for f in sorted(folder.glob("*.safetensors")):
        raw = f.read_bytes()
        n = struct.unpack("<Q", raw[:8])[0]
        header = json.loads(raw[8:8 + n])
        base = 8 + n
        for name, info in header.items():
            if name == "__metadata__":
                continue
            a, b = info["data_offsets"]
            buf = raw[base + a:base + b]
            dt = info["dtype"]
            if dt == "BF16":
                arr = (np.frombuffer(buf, dtype=np.uint16).astype(np.uint32) << 16).view(np.float32)
            elif dt == "F16":
                arr = np.frombuffer(buf, dtype=np.float16).astype(np.float32)
            elif dt == "F32":
                arr = np.frombuffer(buf, dtype=np.float32)
            else:
                raise ValueError(f"{name}: can't read {dt}")
            out[name] = arr.reshape(info["shape"])
    return out


def quantize_q8_0(x: np.ndarray) -> bytes:
    """Rows of float values -> Q8_0 blocks (2-byte half-float scale + 32 signed bytes per 32 values)."""
    v = x.astype(np.float32).reshape(-1, 32)
    d = np.abs(v).max(axis=1) / 127.0
    inv = np.where(d > 0, 1.0 / np.where(d > 0, d, 1), 0)
    q = np.clip(np.rint(v * inv[:, None]), -127, 127).astype(np.int8)
    blocks = np.empty(v.shape[0], dtype=[("d", "<f2"), ("q", "i1", 32)])
    blocks["d"] = d.astype(np.float16)
    blocks["q"] = q
    return blocks.tobytes()


def convert(template: str, model_dir: str, out: str) -> None:
    g = GGUF(template)
    weights = _load_safetensors(Path(model_dir))
    if "lm_head.weight" not in weights:
        weights["lm_head.weight"] = weights["model.embed_tokens.weight"]  # tied word table
    start = min(t.offset for t in g.tensors.values())
    with open(out, "wb") as f:
        f.write(g.mm[:start])  # the template's header, exactly
        for t in sorted(g.tensors.values(), key=lambda t: t.offset):
            hf = _hf_name(t.name)
            if hf is None or hf not in weights:
                raise ValueError(f"no fine-tuned weights for {t.name}")
            w = weights[hf]
            if t.type == Q8_0:
                data = quantize_q8_0(w)
            elif t.type == F32:
                data = w.astype(np.float32).tobytes()
            else:
                raise ValueError(f"{t.name}: template storage type {t.type} isn't supported")
            if len(data) != t.nbytes:
                raise ValueError(f"{t.name}: size {len(data)} != template {t.nbytes} (different model size?)")
            f.seek(t.offset)
            f.write(data)
        f.truncate(max(t.offset + t.nbytes for t in g.tensors.values()))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--template", required=True)
    ap.add_argument("--model", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    convert(a.template, a.model, a.out)
    print("wrote", a.out)


if __name__ == "__main__":
    main()
