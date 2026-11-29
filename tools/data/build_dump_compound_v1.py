#!/usr/bin/env python3
"""Dump compound + discourse pack: keep compounds atomic; split on discourse.

Targets harder/hard dump fails:
  - trial and error / terms and conditions / pros and cons / also known as
  - as well as / not to mention / on top of that / meanwhile / btw / afterwards
  - research and development as one span
"""

from __future__ import annotations

import argparse
import json
import random
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "anchor_multitask_dump_compound_v1.jsonl"

COMPOUND_TASKS = [
    ("document the trial and error notes from lab", "medium"),
    ("sign the terms and conditions for the coworking desk", "medium"),
    ("jot pros and cons of switching ISPs", "medium"),
    ("finish the research and development writeup for Capstone", "heavy"),
    ("rename the repo also known as legacy-monolith before the audit", "medium"),
    ("mail Nana her care package", "medium"),
    ("file the 1099 for the freelance gig", "medium"),
    ("fold the towels", "quick_win"),
]

SIMPLE_TASKS = [
    ("renew the library card", "medium"),
    ("drop off the dry cleaning", "medium"),
    ("schedule the furnace tune-up", "medium"),
    ("refill the metro card", "quick_win"),
    ("text Pat the gate code", "quick_win"),
    ("cancel the unused Adobe seat", "medium"),
    ("water the succulents", "quick_win"),
    ("buy cat litter", "quick_win"),
    ("return the HDMI cable to Best Buy", "medium"),
    ("charge the camera battery", "quick_win"),
    ("export weekend photos", "medium"),
    ("upload to Drive", "quick_win"),
    ("send Grandma the birthday photo", "medium"),
    ("put gas in the car first", "quick_win"),
    ("book the DMV road test", "medium"),
]

CONNECTORS = [
    " as well as ",
    " not to mention ",
    " on top of that ",
    " meanwhile ",
    " btw ",
    " afterwards ",
    " and then ",
    " plus ",
]


def _norm(t: str) -> str:
    t = t.lower().strip()
    t = re.sub(r"[^\w\s]", " ", t)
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
            raise ValueError(f"missing {task}")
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


def make_compound_list(rng: random.Random) -> dict:
    compounds = rng.sample(COMPOUND_TASKS, k=rng.randint(3, 4))
    extra = rng.choice(SIMPLE_TASKS)
    pairs = compounds + [extra]
    rng.shuffle(pairs)
    # dedupe
    seen, uniq = set(), []
    for t, e in pairs:
        if t in seen:
            continue
        seen.add(t)
        uniq.append((t, e))
    text = "need to " + ", ".join(t for t, _ in uniq)
    return _pack(text, uniq, "dump_compound_list")


def make_discourse_chain(rng: random.Random) -> dict:
    n = rng.randint(4, 6)
    pairs = rng.sample(SIMPLE_TASKS, k=n)
    text = pairs[0][0]
    for t, _ in pairs[1:]:
        text += rng.choice(CONNECTORS) + t
    return _pack(text, pairs, "dump_discourse_chain")


def make_aka_conditional(rng: random.Random) -> dict:
    aka_opts = [
        "rename the repo also known as legacy-monolith before the audit",
        "rename the service also known as billing-api before the freeze",
        "tag the branch also known as hotfix-queue before merge",
    ]
    aka = (rng.choice(aka_opts), "medium")
    fold = rng.choice(
        [
            ("fold the towels", "quick_win"),
            ("fold the laundry", "quick_win"),
            ("hang the damp towels", "quick_win"),
        ]
    )
    other = rng.choice(
        [
            ("file the 1099 for the freelance gig", "medium"),
            ("mail Nana her care package", "medium"),
            ("print the W-9 for the side gig", "medium"),
        ]
    )
    cond = rng.choice(
        [
            " if the dryer beeps",
            " if the washer chirps",
            " when the timer rings",
        ]
    )
    text = f"{aka[0]}{cond} then {fold[0]} and {other[0]}"
    return _pack(text, [aka, fold, other], "dump_aka_conditional")


def make_amp_numbered(rng: random.Random) -> dict:
    pool = list(SIMPLE_TASKS)
    rng.shuffle(pool)
    a, b, c, d, e = pool[:5]
    lead = rng.choice(["tonight: ", "errands: ", "quick list: ", ""])
    text = f"{lead}{a[0]} & {b[0]} & 1) {c[0]} 2) {d[0]} 3) {e[0]}"
    return _pack(text, [a, b, c, d, e], "dump_amp_numbered")


def make_rd_compound(rng: random.Random) -> dict:
    rd = ("finish the research and development writeup for Capstone", "heavy")
    extras = rng.sample(
        [
            ("book the DMV road test", "medium"),
            ("send Grandma the birthday photo", "medium"),
            ("put gas in the car first", "quick_win"),
        ],
        k=2,
    )
    pairs = [rd] + extras
    rng.shuffle(pairs)
    text = "todo: " + " then ".join(t for t, _ in pairs)
    return _pack(text, pairs, "dump_rd_compound")


FAMILIES = [
    (make_compound_list, 0.30),
    (make_discourse_chain, 0.30),
    (make_aka_conditional, 0.15),
    (make_amp_numbered, 0.10),
    (make_rd_compound, 0.15),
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
        ex["id"] = f"cmp_{len(rows):04d}"
        ex["split"] = "train"
        ex["batch"] = "dump_compound_v1"
        rows.append(ex)
    if len(rows) < n:
        raise RuntimeError(f"only {len(rows)}/{n}")
    return rows


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=350)
    ap.add_argument("--seed", type=int, default=31)
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args()
    rows = generate(args.n, args.seed)
    with args.out.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    stats = {
        "n_examples": len(rows),
        "family_counts": dict(Counter(r["family"] for r in rows)),
    }
    args.out.with_suffix(".stats.json").write_text(json.dumps(stats, indent=2), encoding="utf-8")
    print(json.dumps(stats, indent=2), flush=True)
    print(f"Wrote {args.out}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
