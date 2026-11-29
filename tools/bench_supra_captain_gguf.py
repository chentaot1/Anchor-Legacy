#!/usr/bin/env python3
"""Bench Supra Captain LoRA via llama-server (base Q8 + GGUF LoRA adapter).

Target: Smol-level quality (~0.9) at untuned-Supra speed (~1s).
Uses tightened CHAT_SYSTEM (mandatory you + actionable verb).
"""

from __future__ import annotations

import json
import sys
from dataclasses import asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from bench_captain_slm_candidates import (  # noqa: E402
    LLAMA_SERVER,
    OUT_DIR,
    run_llama_model,
    summarize,
)

BASE = Path(r"C:\Users\CT\Downloads\Supra2.5-Pro-Instruct-Q8_0.gguf")
BASE_ALT = Path(
    r"C:\Users\CT\Downloads\anchor-bench-models\Supra2.5-Pro-Instruct\Supra2.5-65M.Q8_0.gguf"
)
LORA = Path(r"C:\Users\CT\Downloads\anchor-bench-models\Supra2.5-Captain-LoRA-adapter.gguf")
NAME = "Supra2.5-Captain-LoRA-Q8"


def main() -> int:
    base = BASE if BASE.exists() else BASE_ALT
    if not base.exists():
        raise SystemExit(f"missing base GGUF {BASE} / {BASE_ALT}")
    if not LORA.exists():
        raise SystemExit(f"missing LoRA GGUF {LORA}")
    if not LLAMA_SERVER.exists():
        raise SystemExit(f"missing {LLAMA_SERVER}")
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    print(f"=== {NAME} base={base.name} lora={LORA.name} ===", flush=True)
    rows = run_llama_model(NAME, base, lora_path=LORA)
    summary = summarize(rows)
    prior = {
        "Supra_Q8_untuned": {"mean_score": 0.625, "mean_latency_ms": 954, "mean_tps": 43.2},
        "Supra_LoRA_HF_old_prompt": {"mean_score": 0.85, "mean_latency_ms": 10850},
        "SmolLM2-360M-Instruct-Q6": {"mean_score": 0.9, "mean_latency_ms": 3654, "mean_tps": 12.8},
    }
    payload = {
        "base_gguf": str(base),
        "lora_gguf": str(LORA),
        "summary": summary,
        "prior": prior,
        "rows": [asdict(r) for r in rows],
    }
    out_json = OUT_DIR / "captain-supra-lora-gguf-bench.json"
    out_md = OUT_DIR / "captain-supra-lora-gguf-bench.md"
    out_json.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    s = summary[NAME]
    lines = [
        "# Captain bench: Supra Captain LoRA (llama-server Q8 + adapter)",
        "",
        "| Model | Mean score | Mean latency | Mean t/s |",
        "|---|---:|---:|---:|",
        f"| **{NAME}** | **{s['mean_score']:.3f}** | {s['mean_latency_ms']:.0f} ms | {s['mean_tps']:.1f} |",
        "| Supra Q8 untuned | 0.625 | 954 ms | 43.2 |",
        "| SmolLM2-360 Instruct Q6 | 0.900 | 3654 ms | 12.8 |",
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
