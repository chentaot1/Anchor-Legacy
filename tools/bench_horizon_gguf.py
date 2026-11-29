#!/usr/bin/env python3
"""Bench K2-Horizon-0.9B GGUF on Captain generative cases vs prior Supra numbers."""

from __future__ import annotations

import json
import sys
from dataclasses import asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from bench_captain_slm_candidates import (  # noqa: E402
    OUT_DIR,
    run_llama_model,
    summarize,
)

HORIZON = Path(r"C:\Users\CT\Downloads\K2-Horizon-0.9B.i1-Q4_K_M.gguf")
NAME = "K2-Horizon-0.9B-Q4_K_M"


def main() -> int:
    if not HORIZON.exists():
        raise SystemExit(f"missing {HORIZON}")
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    print(f"=== {NAME} (arch=k2-horizon, ~635MB Q4) ===", flush=True)
    rows = run_llama_model(NAME, HORIZON)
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
    }
    payload = {
        "model_path": str(HORIZON),
        "summary": summary,
        "prior": prior,
        "rows": [asdict(r) for r in rows],
    }
    out_json = OUT_DIR / "captain-horizon-bench.json"
    out_md = OUT_DIR / "captain-horizon-bench.md"
    out_json.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    s = summary[NAME]
    lines = [
        "# Captain bench: K2-Horizon-0.9B Q4_K_M",
        "",
        "| Model | Mean score | Mean latency | Mean t/s |",
        "|---|---:|---:|---:|",
        f"| **{NAME}** | **{s['mean_score']:.3f}** | {s['mean_latency_ms']:.0f} ms | {s['mean_tps']:.1f} |",
        "| Supra Q8 untuned | 0.625 | 954 ms | 43.2 |",
        "| Supra LoRA (HF eval) | 0.788 | ~10737 ms | — |",
        "",
        "## Per-case",
    ]
    for cid, c in s["cases"].items():
        lines.append(
            f"- **{cid}**: score={c['score']:.2f}, {c['ms']:.0f} ms — {', '.join(c['notes']) or 'ok'}"
        )
    lines.append("")
    lines.append("## Outputs")
    for r in rows:
        snippet = (r.output or "").replace("\n", " / ")[:220]
        lines.append(f"- `{r.case_id}`: {snippet}")
    out_md.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2), flush=True)
    print(f"Wrote {out_md}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
