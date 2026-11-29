#!/usr/bin/env python3
"""Final suite with greedy JSON (temp=0) + normal chat temp."""

from __future__ import annotations

import json
import sys
from dataclasses import asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from bench_captain_slm_candidates import (  # noqa: E402
    CASES,
    CaseResult,
    OUT_DIR,
    llama_chat,
    score_case,
    start_server,
    stop_server,
    summarize,
)
from bench_supra_heldout5 import CASES as HELDOUT5  # noqa: E402

# Ship acceptance: merged Captain Q8 (no --lora). Fallback: base+final adapter.
MERGED = Path(r"C:\Users\CT\Downloads\anchor-bench-models\Supra2.5-Captain-Q8_0.gguf")
BASE = Path(r"C:\Users\CT\Downloads\Supra2.5-Pro-Instruct-Q8_0.gguf")
LORA = Path(r"C:\Users\CT\Downloads\anchor-bench-models\Supra2.5-Captain-LoRA-final-adapter.gguf")
NAME = "Supra2.5-Captain-merged-greedy"


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    if MERGED.exists():
        model, lora, label = MERGED, None, NAME
    else:
        model, lora, label = BASE, LORA, "Supra2.5-Captain-LoRA-final-greedy"
        print(f"WARN: missing {MERGED}; falling back to base+LoRA", flush=True)
    print(f"=== {label} model={model.name} lora={lora.name if lora else 'none'} ===", flush=True)
    proc = start_server(model, lora_path=lora)
    rows: list[CaseResult] = []
    try:
        for case in list(CASES) + list(HELDOUT5):
            temp = 0.0 if case["kind"] != "chat" else case["temperature"]
            print(f"  [{case['id']}] temp={temp} ...", flush=True)
            text, timings = llama_chat(
                case["system"],
                case["user"],
                grammar=case.get("grammar"),
                temperature=temp,
                n_predict=case["n_predict"],
            )
            ok, score, notes = score_case(case, text)
            rows.append(
                CaseResult(
                    model=label,
                    case_id=case["id"],
                    ok_json=ok if case["kind"] != "chat" else True,
                    score=score,
                    latency_ms=timings["latency_ms"],
                    tokens_per_sec=timings["tokens_per_sec"],
                    tokens_predicted=timings["completion_tokens"],
                    notes=notes,
                    output=text[:1200],
                )
            )
            print(
                f"    score={score:.2f} {timings['latency_ms']:.0f}ms notes={notes}",
                flush=True,
            )
            print(f"    OUT: {text[:220].replace(chr(10), ' / ')}", flush=True)
    finally:
        stop_server(proc)

    core = rows[: len(CASES)]
    held = rows[len(CASES) :]
    payload = {
        "core_mean": round(sum(r.score for r in core) / len(core), 3),
        "heldout5_mean": round(sum(r.score for r in held) / len(held), 3),
        "overall_mean": round(sum(r.score for r in rows) / len(rows), 3),
        "mean_latency_ms": round(sum(r.latency_ms for r in rows) / len(rows), 1),
        "summary": summarize(rows),
        "rows": [asdict(r) for r in rows],
    }
    out_json = OUT_DIR / "captain-supra-final-greedy-bench.json"
    out_md = OUT_DIR / "captain-supra-final-greedy-bench.md"
    out_json.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    lines = [
        "# Captain FINAL (greedy JSON)",
        "",
        f"- overall **{payload['overall_mean']:.3f}**",
        f"- core **{payload['core_mean']:.3f}** · held-out5 **{payload['heldout5_mean']:.3f}**",
        f"- mean latency **{payload['mean_latency_ms']:.0f} ms**",
        "",
    ]
    for r in rows:
        lines.append(
            f"- **{r.case_id}**: {r.score:.2f} ({r.latency_ms:.0f} ms) — {', '.join(r.notes) or 'ok'}"
        )
        lines.append(f"  - {(r.output or '')[:220].replace(chr(10), ' / ')}")
    out_md.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps({k: payload[k] for k in ("core_mean", "heldout5_mean", "overall_mean", "mean_latency_ms")}, indent=2))
    print(f"Wrote {out_md}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
