#!/usr/bin/env python3
"""Backfill urgency labels onto multitask JSONL that only has effort.

Rules (conservative; prefer none over false due_now):
  due_now — explicit deadline / due / cutoff / before N am|pm session
  soon    — soft near-term without hard cutoff (today/tomorrow/this week)
  none    — otherwise

Does not overwrite existing urgency keys.
"""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from pathlib import Path

DUE_RE = re.compile(
    r"(?:"
    r"\bdue\b|"
    r"deadline|"
    r"cutoff|"
    r"without fail|"
    r"locks? at midnight|"
    r"before the\s+\d{1,2}\s*(?:am|pm)|"
    r"before the\s+\d{1,2}:\d{2}|"
    r"due\s+(?:at\s+)?(?:tonight|tomorrow|noon|midnight|\d)"
    r")",
    re.I,
)
SOON_RE = re.compile(
    r"\b(?:today|tomorrow|this week|before friday|for tomorrow|this afternoon)\b",
    re.I,
)


def infer_urgency(text: str) -> str:
    if DUE_RE.search(text):
        return "due_now"
    if SOON_RE.search(text):
        return "soon"
    return "none"


def backfill(rows: list[dict]) -> tuple[list[dict], Counter]:
    counts: Counter = Counter()
    out = []
    for row in rows:
        tasks = []
        for t in row.get("tasks", []):
            t2 = dict(t)
            if t2.get("urgency") not in ("none", "soon", "due_now"):
                t2["urgency"] = infer_urgency(t2.get("text", ""))
            counts[t2["urgency"]] += 1
            tasks.append(t2)
        row2 = dict(row)
        row2["tasks"] = tasks
        out.append(row2)
    return out, counts


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="inp", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    rows = [json.loads(l) for l in args.inp.read_text(encoding="utf-8").splitlines() if l.strip()]
    rows, counts = backfill(rows)
    with args.out.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(json.dumps({"n": len(rows), "urgency": dict(counts), "out": str(args.out)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
