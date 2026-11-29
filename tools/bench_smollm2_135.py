#!/usr/bin/env python3
"""Bench SmolLM2-135M-Instruct Q6_K vs prior 360M / Supra Captain numbers."""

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
REPO = "mradermacher/SmolLM2-135M-Instruct-GGUF"
FILENAME = "SmolLM2-135M-Instruct.Q6_K.gguf"
NAME = "SmolLM2-135M-Instruct-Q6_K"


def ensure_gguf() -> Path:
    CACHE.mkdir(parents=True, exist_ok=True)
    dest = CACHE / FILENAME
    if dest.exists() and dest.stat().st_size > 50_000_000:
        return dest
    print(f"Downloading {REPO}/{FILENAME} ...", flush=True)
    return Path(
        hf_hub_download(repo_id=REPO, filename=FILENAME, local_dir=str(CACHE))
    )


def main() -> int:
    if not LLAMA_SERVER.exists():
        raise SystemExit(f"missing llama-server at {LLAMA_SERVER}")
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    gguf = ensure_gguf()
    print(f"\n=== {NAME} ({gguf.name}) ===", flush=True)
    rows = run_llama_model(NAME, gguf)
    summary = summarize(rows)

    prior = {
        "SmolLM2-360M-Instruct-Q6_K": {
            "mean_score": 0.9,
            "mean_latency_ms": 3654.3,
            "mean_tps": 12.81,
        },
        "Supra2.5-Pro-Instruct-Q8_untuned": {
            "mean_score": 0.625,
            "mean_latency_ms": 954,
            "mean_tps": 43.2,
        },
        "Supra2.5-Pro-Instruct_lora": {
            "mean_score": 0.788,
            "note": "transformers eval",
        },
    }
    payload = {
        "model_path": str(gguf),
        "repo": REPO,
        "summary": summary,
        "prior": prior,
        "rows": [asdict(r) for r in rows],
    }
    out_json = OUT_DIR / "captain-smollm2-135-bench.json"
    out_md = OUT_DIR / "captain-smollm2-135-bench.md"
    out_json.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    s = summary[NAME]
    lines = [
        "# Captain bench: SmolLM2-135M-Instruct Q6_K",
        "",
        "| Model | Mean score | Mean latency | Mean t/s |",
        "|---|---:|---:|---:|",
        f"| **{NAME}** | **{s['mean_score']:.3f}** | {s['mean_latency_ms']:.0f} ms | {s['mean_tps']:.1f} |",
        "| SmolLM2-360M Instruct Q6 | 0.900 | 3654 ms | 12.8 |",
        "| Supra Q8 untuned | 0.625 | 954 ms | 43.2 |",
        "| Supra LoRA (HF eval) | 0.788 | ~10737 ms | — |",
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
    out_md.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2), flush=True)
    print(f"Wrote {out_md}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
