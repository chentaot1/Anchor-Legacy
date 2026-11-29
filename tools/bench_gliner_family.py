#!/usr/bin/env python3
"""Compare GLiNER2.5 small / base / multi on Anchor brain-dump + triage."""

from __future__ import annotations

import json
import re
import time
from pathlib import Path

OUT = Path(r"C:\opt\cursor\artifacts")
OUT.mkdir(parents=True, exist_ok=True)

MODELS = [
    "fastino/gliner2.5-small-v1",
    "fastino/gliner2.5-base-v1",
    "fastino/gliner2.5-multi-v1",
]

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

TRIAGE = [
    {
        "id": "triage_clinic",
        "tasks": [
            "Draft NSF grant proposal outline",
            "Confirm dentist appointment (2 min text)",
            "Annotate two papers for journal club",
            "Build slides for Friday talk",
        ],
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
        "quick_pat": re.compile(r"email|reply|5.?min", re.I),
        "heavy_pat": re.compile(r"10-page|research paper", re.I),
    },
]


def normalize(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip().strip(".,;:")


def entity_texts(result: dict) -> list[str]:
    ents = result.get("entities") or {}
    out: list[str] = []
    for items in ents.values():
        if not items:
            continue
        for item in items:
            t = item.get("text") if isinstance(item, dict) else str(item)
            if t:
                out.append(normalize(t))
    seen, uniq = set(), []
    for t in out:
        k = t.lower()
        if k not in seen:
            seen.add(k)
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
    score += 0.4 * (hits / max(len(expected_any), 1))
    notes.append(f"keyword_cover={hits}/{len(expected_any)}")
    return min(1.0, score), notes


def score_triage(ordered: list[str], case: dict) -> tuple[float, list[str]]:
    notes: list[str] = []
    if not ordered:
        return 0.0, ["empty"]
    score = 0.35
    if len(ordered) == len(case["tasks"]):
        score += 0.25
    if case["quick_pat"].search(ordered[0] or ""):
        score += 0.25
        notes.append("quick_first")
    else:
        notes.append("quick_not_first")
    if case["heavy_pat"].search(ordered[-1] or ""):
        score += 0.15
        notes.append("heavy_last")
    return min(1.0, score), notes


def run_model(repo: str) -> dict:
    print(f"\n=== {repo} ===", flush=True)
    from gliner2 import AutoExtractor

    t0 = time.perf_counter()
    model = AutoExtractor.from_pretrained(repo, map_location="cpu")
    load_ms = (time.perf_counter() - t0) * 1000
    print(f"loaded in {load_ms:.0f} ms", flush=True)

    _ = model.extract_entities("Email the TA about the extension.", ["task"])

    brain_rows = []
    labels = {"task": "A concrete actionable to-do the person needs to do (short title)"}
    for case in BRAINDUMPS:
        t1 = time.perf_counter()
        result = model.extract_entities(
            case["text"], labels, include_confidence=True, include_spans=True
        )
        ms = (time.perf_counter() - t1) * 1000
        tasks = entity_texts(result)
        score, notes = score_braindump(tasks, case["expected_any"])
        brain_rows.append(
            {
                "id": case["id"],
                "latency_ms": round(ms, 1),
                "tasks": tasks,
                "score": round(score, 3),
                "notes": notes,
            }
        )
        print(f"  brain {case['id']}: {ms:.0f} ms score={score:.2f} -> {tasks}", flush=True)

    triage_rows = []
    effort_labels = ["quick_win", "medium", "heavy"]
    for case in TRIAGE:
        order_scores = []
        total_ms = 0.0
        label_map = {}
        for task in case["tasks"]:
            t1 = time.perf_counter()
            clf = model.classify_text(
                task,
                {"effort": {"labels": effort_labels, "multi_label": False}},
            )
            total_ms += (time.perf_counter() - t1) * 1000
            label = clf.get("effort")
            if isinstance(label, dict):
                label = label.get("label") or label.get("value")
            label_map[task] = label
            rank = {"quick_win": 0, "medium": 1, "heavy": 2}.get(str(label), 1)
            order_scores.append((rank, task))
        order_scores.sort(key=lambda x: x[0])
        ordered = [t for _, t in order_scores]
        score, notes = score_triage(ordered, case)
        triage_rows.append(
            {
                "id": case["id"],
                "latency_ms": round(total_ms, 1),
                "ordered": ordered,
                "labels": label_map,
                "score": round(score, 3),
                "notes": notes,
            }
        )
        print(
            f"  triage {case['id']}: {total_ms:.0f} ms score={score:.2f} {ordered}",
            flush=True,
        )

    return {
        "repo": repo,
        "load_ms": round(load_ms, 1),
        "braindump_mean_score": round(sum(r["score"] for r in brain_rows) / len(brain_rows), 3),
        "braindump_mean_latency_ms": round(
            sum(r["latency_ms"] for r in brain_rows) / len(brain_rows), 1
        ),
        "triage_mean_score": round(sum(r["score"] for r in triage_rows) / len(triage_rows), 3),
        "triage_mean_latency_ms": round(
            sum(r["latency_ms"] for r in triage_rows) / len(triage_rows), 1
        ),
        "braindump": brain_rows,
        "triage": triage_rows,
    }


def main() -> int:
    results = [run_model(repo) for repo in MODELS]
    payload = {"device": "cpu", "models": results}
    (OUT / "gliner25-family-compare.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")

    lines = [
        "# GLiNER2.5 family compare (small / base / multi)",
        "",
        "Same brain-dump + triage cases, CPU, warm inference.",
        "",
        "| Model | Brain score | Brain ms | Triage score | Triage ms | Load ms |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for r in results:
        short = r["repo"].split("/")[-1]
        lines.append(
            f"| {short} | {r['braindump_mean_score']:.3f} | {r['braindump_mean_latency_ms']:.0f} | "
            f"{r['triage_mean_score']:.3f} | {r['triage_mean_latency_ms']:.0f} | {r['load_ms']:.0f} |"
        )
    lines += ["", "## Per model highlights", ""]
    for r in results:
        lines.append(f"### {r['repo']}")
        for b in r["braindump"]:
            lines.append(f"- brain `{b['id']}`: {b['score']:.2f} @ {b['latency_ms']:.0f} ms → {b['tasks']}")
        for t in r["triage"]:
            lines.append(
                f"- triage `{t['id']}`: {t['score']:.2f} @ {t['latency_ms']:.0f} ms → {t['ordered']} ({t['notes']})"
            )
        lines.append("")
    best = max(
        results,
        key=lambda r: (
            (r["braindump_mean_score"] + r["triage_mean_score"]) / 2,
            -(r["braindump_mean_latency_ms"] + r["triage_mean_latency_ms"]),
        ),
    )
    lines += [
        "## Verdict",
        "",
        f"Best quality/speed balance on this suite: **{best['repo']}** "
        f"(brain {best['braindump_mean_score']:.3f} @ {best['braindump_mean_latency_ms']:.0f} ms, "
        f"triage {best['triage_mean_score']:.3f} @ {best['triage_mean_latency_ms']:.0f} ms).",
        "",
    ]
    (OUT / "gliner25-family-compare.md").write_text("\n".join(lines), encoding="utf-8")
    print("\n" + "\n".join(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
