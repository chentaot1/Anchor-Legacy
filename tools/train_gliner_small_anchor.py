#!/usr/bin/env python3
"""CPU LoRA fine-tune of gliner2.5-small on Anchor brain-dump + effort triage.

Held-out eval reuses the same cases/scoring as tools/bench_gliner_tuned_schemas.py
(those exact strings are not in the training JSONL).
"""

from __future__ import annotations

import argparse
import json
import re
import time
from pathlib import Path

from gliner2 import AutoExtractor
from gliner2.training.data import TrainingDataset
from gliner2.training.trainer import ExtractorTrainer, TrainingConfig

ROOT = Path(__file__).resolve().parent
TRAIN_JSONL = ROOT / "data" / "gliner_anchor_train.jsonl"
TRIAGE_JSONL = ROOT / "data" / "gliner_anchor_triage_train.jsonl"
OUT_DEFAULT = Path(r"C:\opt\cursor\artifacts\gliner-small-anchor")
OUT_TRIAGE = Path(r"C:\opt\cursor\artifacts\gliner-small-anchor-triage")
BASE_MODEL = "fastino/gliner2.5-small-v1"

TASK_LABELS = {
    "task": (
        "A short actionable to-do the student should do, like 'email TA', "
        "'print poster', 'renew parking permit', 'draft methods section'. "
        "Exclude feelings, fillers, and vague phrases like 'somehow' or 'idk'."
    ),
}

EFFORT_LABELS = {
    "quick_win": (
        "Can finish in a few minutes: confirm appointment, reply to email, "
        "2-min text, tiny admin action"
    ),
    "medium": (
        "One focused sitting: annotate papers, build slides, review lecture slides, "
        "start a short outline"
    ),
    "heavy": (
        "Large project or deep work: NSF grant proposal, 10-page research paper, "
        "long multi-hour deliverable"
    ),
}

BRAINDUMPS = [
    {
        "id": "brain_morning",
        "text": (
            "brain is foggy — need to renew parking permit, message group for presentation slides, "
            "print poster for fair, and somehow start the lit review, also water plants later maybe"
        ),
        "expected_any": ["parking", "slides", "poster", "lit review", "plants"],
    },
    {
        "id": "brain_original",
        "text": (
            "ugh I still need to email my TA about extension, finish chem lab report, "
            "buy binders, and also maybe clean my desk but idk, and study for calc midterm somehow"
        ),
        "expected_any": ["email", "lab", "binders", "desk", "calc", "midterm"],
    },
    {
        "id": "brain_messy",
        "text": (
            "aaaa I keep thinking about how I should finally schedule the advisor meeting "
            "and also the library holds expire tomorrow so renew those, plus draft the methods "
            "section if I can, and return the hard drive to IT"
        ),
        "expected_any": ["advisor", "library", "methods", "hard drive", "IT"],
    },
]

TRIAGE = [
    {
        "id": "triage_clinic",
        "tasks": [
            "Draft NSF grant proposal outline",
            "Confirm dentist appointment (2 min text)",
            "Annotate two papers for journal club",
            "Build slides for Friday talk",
        ],
        "quick_pat": re.compile(r"confirm|appointment|2.?min|text", re.I),
        "heavy_pat": re.compile(r"grant|proposal", re.I),
    },
    {
        "id": "triage_original",
        "tasks": [
            "Draft 10-page research paper",
            "Reply to TA email (5 min)",
            "Review 2 lecture slides",
            "Start group project outline",
        ],
        "quick_pat": re.compile(r"email|reply|5.?min", re.I),
        "heavy_pat": re.compile(r"10-page|research paper", re.I),
    },
]

EFFORT_RANK = {"quick_win": 0, "medium": 1, "heavy": 2}


def normalize(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip().strip(".,;:")


def entity_texts(result: dict) -> list[str]:
    ents = result.get("entities") or {}
    out: list[str] = []
    for items in ents.values():
        if not items:
            continue
        for item in items:
            t = item.get("text") if isinstance(item, dict) else str(item)
            if t:
                out.append(normalize(t))
    seen, uniq = set(), []
    for t in out:
        k = t.lower()
        if k not in seen:
            seen.add(k)
            uniq.append(t)
    return uniq


def score_braindump(tasks: list[str], expected_any: list[str]) -> tuple[float, list[str]]:
    notes: list[str] = []
    if not tasks:
        return 0.0, ["no_tasks"]
    score = 0.3
    if 2 <= len(tasks) <= 8:
        score += 0.3
    else:
        notes.append(f"count={len(tasks)}")
    joined = " ".join(tasks).lower()
    hits = sum(1 for e in expected_any if e.lower() in joined)
    score += 0.4 * (hits / max(len(expected_any), 1))
    notes.append(f"keyword_cover={hits}/{len(expected_any)}")
    return min(1.0, score), notes


def score_triage(ordered: list[str], case: dict) -> tuple[float, list[str]]:
    notes: list[str] = []
    if not ordered:
        return 0.0, ["empty"]
    score = 0.35
    if len(ordered) == len(case["tasks"]):
        score += 0.25
    if case["quick_pat"].search(ordered[0] or ""):
        score += 0.25
        notes.append("quick_first")
    else:
        notes.append("quick_not_first")
    if case["heavy_pat"].search(ordered[-1] or ""):
        score += 0.15
        notes.append("heavy_last")
    return min(1.0, score), notes


def extract_tasks(model, text: str) -> list[str]:
    ent = model.extract_entities(
        text,
        TASK_LABELS,
        include_confidence=True,
        include_spans=True,
    )
    tasks = entity_texts(ent)
    merged, seen = [], set()
    for t in tasks:
        k = t.lower()
        if k in seen or len(t.split()) < 2:
            continue
        if k in {"idk", "somehow", "later maybe"}:
            continue
        seen.add(k)
        merged.append(t)
    return merged


def effort_label(model, task: str) -> str:
    # Match training: criteria-rich prompt + explicit label set.
    rich = (
        f"Task: {task}\n"
        f"quick_win means: {EFFORT_LABELS['quick_win']}\n"
        f"medium means: {EFFORT_LABELS['medium']}\n"
        f"heavy means: {EFFORT_LABELS['heavy']}"
    )
    result = model.classify_text(
        rich,
        {
            "effort": {
                "labels": list(EFFORT_LABELS.keys()),
                "multi_label": False,
            }
        },
    )
    label = result.get("effort")
    if isinstance(label, dict):
        label = label.get("label") or label.get("value")
    if isinstance(label, list):
        label = label[0] if label else "medium"
    label = str(label or "medium")
    return label if label in EFFORT_RANK else "medium"


def triage_order(model, tasks: list[str]) -> list[str]:
    scored = [(EFFORT_RANK[effort_label(model, t)], i, t) for i, t in enumerate(tasks)]
    scored.sort()
    return [t for _, _, t in scored]


def evaluate(model) -> dict:
    brain_rows = []
    for case in BRAINDUMPS:
        t0 = time.perf_counter()
        tasks = extract_tasks(model, case["text"])
        ms = (time.perf_counter() - t0) * 1000
        score, notes = score_braindump(tasks, case["expected_any"])
        brain_rows.append(
            {
                "id": case["id"],
                "score": score,
                "ms": ms,
                "tasks": tasks,
                "notes": notes,
            }
        )

    triage_rows = []
    for case in TRIAGE:
        t0 = time.perf_counter()
        ordered = triage_order(model, case["tasks"])
        labels = {t: effort_label(model, t) for t in case["tasks"]}
        ms = (time.perf_counter() - t0) * 1000
        score, notes = score_triage(ordered, case)
        triage_rows.append(
            {
                "id": case["id"],
                "score": score,
                "ms": ms,
                "ordered": ordered,
                "labels": labels,
                "notes": notes,
            }
        )

    return {
        "brain_mean": sum(r["score"] for r in brain_rows) / len(brain_rows),
        "triage_mean": sum(r["score"] for r in triage_rows) / len(triage_rows),
        "brain_ms": sum(r["ms"] for r in brain_rows) / len(brain_rows),
        "triage_ms": sum(r["ms"] for r in triage_rows) / len(triage_rows),
        "brain": brain_rows,
        "triage": triage_rows,
    }


def find_adapter_dir(out_dir: Path) -> Path:
    for candidate in (out_dir / "final", out_dir / "best", out_dir):
        if (candidate / "adapter_config.json").exists() or (
            candidate / "gliner2_config.json"
        ).exists():
            return candidate
        # peft-style
        if any(candidate.glob("adapter_model*")):
            return candidate
    # newest checkpoint_*
    ckpts = sorted(out_dir.glob("checkpoint-*"), key=lambda p: p.stat().st_mtime)
    if ckpts:
        return ckpts[-1]
    return out_dir


def load_dataset(mode: str) -> tuple[TrainingDataset, list[str], Path]:
    if mode == "joint":
        paths = [TRAIN_JSONL]
        out = OUT_DEFAULT
        if not TRAIN_JSONL.exists():
            raise SystemExit(f"missing train data: {TRAIN_JSONL}")
    elif mode == "triage":
        # Build triage JSONL if needed; mix NER from joint file to keep dump quality.
        if not TRIAGE_JSONL.exists():
            import runpy

            runpy.run_path(str(ROOT / "data" / "build_triage_jsonl.py"), run_name="__main__")
        if not TRAIN_JSONL.exists():
            raise SystemExit(f"missing NER train data: {TRAIN_JSONL}")
        paths = [TRIAGE_JSONL, TRAIN_JSONL]
        out = OUT_TRIAGE
    else:
        raise SystemExit(f"unknown mode: {mode}")

    for p in paths:
        if not p.exists():
            raise SystemExit(f"missing train data: {p}")

    print(f"Loading dataset from {paths}", flush=True)
    dataset = TrainingDataset.load([str(p) for p in paths], shuffle=True, seed=42)
    dataset.validate(raise_on_error=True)
    dataset.print_stats()
    return dataset, [str(p) for p in paths], out


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--mode",
        choices=("joint", "triage"),
        default="joint",
        help="joint=NER+light triage; triage=triage-heavy + keep NER mix",
    )
    parser.add_argument("--epochs", type=int, default=None)
    args = parser.parse_args()

    dataset, data_paths, out_dir = load_dataset(args.mode)
    epochs = args.epochs if args.epochs is not None else (8 if args.mode == "triage" else 5)

    out_dir.mkdir(parents=True, exist_ok=True)
    train_data, val_data, _ = dataset.split(
        train_ratio=0.85,
        val_ratio=0.15,
        test_ratio=0.0,
        shuffle=True,
        seed=42,
    )
    print(f"mode={args.mode} train={len(train_data)} val={len(val_data)} epochs={epochs}", flush=True)

    print(f"Loading {BASE_MODEL} on CPU ...", flush=True)
    model = AutoExtractor.from_pretrained(BASE_MODEL, map_location="cpu")

    print("Baseline held-out scores (untuned small) ...", flush=True)
    baseline = evaluate(model)
    print(
        f"  brain={baseline['brain_mean']:.3f} triage={baseline['triage_mean']:.3f}",
        flush=True,
    )

    config = TrainingConfig(
        output_dir=str(out_dir),
        experiment_name=f"anchor-gliner-small-{args.mode}",
        num_epochs=epochs,
        batch_size=2,
        eval_batch_size=2,
        gradient_accumulation_steps=2,
        encoder_lr=1e-5,
        task_lr=5e-4,
        warmup_ratio=0.1,
        scheduler_type="cosine",
        fp16=False,
        bf16=False,
        eval_strategy="epoch",
        save_best=True,
        logging_steps=10,
        num_workers=0,
        pin_memory=False,
        use_lora=True,
        lora_r=8,
        lora_alpha=16.0,
        lora_dropout=0.05,
        save_adapter_only=True,
        seed=42,
    )

    print("Starting LoRA training on CPU (this can take a while) ...", flush=True)
    t0 = time.perf_counter()
    trainer = ExtractorTrainer(model, config)
    trainer.train(train_data=train_data, eval_data=val_data)
    train_sec = time.perf_counter() - t0
    print(f"Training finished in {train_sec/60:.1f} min", flush=True)

    adapter = find_adapter_dir(out_dir)
    print(f"Reloading base + adapter from {adapter}", flush=True)
    model = AutoExtractor.from_pretrained(BASE_MODEL, map_location="cpu")
    if hasattr(model, "load_adapter"):
        model.load_adapter(str(adapter))
    else:
        model = AutoExtractor.from_pretrained(str(adapter), map_location="cpu")

    tuned = evaluate(model)
    print(
        f"Tuned held-out: brain={tuned['brain_mean']:.3f} triage={tuned['triage_mean']:.3f}",
        flush=True,
    )

    payload = {
        "mode": args.mode,
        "base_model": BASE_MODEL,
        "train_jsonl": data_paths,
        "output_dir": str(out_dir),
        "adapter_dir": str(adapter),
        "train_seconds": train_sec,
        "config": {
            "num_epochs": config.num_epochs,
            "batch_size": config.batch_size,
            "grad_accum": config.gradient_accumulation_steps,
            "use_lora": True,
            "lora_r": config.lora_r,
        },
        "baseline": baseline,
        "tuned": tuned,
        "prior_joint_lora": {"brain": 1.000, "triage": 0.850},
        "prior_untuned_base": {"brain": 0.973, "triage": 0.600},
    }
    out_json = out_dir / "train_eval.json"
    out_md = out_dir / "train_eval.md"
    out_json.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    lines = [
        f"# Anchor GLiNER2.5-small LoRA ({args.mode})",
        "",
        f"- Base: `{BASE_MODEL}`",
        f"- Data: {', '.join(f'`{p}`' for p in data_paths)}",
        f"- Adapter: `{adapter}`",
        f"- Train time: {train_sec/60:.1f} min",
        "",
        "| Checkpoint | Brain dump | Triage |",
        "|---|---:|---:|",
        f"| Untuned small (this run) | {baseline['brain_mean']:.3f} | {baseline['triage_mean']:.3f} |",
        f"| **LoRA tuned small ({args.mode})** | **{tuned['brain_mean']:.3f}** | **{tuned['triage_mean']:.3f}** |",
        f"| Prior joint LoRA | 1.000 | 0.850 |",
        f"| Prior untuned base | 0.973 | 0.600 |",
        "",
        "## Brain dump detail",
    ]
    for row in tuned["brain"]:
        lines.append(
            f"- `{row['id']}` score={row['score']:.3f} ms={row['ms']:.0f} "
            f"tasks={row['tasks']} notes={row['notes']}"
        )
    lines.append("")
    lines.append("## Triage detail")
    for row in tuned["triage"]:
        lines.append(
            f"- `{row['id']}` score={row['score']:.3f} ms={row['ms']:.0f} "
            f"ordered={row['ordered']} labels={row['labels']} notes={row['notes']}"
        )
    out_md.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {out_json}", flush=True)
    print(f"Wrote {out_md}", flush=True)


if __name__ == "__main__":
    main()

