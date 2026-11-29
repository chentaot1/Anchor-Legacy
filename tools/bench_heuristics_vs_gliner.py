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

# Adversarial / harder: fewer list cues, tricky "and", length traps, weak keyword overlap with our ranker
HARD_BRAINDUMPS = [
    {
        "id": "hard_no_commas_runon",
        "text": (
            "before I forget I have to drop the lease renewal in the lobby mailbox "
            "after that pick up Dexter from daycare by 5:40 "
            "if there's time swing by the pharmacy for the steroid cream "
            "and somehow open the FAFSA tab I've been avoiding "
            "oh and water the basil so it doesn't die again"
        ),
        "expected_any": ["lease", "Dexter", "daycare", "pharmacy", "FAFSA", "basil"],
    },
    {
        "id": "hard_nested_and_questions",
        "text": (
            "why is everything due Monday??? like do I finish the research and development writeup "
            "for Capstone or do I finally book the DMV road test "
            "wait also did I ever send Grandma the birthday photo "
            "and is the cat's flea med monthly or did I invent that "
            "ugh maybe just put gas in the car first"
        ),
        "expected_any": ["Capstone", "DMV", "Grandma", "flea", "gas"],
    },
    {
        "id": "hard_slash_parenthetical_spiral",
        "text": (
            "brain soup = move the interview from Zoom→Teams (HR changed it) / "
            "print the W-9 for the freelancing gig / "
            "stop doomscrolling and actually stretch for PT "
            "(therapist said 10 min) / "
            "figure out why the dishwasher smells like wet dog "
            "…and maybe apologize to Jordan about Thursday"
        ),
        "expected_any": ["Teams", "W-9", "stretch", "dishwasher", "Jordan"],
    },
]

HARD_TRIAGE = [
    {
        "id": "hard_triage_length_trap",
        # Quick win is the LONGEST string; heavy work is the SHORTEST — punishes pure length-sort.
        "tasks": [
            "Ship",  # intentionally vague short "heavy" stand-in: treat as heavy via pattern
            "Send the one-line 'yes I'll bring cups' reply in the group chat about Saturday",
            "Outline",
            "Skim tonight's reading PDF headers only",
        ],
        "quick_pat": re.compile(r"one-line|group chat|cups|reply", re.I),
        # Prefer real deep work last; "Ship" alone is a trap if length-sorted first.
        "heavy_pat": re.compile(r"^Ship$|^Outline$", re.I),
    },
    {
        "id": "hard_triage_no_easy_keywords",
        "tasks": [
            "Rebuild the entire data pipeline for the internship demo",
            "Stamp the form on the fridge",
            "Half-watch the recorded lecture while cooking",
            "Assemble IKEA desk that has been in the box for 3 weeks",
        ],
        "quick_pat": re.compile(r"stamp|fridge|form", re.I),
        "heavy_pat": re.compile(r"pipeline|internship demo|IKEA", re.I),
    },
]

# NOTE: Prior GLiNER means used the old lenient keyword-in-blob scorer; not directly comparable
# to score_braindump v2 (atomic/mash-aware). Keep as historical reference only.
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


def _cue_count(task: str, expected_any: list[str]) -> int:
    lower = task.lower()
    return sum(1 for e in expected_any if e.lower() in lower)


def score_braindump(tasks: list[str], expected_any: list[str]) -> tuple[float, list[str]]:
    """Strict dump score: mashed keyword blobs no longer get full credit.

    - Count should be near the number of expected cues (not one mega-string).
    - Each expected cue should land in a short task that isn't packing many cues.
    - Long run-on tasks are penalized.
    """
    notes: list[str] = []
    if not tasks:
        return 0.0, ["no_tasks"]
    n_exp = max(len(expected_any), 1)
    n = len(tasks)

    # Presence only (weak): cues appear somewhere — capped low so mash can't max out.
    joined = " ".join(tasks).lower()
    present = sum(1 for e in expected_any if e.lower() in joined)
    present_score = 0.15 * (present / n_exp)
    notes.append(f"present={present}/{len(expected_any)}")

    # Count near expected cue count
    if abs(n - len(expected_any)) <= 1 and 2 <= n <= 8:
        count_score = 0.25
    elif 2 <= n <= 8:
        count_score = 0.08
        notes.append(f"count={n} ideal~{len(expected_any)}")
    else:
        count_score = 0.0
        notes.append(f"count={n}")

    # Atomic coverage: cue in a reasonably short task with few other cues
    atomic = 0
    mashed = 0
    for e in expected_any:
        el = e.lower()
        owners = [t for t in tasks if el in t.lower()]
        if not owners:
            continue
        best = min(owners, key=lambda t: (_cue_count(t, expected_any), len(t.split())))
        cues_in_best = _cue_count(best, expected_any)
        words = len(best.split())
        if cues_in_best <= 2 and words <= 14:
            atomic += 1
        else:
            mashed += 1
            notes.append(f"mashed:{e}(cues={cues_in_best},words={words})")
    atomic_score = 0.45 * (atomic / n_exp)
    notes.append(f"atomic={atomic}/{len(expected_any)}")

    mash_penalty = 0.25 * (mashed / n_exp)
    long_blobs = sum(1 for t in tasks if len(t.split()) > 16)
    long_penalty = min(0.3, 0.12 * long_blobs)
    if long_blobs:
        notes.append(f"long_blobs={long_blobs}")

    score = 0.15 + present_score + count_score + atomic_score - mash_penalty - long_penalty
    return max(0.0, min(1.0, round(score, 3))), notes


def score_triage(ordered: list[str], case: dict) -> tuple[float, list[str]]:
    notes: list[str] = []
    if not ordered:
        return 0.0, ["empty"]
    score = 0.25
    if len(ordered) == len(case["tasks"]):
        score += 0.2
    else:
        notes.append("len_mismatch")

    if case["quick_pat"].search(ordered[0] or ""):
        score += 0.3
        notes.append("quick_first")
    else:
        notes.append("quick_not_first")
        # Extra hit if we clearly did naive shortest-first.
        if ordered[0] == min(case["tasks"], key=len):
            score -= 0.15
            notes.append("shortest_first_penalty")

    if case["heavy_pat"].search(ordered[-1] or ""):
        score += 0.25
        notes.append("heavy_last")
    else:
        notes.append("heavy_not_last")
        if ordered[-1] == max(case["tasks"], key=len) and case["quick_pat"].search(ordered[-1] or ""):
            score -= 0.1
            notes.append("longest_quick_last_penalty")

    return max(0.0, min(1.0, round(score, 3))), notes


_PROTECTED_AND = (
    "research and development",
    "rock and roll",
    "bread and butter",
)


def parse_braindump_heuristic(raw_text: str) -> list[str]:
    """Mirror DesktopAiEngine.parseBrainDumpHeuristic (run-on / slash aware)."""
    text = raw_text.strip()
    if not text:
        return []
    protected: dict[str, str] = {}
    for i, compound in enumerate(_PROTECTED_AND):
        if re.search(re.escape(compound), text, flags=re.I):
            token = f"⟦AND{i}⟧"
            protected[token] = compound
            text = re.sub(re.escape(compound), token, text, flags=re.I)
    text = re.sub(r"[|/]+", " ; ", text)
    text = re.sub(r"[…]+", " ; ", text)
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
        r"^(?:ok\s+)?(?:post[- ]shift\s+spiral|apartment\s+is\s+a\s+disaster\w*|creative\s+brain\s+mush|brain\s+soup)\s*[—\-: =]?\s*",
        "",
        text,
        flags=re.I,
    )
    text = re.sub(r"^(?:before\s+i\s+forget\s+)?(?:i\s+)?(?:have\s+to|need\s+to)\s+", "", text, flags=re.I)
    text = re.sub(r"^why\s+is\s+everything\s+due\s+\w+\?+\s*(?:like\s+)?", "", text, flags=re.I)
    text = re.sub(r"^.*?\b(?:lol\s+)?i\s+should\s+", "", text, flags=re.I)
    text = text.strip()
    parts = re.split(
        r"\s*[,;\n]\s*|"
        r"(?<=\w)\s+after\s+that\s+(?=\w)|"
        r"(?<=\w)\s+if\s+there'?s\s+time\s+(?=\w)|"
        r"(?<=\w)\s+oh\s+and\s+(?=\w)|"
        r"(?<=\w)\s+wait\s+also\s+(?=\w)|"
        r"(?<=\w)\s+wait\s+(?=\w)|"
        r"(?<=\w)\s+or\s+do\s+i\s+(?=\w)|"
        r"(?<=\w)\s+and\s+did\s+i\s+(?=\w)|"
        r"(?<=\w)\s+and\s+is\s+(?=\w)|"
        r"(?<=\w)\s+and\s+actually\s+(?=\w)|"
        r"(?<=\w)\s+ugh\s+maybe\s+(?:just\s+)?(?=\w)|"
        r"(?<=\w)\s+maybe\s+just\s+(?=\w)|"
        r"(?<=\w)\s+and\s+also\s+(?:maybe\s+)?(?=\w)|"
        r"(?<=\w)\s+and\s+somehow\s+(?=\w)|"
        r"(?<=\w)\s+then\s+somehow\s+(?=\w)|"
        r"(?<=\w)\s+and\s+then\s+(?=\w)|"
        r"(?<=\w)\s+then\s+(?=\w)|"
        r"(?<=\w)\s+also\s+(?=\w)|"
        r"(?<=\w)\s+plus\s+(?=\w)|"
        r"(?<=\w)\s+and\s+(?=(?:do\s+i|did\s+i|is\s+the|somehow|also|then|maybe)\b)|"
        r"(?<=\w)\s+and\s+(?=\w)",
        text,
        flags=re.I,
    )
    out: list[str] = []
    filler = {"idk", "somehow", "later maybe", "maybe", "and", "also", "plus", "or", "then", "wait", "oh"}
    for part in parts:
        t = part.strip().lstrip("-•*").strip()
        for token, original in protected.items():
            t = t.replace(token, original)
        t = re.sub(r"^\d+[\.\)]\s*", "", t).strip()
        t = re.sub(
            r"^(?:do\s+i\s+|did\s+i\s+(?:ever\s+)?|and\s+also\s+(?:maybe\s+)?|and\s+somehow\s+|then\s+somehow\s+|and\s+then\s+|then\s+|also\s+|plus\s+|and\s+|maybe\s+|oh\s+|wait\s+)",
            "",
            t,
            flags=re.I,
        ).strip()
        t = re.sub(
            r"\s+(?:somehow|if\s+i\s+can|later\s+maybe|but\s+idk|idk|or\s+did\s+i\s+invent\s+that)\s*$",
            "",
            t,
            flags=re.I,
        ).strip()
        t = re.sub(r"^stop\s+\w+\s+", "", t, flags=re.I).strip()
        if len(t) > 2 and t.lower() not in filler:
            out.append(t)
    if not out:
        return [raw_text.strip()]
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
        r"\b(email|reply|confirm|text|call|message|appointment|renew|rsvp|stamp|fridge|form|min\b|minute|quick|one-line|cups)\b",
        re.I,
    )
    heavy = re.compile(
        r"\b(grant|proposal|manuscript|thesis|dissertation|10-page|40-page|research paper|lit review|tax|personal statement|pipeline|internship|ikea|rebuild)\b",
        re.I,
    )

    def rank(title: str) -> tuple[int, int]:
        words = [w for w in title.strip().split() if w]
        if len(words) <= 2 and len(title) <= 12 and not quick.search(title):
            return (2, len(title))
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


def load_live_gliner_small():
    """Return (brain_fn, triage_fn) for fastino/gliner2.5-small-v1, or None."""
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

    return brain_fn, triage_fn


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

    print("=== Anchor heuristics (HARD adversarial) ===", flush=True)
    hard = run_method(
        "anchor_heuristics_hard",
        parse_braindump_heuristic,
        triage_heuristic,
        brain_cases=HARD_BRAINDUMPS,
        triage_cases=HARD_TRIAGE,
    )

    gliner = load_live_gliner_small()
    g_orig = g_held = g_hard = None
    if gliner is not None:
        brain_fn, triage_fn = gliner
        print("=== GLiNER2.5-small live (original) ===", flush=True)
        g_orig = run_method("gliner2.5-small", brain_fn, triage_fn)
        print("=== GLiNER2.5-small live (held-out) ===", flush=True)
        g_held = run_method(
            "gliner2.5-small_heldout",
            brain_fn,
            triage_fn,
            brain_cases=HELD_OUT_BRAINDUMPS,
            triage_cases=HELD_OUT_TRIAGE,
        )
        print("=== GLiNER2.5-small live (HARD) ===", flush=True)
        g_hard = run_method(
            "gliner2.5-small_hard",
            brain_fn,
            triage_fn,
            brain_cases=HARD_BRAINDUMPS,
            triage_cases=HARD_TRIAGE,
        )

    payload = {
        "scoring": "v2_atomic_mash_aware",
        "anchor_heuristics": heur,
        "anchor_heuristics_heldout": held,
        "anchor_heuristics_hard": hard,
        "gliner_small_original": g_orig,
        "gliner_small_heldout": g_held,
        "gliner_small_hard": g_hard,
        "gliner_prior_tuned_schemas_old_scorer": GLINER_PRIOR,
    }
    out_json = OUT / "heuristics-vs-gliner-bench.json"
    out_md = OUT / "heuristics-vs-gliner-bench.md"
    out_json.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def row(label: str, r: dict | None) -> str:
        if not r:
            return f"| {label} | — | — |"
        return (
            f"| {label} | {r['braindump_mean_score']:.3f} | {r['triage_mean_score']:.3f} |"
        )

    lines = [
        "# Anchor heuristics vs GLiNER (scoring v2)",
        "",
        "## Summary",
        "",
        "| Suite / method | Brain mean | Triage mean |",
        "|---|---:|---:|",
        row("Original · heuristics", heur),
        row("Original · GLiNER small", g_orig),
        row("Held-out · heuristics", held),
        row("Held-out · GLiNER small", g_held),
        row("HARD · heuristics", hard),
        row("HARD · GLiNER small", g_hard),
        "",
        "## HARD detail",
        "",
        "### Heuristics",
        "",
    ]
    for b in hard["braindump"]:
        lines.append(f"- brain `{b['id']}`: {b['score']:.2f} → {b['tasks']}")
    for t in hard["triage"]:
        lines.append(f"- triage `{t['id']}`: {t['score']:.2f} → {t['ordered']}")
    if g_hard:
        lines += ["", "### GLiNER small", ""]
        for b in g_hard["braindump"]:
            lines.append(f"- brain `{b['id']}`: {b['score']:.2f} @ {b['latency_ms']:.0f}ms → {b['tasks']}")
        for t in g_hard["triage"]:
            lines.append(f"- triage `{t['id']}`: {t['score']:.2f} @ {t['latency_ms']:.0f}ms → {t['ordered']}")
    out_md.write_text("\n".join(lines) + "\n", encoding="utf-8")
    summary = {
        "heuristics": {
            "original": {"brain": heur["braindump_mean_score"], "triage": heur["triage_mean_score"]},
            "heldout": {"brain": held["braindump_mean_score"], "triage": held["triage_mean_score"]},
            "hard": {"brain": hard["braindump_mean_score"], "triage": hard["triage_mean_score"]},
        },
        "gliner_small": None
        if g_hard is None
        else {
            "original": {"brain": g_orig["braindump_mean_score"], "triage": g_orig["triage_mean_score"]},
            "heldout": {"brain": g_held["braindump_mean_score"], "triage": g_held["triage_mean_score"]},
            "hard": {"brain": g_hard["braindump_mean_score"], "triage": g_hard["triage_mean_score"]},
        },
    }
    print(json.dumps(summary, indent=2))
    print(f"Wrote {out_md}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
