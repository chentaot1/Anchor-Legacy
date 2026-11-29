#!/usr/bin/env python3
"""Export urg4-micro multitask TinyBERT to a single float32 ONNX bundle.

Outputs (default):
  C:\\opt\\cursor\\artifacts\\anchor-multitask-tinybert-onnx\\
    multitask_tinybert.onnx
    vocab.txt
    tokenizer_config.json
    model_meta.json
    MANIFEST.json

Graph:
  input_ids, attention_mask -> bio_logits, effort_logits, urgency_logits

Pooling for effort/urgency matches the Python bench: mean hidden state over
tokens that are neither pad nor special ([CLS]/[SEP]), i.e. attention_mask==1
and input_ids not in {pad, cls, sep}.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

import torch
import torch.nn as nn
from transformers import AutoTokenizer

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from train_multitask_tinybert import (  # noqa: E402
    BIO_LABELS,
    EFFORT_LABELS,
    URGENCY_LABELS,
    MultitaskTinyBert,
)

CKPT_DEFAULT = Path(r"C:\opt\cursor\artifacts\anchor-multitask-bert-tiny-google-urg4-micro")
OUT_DEFAULT = Path(r"C:\opt\cursor\artifacts\anchor-multitask-tinybert-onnx")
MAX_LEN = 256
ONNX_NAME = "multitask_tinybert.onnx"


class ExportWrapper(nn.Module):
    """Inference-only graph with in-ONNX mean-pool for effort/urgency heads."""

    def __init__(self, model: MultitaskTinyBert, pad_id: int, cls_id: int, sep_id: int):
        super().__init__()
        self.encoder = model.encoder
        self.bio_head = model.bio_head
        self.effort_head = model.effort_head
        self.urgency_head = model.urgency_head
        self.pad_id = int(pad_id)
        self.cls_id = int(cls_id)
        self.sep_id = int(sep_id)

    def forward(self, input_ids: torch.Tensor, attention_mask: torch.Tensor):
        # eval mode: dropout disabled
        h = self.encoder(input_ids=input_ids, attention_mask=attention_mask).last_hidden_state
        bio_logits = self.bio_head(h)

        special = (
            (input_ids == self.pad_id)
            | (input_ids == self.cls_id)
            | (input_ids == self.sep_id)
        )
        pool_mask = (attention_mask == 1) & (~special)
        mask_f = pool_mask.unsqueeze(-1).to(dtype=h.dtype)
        summed = (h * mask_f).sum(dim=1)
        denom = mask_f.sum(dim=1).clamp(min=1.0)
        pooled = summed / denom

        effort_logits = self.effort_head(pooled)
        urgency_logits = self.urgency_head(pooled)
        return bio_logits, effort_logits, urgency_logits


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def write_vocab_txt(tok, out_path: Path) -> None:
    """HF BertTokenizer-compatible vocab.txt (id order)."""
    vocab = tok.get_vocab()
    # id -> token
    inv = [None] * len(vocab)
    for piece, idx in vocab.items():
        inv[idx] = piece
    missing = [i for i, t in enumerate(inv) if t is None]
    if missing:
        raise RuntimeError(f"vocab has gaps at ids {missing[:5]}...")
    out_path.write_text("\n".join(inv) + "\n", encoding="utf-8")


def export(ckpt_dir: Path, out_dir: Path) -> None:
    device = torch.device("cpu")
    ckpt_path = ckpt_dir / "best.pt"
    ckpt = torch.load(ckpt_path, map_location=device, weights_only=False)
    base = ckpt.get("base_model", "google/bert_uncased_L-2_H-128_A-2")

    tok = AutoTokenizer.from_pretrained(
        ckpt_dir if (ckpt_dir / "tokenizer_config.json").exists() else base
    )
    model = MultitaskTinyBert(base)
    model.load_state_dict(ckpt["model_state"])
    model.eval()
    model.to(device)

    pad_id = tok.pad_token_id if tok.pad_token_id is not None else 0
    cls_id = tok.cls_token_id if tok.cls_token_id is not None else 101
    sep_id = tok.sep_token_id if tok.sep_token_id is not None else 102

    wrapper = ExportWrapper(model, pad_id=pad_id, cls_id=cls_id, sep_id=sep_id)
    wrapper.eval()

    out_dir.mkdir(parents=True, exist_ok=True)
    onnx_path = out_dir / ONNX_NAME

    dummy = tok(
        "call the pharmacy and finish the thesis chapter",
        return_tensors="pt",
        truncation=True,
        max_length=MAX_LEN,
    )
    input_ids = dummy["input_ids"]
    attention_mask = dummy["attention_mask"]

    torch.onnx.export(
        wrapper,
        (input_ids, attention_mask),
        str(onnx_path),
        input_names=["input_ids", "attention_mask"],
        output_names=["bio_logits", "effort_logits", "urgency_logits"],
        dynamic_axes={
            "input_ids": {0: "batch", 1: "seq"},
            "attention_mask": {0: "batch", 1: "seq"},
            "bio_logits": {0: "batch", 1: "seq"},
            "effort_logits": {0: "batch"},
            "urgency_logits": {0: "batch"},
        },
        opset_version=17,
        do_constant_folding=True,
    )

    write_vocab_txt(tok, out_dir / "vocab.txt")
    # Prefer checkpoint tokenizer_config if present; else save from loaded tok
    src_tc = ckpt_dir / "tokenizer_config.json"
    if src_tc.exists():
        (out_dir / "tokenizer_config.json").write_text(src_tc.read_text(encoding="utf-8"), encoding="utf-8")
    else:
        tok.save_pretrained(out_dir)

    meta = {
        "base_model": base,
        "source_ckpt": str(ckpt_dir.resolve()),
        "max_len": MAX_LEN,
        "bio_labels": BIO_LABELS,
        "effort_labels": EFFORT_LABELS,
        "urgency_labels": URGENCY_LABELS,
        "pad_token_id": pad_id,
        "cls_token_id": cls_id,
        "sep_token_id": sep_id,
        "onnx_filename": ONNX_NAME,
        "opset": 17,
        "dtype": "float32",
    }
    (out_dir / "model_meta.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")

    files = [ONNX_NAME, "vocab.txt", "tokenizer_config.json", "model_meta.json"]
    data_sidecar = out_dir / f"{ONNX_NAME}.data"
    if data_sidecar.exists():
        files.insert(1, data_sidecar.name)
    manifest = {"files": {}}
    for name in files:
        p = out_dir / name
        if not p.exists():
            raise FileNotFoundError(p)
        manifest["files"][name] = {
            "bytes": p.stat().st_size,
            "sha256": sha256_file(p),
        }
    (out_dir / "MANIFEST.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    print(f"Wrote {onnx_path} ({manifest['files'][ONNX_NAME]['bytes']} bytes)", flush=True)
    print(f"SHA-256 {manifest['files'][ONNX_NAME]['sha256']}", flush=True)
    print(f"Bundle {out_dir}", flush=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ckpt", type=Path, default=CKPT_DEFAULT)
    ap.add_argument("--out", type=Path, default=OUT_DEFAULT)
    args = ap.parse_args()
    export(args.ckpt, args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
