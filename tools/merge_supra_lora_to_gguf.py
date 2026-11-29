#!/usr/bin/env python3
"""Merge Supra Captain LoRA into base HF weights, then export Q8 GGUF for llama-server.

Fast path for product: quality of LoRA + speed of GGUF (~1s like untuned Supra).
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

import torch
from peft import PeftModel
from transformers import AutoModelForCausalLM, AutoTokenizer

CACHE = Path(r"C:\Users\CT\Downloads\anchor-bench-models")
DEFAULT_ADAPTER = Path(r"C:\opt\cursor\artifacts\supra-captain-lora-ship\final")
MERGED_DIR = CACHE / "Supra2.5-Pro-Instruct-captain-merged"
GGUF_OUT = Path(r"C:\Users\CT\Downloads\anchor-bench-models\Supra2.5-Captain-Q8_0.gguf")
LLAMA_QUANTIZE = Path(
    r"C:\Users\CT\AppData\Local\Microsoft\WinGet\Packages"
    r"\ggml.llamacpp_Microsoft.Winget.Source_8wekyb3d8bbwe\llama-quantize.exe"
)
CONVERT_DIR = CACHE / "llama.cpp"


def merge(adapter: Path, out_dir: Path) -> Path:
    base = CACHE / "Supra2.5-Pro-Instruct"
    if not (base / "config.json").exists():
        raise SystemExit(f"missing base at {base}")
    print(f"Merging {adapter} into {base} -> {out_dir}", flush=True)
    tok = AutoTokenizer.from_pretrained(str(base))
    model = AutoModelForCausalLM.from_pretrained(
        str(base),
        torch_dtype=torch.float32,
        device_map="cpu",
    )
    model = PeftModel.from_pretrained(model, str(adapter))
    merged = model.merge_and_unload()
    out_dir.mkdir(parents=True, exist_ok=True)
    merged.save_pretrained(str(out_dir), safe_serialization=True)
    tok.save_pretrained(str(out_dir))
    print("Merge done", flush=True)
    return out_dir


# Supra/Qwen3-65M BPE pre-tokenizer checksum; map to tokenizer.ggml.pre=default
# (matches shipped base GGUF). Required until upstream convert_hf_to_gguf knows this hash.
SUPRA_BPE_PRE_HASH = "4ff12c222f0a903105d1f9bce8f31ac67fe99d7005ef06ea89f94e0eff7872bf"


def ensure_convert_script() -> Path:
    script = CONVERT_DIR / "convert_hf_to_gguf.py"
    if not script.exists():
        raise SystemExit(
            f"missing {script}; clone ggml-org/llama.cpp under {CONVERT_DIR} "
            "(needs convert_hf_to_gguf.py + conversion/ + gguf-py)"
        )
    # Local convert trees often lack this tiny-Qwen3 hash → NotImplementedError on BPE pre.
    base_py = CONVERT_DIR / "conversion" / "base.py"
    if base_py.exists() and SUPRA_BPE_PRE_HASH not in base_py.read_text(encoding="utf-8", errors="ignore"):
        needle = "        if res is None:\n"
        patch = (
            f'        if chkhsh == "{SUPRA_BPE_PRE_HASH}":\n'
            "            # ref: Supra2.5-Pro-Instruct / Qwen3-65M-class "
            "(tokenizer.ggml.pre=default)\n"
            '            res = "default"\n\n'
            "        if res is None:\n"
        )
        text = base_py.read_text(encoding="utf-8")
        if needle not in text:
            raise SystemExit(
                f"{base_py} missing get_vocab_base_pre sentinel; "
                f"manually add chkhsh {SUPRA_BPE_PRE_HASH} -> default"
            )
        base_py.write_text(text.replace(needle, patch, 1), encoding="utf-8")
        print(f"Patched {base_py} with Supra BPE pre hash", flush=True)
    return script


def convert_to_gguf(merged: Path, gguf: Path) -> Path:
    script = ensure_convert_script()
    f16 = gguf.with_name(gguf.stem.replace("Q8_0", "f16") + ".gguf")
    if "Q8_0" in gguf.name:
        f16 = gguf.with_name(gguf.name.replace("Q8_0", "f16"))
    else:
        f16 = gguf.with_suffix("").with_name(gguf.stem + "-f16.gguf")

    print(f"Converting HF -> GGUF f16 via {script}", flush=True)
    subprocess.check_call(
        [
            sys.executable,
            str(script),
            str(merged),
            "--outfile",
            str(f16),
            "--outtype",
            "f16",
        ]
    )
    if not LLAMA_QUANTIZE.exists():
        raise SystemExit(f"missing {LLAMA_QUANTIZE}")
    print(f"Quantizing -> {gguf}", flush=True)
    subprocess.check_call([str(LLAMA_QUANTIZE), str(f16), str(gguf), "Q8_0"])
    print(f"Wrote {gguf}", flush=True)
    return gguf


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--adapter", type=Path, default=DEFAULT_ADAPTER)
    ap.add_argument("--skip-merge", action="store_true")
    ap.add_argument("--skip-gguf", action="store_true")
    args = ap.parse_args()

    if not args.skip_merge:
        merge(args.adapter, MERGED_DIR)
    if not args.skip_gguf:
        # gguf python dep required by convert script
        try:
            import gguf  # noqa: F401
        except ImportError:
            subprocess.check_call([sys.executable, "-m", "pip", "install", "-q", "gguf", "sentencepiece"])
        convert_to_gguf(MERGED_DIR, GGUF_OUT)
    print(f"READY {GGUF_OUT}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
