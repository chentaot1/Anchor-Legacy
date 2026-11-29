#!/usr/bin/env python3
"""Micro continue-train: keep long first actions exact (esp. PDF / app suffixes)."""

from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

import runpy
import torch
from datasets import Dataset
from peft import PeftModel
from transformers import AutoModelForCausalLM, AutoTokenizer
from trl import SFTConfig, SFTTrainer

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

_sft = runpy.run_path(str(ROOT / "data" / "build_boris_captain_sft.py"))
row = _sft["row"]
BREAKDOWN_SYSTEM = _sft["BREAKDOWN_SYSTEM"]
REPLAN_SYSTEM = _sft["REPLAN_SYSTEM"]
CHAT_SYSTEM = _sft["CHAT_SYSTEM"]
_you = runpy.run_path(str(ROOT / "continue_supra_you_chat.py"))
YOU_CHATS = _you["YOU_CHATS"]

CACHE = Path(r"C:\Users\CT\Downloads\anchor-bench-models")
BASE = CACHE / "Supra2.5-Pro-Instruct"
PARENT = Path(r"C:\opt\cursor\artifacts\supra-captain-lora-final\final")
OUT = Path(r"C:\opt\cursor\artifacts\supra-captain-lora-ship")
DATA = ROOT / "data" / "supra_first_exact.jsonl"
LORA_GGUF = CACHE / "Supra2.5-Captain-LoRA-ship-adapter.gguf"
LLAMA_CPP = CACHE / "llama.cpp"

EXACT_FIRST = [
    (
        'Task: Write a short response paper for ENGL 101\n'
        'Draft plan: ["Open the essay prompt PDF", "Highlight the thesis question", '
        '"Draft three bullets", "Write the first paragraph", "Save to Drive"]\n'
        "Improve this plan for this task, keeping the first action exactly.",
        ["Open the essay prompt PDF", "Highlight the thesis question", "Draft three bullets", "Write the first paragraph", "Save to Drive"],
    ),
    (
        'Task: Annotate the reading packet\n'
        'Draft plan: ["Open the reading packet PDF", "Mark two claims", '
        '"Write one margin note", "Photograph the page", "Upload to Canvas"]\n'
        "Improve this plan for this task, keeping the first action exactly.",
        ["Open the reading packet PDF", "Mark two claims", "Write one margin note", "Photograph the page", "Upload to Canvas"],
    ),
    (
        'Task: Finish the worksheet scan review\n'
        'Draft plan: ["Open the worksheet PDF", "Check question 2", '
        '"Fix one wrong answer", "Export corrected PDF", "Submit on portal"]\n'
        "Improve this plan for this task, keeping the first action exactly.",
        ["Open the worksheet PDF", "Check question 2", "Fix one wrong answer", "Export corrected PDF", "Submit on portal"],
    ),
    (
        'Task: Prep slides from the brief\n'
        'Draft plan: ["Open the brief PDF", "Copy the three goals", '
        '"Make title slide", "Add one evidence slide", "Export PDF"]\n'
        "Improve this plan for this task, keeping the first action exactly.",
        ["Open the brief PDF", "Copy the three goals", "Make title slide", "Add one evidence slide", "Export PDF"],
    ),
    (
        'Task: Fix login timeout homework bug\n'
        'Draft plan: ["Open the bug report in Linear", "Reproduce locally", '
        '"Patch session refresh", "Run auth tests", "Push branch"]\n'
        "Improve this plan for this task, keeping the first action exactly.",
        ["Open the bug report in Linear", "Reproduce locally", "Patch session refresh", "Run auth tests", "Push branch"],
    ),
    (
        'Task: Update club flyer\n'
        'Draft plan: ["Open the Figma file for the flyer", "Duplicate frame", '
        '"Swap headline", "Export PNG", "Post in Discord"]\n'
        "Improve this plan for this task, keeping the first action exactly.",
        ["Open the Figma file for the flyer", "Duplicate frame", "Swap headline", "Export PNG", "Post in Discord"],
    ),
]

PARTITION_REPLANS = [
    (
        "Morning clinic ran long. Still open: tasks: refill prescriptions, "
        "email landlord about heat, outline midterm study sheet, meal-prep for Wednesday.",
        ["refill prescriptions", "email landlord about heat"],
        ["outline midterm study sheet", "meal-prep for Wednesday"],
    ),
    (
        "Derailed after lunch. Still open: tasks: finish lab report, reply to advisor, "
        "start reading chapter 6, plan weekend trip.",
        ["reply to advisor", "finish lab report"],
        ["start reading chapter 6", "plan weekend trip"],
    ),
    (
        "Afternoon vanished. Open: pay the water bill, submit timesheet in Workday, "
        "skim chapter 9, text the roommate.",
        ["submit timesheet in Workday"],
        ["pay the water bill", "skim chapter 9", "text the roommate"],
    ),
]


def build() -> None:
    examples = []
    for user, steps in EXACT_FIRST:
        examples.append(
            row(BREAKDOWN_SYSTEM, user, json.dumps({"steps": steps}, ensure_ascii=False))
        )
    for user, rec, defer in PARTITION_REPLANS:
        examples.append(
            row(
                REPLAN_SYSTEM,
                user,
                json.dumps(
                    {"recommended_titles": rec, "defer_titles": defer},
                    ensure_ascii=False,
                ),
            )
        )
    chats = [row(CHAT_SYSTEM, u, a) for u, a in YOU_CHATS[:12]]
    mixed = examples * 5 + chats * 2
    DATA.write_text("\n".join(json.dumps(e, ensure_ascii=False) for e in mixed) + "\n", encoding="utf-8")
    print(f"wrote {len(mixed)} -> {DATA}", flush=True)


def train() -> Path:
    build()
    OUT.mkdir(parents=True, exist_ok=True)
    tok = AutoTokenizer.from_pretrained(str(BASE))
    if tok.pad_token is None:
        tok.pad_token = tok.eos_token
    base = AutoModelForCausalLM.from_pretrained(str(BASE), torch_dtype=torch.float32, device_map="cpu")
    model = PeftModel.from_pretrained(base, str(PARENT))
    model.train()
    for n, p in model.named_parameters():
        if "lora_" in n:
            p.requires_grad = True
    model.config.use_cache = False
    raw = Dataset.from_list([json.loads(l) for l in DATA.read_text(encoding="utf-8").splitlines() if l.strip()])

    def to_text(ex):
        return {"text": tok.apply_chat_template(ex["messages"], tokenize=False, add_generation_prompt=False)}

    ds = raw.map(to_text, remove_columns=raw.column_names)
    args = SFTConfig(
        output_dir=str(OUT),
        num_train_epochs=3,
        per_device_train_batch_size=1,
        gradient_accumulation_steps=4,
        learning_rate=8e-5,
        lr_scheduler_type="cosine",
        warmup_steps=3,
        logging_steps=5,
        save_strategy="epoch",
        save_total_limit=1,
        bf16=False,
        fp16=False,
        optim="adamw_torch",
        max_length=512,
        packing=False,
        report_to="none",
        seed=7,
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
    print(f"done {(time.perf_counter()-t0)/60:.1f} min -> {final}", flush=True)
    return final


def export(adapter: Path) -> None:
    subprocess.check_call(
        [
            sys.executable,
            str(LLAMA_CPP / "convert_lora_to_gguf.py"),
            str(adapter),
            "--base",
            str(BASE),
            "--outfile",
            str(LORA_GGUF),
            "--outtype",
            "f16",
        ]
    )


def main() -> int:
    adapter = train()
    export(adapter)
    # reuse greedy final bench pointing at ship adapter
    import bench_supra_final_greedy as g

    g.LORA = LORA_GGUF
    g.NAME = "Supra2.5-Captain-LoRA-ship"
    return g.main()


if __name__ == "__main__":
    raise SystemExit(main())
