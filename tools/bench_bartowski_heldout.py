#!/usr/bin/env python3
"""Held-out suite for bartowski LFM3-1.7B Q4_K_M vs prior Artemis/MiniCPM results."""

from __future__ import annotations

import importlib.util
import json
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
HELD = ROOT / "bench_captain_heldout.py"
OUT_DIR = Path(r"C:\opt\cursor\artifacts")
PRIOR = OUT_DIR / "captain-heldout-bench.json"
MODEL = Path(r"C:\Users\CT\Downloads\anchor-bench-models\LFM3-1.7B-Q4_K_M.gguf")


def load_held():
    import sys

    spec = importlib.util.spec_from_file_location("held", HELD)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules["held"] = mod
    spec.loader.exec_module(mod)
    return mod


def main() -> int:
    mod = load_held()
    name = "lfm3-bartowski-q4km"
    results = mod.run_model(
        name,
        MODEL,
        jinja=True,
        mode="chat",
        stack="lfm",  # same tuned LFM prompts/sampling as Artemis
    )
    summary = mod.summarize(results)

    prior = json.loads(PRIOR.read_text(encoding="utf-8")) if PRIOR.exists() else {"summary": {}, "results": []}
    # Drop any previous bartowski rows if re-run
    prior_results = [r for r in prior.get("results", []) if r.get("model") != name]
    prior_results.extend(
        [
            {
                "model": r.model,
                "case_id": r.case_id,
                "ok_json": r.ok_json,
                "score": r.score,
                "latency_ms": r.latency_ms,
                "tokens_per_sec": r.tokens_per_sec,
                "tokens_predicted": r.tokens_predicted,
                "notes": r.notes,
                "output": r.output,
            }
            for r in results
        ]
    )
    summary_all = dict(prior.get("summary") or {})
    summary_all[name] = summary

    payload = {
        "held_out": True,
        "case_ids": prior.get("case_ids") or [c["id"] for c in mod.HELD_OUT],
        "summary": summary_all,
        "results": prior_results,
        "quant_compare_note": (
            "bartowski LFM3-1.7B-Q4_K_M vs turintech Artemis Q4_K_M vs MiniCPM5 Q8; "
            "same held-out cases; LFM variants use tuned LFM prompts."
        ),
    }
    out_json = OUT_DIR / "captain-heldout-quant-compare.json"
    out_md = OUT_DIR / "captain-heldout-quant-compare.md"
    out_json.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    order = ["minicpm5-q8", "lfm3-artemis-q4-tuned", name]
    lines = [
        "# Held-out quant compare: MiniCPM vs Artemis Q4 vs bartowski Q4_K_M",
        "",
        "| Model | Mean score | JSON OK | Mean latency (ms) | Mean tok/s | Mean toks |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for key in order:
        s = summary_all.get(key)
        if not s:
            continue
        lines.append(
            f"| {key} | {s['mean_score']:.3f} | {s['json_ok']}/{s['cases']} | "
            f"{s['mean_latency_ms']:.0f} | {s['mean_tps']:.1f} | {s.get('mean_tokens', 0):.0f} |"
        )

    lines += ["", "## bartowski per-case", ""]
    for r in results:
        preview = r.output.replace("\n", " ")[:220]
        lines.append(
            f"- **{r.case_id}**: score={r.score:.2f}, {r.latency_ms:.0f} ms, "
            f"{r.tokens_predicted} toks, {r.tokens_per_sec:.1f} t/s — {', '.join(r.notes) or 'ok'}"
        )
        lines.append(f"  - `{preview}`")

    artemis = summary_all.get("lfm3-artemis-q4-tuned") or {}
    lines += ["", "## Quant read", ""]
    if artemis:
        d_tps = summary["mean_tps"] - artemis.get("mean_tps", 0)
        d_lat = summary["mean_latency_ms"] - artemis.get("mean_latency_ms", 0)
        d_score = summary["mean_score"] - artemis.get("mean_score", 0)
        lines.append(
            f"bartowski vs Artemis on same suite: "
            f"Δscore={d_score:+.3f}, Δlatency={d_lat:+.0f} ms, Δtok/s={d_tps:+.2f}."
        )
        if abs(d_tps) < 0.5 and abs(d_lat) < 1500:
            lines.append(
                "Speed is essentially unchanged → not an Artemis-vs-bartowski quant issue; "
                "the gap vs MiniCPM is mostly model size/architecture + verbosity."
            )
        elif d_tps > 0.8:
            lines.append("bartowski is meaningfully faster → quant recipe may have been part of the Artemis slowness.")
        else:
            lines.append("Mixed/small difference → quant choice is secondary to the 1.7B vs 1B gap.")
    lines.append("")
    out_md.write_text("\n".join(lines), encoding="utf-8")
    print("\n" + "\n".join(lines))
    print(f"Wrote {out_md}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
