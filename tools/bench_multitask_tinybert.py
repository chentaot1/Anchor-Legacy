#!/usr/bin/env python3
"""Bench Google multitask TinyBERT on ALL Anchor dump/triage suites.

Suites (same cases + scoring v2 as tools/bench_heuristics_vs_gliner.py):
  original, heldout, HARD, HARDER, GAP, ALGO

Also runs heuristics side-by-side for comparison.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import torch
from transformers import AutoTokenizer

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from bench_heuristics_vs_gliner import (  # noqa: E402
    ALGO_BRAINDUMPS,
    ALGO_TRIAGE,
    BRAINDUMPS,
    GAP_BRAINDUMPS,
    GAP_TRIAGE,
    HARD_BRAINDUMPS,
    HARD_TRIAGE,
    HARDER_BRAINDUMPS,
    HARDER_TRIAGE,
    HELD_OUT_BRAINDUMPS,
    HELD_OUT_TRIAGE,
    TRIAGE,
    parse_braindump_heuristic,
    run_method,
    triage_heuristic,
)
from train_multitask_tinybert import (  # noqa: E402
    BIO2ID,
    EFFORT_LABELS,
    URGENCY_LABELS,
    MultitaskTinyBert,
    decode_spans_from_bio,
)

OUT = Path(r"C:\opt\cursor\artifacts")
CKPT_DEFAULT = OUT / "anchor-multitask-bert-tiny-google-urg4"
EFFORT_RANK = {"quick_win": 0, "medium": 1, "heavy": 2}
# Higher urgency first in sort key (negate)
URGENCY_RANK = {"none": 0, "soon": 1, "due_now": 2}


def load_model(ckpt_dir: Path, device: torch.device):
    ckpt_path = ckpt_dir / "best.pt"
    ckpt = torch.load(ckpt_path, map_location=device, weights_only=False)
    base = ckpt.get("base_model", "google/bert_uncased_L-2_H-128_A-2")
    tok = AutoTokenizer.from_pretrained(ckpt_dir if (ckpt_dir / "tokenizer_config.json").exists() else base)
    model = MultitaskTinyBert(base)
    model.load_state_dict(ckpt["model_state"])
    model.to(device)
    model.eval()
    return model, tok, base


@torch.no_grad()
def make_fns(model, tok, device, max_len: int = 256):
    def parse_dump(text: str) -> list[str]:
        enc = tok(
            text,
            truncation=True,
            max_length=max_len,
            return_offsets_mapping=True,
            return_tensors="pt",
        )
        offsets = [(int(a), int(b)) for a, b in enc["offset_mapping"][0].tolist()]
        out = model(
            input_ids=enc["input_ids"].to(device),
            attention_mask=enc["attention_mask"].to(device),
        )
        bio = out["bio_logits"][0].argmax(-1).tolist()
        for i, (a, b) in enumerate(offsets):
            if a == b == 0:
                bio[i] = BIO2ID["O"]
        spans = decode_spans_from_bio(bio, offsets, text)
        tasks = []
        for s, e in spans:
            t = text[s:e].strip(" ,;./→·&-")
            if len(t) >= 2:
                tasks.append(t)
        # de-dupe preserve order
        seen = set()
        uniq = []
        for t in tasks:
            k = t.lower()
            if k not in seen:
                seen.add(k)
                uniq.append(t)
        return uniq

    def triage(tasks: list[str]) -> list[str]:
        scored = []
        has_urg = hasattr(model, "urgency_head")
        for t in tasks:
            enc = tok(
                t,
                truncation=True,
                max_length=max_len,
                return_offsets_mapping=True,
                return_tensors="pt",
            )
            offsets = [(int(a), int(b)) for a, b in enc["offset_mapping"][0].tolist()]
            ids = enc["input_ids"].to(device)
            mask = enc["attention_mask"].to(device)
            h = model.encoder(input_ids=ids, attention_mask=mask).last_hidden_state[0]
            idxs = [i for i, (a, b) in enumerate(offsets) if not (a == b == 0)]
            if not idxs:
                effort = "medium"
                urg = "none"
            else:
                vec = h[idxs].mean(0)
                effort = EFFORT_LABELS[int(model.effort_head(vec).argmax().item())]
                if has_urg:
                    urg = URGENCY_LABELS[int(model.urgency_head(vec).argmax().item())]
                else:
                    urg = "none"
            # urgency desc, then effort asc, then length
            scored.append((-URGENCY_RANK[urg], EFFORT_RANK[effort], len(t), t))
        scored.sort()
        return [t for _, _, _, t in scored]

    return parse_dump, triage


def brain_fn_for_case(parse_fn, case: dict) -> list[str]:
    if "text" in case:
        return parse_fn(case["text"])
    # merge-only GAP cases: parse both sides and union (model has no merge API)
    if "merge_primary" in case:
        a = parse_fn(case["merge_primary"])
        b = parse_fn(case.get("merge_secondary", ""))
        seen = set()
        out = []
        for t in a + b:
            k = t.lower()
            if k not in seen:
                seen.add(k)
                out.append(t)
        return out
    return parse_fn(str(case))


def run_tinybert_suite(name: str, parse_fn, triage_fn, brain_cases, triage_cases) -> dict:
    """Like run_method but supports merge-only cases via text-or-merge parse."""
    from bench_heuristics_vs_gliner import score_braindump, score_triage

    brain_rows = []
    for case in brain_cases:
        t0 = time.perf_counter()
        tasks = brain_fn_for_case(parse_fn, case)
        ms = (time.perf_counter() - t0) * 1000
        score, notes = score_braindump(tasks, case["expected_any"])
        brain_rows.append(
            {
                "id": case["id"],
                "score": round(score, 3),
                "latency_ms": round(ms, 2),
                "tasks": tasks,
                "notes": notes,
            }
        )
        print(f"  [{name}] brain {case['id']}: {score:.2f} @ {ms:.2f} ms → {tasks}", flush=True)

    triage_rows = []
    for case in triage_cases:
        t0 = time.perf_counter()
        ordered = triage_fn(list(case["tasks"]))
        ms = (time.perf_counter() - t0) * 1000
        score, notes = score_triage(ordered, case)
        triage_rows.append(
            {
                "id": case["id"],
                "score": round(score, 3),
                "latency_ms": round(ms, 2),
                "ordered": ordered,
                "notes": notes,
            }
        )
        print(f"  [{name}] triage {case['id']}: {score:.2f} @ {ms:.2f} ms → {ordered}", flush=True)

    return {
        "method": name,
        "braindump_mean_score": round(sum(r["score"] for r in brain_rows) / len(brain_rows), 3),
        "braindump_mean_latency_ms": round(sum(r["latency_ms"] for r in brain_rows) / len(brain_rows), 2),
        "triage_mean_score": round(sum(r["score"] for r in triage_rows) / len(triage_rows), 3),
        "triage_mean_latency_ms": round(sum(r["latency_ms"] for r in triage_rows) / len(triage_rows), 2),
        "braindump": brain_rows,
        "triage": triage_rows,
    }


SUITES = [
    ("original", BRAINDUMPS, TRIAGE),
    ("heldout", HELD_OUT_BRAINDUMPS, HELD_OUT_TRIAGE),
    ("hard", HARD_BRAINDUMPS, HARD_TRIAGE),
    ("harder", HARDER_BRAINDUMPS, HARDER_TRIAGE),
    ("gap", GAP_BRAINDUMPS, GAP_TRIAGE),
    ("algo", ALGO_BRAINDUMPS, ALGO_TRIAGE),
]


def main() -> int:
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--ckpt", type=Path, default=CKPT_DEFAULT)
    args = ap.parse_args()

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"Loading {args.ckpt} on {device} ...", flush=True)
    model, tok, base = load_model(args.ckpt, device)
    parse_fn, triage_fn = make_fns(model, tok, device)
    print(f"base={base}", flush=True)

    payload = {"scoring": "v2_atomic_mash_aware", "base_model": base, "ckpt": str(args.ckpt)}
    summary_rows = []

    for label, brains, triages in SUITES:
        print(f"\n=== heuristics ({label}) ===", flush=True)
        h = run_method(
            f"heuristics_{label}",
            parse_braindump_heuristic,
            triage_heuristic,
            brain_cases=brains,
            triage_cases=triages,
        )
        print(f"\n=== tinybert-google ({label}) ===", flush=True)
        t = run_tinybert_suite(f"tinybert_google_{label}", parse_fn, triage_fn, brains, triages)
        payload[f"heuristics_{label}"] = h
        payload[f"tinybert_google_{label}"] = t
        summary_rows.append(
            (
                label,
                h["braindump_mean_score"],
                h["triage_mean_score"],
                t["braindump_mean_score"],
                t["triage_mean_score"],
            )
        )

    out_json = OUT / "tinybert-vs-heuristics-all-suites.json"
    out_md = OUT / "tinybert-vs-heuristics-all-suites.md"
    out_json.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    lines = [
        "# TinyBERT (Google) vs heuristics — all suites",
        "",
        f"Checkpoint: `{args.ckpt}`  ",
        f"Base: `{base}`  ",
        "Scoring: v2 atomic/mash-aware",
        "",
        "| Suite | Heur dump | Heur triage | TinyBERT dump | TinyBERT triage |",
        "|---|---:|---:|---:|---:|",
    ]
    for label, hd, ht, td, tt in summary_rows:
        lines.append(f"| {label} | {hd:.3f} | {ht:.3f} | {td:.3f} | {tt:.3f} |")
    out_md.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n" + "\n".join(lines), flush=True)
    print(f"\nWrote {out_json}", flush=True)
    print(f"Wrote {out_md}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
