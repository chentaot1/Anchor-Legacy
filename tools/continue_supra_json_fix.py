#!/usr/bin/env python3
"""Continue-train Supra Captain for exact first-step + verbatim replan titles.

Parent: supra-captain-lora-you → supra-captain-lora-final
Then export GGUF adapter and run final held-out suite.
"""

from __future__ import annotations

import json
import subprocess
import sys
import time
from dataclasses import asdict
from pathlib import Path

import runpy
import torch
from datasets import Dataset
from peft import PeftModel
from transformers import AutoModelForCausalLM, AutoTokenizer
from trl import SFTConfig, SFTTrainer

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from bench_captain_slm_candidates import (  # noqa: E402
    CASES as CORE_CASES,
    CaseResult,
    LLAMA_SERVER,
    OUT_DIR,
    llama_chat,
    run_llama_model,
    score_case,
    start_server,
    stop_server,
    summarize,
)
from bench_supra_heldout5 import CASES as HELDOUT5  # noqa: E402

_sft = runpy.run_path(str(ROOT / "data" / "build_boris_captain_sft.py"))
BREAKDOWN_SYSTEM = _sft["BREAKDOWN_SYSTEM"]
BREAKDOWNS = _sft["BREAKDOWNS"]
CHAT_SYSTEM = _sft["CHAT_SYSTEM"]
REPLAN_SYSTEM = _sft["REPLAN_SYSTEM"]
REPLANS = _sft["REPLANS"]
row = _sft["row"]

# Pull you-chats from continue script without re-executing train
_you = runpy.run_path(str(ROOT / "continue_supra_you_chat.py"))
YOU_CHATS = _you["YOU_CHATS"]

CACHE = Path(r"C:\Users\CT\Downloads\anchor-bench-models")
BASE = CACHE / "Supra2.5-Pro-Instruct"
PARENT = Path(r"C:\opt\cursor\artifacts\supra-captain-lora-you\final")
OUT = Path(r"C:\opt\cursor\artifacts\supra-captain-lora-final")
DATA = ROOT / "data" / "supra_json_fix.jsonl"
BASE_GGUF = Path(r"C:\Users\CT\Downloads\Supra2.5-Pro-Instruct-Q8_0.gguf")
LORA_GGUF = CACHE / "Supra2.5-Captain-LoRA-final-adapter.gguf"
LLAMA_CPP = CACHE / "llama.cpp"
NAME = "Supra2.5-Captain-LoRA-final"

# Extra breakdowns: first action has a tool/app suffix that must stay verbatim.
EXTRA_BREAKDOWNS = [
    {
        "user": (
            'Task: Patch the flaky payment webhook for internship demo\n'
            'Draft plan: ["Open the bug report in Linear", '
            '"Reproduce with the sandbox key", "Fix the retry backoff", '
            '"Re-run webhook tests", "Comment on the ticket"]\n'
            "Improve this plan for this task, keeping the first action exactly."
        ),
        "assistant": json.dumps(
            {
                "steps": [
                    "Open the bug report in Linear",
                    "Reproduce with the sandbox key",
                    "Fix the retry backoff",
                    "Re-run webhook tests",
                    "Comment on the ticket",
                ]
            },
            ensure_ascii=False,
        ),
    },
    {
        "user": (
            'Task: Redesign the club flyer in Figma before Friday\n'
            'Draft plan: ["Open the Figma file for the flyer", '
            '"Duplicate the current frame", "Swap the headline text", '
            '"Export a PNG", "Drop it in the Discord channel"]\n'
            "Improve this plan for this task, keeping the first action exactly."
        ),
        "assistant": json.dumps(
            {
                "steps": [
                    "Open the Figma file for the flyer",
                    "Duplicate the current frame",
                    "Swap the headline text",
                    "Export a PNG",
                    "Drop it in the Discord channel",
                ]
            },
            ensure_ascii=False,
        ),
    },
    {
        "user": (
            'Task: Update inventory counts in the warehouse sheet\n'
            'Draft plan: ["Open the inventory sheet in Notion", '
            '"Filter to aisle B", "Correct three mismatched counts", '
            '"Add a note for the missing SKU", "Share the page with ops"]\n'
            "Improve this plan for this task, keeping the first action exactly."
        ),
        "assistant": json.dumps(
            {
                "steps": [
                    "Open the inventory sheet in Notion",
                    "Filter to aisle B",
                    "Correct three mismatched counts",
                    "Add a note for the missing SKU",
                    "Share the page with ops",
                ]
            },
            ensure_ascii=False,
        ),
    },
    {
        "user": (
            'Task: Record a Loom walkthrough of the onboarding flow\n'
            'Draft plan: ["Open the Loom desktop app", '
            '"Start a tab recording", "Click through signup once", '
            '"Stop and title the video", "Paste the link in Notion"]\n'
            "Improve this plan for this task, keeping the first action exactly."
        ),
        "assistant": json.dumps(
            {
                "steps": [
                    "Open the Loom desktop app",
                    "Start a tab recording",
                    "Click through signup once",
                    "Stop and title the video",
                    "Paste the link in Notion",
                ]
            },
            ensure_ascii=False,
        ),
    },
]

# Extra replans: titles must be copied verbatim (including odd punctuation/casing).
EXTRA_REPLANS = [
    {
        "user": (
            "Evening crashed. Still open: tasks: email landlord about heat, "
            "refill prescriptions, outline midterm study sheet, meal-prep for Wednesday."
        ),
        "assistant": json.dumps(
            {
                "recommended_titles": ["refill prescriptions", "email landlord about heat"],
                "defer_titles": ["outline midterm study sheet", "meal-prep for Wednesday"],
            },
            ensure_ascii=False,
        ),
    },
    {
        "user": (
            "Derailed after standup. Open tasks: fix flaky CI on main, "
            "reply to design critique, book dentist, write RFC intro."
        ),
        "assistant": json.dumps(
            {
                "recommended_titles": ["reply to design critique", "fix flaky CI on main"],
                "defer_titles": ["book dentist", "write RFC intro"],
            },
            ensure_ascii=False,
        ),
    },
    {
        "user": (
            "Lost the afternoon. Remaining: pay the water bill, "
            "submit timesheet in Workday, skim chapter 9, text the roommate."
        ),
        "assistant": json.dumps(
            {
                "recommended_titles": ["submit timesheet in Workday", "pay the water bill"],
                "defer_titles": ["skim chapter 9", "text the roommate"],
            },
            ensure_ascii=False,
        ),
    },
    {
        "user": (
            "Spiraled after meetings. Left: confirm interview Zoom, "
            "draft thank-you note, rewrite intro, plan weekend trip."
        ),
        "assistant": json.dumps(
            {
                "recommended_titles": ["confirm interview Zoom", "draft thank-you note"],
                "defer_titles": ["rewrite intro", "plan weekend trip"],
            },
            ensure_ascii=False,
        ),
    },
]


def build_data() -> Path:
    examples: list[dict] = []
    for item in list(BREAKDOWNS) + EXTRA_BREAKDOWNS:
        examples.append(row(BREAKDOWN_SYSTEM, item["user"], item["assistant"]))
    for item in list(REPLANS) + EXTRA_REPLANS:
        examples.append(row(REPLAN_SYSTEM, item["user"], item["assistant"]))
    chats = [row(CHAT_SYSTEM, u, a) for u, a in YOU_CHATS]

    # Oversample the failure modes; keep chat from regressing.
    breakdowns = [e for e in examples if "steps" in e["messages"][2]["content"]]
    replans = [e for e in examples if "recommended_titles" in e["messages"][2]["content"]]
    mixed = breakdowns * 3 + replans * 3 + chats * 2
    DATA.write_text(
        "\n".join(json.dumps(ex, ensure_ascii=False) for ex in mixed) + "\n",
        encoding="utf-8",
    )
    print(
        f"wrote {len(mixed)} rows "
        f"(bd={len(breakdowns)}x3 rp={len(replans)}x3 chat={len(chats)}x2) -> {DATA}",
        flush=True,
    )
    return DATA


def train() -> Path:
    if not PARENT.exists():
        raise SystemExit(f"missing parent adapter {PARENT}")
    build_data()
    OUT.mkdir(parents=True, exist_ok=True)
    tok = AutoTokenizer.from_pretrained(str(BASE))
    if tok.pad_token is None:
        tok.pad_token = tok.eos_token
    base = AutoModelForCausalLM.from_pretrained(
        str(BASE), torch_dtype=torch.float32, device_map="cpu"
    )
    model = PeftModel.from_pretrained(base, str(PARENT))
    model.train()
    for n, p in model.named_parameters():
        if "lora_" in n:
            p.requires_grad = True
    model.config.use_cache = False

    raw = Dataset.from_list(
        [json.loads(l) for l in DATA.read_text(encoding="utf-8").splitlines() if l.strip()]
    )

    def to_text(ex):
        return {
            "text": tok.apply_chat_template(
                ex["messages"], tokenize=False, add_generation_prompt=False
            )
        }

    ds = raw.map(to_text, remove_columns=raw.column_names)
    args = SFTConfig(
        output_dir=str(OUT),
        num_train_epochs=4,
        per_device_train_batch_size=1,
        gradient_accumulation_steps=4,
        learning_rate=1e-4,
        lr_scheduler_type="cosine",
        warmup_steps=5,
        logging_steps=10,
        save_strategy="epoch",
        save_total_limit=1,
        bf16=False,
        fp16=False,
        optim="adamw_torch",
        max_length=512,
        packing=False,
        report_to="none",
        seed=42,
        use_cpu=True,
        dataloader_num_workers=0,
        dataset_text_field="text",
        assistant_only_loss=False,
        completion_only_loss=False,
        gradient_checkpointing=False,
    )
    t0 = time.perf_counter()
    trainer = SFTTrainer(model=model, args=args, train_dataset=ds, processing_class=tok)
    trainer.train()
    final = OUT / "final"
    trainer.save_model(str(final))
    tok.save_pretrained(str(final))
    print(f"json-fix train done in {(time.perf_counter()-t0)/60:.1f} min -> {final}", flush=True)
    return final


def export_lora_gguf(adapter: Path) -> Path:
    script = LLAMA_CPP / "convert_lora_to_gguf.py"
    subprocess.check_call(
        [
            sys.executable,
            str(script),
            str(adapter),
            "--base",
            str(BASE),
            "--outfile",
            str(LORA_GGUF),
            "--outtype",
            "f16",
        ]
    )
    return LORA_GGUF


def run_suite(cases: list[dict], label: str) -> list[CaseResult]:
    proc = start_server(BASE_GGUF, lora_path=LORA_GGUF)
    rows: list[CaseResult] = []
    try:
        for case in cases:
            print(f"  [{label}] {case['id']} ...", flush=True)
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
            print(f"    OUT: {text[:220].replace(chr(10), ' / ')}", flush=True)
    finally:
        stop_server(proc)
    return rows


def final_bench() -> dict:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    print(f"\n=== FINAL core bench ({NAME}) ===", flush=True)
    core = run_suite(CORE_CASES, "core")
    print(f"\n=== FINAL held-out5 ({NAME}) ===", flush=True)
    held = run_suite(HELDOUT5, "heldout")
    all_rows = core + held
    summary = summarize(all_rows)
    # Also split means
    def mean(rows):
        return round(sum(r.score for r in rows) / len(rows), 3)

    payload = {
        "model": NAME,
        "base_gguf": str(BASE_GGUF),
        "lora_gguf": str(LORA_GGUF),
        "core_mean": mean(core),
        "heldout5_mean": mean(held),
        "overall_mean": mean(all_rows),
        "summary": summary,
        "rows": [asdict(r) for r in all_rows],
    }
    out_json = OUT_DIR / "captain-supra-final-bench.json"
    out_md = OUT_DIR / "captain-supra-final-bench.md"
    out_json.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    lines = [
        "# Captain FINAL: Supra LoRA (you + JSON fixes)",
        "",
        f"- **Overall mean:** {payload['overall_mean']:.3f}",
        f"- **Core mean:** {payload['core_mean']:.3f}",
        f"- **Held-out5 mean:** {payload['heldout5_mean']:.3f}",
        f"- Latency (core+held): see per-case",
        "",
        "## Core",
    ]
    for r in core:
        lines.append(
            f"- **{r.case_id}**: {r.score:.2f} ({r.latency_ms:.0f} ms) — "
            f"{', '.join(r.notes) or 'ok'}"
        )
    lines.append("")
    lines.append("## Held-out 5")
    for r in held:
        lines.append(
            f"- **{r.case_id}**: {r.score:.2f} ({r.latency_ms:.0f} ms) — "
            f"{', '.join(r.notes) or 'ok'}"
        )
    lines.append("")
    lines.append("## Outputs")
    for r in all_rows:
        lines.append(f"- `{r.case_id}`: {(r.output or '')[:240].replace(chr(10), ' / ')}")
    out_md.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps({k: payload[k] for k in ("core_mean", "heldout5_mean", "overall_mean")}, indent=2), flush=True)
    print(f"Wrote {out_md}", flush=True)
    return payload


def main() -> int:
    if not LLAMA_SERVER.exists():
        raise SystemExit(f"missing {LLAMA_SERVER}")
    adapter = train()
    export_lora_gguf(adapter)
    final_bench()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
