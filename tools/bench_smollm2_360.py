#!/usr/bin/env python3
"""Bench SmolLM2-360M Instruct on Captain generative cases.

Priority (from model cards):
  1. HuggingFaceTB/SmolLM2-360M-Instruct — official SFT+DPO chat model (via Instruct GGUF)
  2. Skip mradermacher/SmolLM2-360M-i1-GGUF — BASE SmolLM2-360M, not Instruct
  3. Skip bayliner1980 MoE — base, ~0.10 mean-acc behind dense
  4. Skip Siliquant — base quant + exotic runtime; not instruct

Uses mradermacher Instruct Q6_K GGUF + llama-server (fair vs Supra).
"""

from __future__ import annotations

import json
import sys
from dataclasses import asdict
from pathlib import Path

from huggingface_hub import hf_hub_download

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from bench_captain_slm_candidates import (  # noqa: E402
    LLAMA_SERVER,
    OUT_DIR,
    run_llama_model,
    summarize,
)

CACHE = Path(r"C:\Users\CT\Downloads\anchor-bench-models")
REPO = "mradermacher/SmolLM2-360M-Instruct-GGUF"
FILENAME = "SmolLM2-360M-Instruct.Q6_K.gguf"
NAME = "SmolLM2-360M-Instruct-Q6_K"

SKIPPED = {
    "mradermacher/SmolLM2-360M-i1-GGUF (incl. i1-Q6_K)": (
        "imatrix quants of BASE SmolLM2-360M, not Instruct — wrong for Captain chat/JSON"
    ),
    "bayliner1980/SmolLM2-360M-MoE-A0.2B": (
        "base MoE; ~0.10 mean-acc behind dense; not instruction-tuned"
    ),
    "ahrazzle/...Siliquant...4.5bpw": (
        "quant of BASE SmolLM2-360M; research siliquant runtime, not instruct"
    ),
}


def ensure_gguf() -> Path:
    CACHE.mkdir(parents=True, exist_ok=True)
    dest = CACHE / FILENAME
    if dest.exists() and dest.stat().st_size > 100_000_000:
        return dest
    print(f"Downloading {REPO}/{FILENAME} ...", flush=True)
    path = hf_hub_download(
        repo_id=REPO,
        filename=FILENAME,
        local_dir=str(CACHE),
    )
    return Path(path)


def main() -> int:
    if not LLAMA_SERVER.exists():
        raise SystemExit(f"missing llama-server at {LLAMA_SERVER}")
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    gguf = ensure_gguf()
    print(f"\n=== {NAME} ({gguf.name}) ===", flush=True)
    print("Skipped:", json.dumps(SKIPPED, indent=2), flush=True)

    rows = run_llama_model(NAME, gguf)
    summary = summarize(rows)

    prior = {
        "Supra2.5-Pro-Instruct-Q8_untuned": {
            "mean_score": 0.625,
            "mean_latency_ms": 954,
            "mean_tps": 43.2,
        },
        "Supra2.5-Pro-Instruct_lora": {
            "mean_score": 0.788,
            "mean_latency_ms": 10736,
            "note": "transformers eval, not llama-server",
        },
        "Horizon_0.9B_Q4": {"mean_score": 0.188, "mean_latency_ms": 8955, "mean_tps": 6.1},
    }
    payload = {
        "model_path": str(gguf),
        "repo": REPO,
        "skipped": SKIPPED,
        "note": (
            "Official Instruct via GGUF Q6_K. Linked i1-Q6_K is base-only; "
            "MoE/Siliquant deferred."
        ),
        "summary": summary,
        "prior": prior,
        "rows": [asdict(r) for r in rows],
    }
    out_json = OUT_DIR / "captain-smollm2-360-bench.json"
    out_md = OUT_DIR / "captain-smollm2-360-bench.md"
    out_json.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    s = summary[NAME]
    lines = [
        "# Captain bench: SmolLM2-360M-Instruct Q6_K",
        "",
        "Started with official Instruct (SFT+DPO). Deferred MoE / Siliquant / base i1 GGUF.",
        "",
        "| Model | Mean score | Mean latency | Mean t/s |",
        "|---|---:|---:|---:|",
        f"| **{NAME}** | **{s['mean_score']:.3f}** | {s['mean_latency_ms']:.0f} ms | {s['mean_tps']:.1f} |",
        "| Supra Q8 untuned | 0.625 | 954 ms | 43.2 |",
        "| Supra LoRA (HF eval) | 0.788 | ~10737 ms | — |",
        "| Horizon 0.9B Q4 | 0.188 | 8955 ms | 6.1 |",
        "",
        "## Per-case",
    ]
    for cid, c in s["cases"].items():
        lines.append(
            f"- **{cid}**: score={c['score']:.2f}, {c['ms']:.0f} ms — {', '.join(c['notes']) or 'ok'}"
        )
    lines += ["", "## Outputs"]
    for r in rows:
        snippet = (r.output or "").replace("\n", " / ")[:220]
        lines.append(f"- `{r.case_id}`: {snippet}")
    lines += ["", "## Skipped"]
    for k, v in SKIPPED.items():
        lines.append(f"- **{k}**: {v}")
    out_md.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2), flush=True)
    print(f"Wrote {out_md}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
