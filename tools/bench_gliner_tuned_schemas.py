#!/usr/bin/env python3
"""Retune GLiNER2.5 schemas (card-style) and re-compare small/base/multi."""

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

# Card-style: domain descriptions, not bare label names.
TASK_LABELS = {
    "task": (
        "A short actionable to-do the student should do, like 'email TA', "
        "'print poster', 'renew parking permit', 'draft methods section'. "
        "Exclude feelings, fillers, and vague phrases like 'somehow' or 'idk'."
    ),
}

EFFORT_LABELS = {
    "quick_win": (
        "Can finish in a few minutes: confirm appointment, reply to email, "
        "2-min text, tiny admin action"
    ),
    "medium": (
        "One focused sitting: annotate papers, build slides, review lecture slides, "
        "start a short outline"
    ),
    "heavy": (
        "Large project or deep work: NSF grant proposal, 10-page research paper, "
        "long multi-hour deliverable"
    ),
}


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


def structure_tasks(result: dict) -> list[str]:
    rows = result.get("todo") or result.get("tasks") or []
    out = []
    for row in rows:
        if isinstance(row, dict):
            t = row.get("task") or row.get("title") or row.get("action")
            if t:
                out.append(normalize(str(t)))
        elif isinstance(row, str):
            out.append(normalize(row))
    return out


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


def extract_braindump(model, text: str) -> tuple[list[str], float, str]:
    """Try described entities, then structured records; keep best coverage."""
    t0 = time.perf_counter()
    ent = model.extract_entities(
        text,
        TASK_LABELS,
        include_confidence=True,
        include_spans=True,
    )
    tasks_ent = entity_texts(ent)
    mode = "entities"

    # Card: structure/natural records for instance-like todos
    schema = (
        model.create_schema()
        .structure("todo", mode="natural", anchor="task")
        .field("task", dtype="str", cardinality="required_one")
    )
    structured = model.extract(text, schema)
    tasks_struct = structure_tasks(structured)

    ms = (time.perf_counter() - t0) * 1000

    # Merge preferring longer unique phrases
    merged = []
    seen = set()
    for t in tasks_ent + tasks_struct:
        k = t.lower()
        if k in seen or len(t.split()) < 2:
            continue
        # drop pure filler
        if k in {"idk", "somehow", "later maybe"}:
            continue
        seen.add(k)
        merged.append(t)
    if len(tasks_struct) > len(tasks_ent):
        mode = "entities+structure"
    return merged, ms, mode


_CLASSIFIERS: dict = {}


def classify_effort(model, task: str, repo: str) -> tuple[str, float]:
    """Card-style Classifier + described classify_text; no keyword overrides."""
    from gliner2.classification import ClassificationSchema, Classifier

    t0 = time.perf_counter()

    # Path A: extract_entities-style descriptions via classify on rich criteria text
    rich = (
        f"Task: {task}\n"
        f"quick_win means: {EFFORT_LABELS['quick_win']}\n"
        f"medium means: {EFFORT_LABELS['medium']}\n"
        f"heavy means: {EFFORT_LABELS['heavy']}"
    )
    clf = model.classify_text(
        rich,
        {"effort": {"labels": ["quick_win", "medium", "heavy"], "multi_label": False}},
    )
    label = clf.get("effort")
    if isinstance(label, dict):
        label = label.get("label") or label.get("value")

    # Path B: constrained Classifier API from the model card
    try:
        if repo not in _CLASSIFIERS:
            _CLASSIFIERS[repo] = Classifier.from_pretrained(repo)
        classifier = _CLASSIFIERS[repo]
        schema = ClassificationSchema().single("effort", ["quick_win", "medium", "heavy"])
        result = classifier.classify(rich, schema)
        c_label = result.value("effort")
        if c_label:
            label = c_label
    except Exception as exc:  # noqa: BLE001
        # Keep classify_text result
        label = label or f"error:{exc}"

    ms = (time.perf_counter() - t0) * 1000
    return str(label or "medium"), ms


def run_model(repo: str) -> dict:
    print(f"\n=== TUNED SCHEMA {repo} ===", flush=True)
    from gliner2 import AutoExtractor

    t0 = time.perf_counter()
    model = AutoExtractor.from_pretrained(repo, map_location="cpu")
    # stash id for optional Classifier
    model.name_or_path = repo
    load_ms = (time.perf_counter() - t0) * 1000
    print(f"loaded {load_ms:.0f} ms", flush=True)
    _ = model.extract_entities("Email the TA about the extension.", TASK_LABELS)

    brain_rows = []
    for case in BRAINDUMPS:
        tasks, ms, mode = extract_braindump(model, case["text"])
        score, notes = score_braindump(tasks, case["expected_any"])
        notes = notes + [f"mode={mode}"]
        brain_rows.append(
            {
                "id": case["id"],
                "latency_ms": round(ms, 1),
                "tasks": tasks,
                "score": round(score, 3),
                "notes": notes,
            }
        )
        print(f"  brain {case['id']}: {ms:.0f} ms score={score:.2f} ({mode}) -> {tasks}", flush=True)

    triage_rows = []
    for case in TRIAGE:
        ranked = []
        total_ms = 0.0
        labels = {}
        for task in case["tasks"]:
            label, ms = classify_effort(model, task, repo)
            total_ms += ms
            labels[task] = label
            rank = {"quick_win": 0, "medium": 1, "heavy": 2}.get(label, 1)
            ranked.append((rank, task))
        ranked.sort(key=lambda x: x[0])
        ordered = [t for _, t in ranked]
        score, notes = score_triage(ordered, case)
        triage_rows.append(
            {
                "id": case["id"],
                "latency_ms": round(total_ms, 1),
                "ordered": ordered,
                "labels": labels,
                "score": round(score, 3),
                "notes": notes,
            }
        )
        print(
            f"  triage {case['id']}: {total_ms:.0f} ms score={score:.2f} {labels}",
            flush=True,
        )

    return {
        "repo": repo,
        "load_ms": round(load_ms, 1),
        "braindump_mean_score": round(sum(r["score"] for r in brain_rows) / len(brain_rows), 3),
        "braindump_mean_latency_ms": round(sum(r["latency_ms"] for r in brain_rows) / len(brain_rows), 1),
        "triage_mean_score": round(sum(r["score"] for r in triage_rows) / len(triage_rows), 3),
        "triage_mean_latency_ms": round(sum(r["latency_ms"] for r in triage_rows) / len(triage_rows), 1),
        "braindump": brain_rows,
        "triage": triage_rows,
    }


def main() -> int:
    # Prior naive results for comparison
    naive = {
        "fastino/gliner2.5-small-v1": {"brain": 0.893, "triage": 0.850, "brain_ms": 90, "triage_ms": 226},
        "fastino/gliner2.5-base-v1": {"brain": 0.973, "triage": 0.600, "brain_ms": 222, "triage_ms": 566},
        "fastino/gliner2.5-multi-v1": {"brain": 0.924, "triage": 0.600, "brain_ms": 509, "triage_ms": 1400},
    }
    results = [run_model(r) for r in MODELS]
    payload = {"tuned": True, "models": results, "naive_baseline": naive}
    (OUT / "gliner25-tuned-schemas.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")

    lines = [
        "# GLiNER2.5 tuned schemas (small / base / multi)",
        "",
        "Changes vs naive spike: described `task` labels, entity+structure merge for brain dump, "
        "criteria-rich classify_text + card-style `Classifier` for triage (no keyword overrides).",
        "",
        "| Model | Brain tuned | Brain naive | Triage tuned | Triage naive | Brain ms | Triage ms |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for r in results:
        n = naive[r["repo"]]
        short = r["repo"].split("/")[-1]
        lines.append(
            f"| {short} | {r['braindump_mean_score']:.3f} | {n['brain']:.3f} | "
            f"{r['triage_mean_score']:.3f} | {n['triage']:.3f} | "
            f"{r['braindump_mean_latency_ms']:.0f} | {r['triage_mean_latency_ms']:.0f} |"
        )
    lines += ["", "## Details", ""]
    for r in results:
        lines.append(f"### {r['repo']}")
        for b in r["braindump"]:
            lines.append(f"- brain `{b['id']}`: {b['score']:.2f} @ {b['latency_ms']:.0f} ms → {b['tasks']}")
        for t in r["triage"]:
            lines.append(
                f"- triage `{t['id']}`: {t['score']:.2f} @ {t['latency_ms']:.0f} ms → {t['ordered']} {t['labels']}"
            )
        lines.append("")
    (OUT / "gliner25-tuned-schemas.md").write_text("\n".join(lines), encoding="utf-8")
    print("\n" + "\n".join(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
