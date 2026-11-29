#!/usr/bin/env python3
"""Parity gate: PyTorch urg4-micro vs exported ONNX on dump/triage suites.

Fails if:
  - any suite dump/triage mean drops > 0.02 vs PyTorch, or
  - any P0 case scores strictly lower on ONNX than PyTorch.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import onnxruntime as ort
import torch
from transformers import AutoTokenizer

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from bench_heuristics_vs_gliner import (  # noqa: E402
    ALGO_BRAINDUMPS,
    ALGO_TRIAGE,
    BRAINDUMPS,
    CASE_REALISM_TIER,
    GAP_BRAINDUMPS,
    GAP_TRIAGE,
    HARD_BRAINDUMPS,
    HARD_TRIAGE,
    HARDER_BRAINDUMPS,
    HARDER_TRIAGE,
    HELD_OUT_BRAINDUMPS,
    HELD_OUT_TRIAGE,
    TRIAGE,
    score_braindump,
    score_triage,
)
from bench_multitask_tinybert import load_model, make_fns  # noqa: E402
from train_multitask_tinybert import (  # noqa: E402
    BIO2ID,
    EFFORT_LABELS,
    URGENCY_LABELS,
    decode_spans_from_bio,
)

CKPT_DEFAULT = Path(r"C:\opt\cursor\artifacts\anchor-multitask-bert-tiny-google-urg4-micro")
ONNX_DIR_DEFAULT = Path(r"C:\opt\cursor\artifacts\anchor-multitask-tinybert-onnx")
MAX_LEN = 256
EFFORT_RANK = {"quick_win": 0, "medium": 1, "heavy": 2}
URGENCY_RANK = {"none": 0, "soon": 1, "due_now": 2}

SUITES = [
    ("original", BRAINDUMPS, TRIAGE),
    ("heldout", HELD_OUT_BRAINDUMPS, HELD_OUT_TRIAGE),
    ("hard", HARD_BRAINDUMPS, HARD_TRIAGE),
    ("harder", HARDER_BRAINDUMPS, HARDER_TRIAGE),
    ("gap", GAP_BRAINDUMPS, GAP_TRIAGE),
    ("algo", ALGO_BRAINDUMPS, ALGO_TRIAGE),
]


def make_onnx_fns(onnx_dir: Path, tok, max_len: int = MAX_LEN):
    sess = ort.InferenceSession(str(onnx_dir / "multitask_tinybert.onnx"), providers=["CPUExecutionProvider"])

    def run_enc(text: str):
        enc = tok(
            text,
            truncation=True,
            max_length=max_len,
            return_offsets_mapping=True,
            return_tensors="np",
        )
        feeds = {
            "input_ids": enc["input_ids"].astype(np.int64),
            "attention_mask": enc["attention_mask"].astype(np.int64),
        }
        bio, effort, urgency = sess.run(None, feeds)
        offsets = [(int(a), int(b)) for a, b in enc["offset_mapping"][0].tolist()]
        return bio[0], effort[0], urgency[0], offsets, text

    def parse_dump(text: str) -> list[str]:
        bio, _, _, offsets, raw = run_enc(text)
        bio_ids = bio.argmax(-1).tolist()
        for i, (a, b) in enumerate(offsets):
            if a == b == 0:
                bio_ids[i] = BIO2ID["O"]
        spans = decode_spans_from_bio(bio_ids, offsets, raw)
        tasks = []
        for s, e in spans:
            t = raw[s:e].strip(" ,;./→·&-")
            if len(t) >= 2:
                tasks.append(t)
        seen, uniq = set(), []
        for t in tasks:
            k = t.lower()
            if k not in seen:
                seen.add(k)
                uniq.append(t)
        return uniq

    def triage(tasks: list[str]) -> list[str]:
        scored = []
        for t in tasks:
            _, effort, urgency, _, _ = run_enc(t)
            e = EFFORT_LABELS[int(effort.argmax())]
            u = URGENCY_LABELS[int(urgency.argmax())]
            scored.append((-URGENCY_RANK[u], EFFORT_RANK[e], len(t), t))
        scored.sort()
        return [t for _, _, _, t in scored]

    return parse_dump, triage


def brain_fn_for_case(parse_fn, case: dict) -> list[str]:
    if "text" in case:
        return parse_fn(case["text"])
    if "merge_primary" in case:
        a = parse_fn(case["merge_primary"])
        b = parse_fn(case.get("merge_secondary", ""))
        seen, out = set(), []
        for t in a + b:
            k = t.lower()
            if k not in seen:
                seen.add(k)
                out.append(t)
        return out
    return parse_fn(str(case))


def eval_suite(name: str, parse_fn, triage_fn, brain_cases, triage_cases) -> dict:
    brain_rows = []
    for case in brain_cases:
        tasks = brain_fn_for_case(parse_fn, case)
        score, notes = score_braindump(tasks, case["expected_any"])
        brain_rows.append({"id": case["id"], "score": round(score, 3), "notes": notes, "tasks": tasks})
    triage_rows = []
    for case in triage_cases:
        ordered = triage_fn(list(case["tasks"]))
        score, notes = score_triage(ordered, case)
        triage_rows.append({"id": case["id"], "score": round(score, 3), "notes": notes, "ordered": ordered})
    return {
        "method": name,
        "braindump_mean_score": round(sum(r["score"] for r in brain_rows) / len(brain_rows), 3),
        "triage_mean_score": round(sum(r["score"] for r in triage_rows) / len(triage_rows), 3),
        "braindump": brain_rows,
        "triage": triage_rows,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ckpt", type=Path, default=CKPT_DEFAULT)
    ap.add_argument("--onnx-dir", type=Path, default=ONNX_DIR_DEFAULT)
    ap.add_argument("--max-drop", type=float, default=0.02)
    args = ap.parse_args()

    device = torch.device("cpu")
    model, tok, base = load_model(args.ckpt, device)
    pt_parse, pt_triage = make_fns(model, tok, device)
    onnx_parse, onnx_triage = make_onnx_fns(args.onnx_dir, tok)

    failures: list[str] = []
    summary = []
    payload = {"base_model": base, "ckpt": str(args.ckpt), "onnx_dir": str(args.onnx_dir)}

    for label, brains, triages in SUITES:
        pt = eval_suite(f"pytorch_{label}", pt_parse, pt_triage, brains, triages)
        ox = eval_suite(f"onnx_{label}", onnx_parse, onnx_triage, brains, triages)
        payload[f"pytorch_{label}"] = pt
        payload[f"onnx_{label}"] = ox
        summary.append((label, pt["braindump_mean_score"], pt["triage_mean_score"], ox["braindump_mean_score"], ox["triage_mean_score"]))

        for kind, key in (("braindump", "braindump_mean_score"), ("triage", "triage_mean_score")):
            drop = pt[key] - ox[key]
            if drop > args.max_drop + 1e-9:
                failures.append(f"{label} {kind} mean drop {drop:.3f} > {args.max_drop}")

        for side, rows_key in (("braindump", "braindump"), ("triage", "triage")):
            pt_by = {r["id"]: r["score"] for r in pt[rows_key]}
            for r in ox[rows_key]:
                tier = CASE_REALISM_TIER.get(r["id"], "P2")
                if tier == "P0" and r["score"] < pt_by[r["id"]] - 1e-9:
                    failures.append(
                        f"P0 {side} {r['id']}: onnx {r['score']} < pytorch {pt_by[r['id']]}"
                    )

    out = Path(r"C:\opt\cursor\artifacts") / "tinybert-onnx-parity.json"
    out.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    print("| Suite | PT dump | PT triage | ONNX dump | ONNX triage |")
    print("|---|---:|---:|---:|---:|")
    for label, pd_, pt_, od, ot in summary:
        print(f"| {label} | {pd_:.3f} | {pt_:.3f} | {od:.3f} | {ot:.3f} |")
    print(f"Wrote {out}")

    if failures:
        print("PARITY FAIL:")
        for f in failures:
            print(" -", f)
        return 1
    print("PARITY OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
