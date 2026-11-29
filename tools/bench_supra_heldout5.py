#!/usr/bin/env python3
"""5 unique held-out Captain prompts (never in prior bench/you-boost set)."""

from __future__ import annotations

import json
import sys
from dataclasses import asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from bench_captain_slm_candidates import (  # noqa: E402
    BREAKDOWN_GRAMMAR,
    BREAKDOWN_SYSTEM,
    CHAT_SYSTEM,
    CaseResult,
    LLAMA_SERVER,
    OUT_DIR,
    REPLAN_GRAMMAR,
    REPLAN_SYSTEM,
    llama_chat,
    score_case,
    start_server,
    stop_server,
    summarize,
)

BASE = Path(r"C:\Users\CT\Downloads\Supra2.5-Pro-Instruct-Q8_0.gguf")
LORA = Path(r"C:\Users\CT\Downloads\anchor-bench-models\Supra2.5-Captain-LoRA-you-adapter.gguf")
NAME = "Supra2.5-Captain-LoRA-you-heldout5"

CASES = [
    {
        "id": "breakdown_nursing_care_plan",
        "kind": "breakdown",
        "system": BREAKDOWN_SYSTEM,
        "first": "Open the care-plan template",
        "user": (
            'Task: Draft a nursing care plan for a post-op patient in NURS 312, due Monday\n'
            'Draft plan: ["Open the care-plan template", '
            '"List two priority nursing diagnoses", "Write one intervention each", '
            '"Add expected outcomes", "Proofread for rubric keywords"]\n'
            "Improve this plan for this task, keeping the first action exactly."
        ),
        "grammar": BREAKDOWN_GRAMMAR,
        "temperature": 0.2,
        "n_predict": 256,
    },
    {
        "id": "breakdown_leak_grocery_vs_code",
        "kind": "breakdown",
        "system": BREAKDOWN_SYSTEM,
        "first": "Open the bug report in Linear",
        "user": (
            'Task: Fix the login timeout bug for CS 450 homework and submit the patch\n'
            'Draft plan: ["Open the bug report in Linear", '
            '"Reproduce the timeout locally", "Patch the session refresh", '
            '"Run the auth tests", "Push the branch"]\n'
            "Improve this plan for this task, keeping the first action exactly."
        ),
        "grammar": BREAKDOWN_GRAMMAR,
        "temperature": 0.2,
        "n_predict": 256,
    },
    {
        "id": "replan_clinic_day",
        "kind": "replan",
        "system": REPLAN_SYSTEM,
        "user": (
            "Morning clinic ran long and I am wiped. Still open: "
            "tasks: refill prescriptions, email landlord about heat, "
            "outline midterm study sheet, meal-prep for Wednesday."
        ),
        "grammar": REPLAN_GRAMMAR,
        "temperature": 0.2,
        "n_predict": 192,
    },
    {
        "id": "chat_spreadsheet_freeze",
        "kind": "chat",
        "system": CHAT_SYSTEM,
        "user": (
            "I need to update the budget spreadsheet before rent is due, "
            "but I keep opening Excel and immediately switching to YouTube."
        ),
        "grammar": None,
        "temperature": 0.4,
        "n_predict": 120,
    },
    {
        "id": "chat_group_project_avoid",
        "kind": "chat",
        "system": CHAT_SYSTEM,
        "user": (
            "Our group Slack is full of messages about the presentation and "
            "I keep muting it instead of writing my two slides."
        ),
        "grammar": None,
        "temperature": 0.4,
        "n_predict": 120,
    },
]


def main() -> int:
    if not BASE.exists() or not LORA.exists():
        raise SystemExit(f"missing {BASE} or {LORA}")
    if not LLAMA_SERVER.exists():
        raise SystemExit(f"missing {LLAMA_SERVER}")
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    print(f"=== {NAME} (5 unique held-out) ===", flush=True)
    proc = start_server(BASE, lora_path=LORA)
    rows: list[CaseResult] = []
    try:
        for case in CASES:
            print(f"  [{case['id']}] ...", flush=True)
            text, timings = llama_chat(
                case["system"],
                case["user"],
                grammar=case.get("grammar"),
                temperature=case["temperature"],
                n_predict=case["n_predict"],
            )
            ok, score, notes = score_case(case, text)
            rows.append(
                CaseResult(
                    model=NAME,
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
                f"    score={score:.2f} {timings['latency_ms']:.0f}ms "
                f"{timings['tokens_per_sec']:.1f} t/s notes={notes}",
                flush=True,
            )
            print(f"    OUT: {text[:240].replace(chr(10), ' / ')}", flush=True)
    finally:
        stop_server(proc)

    summary = summarize(rows)
    payload = {
        "note": "5 unique held-out prompts not used in prior Captain benches or you-boost SFT",
        "summary": summary,
        "rows": [asdict(r) for r in rows],
    }
    out_json = OUT_DIR / "captain-supra-heldout5.json"
    out_md = OUT_DIR / "captain-supra-heldout5.md"
    out_json.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    s = summary[NAME]
    lines = [
        "# Supra Captain held-out 5",
        "",
        f"**Mean score {s['mean_score']:.3f}** · {s['mean_latency_ms']:.0f} ms · {s['mean_tps']:.1f} t/s",
        "",
    ]
    for r in rows:
        lines.append(f"### {r.case_id} — score {r.score:.2f} ({r.latency_ms:.0f} ms)")
        lines.append(f"- notes: {', '.join(r.notes) or 'ok'}")
        lines.append(f"- output: {(r.output or '')[:400]}")
        lines.append("")
    out_md.write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps(summary, indent=2), flush=True)
    print(f"Wrote {out_md}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
