#!/usr/bin/env python3
"""Spike: Laya decision model for Anchor triage + replan (no text generation)."""

from __future__ import annotations

import json
import re
import time
from pathlib import Path

OUT = Path(r"C:\opt\cursor\artifacts")
OUT.mkdir(parents=True, exist_ok=True)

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

REPLAN = [
    {
        "id": "replan_travel",
        "tasks": [
            "pack overnight bag for conference",
            "email advisor the abstract",
            "finish problem set 4",
            "buy train ticket",
        ],
        "context": (
            "Day fell apart after a long meeting. Student needs to pick 1-2 tasks for today "
            "and defer the rest."
        ),
    },
    {
        "id": "replan_derailed",
        "tasks": [
            "finish lab report",
            "reply to advisor",
            "start reading chapter 6",
            "plan weekend trip",
        ],
        "context": "I got derailed after lunch and need to get back on track today.",
    },
]

EFFORT_Q = {
    "effort": {
        "type": "choice",
        "instructions": (
            "For an ADHD student planner, how heavy is this single task right now? "
            "quick_win = can finish in a few minutes; medium = a focused work block; "
            "heavy = large project or deep work."
        ),
        "criteria": {
            "quick_win": "2-15 minute actions: emails, confirmations, short replies, tiny chores",
            "medium": "one sitting of focused work: annotate papers, build slides, short outlines",
            "heavy": "large projects: multi-page papers, grants, long problem sets, deep research",
        },
    }
}

TODAY_Q = {
    "do_today": {
        "type": "noul",
        "instructions": (
            "Should this task be done today as one of at most two priorities after a derailed day? "
            "Prefer urgent communication and packing/travel blockers over optional leisure planning."
        ),
    }
}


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


def score_replan(recommended: list[str], defer: list[str]) -> tuple[float, list[str]]:
    notes: list[str] = []
    score = 0.4
    if 1 <= len(recommended) <= 2:
        score += 0.3
    else:
        notes.append(f"recommend_count={len(recommended)}")
    if len(defer) >= 1:
        score += 0.3
    else:
        notes.append("no_deferrals")
    return min(1.0, score), notes


def choice_of(answer: dict) -> str | None:
    if not isinstance(answer, dict):
        return None
    return answer.get("choice") or answer.get("value")


def noul_prob(answer: dict) -> float:
    if not isinstance(answer, dict):
        return 0.0
    # noul is P(yes)
    for key in ("noul", "probability", "p", "score"):
        if key in answer and isinstance(answer[key], (int, float)):
            return float(answer[key])
    return 0.0


def main() -> int:
    print("Loading Laya Router...", flush=True)
    t0 = time.perf_counter()
    from laya import Router

    # Prefer classic encoder checkpoint for local CPU spike; vegaml path may pull larger readers.
    try:
        from laya import Agent

        agent = Agent("convaiinnovations/laya", vegaml=False)
        predict = agent.predict
        backend = "laya.Agent(convaiinnovations/laya, vegaml=False)"
    except Exception as exc:  # noqa: BLE001
        print(f"Agent path failed ({exc}); falling back to Router()", flush=True)
        router = Router()
        predict = router.predict
        backend = "laya.Router()"
    load_ms = (time.perf_counter() - t0) * 1000
    print(f"backend={backend} load_ms={load_ms:.0f}", flush=True)

    # Warmup
    _ = predict("Reply to a 2-minute email.", EFFORT_Q)

    triage_rows = []
    for case in TRIAGE:
        ranked = []
        total_ms = 0.0
        labels = {}
        for task in case["tasks"]:
            t1 = time.perf_counter()
            result = predict(task, EFFORT_Q)
            total_ms += (time.perf_counter() - t1) * 1000
            ans = (result.get("answers") or {}).get("effort") or {}
            label = choice_of(ans) or "medium"
            labels[task] = {"label": label, "raw": ans, "route": (result.get("routing") or {})}
            rank = {"quick_win": 0, "medium": 1, "heavy": 2}.get(str(label), 1)
            ranked.append((rank, task))
        ranked.sort(key=lambda x: x[0])
        ordered = [t for _, t in ranked]
        score, notes = score_triage(ordered, case)
        triage_rows.append(
            {
                "id": case["id"],
                "latency_ms": round(total_ms, 1),
                "ordered": ordered,
                "labels": {k: v["label"] for k, v in labels.items()},
                "details": labels,
                "score": round(score, 3),
                "notes": notes,
            }
        )
        print(f"triage {case['id']}: {total_ms:.0f} ms score={score:.2f} {ordered}", flush=True)

    replan_rows = []
    for case in REPLAN:
        scored = []
        total_ms = 0.0
        for task in case["tasks"]:
            state = f"{case['context']}\nTask candidate: {task}"
            t1 = time.perf_counter()
            result = predict(state, TODAY_Q)
            total_ms += (time.perf_counter() - t1) * 1000
            ans = (result.get("answers") or {}).get("do_today") or {}
            p = noul_prob(ans)
            scored.append((p, task, ans))
        scored.sort(key=lambda x: x[0], reverse=True)
        # Pick top 1-2 with p>=0.5 if possible, else top 1
        recommended = [t for p, t, _ in scored if p >= 0.5][:2]
        if not recommended:
            recommended = [scored[0][1]]
        if len(recommended) == 1 and len(scored) > 1 and scored[1][0] >= 0.45:
            recommended.append(scored[1][1])
        defer = [t for _, t, _ in scored if t not in recommended]
        score, notes = score_replan(recommended, defer)
        replan_rows.append(
            {
                "id": case["id"],
                "latency_ms": round(total_ms, 1),
                "recommended": recommended,
                "defer": defer,
                "probs": {t: round(p, 3) for p, t, _ in scored},
                "score": round(score, 3),
                "notes": notes,
            }
        )
        print(
            f"replan {case['id']}: {total_ms:.0f} ms score={score:.2f} rec={recommended} defer={defer}",
            flush=True,
        )

    summary = {
        "backend": backend,
        "load_ms": round(load_ms, 1),
        "triage_mean_score": round(sum(r["score"] for r in triage_rows) / len(triage_rows), 3),
        "triage_mean_latency_ms": round(sum(r["latency_ms"] for r in triage_rows) / len(triage_rows), 1),
        "replan_mean_score": round(sum(r["score"] for r in replan_rows) / len(replan_rows), 3),
        "replan_mean_latency_ms": round(sum(r["latency_ms"] for r in replan_rows) / len(replan_rows), 1),
        "gguf_note": "ggml-org/Laya-GGUF Q8 downloaded for llama.cpp /v1/systemone; this spike uses Python laya Agent/Router.",
        "compare": {
            "gliner_triage_ms": 338,
            "gliner_triage_score": 0.85,
            "minicpm_triage_ms": 6000,
            "lfm3_triage_ms": 12000,
        },
    }
    payload = {"summary": summary, "triage": triage_rows, "replan": replan_rows}
    (OUT / "laya-spike.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    lines = [
        "# Laya decision-model spike",
        "",
        f"- Backend: `{backend}`",
        f"- Load: {summary['load_ms']:.0f} ms",
        f"- Triage: **{summary['triage_mean_score']:.3f}** @ **{summary['triage_mean_latency_ms']:.0f} ms**",
        f"- Replan: **{summary['replan_mean_score']:.3f}** @ **{summary['replan_mean_latency_ms']:.0f} ms**",
        "",
        "## Triage",
        "",
    ]
    for r in triage_rows:
        lines.append(
            f"- **{r['id']}**: score={r['score']:.2f}, {r['latency_ms']:.0f} ms — {r['ordered']} ({r['notes']})"
        )
    lines += ["", "## Replan", ""]
    for r in replan_rows:
        lines.append(
            f"- **{r['id']}**: score={r['score']:.2f}, {r['latency_ms']:.0f} ms — "
            f"today={r['recommended']} defer={r['defer']} probs={r['probs']}"
        )
    lines += [
        "",
        "## Read",
        "",
        "Laya is a non-generative decision model (choice/score/noul), not a chat LLM. "
        "Fit for triage/replan; not for brain-dump title generation or coaching chat.",
        "",
    ]
    (OUT / "laya-spike.md").write_text("\n".join(lines), encoding="utf-8")
    print("\n" + "\n".join(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
