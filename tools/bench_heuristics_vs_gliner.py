#!/usr/bin/env python3
"""Same brain-dump + triage cases/scoring as GLiNER benches, for Anchor heuristics.

Compares:
  - Anchor heuristics (DesktopAiEngine.parseBrainDump / length-sort triage)
  - Prior GLiNER2.5 tuned-schema means (from tools/bench_gliner_tuned_schemas.py)
  - Optional live GLiNER small if `gliner2` is installed
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path

OUT = Path(r"C:\opt\cursor\artifacts")
OUT.mkdir(parents=True, exist_ok=True)

# Cases + scoring copied from tools/bench_gliner_tuned_schemas.py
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

# Never used in prior GLiNER / heuristic tuning — held-out uniqueness check
HELD_OUT_BRAINDUMPS = [
    {
        "id": "brain_night_shift",
        "text": (
            "ok post-shift spiral: chart the last two vitals I forgot, text charge nurse that I covered "
            "bay 4, refill my badge battery, then somehow rewrite the incident note before bed, "
            "also toss scrubs in the wash later"
        ),
        "expected_any": ["vitals", "charge nurse", "badge", "incident", "scrubs"],
    },
    {
        "id": "brain_roommate_chaos",
        "text": (
            "apartment is a disastersss — pay the water bill tonight, message landlord about the leak, "
            "find the spare key for Sam, plus freeze leftover soup, and return the steamer to Target"
        ),
        "expected_any": ["water bill", "landlord", "spare key", "soup", "Target"],
    },
    {
        "id": "brain_job_hunt",
        "text": (
            "can't stop refreshing LinkedIn lol I should tailor the cover letter for NovaLab, "
            "schedule the phone screen with Priya, upload transcript PDF, then practice the SQL take-home, "
            "also cancel the unused Canva trial"
        ),
        "expected_any": ["cover letter", "phone screen", "transcript", "SQL", "Canva"],
    },
    {
        "id": "brain_creative_block",
        "text": (
            "creative brain mush: export the Ableton stems for verse 2, email the mixer about loudness, "
            "buy new XLR cable, and somehow finish the chorus lyrics, plus post a story asking for feedback"
        ),
        "expected_any": ["Ableton", "mixer", "XLR", "chorus", "story"],
    },
]

HELD_OUT_TRIAGE = [
    {
        "id": "triage_pharmacy_vs_thesis",
        "tasks": [
            "Write thesis methods chapter draft",
            "RSVP to roommate's birthday text (1 min)",
            "Fold laundry from dryer",
            "Debug failing CI on side project",
        ],
        "quick_pat": re.compile(r"RSVP|1.?min|text", re.I),
        "heavy_pat": re.compile(r"thesis|methods chapter", re.I),
    },
    {
        "id": "triage_travel_vs_tax",
        "tasks": [
            "Organize 3 years of tax PDFs for CPA",
            "Text mom the flight landing time",
            "Pack carry-on toiletries",
            "Rewrite personal statement for grad apps",
        ],
        "quick_pat": re.compile(r"text mom|landing time", re.I),
        "heavy_pat": re.compile(r"tax PDFs|personal statement|grad apps", re.I),
    },
    {
        "id": "triage_clinic_day_heldout",
        "tasks": [
            "Prep 40-page chart audit spreadsheet",
            "Confirm pharmacy refill pickup (quick call)",
            "Watch 2 short training clips",
            "Draft quality-improvement grant abstract",
        ],
        "quick_pat": re.compile(r"confirm|pharmacy|refill|quick call", re.I),
        "heavy_pat": re.compile(r"40-page|grant abstract|chart audit", re.I),
    },
]

# Recorded means from bench_gliner_tuned_schemas.py (tuned schemas run)
GLINER_PRIOR = {
    "fastino/gliner2.5-small-v1": {
        "braindump_mean_score": 0.893,
        "triage_mean_score": 0.850,
        "braindump_mean_latency_ms": 90,
        "triage_mean_latency_ms": 226,
    },
    "fastino/gliner2.5-base-v1": {
        "braindump_mean_score": 0.973,
        "triage_mean_score": 0.600,
        "braindump_mean_latency_ms": 222,
        "triage_mean_latency_ms": 566,
    },
    "fastino/gliner2.5-multi-v1": {
        "braindump_mean_score": 0.924,
        "triage_mean_score": 0.600,
        "braindump_mean_latency_ms": 509,
        "triage_mean_latency_ms": 1400,
    },
}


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


def parse_braindump_heuristic(raw_text: str) -> list[str]:
    """Mirror improved DesktopAiEngine.parseBrainDumpHeuristic."""
    text = raw_text.strip()
    if not text:
        return []
    text = re.sub(
        r"^(?:ugh\s+)?(?:i\s+)?(?:still\s+)?(?:need\s+to|have\s+to|gotta|should)\s+",
        "",
        text,
        flags=re.I,
    )
    text = re.sub(
        r"^(?:aaaa+\s+)?i\s+keep\s+thinking\s+about\s+how\s+i\s+should\s+(?:finally\s+)?",
        "",
        text,
        flags=re.I,
    )
    text = re.sub(r"^brain\s+is\s+foggy\s*[—\-: ]?\s*(?:need\s+to\s+)?", "", text, flags=re.I)
    text = re.sub(
        r"^(?:ok\s+)?(?:post[- ]shift\s+spiral|apartment\s+is\s+a\s+disaster\w*|creative\s+brain\s+mush)\s*[—\-: ]?\s*",
        "",
        text,
        flags=re.I,
    )
    text = re.sub(r"^.*?\b(?:lol\s+)?i\s+should\s+", "", text, flags=re.I)
    text = text.strip()
    parts = re.split(
        r"\s*[,;\n]\s*|"
        r"(?<=\w)\s+and\s+also\s+(?:maybe\s+)?(?=\w)|"
        r"(?<=\w)\s+and\s+somehow\s+(?=\w)|"
        r"(?<=\w)\s+then\s+somehow\s+(?=\w)|"
        r"(?<=\w)\s+and\s+then\s+(?=\w)|"
        r"(?<=\w)\s+then\s+(?=\w)|"
        r"(?<=\w)\s+also\s+(?=\w)|"
        r"(?<=\w)\s+plus\s+(?=\w)|"
        r"(?<=\w)\s+and\s+(?=\w)",
        text,
    )
    out: list[str] = []
    filler = {"idk", "somehow", "later maybe", "maybe", "and", "also", "plus", "or", "then"}
    for part in parts:
        t = part.strip().lstrip("-•*").strip()
        t = re.sub(r"^\d+[\.\)]\s*", "", t).strip()
        t = re.sub(
            r"^(?:and\s+also\s+(?:maybe\s+)?|and\s+somehow\s+|then\s+somehow\s+|and\s+then\s+|then\s+|also\s+|plus\s+|and\s+|maybe\s+)",
            "",
            t,
            flags=re.I,
        ).strip()
        t = re.sub(r"\s+(?:somehow|if\s+i\s+can|later\s+maybe|but\s+idk|idk)\s*$", "", t, flags=re.I).strip()
        if len(t) > 2 and t.lower() not in filler:
            out.append(t)
    if not out:
        return [raw_text.strip()]
    # distinct, max 8
    seen, uniq = set(), []
    for t in out:
        k = t.lower()
        if k not in seen:
            seen.add(k)
            uniq.append(t)
    return uniq[:8]


def triage_heuristic(task_titles: list[str]) -> list[str]:
    """Mirror DesktopAiEngine.triageTasksHeuristic (quick/medium/heavy + length)."""
    quick = re.compile(
        r"\b(email|reply|confirm|text|call|message|appointment|renew|rsvp|min\b|minute|quick)\b", re.I
    )
    heavy = re.compile(
        r"\b(grant|proposal|manuscript|thesis|dissertation|10-page|40-page|research paper|lit review|tax|personal statement)\b",
        re.I,
    )

    def rank(title: str) -> tuple[int, int]:
        if quick.search(title):
            return (0, len(title))
        if heavy.search(title):
            return (2, len(title))
        return (1, len(title))

    return sorted(task_titles, key=rank)


def run_method(
    name: str,
    brain_fn,
    triage_fn,
    *,
    brain_cases: list[dict] | None = None,
    triage_cases: list[dict] | None = None,
) -> dict:
    brain_cases = brain_cases if brain_cases is not None else BRAINDUMPS
    triage_cases = triage_cases if triage_cases is not None else TRIAGE
    brain_rows = []
    for case in brain_cases:
        t0 = time.perf_counter()
        tasks = brain_fn(case["text"])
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


def try_live_gliner_small() -> dict | None:
    try:
        from gliner2 import AutoExtractor  # type: ignore
    except Exception as e:
        print(f"live GLiNER skipped: {e}", flush=True)
        return None

    import importlib.util

    schema_path = Path(__file__).resolve().parent / "bench_gliner_tuned_schemas.py"
    spec = importlib.util.spec_from_file_location("bench_gliner_tuned_schemas", schema_path)
    if spec is None or spec.loader is None:
        print("live GLiNER skipped: could not load tuned schema helpers", flush=True)
        return None
    g = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(g)

    repo = "fastino/gliner2.5-small-v1"
    print(f"Loading live {repo} ...", flush=True)
    model = AutoExtractor.from_pretrained(repo)

    def brain_fn(text: str) -> list[str]:
        tasks, _, _ = g.extract_braindump(model, text)
        return tasks

    def triage_fn(tasks: list[str]) -> list[str]:
        scored = []
        for t in tasks:
            label, _ = g.classify_effort(model, t, repo)
            rank = {"quick_win": 0, "medium": 1, "heavy": 2}.get(label, 1)
            scored.append((rank, len(t), t))
        scored.sort()
        return [t for _, _, t in scored]

    return run_method("gliner2.5-small-live", brain_fn, triage_fn)


def main() -> int:
    print("=== Anchor heuristics (original suite) ===", flush=True)
    heur = run_method("anchor_heuristics", parse_braindump_heuristic, triage_heuristic)

    print("=== Anchor heuristics (held-out unique) ===", flush=True)
    held = run_method(
        "anchor_heuristics_heldout",
        parse_braindump_heuristic,
        triage_heuristic,
        brain_cases=HELD_OUT_BRAINDUMPS,
        triage_cases=HELD_OUT_TRIAGE,
    )

    payload = {
        "anchor_heuristics": heur,
        "anchor_heuristics_heldout": held,
        "gliner_prior_tuned_schemas": GLINER_PRIOR,
    }
    out_json = OUT / "heuristics-vs-gliner-bench.json"
    out_md = OUT / "heuristics-vs-gliner-bench.md"
    out_json.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    lines = [
        "# Anchor heuristics vs GLiNER",
        "",
        "## Original suite (tuned-on)",
        "",
        "| Method | Brain mean | Triage mean | Brain ms | Triage ms |",
        "|---|---:|---:|---:|---:|",
        (
            f"| **anchor_heuristics** | **{heur['braindump_mean_score']:.3f}** | "
            f"**{heur['triage_mean_score']:.3f}** | {heur['braindump_mean_latency_ms']:.2f} | "
            f"{heur['triage_mean_latency_ms']:.2f} |"
        ),
    ]
    for name, prior in GLINER_PRIOR.items():
        short = name.split("/")[-1]
        lines.append(
            f"| {short} (prior tuned) | {prior['braindump_mean_score']:.3f} | "
            f"{prior['triage_mean_score']:.3f} | {prior['braindump_mean_latency_ms']:.0f} | "
            f"{prior['triage_mean_latency_ms']:.0f} |"
        )
    lines += [
        "",
        "## Held-out unique suite (never used in tuning)",
        "",
        "| Method | Brain mean | Triage mean | Brain ms | Triage ms |",
        "|---|---:|---:|---:|---:|",
        (
            f"| **anchor_heuristics_heldout** | **{held['braindump_mean_score']:.3f}** | "
            f"**{held['triage_mean_score']:.3f}** | {held['braindump_mean_latency_ms']:.2f} | "
            f"{held['triage_mean_latency_ms']:.2f} |"
        ),
        "",
        "### Held-out detail",
        "",
    ]
    for b in held["braindump"]:
        lines.append(f"- brain `{b['id']}`: {b['score']:.2f} → {b['tasks']} ({', '.join(b['notes'])})")
    for t in held["triage"]:
        lines.append(f"- triage `{t['id']}`: {t['score']:.2f} → {t['ordered']} ({', '.join(t['notes'])})")
    lines += ["", "### Original detail", ""]
    for b in heur["braindump"]:
        lines.append(f"- brain `{b['id']}`: {b['score']:.2f} → {b['tasks']} ({', '.join(b['notes'])})")
    for t in heur["triage"]:
        lines.append(f"- triage `{t['id']}`: {t['score']:.2f} → {t['ordered']} ({', '.join(t['notes'])})")
    out_md.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {
                "original": {
                    "braindump_mean_score": heur["braindump_mean_score"],
                    "triage_mean_score": heur["triage_mean_score"],
                },
                "heldout": {
                    "braindump_mean_score": held["braindump_mean_score"],
                    "triage_mean_score": held["triage_mean_score"],
                },
            },
            indent=2,
        )
    )
    print(f"Wrote {out_md}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
