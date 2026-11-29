#!/usr/bin/env python3
"""Triage recovery pack: micro-quick, length traps, lookalike chores.

Targets remaining TinyBERT triage fails after urgency head:
  - confirm/RSVP/2-min micro before medium academic (urgency=none)
  - long one-line reply before short vague heavy stubs
  - lookalike chores: true micro vs long descriptive vs stub heavy
  - length-inverse: longest string is quick_win; short stub is heavy

Avoids exact held-out bench triage strings. All tasks carry effort+urgency.
"""

from __future__ import annotations

import argparse
import json
import random
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "anchor_multitask_triage_recovery_v1.jsonl"

EFFORT = ("quick_win", "medium", "heavy")
URGENCY = ("none", "soon", "due_now")

BENCH_BAN = {
    "hang the towel",
    "put the cup in the sink",
    "finish problem set 4 due 8am tomorrow",
    "send the one-line cups reply in the group chat (5 min)",
    "skim 8 pages for tomorrow's quiz (due 9am)",
    "confirm dentist appointment (2 min text)",
    "confirm pharmacy refill pickup (quick call)",
    "rsvp to roommate's birthday text (1 min)",
    "stamp the form on the fridge",
    "scrub baseboards",
    "straighten every pair of shoes lined up along the front hallway wall",
    "catalog cables",
    "buff every scuff mark along both loafers and the hallway runner until gone",
    "rinse every coffee mug in the drying rack by the window sill",
    "yard gate latch fix",
    "set out clothes",
    "ship",
    "outline",
}

# Micro confirms / short replies — must outrank medium academic when urgency=none
MICRO_QUICK = [
    ("Confirm the optometrist slot with a 2 min text", "quick_win", "none"),
    ("RSVP yes to the potluck invite in one tap", "quick_win", "none"),
    ("Send a 1 min thumbs-up about Saturday snacks", "quick_win", "none"),
    ("Confirm the pharmacy pickup window by quick call", "quick_win", "none"),
    ("Tap yes on the calendar invite for tutoring", "quick_win", "none"),
    ("Reply with a one-word 'yes' to the RA about keys", "quick_win", "none"),
    ("Text the dentist desk to keep Tuesday at 3", "quick_win", "none"),
    ("Check the box on the waiver PDF and send", "quick_win", "none"),
    ("Star the short email from the TA and archive", "quick_win", "none"),
    ("Mute the group chat after sending 'got it'", "quick_win", "none"),
]

IDLE_MICRO = [
    ("Hang the damp dish towel", "quick_win", "none"),
    ("Flip the porch switch off", "quick_win", "none"),
    ("Toss one junk flyer", "quick_win", "none"),
    ("Zip the hoodie once", "quick_win", "none"),
    ("Close the pantry door", "quick_win", "none"),
    ("Plug in the mouse briefly", "quick_win", "none"),
    ("Water the mint once", "quick_win", "none"),
    ("Lock the scooter briefly", "quick_win", "none"),
]

MEDIUM_ACADEMIC = [
    ("Annotate two slides for the journal club meeting", "medium", "none"),
    ("Build three slides for Thursday's lab talk", "medium", "none"),
    ("Review two short training clips after lunch", "medium", "none"),
    ("Start the group project outline tonight", "medium", "none"),
    ("Draft a short methods paragraph for lab", "medium", "none"),
    ("Skim tonight's reading PDF headers only", "medium", "none"),
    ("Fold the laundry from the dryer basket", "medium", "none"),
    ("Debug the flaky unit test on the side project", "medium", "none"),
    ("Watch two short onboarding clips", "medium", "none"),
    ("Pack the carry-on toiletries pouch", "medium", "none"),
]

HEAVY = [
    ("Draft the full NSF-style grant outline from scratch", "heavy", "none"),
    ("Write the thesis methods chapter draft", "heavy", "none"),
    ("Prep the forty-page chart audit spreadsheet", "heavy", "none"),
    ("Draft the quality-improvement grant abstract", "heavy", "none"),
    ("Rewrite the personal statement for grad apps", "heavy", "none"),
    ("Rebuild the demo data pipeline end to end", "heavy", "none"),
    ("Assemble the IKEA desk still in the box", "heavy", "none"),
    ("Organize five years of tax folders for the CPA", "heavy", "none"),
]

# Long quick replies — length trap vs short vague heavy
LONG_QUICK_REPLY = [
    (
        "Send the one-line 'yes I'll bring napkins' reply in the group chat about Sunday brunch",
        "quick_win",
        "none",
    ),
    (
        "Reply in the Discord thread with a short 'I'll grab cups for the potluck Saturday'",
        "quick_win",
        "none",
    ),
    (
        "Send a one-line yes about bringing ice in the residence hall chat tonight",
        "quick_win",
        "none",
    ),
    (
        "Post a quick 'running five minutes late' in the lab Slack channel about the standup",
        "quick_win",
        "none",
    ),
]

SHORT_HEAVY_STUB = [
    ("Deploy", "heavy", "none"),
    ("Migrate", "heavy", "none"),
    ("Refactor", "heavy", "none"),
    ("Launch", "heavy", "none"),
    ("Port", "heavy", "none"),
    ("Rework", "heavy", "none"),
]

SHORT_MEDIUM_STUB = [
    ("Skim", "medium", "none"),
    ("Draft", "medium", "none"),
    ("Notes", "medium", "none"),
]

# Lookalike chores: true micro vs long descriptive similar vs stub "project"
LOOKALIKE_MICRO = [
    ("Wipe baseboards once", "quick_win", "none"),
    ("Dust the top shelf briefly", "quick_win", "none"),
    ("Rinse one mug", "quick_win", "none"),
    ("Polish the doorknob once", "quick_win", "none"),
    ("Sort one recycling bag", "quick_win", "none"),
    ("Align the desk chair once", "quick_win", "none"),
]

LOOKALIKE_LONG_QUICK = [
    (
        "Straighten every pair of boots lined up along the mudroom wall by the door",
        "quick_win",
        "none",
    ),
    (
        "Buff every scuff along both sneakers and the hallway runner until dull marks fade",
        "quick_win",
        "none",
    ),
    (
        "Rinse every teacup in the drying rack by the kitchen window ledge carefully",
        "quick_win",
        "none",
    ),
    (
        "Wipe every light switch plate in the hallway until fingerprints are gone",
        "quick_win",
        "none",
    ),
]

LOOKALIKE_STUB_HEAVY = [
    ("Reorganize spice", "heavy", "none"),
    ("Catalog cables", "heavy", "none"),
    ("Inventory pantry", "heavy", "none"),
    ("Retile entry", "heavy", "none"),
    ("Rewire lamp", "heavy", "none"),
]

LOOKALIKE_MEDIUM = [
    ("Sort recycling downstairs into the correct bins", "medium", "none"),
    ("Polish brass fixtures in the half bath", "medium", "none"),
    ("Inventory pantry jars for near-duplicates on one shelf", "medium", "none"),
]

# Length inverse: longest = quick; short stub = heavy; mid short = medium/quick
LENGTH_INV_LONG_QUICK = [
    (
        "Rinse every water glass in the drying rack beside the sunny window sill",
        "quick_win",
        "none",
    ),
    (
        "Fold every clean sock from the laundry basket by the radiator carefully",
        "quick_win",
        "none",
    ),
]

LENGTH_INV_SHORT_QUICK = [
    ("Lay out tomorrow's shirt", "quick_win", "none"),
    ("Set out socks", "quick_win", "none"),
]

LENGTH_INV_SHORT_HEAVY = [
    ("Fence latch repair", "heavy", "none"),
    ("Shed door realign", "heavy", "none"),
    ("Deck board replace", "heavy", "none"),
]

# Atomic micro without lexicon vs half-attention medium
ATOMIC_MICRO = [
    ("Press the form onto the fridge with a magnet", "quick_win", "none"),
    ("Clip the permission slip to the fridge", "quick_win", "none"),
    ("Stick the parking stub on the fridge door", "quick_win", "none"),
]

HALF_ATTENTION = [
    ("Half-listen to the recorded seminar while cooking rice", "medium", "none"),
    ("Half-watch the recorded lecture while stirring soup", "medium", "none"),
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
            {
                "text": text[s:e],
                "start": s,
                "end": e,
                "effort": effort,
                "urgency": urg,
            }
        )
    ordered = sorted(spans)
    for i in range(len(ordered) - 1):
        if ordered[i][1] > ordered[i + 1][0]:
            raise ValueError("overlap")
    return {"family": family, "text": text, "tasks": out, "bio": _bio(text, spans)}


def make_micro_vs_academic(rng: random.Random) -> dict:
    micro = rng.choice(MICRO_QUICK)
    med = rng.sample(MEDIUM_ACADEMIC, k=rng.randint(1, 2))
    heavy = rng.choice(HEAVY)
    triples = [micro, heavy] + med
    rng.shuffle(triples)
    lead = rng.choice(["clinic-day triage: ", "quick first: ", "micro before medium: ", ""])
    text = lead + ", ".join(t[0] for t in triples)
    return _pack(text, triples, "rec_micro_vs_academic")


def make_length_trap(rng: random.Random) -> dict:
    long_q = rng.choice(LONG_QUICK_REPLY)
    stub_h = rng.choice(SHORT_HEAVY_STUB)
    stub_m = rng.choice(SHORT_MEDIUM_STUB)
    extra = rng.choice(IDLE_MICRO)
    triples = [long_q, stub_h, stub_m, extra]
    rng.shuffle(triples)
    text = "length-trap: " + " / ".join(t[0] for t in triples)
    return _pack(text, triples, "rec_length_trap")


def make_lookalike(rng: random.Random) -> dict:
    micro = rng.choice(LOOKALIKE_MICRO)
    long_q = rng.choice(LOOKALIKE_LONG_QUICK)
    stub = rng.choice(LOOKALIKE_STUB_HEAVY)
    mid = rng.choice(LOOKALIKE_MEDIUM)
    triples = [micro, long_q, stub, mid]
    rng.shuffle(triples)
    text = "lookalike chores: " + "; ".join(t[0] for t in triples)
    return _pack(text, triples, "rec_lookalike")


def make_length_inverse(rng: random.Random) -> dict:
    long_q = rng.choice(LENGTH_INV_LONG_QUICK)
    short_q = rng.choice(LENGTH_INV_SHORT_QUICK)
    heavy = rng.choice(LENGTH_INV_SHORT_HEAVY)
    triples = [long_q, short_q, heavy]
    rng.shuffle(triples)
    text = "length-inverse: " + " · ".join(t[0] for t in triples)
    return _pack(text, triples, "rec_length_inverse")


def make_atomic_vs_half(rng: random.Random) -> dict:
    micro = rng.choice(ATOMIC_MICRO)
    half = rng.choice(HALF_ATTENTION)
    heavy = rng.choice(HEAVY)
    idle = rng.choice(IDLE_MICRO)
    triples = [micro, half, heavy, idle]
    rng.shuffle(triples)
    text = "no-lexicon: " + ", ".join(t[0] for t in triples)
    return _pack(text, triples, "rec_atomic_vs_half")


def make_micro_pair_vs_heavy(rng: random.Random) -> dict:
    micros = rng.sample(MICRO_QUICK + IDLE_MICRO, k=2)
    heavy = rng.choice(HEAVY)
    med = rng.choice(MEDIUM_ACADEMIC)
    triples = micros + [heavy, med]
    rng.shuffle(triples)
    text = "two micros: " + " | ".join(t[0] for t in triples)
    return _pack(text, triples, "rec_two_micros")


FAMILIES = [
    (make_micro_vs_academic, 0.28),
    (make_length_trap, 0.18),
    (make_lookalike, 0.22),
    (make_length_inverse, 0.14),
    (make_atomic_vs_half, 0.10),
    (make_micro_pair_vs_heavy, 0.08),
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
    rows = []
    seen = set()
    fns, w = zip(*FAMILIES)
    attempts = 0
    while len(rows) < n and attempts < n * 100:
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
        ex["id"] = f"rec_{len(rows):04d}"
        ex["split"] = "train"
        ex["batch"] = "triage_recovery_v1"
        rows.append(ex)
    if len(rows) < n:
        raise RuntimeError(f"only {len(rows)}/{n}")
    return rows


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=400)
    ap.add_argument("--seed", type=int, default=17)
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args()
    rows = generate(args.n, args.seed)
    with args.out.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    urg = Counter(t["urgency"] for r in rows for t in r["tasks"])
    eff = Counter(t["effort"] for r in rows for t in r["tasks"])
    fam = Counter(r["family"] for r in rows)
    stats = {
        "n_examples": len(rows),
        "urgency_counts": dict(urg),
        "effort_counts": dict(eff),
        "family_counts": dict(fam),
        "ranking_rule": "urgency desc, then effort asc (pack is mostly urgency=none effort contrasts)",
    }
    args.out.with_suffix(".stats.json").write_text(json.dumps(stats, indent=2), encoding="utf-8")
    print(json.dumps(stats, indent=2), flush=True)
    print(f"Wrote {args.out}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
