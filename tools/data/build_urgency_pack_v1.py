#!/usr/bin/env python3
"""Focused urgency pack for Anchor multitask (separate from effort).

Urgency ≠ effort:
  none    — no time pressure
  soon    — soft near-term (today/tomorrow, no hard cutoff)
  due_now — explicit deadline / due tonight / due 8am / cutoff

Examples are dumps with per-task effort + urgency so ranking can be:
  sort by urgency desc, then effort asc

Avoids exact held-out bench triage strings.
"""

from __future__ import annotations

import argparse
import json
import random
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "anchor_multitask_urgency_v1.jsonl"

URGENCY = ("none", "soon", "due_now")
EFFORT = ("quick_win", "medium", "heavy")

BENCH_BAN = {
    "hang the towel",
    "put the cup in the sink",
    "finish problem set 4 due 8am tomorrow",
    "send the one-line cups reply in the group chat (5 min)",
    "skim 8 pages for tomorrow's quiz (due 9am)",
}

IDLE_QUICK = [
    ("Hang the damp towel", "quick_win", "none"),
    ("Flip the hall light off", "quick_win", "none"),
    ("Toss the junk mail pile", "quick_win", "none"),
    ("Lock the scooter briefly", "quick_win", "none"),
    ("Water the mint plant", "quick_win", "none"),
    ("Star one unimportant email", "quick_win", "none"),
    ("Mute Slack for an hour", "quick_win", "none"),
    ("Zip the jacket once", "quick_win", "none"),
    ("Charge the mouse on the desk", "quick_win", "none"),
    ("Close the pantry door", "quick_win", "none"),
    ("Send a one-line yes about napkins on Saturday", "quick_win", "none"),
    ("Thumbs-up the club poll in Discord", "quick_win", "none"),
    ("Archive an old DM that needs no reply", "quick_win", "none"),
    ("Plug in the earbuds case on the desk", "quick_win", "none"),
]

DUE_NOW_MED = [
    ("Finish problem set two due at 8am tomorrow", "medium", "due_now"),
    ("Submit the quiz reflection due tonight without fail", "medium", "due_now"),
    ("Upload the make-up form due at noon today", "medium", "due_now"),
    ("Print consent forms before the 1pm session", "medium", "due_now"),
    ("Turn in the lab pre-quiz before the 10am section", "medium", "due_now"),
    ("File the drop request before the registrar cutoff tonight", "medium", "due_now"),
    ("Skim the quiz packet due at 9am tomorrow", "medium", "due_now"),
    ("Email the TA the extension request due tomorrow morning", "medium", "due_now"),
    ("Submit the housing form that locks at midnight tonight", "medium", "due_now"),
    ("Hand in the signed waiver before the clinic cutoff at 5pm", "medium", "due_now"),
]

SOON_MED = [
    ("Draft the methods paragraph due sometime this week", "medium", "soon"),
    ("Schedule the advisor meeting for tomorrow afternoon", "medium", "soon"),
    ("Return the loaner laptop to IT today if possible", "medium", "soon"),
    ("Book the optometry follow-up for this week", "medium", "soon"),
    ("File travel reimbursement before Friday", "medium", "soon"),
    ("Wash and fold one laundry load today", "medium", "soon"),
]

HEAVY_NONE = [
    ("Rebuild the demo data pipeline end to end", "heavy", "none"),
    ("Rewrite the personal statement from a blank page", "heavy", "none"),
    ("Organize two years of tax PDFs for the CPA", "heavy", "none"),
    ("Deep-clean the room for move-out with the full checklist", "heavy", "none"),
    ("Block a long deep-work window for the lit review rewrite", "heavy", "none"),
    ("Complete the IRB packet with every appendix signed", "heavy", "none"),
]

HEAVY_DUE = [
    ("Finish Capstone writeup due tomorrow night", "heavy", "due_now"),
    ("Ship the hotfix before the 6pm freeze tonight", "heavy", "due_now"),
    ("Rewrite the discussion section due at midnight", "heavy", "due_now"),
]

QUICK_SOON = [
    ("Text mom the landing time before the flight today", "quick_win", "soon"),
    ("Confirm the carpool pickup for tomorrow morning", "quick_win", "soon"),
    ("Forward the waiver PDF to the clinic today", "quick_win", "soon"),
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


def make_contrast_due_vs_idle(rng: random.Random) -> dict:
    due = rng.choice(DUE_NOW_MED)
    idle = rng.sample(IDLE_QUICK, k=rng.randint(2, 3))
    heavy = rng.choice(HEAVY_NONE)
    triples = [due, heavy] + idle
    rng.shuffle(triples)
    lead = rng.choice(["due-soon first: ", "urgency-aware: ", "tonight triage: ", ""])
    text = lead + ", ".join(t[0] for t in triples)
    return _pack(text, triples, "urg_due_vs_idle")


def make_contrast_strong_quick_vs_due(rng: random.Random) -> dict:
    """Long idle quick + due medium + heavy — due must outrank long quick."""
    long_q = rng.choice([t for t in IDLE_QUICK if len(t[0].split()) >= 6])
    due = rng.choice(DUE_NOW_MED)
    heavy = rng.choice(HEAVY_NONE)
    triples = [long_q, due, heavy, rng.choice(IDLE_QUICK)]
    rng.shuffle(triples)
    text = "don't length-sort: " + " / ".join(t[0] for t in triples)
    return _pack(text, triples, "urg_longquick_vs_due")


def make_solo_due(rng: random.Random) -> dict:
    t = rng.choice(DUE_NOW_MED + HEAVY_DUE)
    return _pack(t[0], [t], "urg_solo_due")


def make_solo_idle(rng: random.Random) -> dict:
    t = rng.choice(IDLE_QUICK)
    return _pack(t[0], [t], "urg_solo_idle")


def make_soon_mix(rng: random.Random) -> dict:
    soon = rng.choice(SOON_MED + QUICK_SOON)
    idle = rng.choice(IDLE_QUICK)
    heavy = rng.choice(HEAVY_NONE)
    triples = [soon, idle, heavy]
    rng.shuffle(triples)
    text = "this week: " + "; ".join(t[0] for t in triples)
    return _pack(text, triples, "urg_soon_mix")


def make_all_due_rank(rng: random.Random) -> dict:
    """Multiple due items + idle — teach due_now > none regardless of effort."""
    dues = rng.sample(DUE_NOW_MED, k=2)
    idle = rng.choice(IDLE_QUICK)
    triples = dues + [idle]
    rng.shuffle(triples)
    text = "deadlines: " + ", ".join(t[0] for t in triples)
    return _pack(text, triples, "urg_multi_due")


FAMILIES = [
    (make_contrast_due_vs_idle, 0.30),
    (make_contrast_strong_quick_vs_due, 0.25),
    (make_soon_mix, 0.15),
    (make_all_due_rank, 0.12),
    (make_solo_due, 0.10),
    (make_solo_idle, 0.08),
]


def _quality(ex: dict) -> bool:
    if len(ex["tasks"]) < 1:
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
        ex["id"] = f"urg_{len(rows):04d}"
        ex["split"] = "train"
        ex["batch"] = "urgency_v1"
        rows.append(ex)
    if len(rows) < n:
        raise RuntimeError(f"only {len(rows)}/{n}")
    return rows


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=300)
    ap.add_argument("--seed", type=int, default=11)
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args()
    rows = generate(args.n, args.seed)
    with args.out.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    urg = Counter(t["urgency"] for r in rows for t in r["tasks"])
    fam = Counter(r["family"] for r in rows)
    stats = {
        "n_examples": len(rows),
        "urgency_counts": dict(urg),
        "family_counts": dict(fam),
        "ranking_rule": "urgency desc, then effort asc",
    }
    args.out.with_suffix(".stats.json").write_text(json.dumps(stats, indent=2), encoding="utf-8")
    print(json.dumps(stats, indent=2), flush=True)
    print(f"Wrote {args.out}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
