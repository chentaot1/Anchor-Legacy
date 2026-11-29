#!/usr/bin/env python3
"""Triage pack: medium review/skim before heavy draft/10-page (heavy last)."""

from __future__ import annotations

import argparse
import json
import random
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "anchor_multitask_triage_heavy_last_v1.jsonl"

BENCH_BAN = {
    "draft 10-page research paper",
    "reply to ta email (5 min)",
    "review 2 lecture slides",
    "start group project outline",
}

QUICK = [
    ("Reply to the TA with a 5 min email", "quick_win", "none"),
    ("Send a short yes to the RA about keys", "quick_win", "none"),
    ("Star the short clarification email", "quick_win", "none"),
    ("Text a one-line update to the lab group", "quick_win", "none"),
]

MEDIUM = [
    ("Review two lecture slides before section", "medium", "none"),
    ("Skim three short training clips after lunch", "medium", "none"),
    ("Start the group project outline tonight", "medium", "none"),
    ("Annotate one paper for journal club", "medium", "none"),
    ("Build three slides for Thursday's lab talk", "medium", "none"),
    ("Fold laundry from the dryer basket", "medium", "none"),
]

HEAVY = [
    ("Draft a ten-page research paper from scratch", "heavy", "none"),
    ("Write the full thesis methods chapter draft", "heavy", "none"),
    ("Rewrite the personal statement for grad apps", "heavy", "none"),
    ("Prep the forty-page chart audit spreadsheet", "heavy", "none"),
    ("Draft the NSF-style grant outline completely", "heavy", "none"),
]


def _norm(t: str) -> str:
    t = t.lower().strip()
    t = re.sub(r"[^\w\s]", " ", t)
    return re.sub(r"\s+", " ", t)


def _banned(t: str) -> bool:
    return _norm(t) in BENCH_BAN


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


def _pack(text: str, triples: list[tuple[str, str, str]], family: str) -> dict:
    spans, out = [], []
    for task, effort, urg in triples:
        if _banned(task):
            raise ValueError("banned")
        idx = text.find(task)
        if idx < 0:
            raise ValueError(f"missing {task}")
        s, e = idx, idx + len(task)
        spans.append((s, e))
        out.append(
            {"text": text[s:e], "start": s, "end": e, "effort": effort, "urgency": urg}
        )
    ordered = sorted(spans)
    for i in range(len(ordered) - 1):
        if ordered[i][1] > ordered[i + 1][0]:
            raise ValueError("overlap")
    return {"family": family, "text": text, "tasks": out, "bio": _bio(text, spans)}


def make_review_before_draft(rng: random.Random) -> dict:
    q = rng.choice(QUICK)
    m = rng.sample(MEDIUM, k=2)
    h = rng.choice(HEAVY)
    triples = [q, h] + m
    rng.shuffle(triples)
    text = "heavy last: " + ", ".join(t[0] for t in triples)
    return _pack(text, triples, "triage_heavy_last")


def make_two_medium_one_heavy(rng: random.Random) -> dict:
    m = rng.sample(MEDIUM, k=2)
    h = rng.choice(HEAVY)
    triples = m + [h]
    rng.shuffle(triples)
    text = "medium then heavy: " + " / ".join(t[0] for t in triples)
    return _pack(text, triples, "triage_med_before_heavy")


FAMILIES = [
    (make_review_before_draft, 0.65),
    (make_two_medium_one_heavy, 0.35),
]


def _quality(ex: dict) -> bool:
    keys = [_norm(t["text"]) for t in ex["tasks"]]
    if len(keys) != len(set(keys)):
        return False
    for t in ex["tasks"]:
        if ex["text"][t["start"] : t["end"]] != t["text"]:
            return False
        if _banned(t["text"]):
            return False
    return True


def generate(n: int, seed: int) -> list[dict]:
    rng = random.Random(seed)
    rows, seen = [], set()
    fns, w = zip(*FAMILIES)
    attempts = 0
    while len(rows) < n and attempts < n * 80:
        attempts += 1
        try:
            ex = rng.choices(fns, weights=w, k=1)[0](rng)
        except Exception:
            continue
        if not _quality(ex):
            continue
        nt = _norm(ex["text"])
        if nt in seen:
            continue
        seen.add(nt)
        ex["id"] = f"hlast_{len(rows):04d}"
        ex["split"] = "train"
        ex["batch"] = "triage_heavy_last_v1"
        rows.append(ex)
    if len(rows) < n:
        raise RuntimeError(f"only {len(rows)}/{n}")
    return rows


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=200)
    ap.add_argument("--seed", type=int, default=37)
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args()
    rows = generate(args.n, args.seed)
    with args.out.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    stats = {
        "n_examples": len(rows),
        "family_counts": dict(Counter(r["family"] for r in rows)),
        "effort_counts": dict(Counter(t["effort"] for r in rows for t in r["tasks"])),
    }
    args.out.with_suffix(".stats.json").write_text(json.dumps(stats, indent=2), encoding="utf-8")
    print(json.dumps(stats, indent=2), flush=True)
    print(f"Wrote {args.out}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
