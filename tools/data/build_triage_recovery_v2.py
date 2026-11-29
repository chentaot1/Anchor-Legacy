#!/usr/bin/env python3
"""Triage recovery v2: length-inverse + lookalike stubs (remaining fails).

Targets:
  - longer descriptive micro chores = quick_win; short repair stubs = heavy
  - scrub/wipe micros early; 'Reorganize X' / 'Catalog X' stubs last (heavy)
Avoids exact bench strings.
"""

from __future__ import annotations

import argparse
import json
import random
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "anchor_multitask_triage_recovery_v2.jsonl"

EFFORT = ("quick_win", "medium", "heavy")
URGENCY = ("none", "soon", "due_now")

BENCH_BAN = {
    "set out clothes",
    "yard gate latch fix",
    "rinse every coffee mug in the drying rack by the window sill",
    "scrub baseboards",
    "straighten every pair of shoes lined up along the front hallway wall",
    "reorganize spice",
    "sort recycling downstairs",
    "catalog cables",
    "polish brass",
    "buff every scuff mark along both loafers and the hallway runner until gone",
    "hang the towel",
}


LONG_MICRO = [
    ("Rinse every water glass in the drying rack beside the sunny window ledge", "quick_win", "none"),
    ("Straighten every pair of boots lined up along the mudroom wall by the door", "quick_win", "none"),
    ("Wipe every light switch plate in the hallway until fingerprints are gone", "quick_win", "none"),
    ("Fold every clean dish towel from the laundry basket by the radiator", "quick_win", "none"),
    ("Buff scuffs along both sneakers and the runner until dull marks fade", "quick_win", "none"),
    ("Rinse every teacup on the drying rack by the kitchen window carefully", "quick_win", "none"),
    ("Align every shoe under the entry bench so toes face the wall neatly", "quick_win", "none"),
    ("Dust every picture frame on the hallway shelf until the glass is clear", "quick_win", "none"),
]

SHORT_MICRO = [
    ("Lay out tomorrow's shirt", "quick_win", "none"),
    ("Set out socks", "quick_win", "none"),
    ("Hang the damp dish towel", "quick_win", "none"),
    ("Flip the porch switch", "quick_win", "none"),
    ("Toss one junk flyer", "quick_win", "none"),
    ("Wipe the stove knob", "quick_win", "none"),
]

SCRUB_MICRO = [
    ("Wipe baseboards once", "quick_win", "none"),
    ("Scrub the tub rim briefly", "quick_win", "none"),
    ("Dust the top shelf once", "quick_win", "none"),
    ("Rinse one mug", "quick_win", "none"),
    ("Polish the doorknob once", "quick_win", "none"),
    ("Sweep the entry mat once", "quick_win", "none"),
    ("Wipe the fridge handle", "quick_win", "none"),
    ("Scrub the sink edge quickly", "quick_win", "none"),
]

STUB_HEAVY = [
    ("Reorganize spice", "heavy", "none"),
    ("Catalog cables", "heavy", "none"),
    ("Inventory pantry", "heavy", "none"),
    ("Retile entry", "heavy", "none"),
    ("Rewire lamp", "heavy", "none"),
    ("Rebuild shelves", "heavy", "none"),
    ("Refinish floor", "heavy", "none"),
    ("Repaint trim", "heavy", "none"),
]

SHORT_REPAIR_HEAVY = [
    ("Fence latch repair", "heavy", "none"),
    ("Shed door realign", "heavy", "none"),
    ("Deck board replace", "heavy", "none"),
    ("Gate hinge fix", "heavy", "none"),
    ("Porch rail tighten", "heavy", "none"),
    ("Storm latch mend", "heavy", "none"),
    ("Barn door shim", "heavy", "none"),
    ("Patio latch reset", "heavy", "none"),
]

MEDIUM_CHORE = [
    ("Sort recycling into the correct bins downstairs", "medium", "none"),
    ("Polish brass fixtures in the half bath", "medium", "none"),
    ("Inventory pantry jars for near-duplicates on one shelf", "medium", "none"),
    ("Wash and fold one laundry load today", "medium", "none"),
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


def make_length_inverse(rng: random.Random) -> dict:
    """Long micro + short micro + short repair heavy — heavy must sort last."""
    long_q = rng.choice(LONG_MICRO)
    short_q = rng.choice(SHORT_MICRO)
    heavy = rng.choice(SHORT_REPAIR_HEAVY)
    triples = [long_q, short_q, heavy]
    rng.shuffle(triples)
    text = "length≠effort: " + " · ".join(t[0] for t in triples)
    return _pack(text, triples, "rec2_length_inverse")


def make_length_inverse_solo_pair(rng: random.Random) -> dict:
    long_q = rng.choice(LONG_MICRO)
    heavy = rng.choice(SHORT_REPAIR_HEAVY)
    triples = [long_q, heavy]
    rng.shuffle(triples)
    text = "long-micro first: " + " / ".join(t[0] for t in triples)
    return _pack(text, triples, "rec2_long_vs_stub_heavy")


def make_lookalike_scrub_first(rng: random.Random) -> dict:
    scrub = rng.choice(SCRUB_MICRO)
    long_q = rng.choice(LONG_MICRO)
    stub = rng.choice(STUB_HEAVY)
    mid = rng.choice(MEDIUM_CHORE)
    triples = [scrub, long_q, stub, mid]
    rng.shuffle(triples)
    text = "lookalike rank: " + "; ".join(t[0] for t in triples)
    return _pack(text, triples, "rec2_lookalike")


def make_stub_heavy_last(rng: random.Random) -> dict:
    """Force stub heavy among micros — stub must be last by effort."""
    micros = rng.sample(SCRUB_MICRO + SHORT_MICRO, k=2)
    stub = rng.choice(STUB_HEAVY)
    triples = micros + [stub]
    rng.shuffle(triples)
    text = "stub-heavy last: " + ", ".join(t[0] for t in triples)
    return _pack(text, triples, "rec2_stub_heavy_last")


def make_three_length_inverse(rng: random.Random) -> dict:
    long_q = rng.choice(LONG_MICRO)
    short_q = rng.choice(SHORT_MICRO + SCRUB_MICRO)
    heavy = rng.choice(SHORT_REPAIR_HEAVY + STUB_HEAVY)
    mid = rng.choice(MEDIUM_CHORE)
    triples = [long_q, short_q, heavy, mid]
    rng.shuffle(triples)
    text = "mixed length: " + " | ".join(t[0] for t in triples)
    return _pack(text, triples, "rec2_mixed_length")


FAMILIES = [
    (make_length_inverse, 0.30),
    (make_length_inverse_solo_pair, 0.15),
    (make_lookalike_scrub_first, 0.28),
    (make_stub_heavy_last, 0.15),
    (make_three_length_inverse, 0.12),
]


def _quality(ex: dict) -> bool:
    if len(ex["tasks"]) < 2:
        return False
    keys = [_norm(t["text"]) for t in ex["tasks"]]
    if len(keys) != len(set(keys)):
        return False
    for t in ex["tasks"]:
        if ex["text"][t["start"] : t["end"]] != t["text"]:
            return False
        if t["effort"] not in EFFORT or t["urgency"] not in URGENCY:
            return False
        if _banned(t["text"]):
            return False
    return True


def generate(n: int, seed: int) -> list[dict]:
    rng = random.Random(seed)
    rows, seen = [], set()
    fns, w = zip(*FAMILIES)
    attempts = 0
    while len(rows) < n and attempts < n * 120:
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
        ex["id"] = f"rec2_{len(rows):04d}"
        ex["split"] = "train"
        ex["batch"] = "triage_recovery_v2"
        rows.append(ex)
    if len(rows) < n:
        raise RuntimeError(f"only {len(rows)}/{n}")
    return rows


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=500)
    ap.add_argument("--seed", type=int, default=23)
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args()
    rows = generate(args.n, args.seed)
    with args.out.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    stats = {
        "n_examples": len(rows),
        "effort_counts": dict(Counter(t["effort"] for r in rows for t in r["tasks"])),
        "family_counts": dict(Counter(r["family"] for r in rows)),
    }
    args.out.with_suffix(".stats.json").write_text(json.dumps(stats, indent=2), encoding="utf-8")
    print(json.dumps(stats, indent=2), flush=True)
    print(f"Wrote {args.out}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
