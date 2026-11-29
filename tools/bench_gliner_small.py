#!/usr/bin/env python3
"""Spike: fastino/gliner2.5-small-v1 for Anchor brain-dump + triage (no LLM)."""

from __future__ import annotations

import json
import re
import time
from pathlib import Path

OUT = Path(r"C:\opt\cursor\artifacts")
OUT.mkdir(parents=True, exist_ok=True)

# Held-out style cases (overlap with prior suite + a couple extras).
BRAINDUMPS = [
    {
        "id": "brain_morning",
        "text": (
            "brain is foggy — need to renew parking permit, message group for presentation slides, "
            "print poster for fair, and somehow start the lit review, also water plants later maybe"
        ),
        "expected_any": ["parking", "slides", "poster", "lit review", "plants"],
    },
    {
        "id": "brain_original",
        "text": (
            "ugh I still need to email my TA about extension, finish chem lab report, "
            "buy binders, and also maybe clean my desk but idk, and study for calc midterm somehow"
        ),
        "expected_any": ["email", "lab", "binders", "desk", "calc", "midterm"],
    },
    {
        "id": "brain_messy",
        "text": (
            "aaaa I keep thinking about how I should finally schedule the advisor meeting "
            "and also the library holds expire tomorrow so renew those, plus draft the methods "
            "section if I can, and return the hard drive to IT"
        ),
        "expected_any": ["advisor", "library", "methods", "hard drive", "IT"],
    },
]

TRIAGE_SETS = [
    {
        "id": "triage_clinic",
        "tasks": [
            "Draft NSF grant proposal outline",
            "Confirm dentist appointment (2 min text)",
            "Annotate two papers for journal club",
            "Build slides for Friday talk",
        ],
        "quick_should_be_first": True,
        "quick_pat": re.compile(r"confirm|appointment|2.?min|text", re.I),
        "heavy_pat": re.compile(r"grant|proposal", re.I),
    },
    {
        "id": "triage_original",
        "tasks": [
            "Draft 10-page research paper",
            "Reply to TA email (5 min)",
            "Review 2 lecture slides",
            "Start group project outline",
        ],
        "quick_should_be_first": True,
        "quick_pat": re.compile(r"email|reply|5.?min", re.I),
        "heavy_pat": re.compile(r"10-page|research paper", re.I),
    },
]


def normalize(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip().strip(".,;:")


def entity_texts(result: dict) -> list[str]:
    ents = result.get("entities") or {}
    out: list[str] = []
    for _label, items in ents.items():
        if not items:
            continue
        for item in items:
            if isinstance(item, dict):
                t = item.get("text")
            else:
                t = str(item)
            if t:
                out.append(normalize(t))
    # de-dupe preserve order
    seen = set()
    uniq = []
    for t in out:
        key = t.lower()
        if key not in seen:
            seen.add(key)
            uniq.append(t)
    return uniq


def score_braindump(tasks: list[str], expected_any: list[str]) -> tuple[float, list[str]]:
    notes: list[str] = []
    if not tasks:
        return 0.0, ["no_tasks"]
    score = 0.3
    if 2 <= len(tasks) <= 8:
        score += 0.3
    else:
        notes.append(f"count={len(tasks)}")
    joined = " ".join(tasks).lower()
    hits = sum(1 for e in expected_any if e.lower() in joined)
    cover = hits / max(len(expected_any), 1)
    score += 0.4 * cover
    notes.append(f"keyword_cover={hits}/{len(expected_any)}")
    return min(1.0, score), notes


def score_triage(ordered: list[str], case: dict) -> tuple[float, list[str]]:
    notes: list[str] = []
    if not ordered:
        return 0.0, ["empty"]
    score = 0.35
    if len(ordered) == len(case["tasks"]):
        score += 0.25
    else:
        notes.append("length_mismatch")
    if case["quick_pat"].search(ordered[0] or ""):
        score += 0.25
        notes.append("quick_first")
    else:
        notes.append("quick_not_first")
    if case["heavy_pat"].search(ordered[-1] or ""):
        score += 0.15
        notes.append("heavy_last")
    return min(1.0, score), notes


def main() -> int:
    print("Loading fastino/gliner2.5-small-v1 ...", flush=True)
    t0 = time.perf_counter()
    from gliner2 import AutoExtractor

    model = AutoExtractor.from_pretrained("fastino/gliner2.5-small-v1", map_location="cpu")
    load_ms = (time.perf_counter() - t0) * 1000
    print(f"loaded {type(model).__name__} in {load_ms:.0f} ms", flush=True)

    # Warmup
    _ = model.extract_entities("Email the TA about the extension.", ["task"], include_confidence=True)

    brain_results = []
    for case in BRAINDUMPS:
        labels = {
            "task": "A concrete actionable to-do the person needs to do (short title)",
        }
        # Run 1 timed
        t1 = time.perf_counter()
        result = model.extract_entities(
            case["text"],
            labels,
            include_confidence=True,
            include_spans=True,
        )
        ms = (time.perf_counter() - t1) * 1000
        tasks = entity_texts(result)
        # Fallback: also try structure schema if entities thin
        if len(tasks) < 2:
            schema = (
                model.create_schema()
                .structure("todo", mode="natural", anchor="task")
                .field("task", dtype="str", cardinality="required_one")
            )
            t2 = time.perf_counter()
            structured = model.extract(case["text"], schema)
            ms += (time.perf_counter() - t2) * 1000
            for row in structured.get("todo") or []:
                if isinstance(row, dict) and row.get("task"):
                    tasks.append(normalize(str(row["task"])))
            # de-dupe
            seen = set()
            tasks = [t for t in tasks if not (t.lower() in seen or seen.add(t.lower()))]
        score, notes = score_braindump(tasks, case["expected_any"])
        brain_results.append(
            {
                "id": case["id"],
                "latency_ms": round(ms, 1),
                "tasks": tasks,
                "score": round(score, 3),
                "notes": notes,
                "raw": result,
            }
        )
        print(f"brain {case['id']}: {ms:.0f} ms score={score:.2f} -> {tasks}", flush=True)

    triage_results = []
    effort_labels = ["quick_win", "medium", "heavy"]
    for case in TRIAGE_SETS:
        order_scores = []
        total_ms = 0.0
        for task in case["tasks"]:
            t1 = time.perf_counter()
            clf = model.classify_text(
                task,
                {
                    "effort": {
                        "labels": effort_labels,
                        "multi_label": False,
                    }
                },
            )
            total_ms += (time.perf_counter() - t1) * 1000
            label = clf.get("effort")
            if isinstance(label, dict):
                label = label.get("label") or label.get("value")
            # rank key
            rank = {"quick_win": 0, "medium": 1, "heavy": 2}.get(str(label), 1)
            order_scores.append((rank, task, label))
        order_scores.sort(key=lambda x: x[0])
        ordered = [t for _, t, _ in order_scores]
        labels_out = {t: lab for _, t, lab in order_scores}
        score, notes = score_triage(ordered, case)
        triage_results.append(
            {
                "id": case["id"],
                "latency_ms": round(total_ms, 1),
                "ordered": ordered,
                "labels": labels_out,
                "score": round(score, 3),
                "notes": notes,
            }
        )
        print(
            f"triage {case['id']}: {total_ms:.0f} ms score={score:.2f} labels={labels_out}",
            flush=True,
        )

    # Optional: one-shot classify whole list (document-level) — diagnostic only
    doc = TRIAGE_SETS[0]
    blob = "\n".join(f"- {t}" for t in doc["tasks"])
    t1 = time.perf_counter()
    doc_clf = model.classify_text(
        blob,
        {"first_task_type": ["quick_win", "medium", "heavy"]},
    )
    doc_ms = (time.perf_counter() - t1) * 1000

    summary = {
        "model": "fastino/gliner2.5-small-v1",
        "params": "74M",
        "device": "cpu",
        "load_ms": round(load_ms, 1),
        "braindump_mean_score": round(
            sum(r["score"] for r in brain_results) / max(len(brain_results), 1), 3
        ),
        "braindump_mean_latency_ms": round(
            sum(r["latency_ms"] for r in brain_results) / max(len(brain_results), 1), 1
        ),
        "triage_mean_score": round(
            sum(r["score"] for r in triage_results) / max(len(triage_results), 1), 3
        ),
        "triage_mean_latency_ms": round(
            sum(r["latency_ms"] for r in triage_results) / max(len(triage_results), 1), 1
        ),
        "compare_note": (
            "Prior held-out LLM triage_clinic: MiniCPM 0.60 (~6s), LFM3 0.85 (~12s). "
            "Brain dumps were ~5–12s on LLMs."
        ),
    }
    payload = {
        "summary": summary,
        "braindump": brain_results,
        "triage": triage_results,
        "doc_level_probe": {"latency_ms": round(doc_ms, 1), "result": doc_clf},
    }
    out_json = OUT / "gliner25-small-spike.json"
    out_md = OUT / "gliner25-small-spike.md"
    out_json.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    lines = [
        "# GLiNER2.5-small spike (brain dump + triage)",
        "",
        f"- Model: `fastino/gliner2.5-small-v1` (74M, CPU)",
        f"- Load: {summary['load_ms']:.0f} ms",
        f"- Brain dump mean score/latency: **{summary['braindump_mean_score']:.3f}** / **{summary['braindump_mean_latency_ms']:.0f} ms**",
        f"- Triage mean score/latency: **{summary['triage_mean_score']:.3f}** / **{summary['triage_mean_latency_ms']:.0f} ms**",
        "",
        "## Brain dump",
        "",
    ]
    for r in brain_results:
        lines.append(
            f"- **{r['id']}**: score={r['score']:.2f}, {r['latency_ms']:.0f} ms — {r['tasks']}"
        )
    lines += ["", "## Triage", ""]
    for r in triage_results:
        lines.append(
            f"- **{r['id']}**: score={r['score']:.2f}, {r['latency_ms']:.0f} ms — {r['ordered']} ({r['notes']})"
        )
    lines += [
        "",
        "## vs LLM (same jobs, prior benches)",
        "",
        "| Approach | Brain dump latency | Triage latency | Notes |",
        "|---|---:|---:|---|",
        f"| GLiNER2.5-small | ~{summary['braindump_mean_latency_ms']:.0f} ms | ~{summary['triage_mean_latency_ms']:.0f} ms | 74M CPU extractor/classifier |",
        "| MiniCPM5 Q8 | ~5–7 s | ~6 s | general LLM |",
        "| LFM3 Q4 tuned | ~11–13 s | ~11–12 s | general LLM |",
        "",
    ]
    out_md.write_text("\n".join(lines), encoding="utf-8")
    print("\n" + "\n".join(lines))
    print(f"Wrote {out_md}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
