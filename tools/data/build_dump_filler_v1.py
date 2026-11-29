#!/usr/bin/env python3
"""Dump filler pack: teach O on preamble/noise; keep times & compounds intact.

Addresses over-extraction (foggy, apartment, In, should, 40, die, min) and
time splits (5:40 → 5 / 40).
"""

from __future__ import annotations

import argparse
import json
import random
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "anchor_multitask_dump_filler_v1.jsonl"

EFFORT = ("quick_win", "medium", "heavy")

PREAMBLES = [
    "ok brain mush foggy but I still need to ",
    "apartment is a disastersss — ",
    "can't stop refreshing LinkedIn lol I should ",
    "creative brain mush: ",
    "aaaa keep thinking about how I should finally ",
    "post-shift spiral: ",
    "honestly idk maybe later but first ",
    "wait brain dump: ",
]

TASKS_QW = [
    ("Hang the damp towel", "quick_win"),
    ("Flip the hall light off", "quick_win"),
    ("Toss the junk mail pile", "quick_win"),
    ("Lock the scooter briefly", "quick_win"),
    ("Water the mint plant", "quick_win"),
    ("Star one unimportant email", "quick_win"),
    ("Zip the jacket once", "quick_win"),
    ("Charge the mouse on the desk", "quick_win"),
]

TASKS_MED = [
    ("renew the parking permit online", "medium"),
    ("message the group for presentation slides", "medium"),
    ("print the poster for the fair", "medium"),
    ("pay the water bill tonight", "medium"),
    ("message the landlord about the leak", "medium"),
    ("find the spare key for Sam", "medium"),
    ("freeze leftover soup", "medium"),
    ("return the steamer to Target", "medium"),
    ("tailor the cover letter for NovaLab", "medium"),
    ("schedule the phone screen with Priya", "medium"),
    ("upload the transcript PDF", "medium"),
    ("practice the SQL take-home", "medium"),
    ("cancel the unused Canva trial", "medium"),
    ("export the Ableton stems for verse 2", "medium"),
    ("email the mixer about loudness", "medium"),
    ("chart the last two vitals I forgot", "medium"),
    ("refill my badge battery", "medium"),
]

TASKS_TIME = [
    ("pick up Dexter from daycare by 5:40", "medium"),
    ("drop the lease renewal in the lobby mailbox", "medium"),
    ("swing by the pharmacy for the steroid cream", "medium"),
    ("open the FAFSA tab I've been avoiding", "medium"),
    ("water the basil so it doesn't die again", "quick_win"),
    ("stretch for PT (therapist said 10 min)", "medium"),
    ("move the interview from Zoom to Teams", "medium"),
    ("print the W-9 for the freelancing gig", "medium"),
    ("figure out why the dishwasher smells like wet dog", "medium"),
    ("apologize to Jordan about Thursday", "medium"),
]

TASKS_HEAVY = [
    ("rewrite the incident note before bed", "heavy"),
    ("start the lit review from scratch", "heavy"),
    ("finish the chorus lyrics completely", "heavy"),
    ("rebuild the demo data pipeline end to end", "heavy"),
]

NEG_FILLERS = [
    "don't buy another notebook",
    "skip doomscrolling for now",
    "idk maybe",
    "whatever",
]


def _norm(t: str) -> str:
    t = t.lower().strip()
    t = re.sub(r"[^\w\s:]", " ", t)
    return re.sub(r"\s+", " ", t)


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


def _pack(text: str, pairs: list[tuple[str, str]], family: str) -> dict:
    spans, out = [], []
    for task, effort in pairs:
        idx = text.find(task)
        if idx < 0:
            raise ValueError(f"missing {task!r} in {text!r}")
        s, e = idx, idx + len(task)
        spans.append((s, e))
        out.append(
            {
                "text": text[s:e],
                "start": s,
                "end": e,
                "effort": effort,
                "urgency": "none",
            }
        )
    ordered = sorted(spans)
    for i in range(len(ordered) - 1):
        if ordered[i][1] > ordered[i + 1][0]:
            raise ValueError("overlap")
    return {"family": family, "text": text, "tasks": out, "bio": _bio(text, spans)}


def make_preamble_list(rng: random.Random) -> dict:
    pre = rng.choice(PREAMBLES)
    n = rng.randint(3, 5)
    pool = TASKS_QW + TASKS_MED + TASKS_HEAVY
    chosen = rng.sample(pool, k=min(n, len(pool)))
    # ensure unique surface strings
    seen = set()
    pairs = []
    for t, e in chosen:
        if t in seen:
            continue
        seen.add(t)
        pairs.append((t, e))
    body = ", ".join(t for t, _ in pairs)
    # optional trailing filler that must stay O
    tail = rng.choice(["", " later maybe", " idk", " or whatever"])
    text = pre + body + tail
    return _pack(text, pairs, "dump_preamble_list")


def make_time_runon(rng: random.Random) -> dict:
    """Keep 5:40 and '10 min' inside task spans — no split on colon/min."""
    pre = rng.choice(
        [
            "no commas today: ",
            "run-on: ",
            "gotta ",
            "",
        ]
    )
    chosen = rng.sample(TASKS_TIME, k=rng.randint(4, 5))
    # join without commas to mimic hard_no_commas
    glue = rng.choice([" and ", " then ", " also "])
    text = pre + glue.join(t for t, _ in chosen)
    return _pack(text, chosen, "dump_time_runon")


def make_question_aside(rng: random.Random) -> dict:
    """Questions/asides stay O; atomic tasks labeled."""
    t1 = rng.choice(TASKS_MED)
    t2 = ("send Grandma the birthday photo", "medium")
    t3 = ("put gas in the car first", "quick_win")
    t4 = rng.choice(TASKS_HEAVY)
    aside = rng.choice(
        [
            " and is the cat's flea med monthly or did I already",
            " wait did I already",
            " or did I forget",
        ]
    )
    # Structure: task1, book/send, aside (O), task3, task4
    parts = [
        t1[0],
        "finally book the DMV road test",
        t2[0] + aside,  # careful - we only label t2 without aside
    ]
    # Better: explicit construction
    a = t1[0]
    b = "finally book the DMV road test"
    c = t2[0]
    d = t3[0]
    e = t4[0]
    text = (
        f"need to {a} then {b} then {c}{aside} then {d} plus {e}"
    )
    pairs = [
        (a, t1[1]),
        (b, "medium"),
        (c, t2[1]),
        (d, t3[1]),
        (e, t4[1]),
    ]
    return _pack(text, pairs, "dump_question_aside")


def make_slash_parenthetical(rng: random.Random) -> dict:
    tasks = [
        ("move the interview from Zoom→Teams", "medium"),
        ("print the W-9 for the freelancing gig", "medium"),
        ("stop doomscrolling", "quick_win"),
        ("stretch for PT (therapist said 10 min)", "medium"),
        ("figure out why the dishwasher smells like wet dog", "medium"),
        ("apologize to Jordan about Thursday", "medium"),
    ]
    chosen = rng.sample(tasks, k=5)
    # unique by text
    seen, pairs = set(), []
    for t, e in chosen:
        if t in seen:
            continue
        seen.add(t)
        pairs.append((t, e))
    pre = rng.choice(["soup for brain — ", "spiral: ", ""])
    text = pre + " / ".join(t for t, _ in pairs)
    return _pack(text, pairs, "dump_slash_paren")


def make_negation_filler(rng: random.Random) -> dict:
    neg = rng.choice(NEG_FILLERS)
    real = rng.sample(TASKS_MED + TASKS_QW, k=3)
    # "don't X, but do Y, Z, W"
    text = f"{neg}, but do {real[0][0]}, {real[1][0]}, and {real[2][0]}"
    return _pack(text, real, "dump_negation_filler")


FAMILIES = [
    (make_preamble_list, 0.35),
    (make_time_runon, 0.25),
    (make_question_aside, 0.15),
    (make_slash_parenthetical, 0.15),
    (make_negation_filler, 0.10),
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
        if t["effort"] not in EFFORT:
            return False
    # ensure some O tokens exist (preamble/filler)
    o_count = sum(1 for b in ex["bio"] if b["bio"] == "O")
    if o_count < 2:
        return False
    return True


def generate(n: int, seed: int) -> list[dict]:
    rng = random.Random(seed)
    rows, seen = [], set()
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
        ex["id"] = f"fill_{len(rows):04d}"
        ex["split"] = "train"
        ex["batch"] = "dump_filler_v1"
        rows.append(ex)
    if len(rows) < n:
        raise RuntimeError(f"only {len(rows)}/{n}")
    return rows


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=400)
    ap.add_argument("--seed", type=int, default=29)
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
        "o_token_mean": round(
            sum(sum(1 for b in r["bio"] if b["bio"] == "O") for r in rows) / len(rows), 2
        ),
    }
    args.out.with_suffix(".stats.json").write_text(json.dumps(stats, indent=2), encoding="utf-8")
    print(json.dumps(stats, indent=2), flush=True)
    print(f"Wrote {args.out}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
