#!/usr/bin/env python3
"""Short continue-train so Supra Captain chat reliably says \"you\".

Starts from supra-captain-lora-chat, mixes JSON keepers + you-heavy chats,
saves to supra-captain-lora-you, exports GGUF adapter, benches llama-server.
"""

from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

import torch
from datasets import Dataset
from peft import LoraConfig, PeftModel
from transformers import AutoModelForCausalLM, AutoTokenizer
from trl import SFTConfig, SFTTrainer

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from bench_captain_slm_candidates import (  # noqa: E402
    CASES,
    OUT_DIR,
    run_llama_model,
    score_case,
    summarize,
)
import runpy

_sft = runpy.run_path(str(ROOT / "data" / "build_boris_captain_sft.py"))
BREAKDOWN_SYSTEM = _sft["BREAKDOWN_SYSTEM"]
BREAKDOWNS = _sft["BREAKDOWNS"]
CHAT_SYSTEM = _sft["CHAT_SYSTEM"]
REPLAN_SYSTEM = _sft["REPLAN_SYSTEM"]
REPLANS = _sft["REPLANS"]
row = _sft["row"]

CACHE = Path(r"C:\Users\CT\Downloads\anchor-bench-models")
BASE = CACHE / "Supra2.5-Pro-Instruct"
PARENT = Path(r"C:\opt\cursor\artifacts\supra-captain-lora-chat\final")
OUT = Path(r"C:\opt\cursor\artifacts\supra-captain-lora-you")
DATA = ROOT / "data" / "supra_you_boost.jsonl"
BASE_GGUF = Path(r"C:\Users\CT\Downloads\Supra2.5-Pro-Instruct-Q8_0.gguf")
LORA_GGUF = CACHE / "Supra2.5-Captain-LoRA-you-adapter.gguf"
LLAMA_CPP = CACHE / "llama.cpp"
NAME = "Supra2.5-Captain-LoRA-you-Q8"

# Every assistant line includes you/your + an actionable verb.
YOU_CHATS = [
    ("I keep opening my thesis and closing it.", "That freeze is common when the file feels huge. Open the doc and type one ugly sentence about your topic, then stop."),
    ("My list is endless and I cannot pick.", "A long list makes every item feel equally heavy for you. Write the easiest 2-minute task on a sticky note and start only that."),
    ("I scroll instead of reading.", "Avoidance makes sense when the chapter feels endless to you. Set a 2-minute timer, open the PDF, and read only the first paragraph."),
    ("Inbox refresh loop again.", "Inbox loops are a classic stall for you. Open the oldest unread email and reply with one short sentence only."),
    ("Room is too messy to start.", "Messy rooms trigger all-or-nothing thinking for you. Stand up and put five items into a single pile, then pause."),
    ("I rewrite the outline forever.", "Perfection loops keep you stuck in planning. Open the outline and add one messy bullet under the first heading."),
    ("Anxious about tomorrow's talk.", "Nerves make prep feel impossible for you. Stand up and say your opening sentence out loud once, nothing more."),
    ("One more video before I start.", "One more video rarely stays one for you. Close the tab, open your assignment file, and write the title line."),
    ("Blank essay doc for an hour.", "Staring at a blank page is exhausting for you. Open the essay file and type one rough sentence under the title, then stop."),
    ("Cannot start the lab report.", "Freezing often means the whole report feels too big for you. Open the report and type one sentence under Methods."),
    ("Job apps scare me.", "Fear of rejection makes the blank form feel dangerous for you. Open one application and type your name and email only."),
    ("Stuck before a hard email.", "Hard emails stall because every word feels high stakes for you. Open a draft and write one plain sentence asking for what you need."),
    ("Won't change for a workout.", "The clothes step is often the real barrier for you. Stand up and put on your shoes only, then walk to the door."),
    ("Reread Slack, never reply.", "Rereading is a soft way to avoid committing for you. Open the thread and type a one-line reply, even if imperfect."),
    ("Research tab open for hours.", "An open tab can become avoidance for you. Scroll to the top of your draft and write one rough topic sentence."),
    ("Tax forms shut me down.", "Tax paperwork often triggers total shutdown for you. Open the form and fill only your name and address, then pause."),
    ("Cannot pack for the trip.", "Packing stress makes the suitcase feel impossible for you. Walk to your bag and put in one pair of socks."),
    ("Think about chem, never open book.", "Thinking about studying is not starting for you. Open the chapter and read only the first paragraph out loud."),
    ("Avoid calling the clinic.", "Phone tasks often feel bigger than they are for you. Open your contacts, find the clinic number, and dial once."),
    ("Rearrange icons instead of homework.", "Fidget organizing is a stall for you. Open the homework PDF and write the first problem number on paper."),
    ("Too tired but guilty resting.", "Guilt makes rest and work both feel wrong for you. Set a two-minute timer, open your task file, and type one word."),
    ("Cannot start flashcards.", "Quiz review can feel endless before you begin. Open the first flashcard deck and read three cards, then stop."),
    ("Couch lock before studying.", "That stuck feeling is real for you, not laziness. Stand up, walk to your desk, and open your notes to the first heading."),
    ("Guitar homework untouched.", "Starting practice can feel heavier than playing for you. Pick up the guitar and play one open chord for thirty seconds."),
]


def build_data() -> Path:
    examples = []
    for item in BREAKDOWNS:
        examples.append(row(BREAKDOWN_SYSTEM, item["user"], item["assistant"]))
    for item in REPLANS:
        examples.append(row(REPLAN_SYSTEM, item["user"], item["assistant"]))
    chats = [row(CHAT_SYSTEM, u, a) for u, a in YOU_CHATS]
    # Heavy chat oversample — the failure mode.
    examples.extend(chats * 6)
    DATA.write_text("\n".join(json.dumps(ex, ensure_ascii=False) for ex in examples) + "\n", encoding="utf-8")
    print(f"wrote {len(examples)} rows -> {DATA}", flush=True)
    return DATA


def train() -> Path:
    if not PARENT.exists():
        raise SystemExit(f"missing parent adapter {PARENT}")
    build_data()
    OUT.mkdir(parents=True, exist_ok=True)
    tok = AutoTokenizer.from_pretrained(str(BASE))
    if tok.pad_token is None:
        tok.pad_token = tok.eos_token
    base = AutoModelForCausalLM.from_pretrained(str(BASE), torch_dtype=torch.float32, device_map="cpu")
    model = PeftModel.from_pretrained(base, str(PARENT))
    # Ensure trainable for continue
    for p in model.parameters():
        if p.requires_grad is False and "lora_" in (getattr(p, "name", "") or ""):
            pass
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
    # peft_config not needed — already a PeftModel
    t0 = time.perf_counter()
    trainer = SFTTrainer(model=model, args=args, train_dataset=ds, processing_class=tok)
    trainer.train()
    final = OUT / "final"
    trainer.save_model(str(final))
    tok.save_pretrained(str(final))
    print(f"continue-train done in {(time.perf_counter()-t0)/60:.1f} min -> {final}", flush=True)
    return final


def export_lora_gguf(adapter: Path) -> Path:
    script = LLAMA_CPP / "convert_lora_to_gguf.py"
    if not script.exists():
        raise SystemExit(f"missing {script}")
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


def bench() -> dict:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    rows = run_llama_model(NAME, BASE_GGUF, lora_path=LORA_GGUF)
    summary = summarize(rows)
    payload = {
        "base_gguf": str(BASE_GGUF),
        "lora_gguf": str(LORA_GGUF),
        "summary": summary,
        "rows": [
            {
                "case_id": r.case_id,
                "score": r.score,
                "latency_ms": r.latency_ms,
                "tokens_per_sec": r.tokens_per_sec,
                "notes": r.notes,
                "output": r.output,
            }
            for r in rows
        ],
    }
    out_json = OUT_DIR / "captain-supra-you-gguf-bench.json"
    out_md = OUT_DIR / "captain-supra-you-gguf-bench.md"
    out_json.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    s = summary[NAME]
    lines = [
        "# Captain: Supra LoRA + you-boost (llama-server)",
        "",
        f"| **{NAME}** | **{s['mean_score']:.3f}** | {s['mean_latency_ms']:.0f} ms | {s['mean_tps']:.1f} t/s |",
        "",
        "## Per-case",
    ]
    for cid, c in s["cases"].items():
        lines.append(f"- **{cid}**: {c['score']:.2f} ({c['ms']:.0f} ms) {c['notes']}")
    for r in rows:
        lines.append(f"- `{r.case_id}`: {(r.output or '')[:200].replace(chr(10),' / ')}")
    out_md.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2), flush=True)
    print(f"Wrote {out_md}", flush=True)
    return summary


def main() -> int:
    adapter = train()
    export_lora_gguf(adapter)
    bench()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
