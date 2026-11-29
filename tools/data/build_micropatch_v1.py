#!/usr/bin/env python3
"""Micropatch pack for two residual failures.

Targets:
1) gap_triage_due_window_vs_micro:
   - due-window medium should be first
   - "methods appendix revision" style items should be heavy/last
2) hard_nested_and_questions dump:
   - keep "research and development" as one task
   - keep "cat's flea med monthly" as one task under question wording
"""

from __future__ import annotations

import argparse
import json
import random
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "anchor_multitask_micropatch_v1.jsonl"


def _bio(text: str, spans: list[tuple[int, int]]) -> list[dict]:
    tokens = [
        {"text": m.group(0), "start": m.start(), "end": m.end(), "bio": "O"}
        for m in re.finditer(r"\S+", text)
    ]
    for s, e in spans:
        seen = False
        for tok in tokens:
            if tok["end"] <= s or tok["start"] >= e:
                continue
            tok["bio"] = "B-TASK" if not seen else "I-TASK"
            seen = True
    return tokens


def _pack(text: str, triples: list[tuple[str, str, str]], family: str, i: int) -> dict:
    spans, tasks = [], []
    for t, effort, urg in triples:
        idx = text.find(t)
        if idx < 0:
            raise ValueError(f"missing task: {t}")
        s, e = idx, idx + len(t)
        spans.append((s, e))
        tasks.append({"text": t, "start": s, "end": e, "effort": effort, "urgency": urg})
    return {
        "id": f"mic_{i:04d}",
        "split": "train",
        "batch": "micropatch_v1",
        "family": family,
        "text": text,
        "tasks": tasks,
        "bio": _bio(text, spans),
    }


def build_due_window(rng: random.Random, i: int) -> dict:
    due = rng.choice(
        [
            "Submit attendance form before the 9am cutoff",
            "Upload the waiver before the 8:30am deadline",
            "Turn in the pre-lab quiz before the 10am section",
            "File the drop request before tonight's cutoff",
        ]
    )
    quick = rng.choice(
        [
            "Confirm one checkbox in settings",
            "Zip the hoodie",
            "Put the mug in the sink",
            "Mute one noisy channel",
        ]
    )
    medium = rng.choice(
        [
            "Organize bookmarks by topic",
            "Review two short training clips",
            "Pack carry-on toiletries",
            "Sort receipts into folders",
        ]
    )
    heavy = rng.choice(
        [
            "Draft the methods appendix revision",
            "Rewrite the discussion section for chapter four",
            "Prepare the quarterly roadmap narrative",
            "Draft the full incident retrospective",
        ]
    )
    triples = [
        (due, "medium", "due_now"),
        (quick, "quick_win", "none"),
        (medium, "medium", "none"),
        (heavy, "heavy", "none"),
    ]
    rng.shuffle(triples)
    text = "due-window triage: " + ", ".join(t[0] for t in triples)
    return _pack(text, triples, "mic_due_window_vs_micro", i)


def build_nested_dump(rng: random.Random, i: int) -> dict:
    rd = "finish the research and development writeup for Capstone"
    dmv = "book the DMV road test"
    grandma = "send Grandma the birthday photo"
    flea = "check if the cat's flea med is monthly"
    gas = "put gas in the car first"
    question = rng.choice(
        [
            "wait did I forget something",
            "or did I miss anything",
            "is there anything else",
        ]
    )
    text = (
        f"need to {rd}, then {dmv}, then {grandma}, "
        f"also {flea}, {question}, and {gas}"
    )
    triples = [
        (rd, "heavy", "none"),
        (dmv, "medium", "none"),
        (grandma, "medium", "none"),
        (flea, "medium", "none"),
        (gas, "quick_win", "none"),
    ]
    return _pack(text, triples, "mic_hard_nested_questions", i)


def generate(n_due: int, n_dump: int, seed: int) -> list[dict]:
    rng = random.Random(seed)
    rows = []
    i = 0
    for _ in range(n_due):
        rows.append(build_due_window(rng, i))
        i += 1
    for _ in range(n_dump):
        rows.append(build_nested_dump(rng, i))
        i += 1
    return rows


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n-due", type=int, default=80)
    ap.add_argument("--n-dump", type=int, default=80)
    ap.add_argument("--seed", type=int, default=41)
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args()
    rows = generate(args.n_due, args.n_dump, args.seed)
    with args.out.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    stats = {
        "n_examples": len(rows),
        "family_counts": dict(Counter(r["family"] for r in rows)),
        "effort_counts": dict(Counter(t["effort"] for r in rows for t in r["tasks"])),
        "urgency_counts": dict(Counter(t["urgency"] for r in rows for t in r["tasks"])),
    }
    print(json.dumps(stats, indent=2))
    print(f"Wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

