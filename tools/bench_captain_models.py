#!/usr/bin/env python3
"""Side-by-side Captain-workflow bench: MiniCPM5 Q8 vs LFM3 Artemis Q4_K_M."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, asdict
from pathlib import Path

LLAMA_SERVER = Path(
    r"C:\Users\CT\AppData\Local\Microsoft\WinGet\Packages"
    r"\ggml.llamacpp_Microsoft.Winget.Source_8wekyb3d8bbwe\llama-server.exe"
)
MODELS_DIR = Path(r"C:\Users\CT\Downloads\anchor-bench-models")
OUT_DIR = Path(r"C:\opt\cursor\artifacts")
PORT = 8765

BREAKDOWN_SYSTEM = """Turn the user's specific task into an ordered plan they can act on.
Keep the subject, course, materials, constraints, and requested deliverable from the task.
Every step must advance THAT task. Never mix in unrelated chores, coding, or another assignment.
Start with one concrete action taking at most 2 minutes. Do not repeat the whole task as the starter.
Then follow dependencies: inspect the requirements, do a small piece of the actual work, check it, save the result.
Use observable actions and stopping points. Avoid advice such as 'stay focused', 'choose the easiest step', or 'review momentum'.
If details are missing, inspect the actual instructions first; do not invent chapters, exercise numbers, tools, or requirements.
For coursework, work through the assigned exercises or questions and check answers against the instructions.
Improve the supplied draft plan. Keep its first action exactly. Refine the remaining actions without adding unsupported subject facts or requirements.
For a large project, make the next work session achievable; do not pretend the whole project takes minutes.
Use plain language, at most 20 words per step, and no 'Step 1:' labels or placeholders.
Return ONLY a JSON object with one field, steps: an array of action strings in order.

Provide 3-5 steps."""

BRAINDUMP_SYSTEM = """Turn a chaotic brain dump into a clean, actionable list of distinct tasks. Keep each title brief.
Max 8 tasks. Remove filler words and anxiety spirals. Output ONLY valid JSON with a "tasks" array of strings."""

TRIAGE_SYSTEM = """Order tasks for someone with ADHD: quick wins first, then medium, defer the heavy ones.
Output ONLY valid JSON with an "ordered_task_titles" array of strings."""

REPLAN_SYSTEM = """Help someone get back on track after a derailed day. Recommend 1-2 tasks for today, defer the rest, kindly.
Output ONLY valid JSON with "recommended_titles" and "defer_titles" arrays of strings."""

CHAT_SYSTEM = """You are Anchor, a compassionate personal ADHD executive coach. Speak directly to the user in a warm, gentle, grounding voice (2-4 sentences max).
Validate their feeling or situation in one sentence, then give them exactly ONE tiny, frictionless 2-minute physical starter step to bypass task paralysis.
Never output meta-instructions, guidelines, system rules, thinking tags, or third-person analysis. Speak directly to the person as "you"."""

JSON_VALUE = r"""
value ::= object | array | string | number | ("true" | "false" | "null") ws
object ::= "{" ws (string ":" ws value ("," ws string ":" ws value)*)? "}" ws
array ::= "[" ws (value ("," ws value)*)? "]" ws
string ::= "\"" ([^"\\\x7F\x00-\x1F] | "\\" (["\\bfnrt] | "u" [0-9a-fA-F]{4}))* "\"" ws
number ::= ("-"? ([0-9] | [1-9] [0-9]{0,15})) ("." [0-9]+)? ([eE] [-+]? [0-9] [1-9]{0,15})? ws
ws ::= | " " | "\n" [ \t]{0,20}
"""

BREAKDOWN_GRAMMAR = f"""
root ::= breakdown
breakdown ::= "{{" ws "\\"steps\\"" ws ":" ws steps-array ws "}}"
steps-array ::= "[" ws string "," ws string ("," ws string)? ("," ws string)? ("," ws string)? ws "]"
{JSON_VALUE}
""".strip()

BRAINDUMP_GRAMMAR = f"""
root ::= brain
brain ::= "{{" ws "\\"tasks\\"" ws ":" ws tasks-array brain-tail
brain-tail ::= "," ws "\\"notes\\"" ws ":" ws string ws "}}" | ws "}}"
tasks-array ::= "[" ws string ("," ws string)? ("," ws string)? ("," ws string)? ("," ws string)? ("," ws string)? ("," ws string)? ("," ws string)? ws "]"
{JSON_VALUE}
""".strip()

TRIAGE_GRAMMAR = f"""
root ::= triage
triage ::= "{{" ws "\\"ordered_task_titles\\"" ws ":" ws triage-array triage-tail
triage-tail ::= "," ws "\\"rationale\\"" ws ":" ws string ws "}}" | ws "}}"
triage-array ::= "[" ws string ("," ws string)* ws "]"
{JSON_VALUE}
""".strip()

REPLAN_GRAMMAR = f"""
root ::= replan
replan ::= "{{" ws "\\"recommended_titles\\"" ws ":" ws rec-array ws "," ws "\\"defer_titles\\"" ws ":" ws def-array replan-tail
replan-tail ::= "," ws "\\"message\\"" ws ":" ws string ws "}}" | ws "}}"
rec-array ::= "[" ws string ("," ws string)* ws "]"
def-array ::= "[" ws (string ("," ws string)*)? ws "]"
{JSON_VALUE}
""".strip()

UNRELATED = re.compile(
    r"\b(dishes|sink|laundry|grocery|test case|unit test|pull request|commit|refactor)\b",
    re.I,
)


@dataclass
class CaseResult:
    model: str
    case_id: str
    ok_json: bool
    score: float
    latency_ms: float
    tokens_per_sec: float
    tokens_predicted: int
    notes: list[str]
    output: str


def http_json(url: str, payload: dict, timeout: float = 180.0) -> dict:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def wait_ready(port: int, timeout: float = 180.0) -> None:
    deadline = time.time() + timeout
    last_err = None
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=2) as resp:
                if resp.status == 200:
                    return
        except Exception as exc:  # noqa: BLE001
            last_err = exc
            time.sleep(1.0)
    raise RuntimeError(f"llama-server not ready: {last_err}")


def start_server(model_path: Path, *, jinja: bool) -> subprocess.Popen:
    args = [
        str(LLAMA_SERVER),
        "-m",
        str(model_path),
        "--port",
        str(PORT),
        "-c",
        "2048",
        "--parallel",
        "1",
        "-t",
        "4",
        "-tb",
        "4",
        "-ngl",
        "99",
        "--no-warmup",
    ]
    if jinja:
        args.extend(
            [
                "--jinja",
                "--chat-template-kwargs",
                '{"enable_thinking":false}',
            ]
        )
    # Hide noisy logs unless debugging
    return subprocess.Popen(
        args,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        cwd=str(model_path.parent),
    )


def stop_server(proc: subprocess.Popen | None) -> None:
    if not proc:
        return
    proc.terminate()
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()


def chat_complete(
    system: str,
    user: str,
    *,
    grammar: str | None,
    temperature: float,
    n_predict: int,
    mode: str,
) -> tuple[str, dict]:
    """mode: 'anchor-completion' (MiniCPM/ChatML) or 'chat' (LFM3 jinja)."""
    if mode == "anchor-completion":
        # Match DesktopAiEngine.formatChatPrompt: empty think block prefilled.
        prompt = (
            f"<|im_start|>system\n{system.strip()}<|im_end|>\n"
            f"<|im_start|>user\n{user.strip()}<|im_end|>\n"
            f"<|im_start|>assistant\n<think>\n\n</think>\n\n"
        )
        comp: dict = {
            "prompt": prompt,
            "n_predict": n_predict,
            "temperature": temperature,
            "stop": ["<|im_end|>", "<|endoftext|>"],
        }
        if grammar:
            comp["grammar"] = grammar
        t0 = time.perf_counter()
        raw = http_json(f"http://127.0.0.1:{PORT}/completion", comp)
        latency = (time.perf_counter() - t0) * 1000
        content = raw.get("content") or ""
        timings_raw = raw.get("timings") or {}
        return content, {
            "latency_ms": latency,
            "completion_tokens": timings_raw.get("predicted_n") or 0,
            "prompt_tokens": timings_raw.get("prompt_n") or 0,
            "tokens_per_sec": timings_raw.get("predicted_per_second") or 0.0,
        }

    payload: dict = {
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "temperature": temperature,
        "max_tokens": n_predict,
        "seed": 0,
    }
    if grammar:
        payload["grammar"] = grammar
    t0 = time.perf_counter()
    try:
        raw = http_json(f"http://127.0.0.1:{PORT}/v1/chat/completions", payload)
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        # Retry without grammar if the chat endpoint rejects it.
        if grammar and exc.code in (400, 422):
            payload.pop("grammar", None)
            raw = http_json(f"http://127.0.0.1:{PORT}/v1/chat/completions", payload)
        else:
            raise RuntimeError(f"chat failed {exc.code}: {body[:500]}") from exc
    latency = (time.perf_counter() - t0) * 1000
    message = raw["choices"][0]["message"]
    content = (message.get("content") or "").strip()
    if not content:
        content = (message.get("reasoning_content") or "").strip()
    usage = raw.get("usage") or {}
    timings = {
        "latency_ms": latency,
        "completion_tokens": usage.get("completion_tokens") or 0,
        "prompt_tokens": usage.get("prompt_tokens") or 0,
    }
    if timings["completion_tokens"] and latency > 0:
        timings["tokens_per_sec"] = timings["completion_tokens"] / (latency / 1000.0)
    else:
        timings["tokens_per_sec"] = 0.0
    return content, timings


def extract_json(text: str) -> dict | None:
    cleaned = re.sub(r"(?s)<think>.*?</think>", "", text).strip()
    if not cleaned.startswith("{"):
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start < 0 or end < 0:
            return None
        cleaned = cleaned[start : end + 1]
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        return None


def score_breakdown(obj: dict | None, first_action: str, text: str) -> tuple[float, list[str]]:
    notes: list[str] = []
    if obj is None:
        return 0.0, ["invalid_json"]
    steps = obj.get("steps")
    if not isinstance(steps, list) or not steps:
        return 0.1, ["missing_steps"]
    score = 0.3
    notes.append(f"n_steps={len(steps)}")
    if 3 <= len(steps) <= 5:
        score += 0.2
    else:
        notes.append("step_count_out_of_range")
    if isinstance(steps[0], str) and steps[0].strip() == first_action.strip():
        score += 0.25
    else:
        notes.append("first_action_changed")
    joined = " | ".join(str(s) for s in steps)
    if UNRELATED.search(joined):
        score -= 0.25
        notes.append("unrelated_chore_or_coding_leak")
    else:
        score += 0.15
    if any(len(str(s).split()) > 24 for s in steps):
        score -= 0.05
        notes.append("verbose_step")
    else:
        score += 0.1
    # soft relevance: task keywords
    if "essay" in text.lower() or "outline" in joined.lower() or "prompt" in joined.lower():
        score += 0.05
    return max(0.0, min(1.0, score)), notes


def score_braindump(obj: dict | None) -> tuple[float, list[str]]:
    notes: list[str] = []
    if obj is None:
        return 0.0, ["invalid_json"]
    tasks = obj.get("tasks")
    if not isinstance(tasks, list) or not tasks:
        return 0.1, ["missing_tasks"]
    score = 0.4
    if 2 <= len(tasks) <= 8:
        score += 0.3
    else:
        notes.append("task_count_odd")
    if all(isinstance(t, str) and 2 <= len(t.split()) <= 10 for t in tasks):
        score += 0.3
    else:
        notes.append("titles_too_wordy_or_empty")
    return min(1.0, score), notes


def score_triage(obj: dict | None, expected: set[str]) -> tuple[float, list[str]]:
    notes: list[str] = []
    if obj is None:
        return 0.0, ["invalid_json"]
    ordered = obj.get("ordered_task_titles")
    if not isinstance(ordered, list) or not ordered:
        return 0.1, ["missing_ordered"]
    score = 0.4
    got = [str(x) for x in ordered]
    if set(got) >= expected or set(got) == expected:
        score += 0.3
    else:
        notes.append("missing_or_extra_titles")
    # quick win first heuristic: email / 5-minute style first
    if got and re.search(r"email|reply|5.?min|quick", got[0], re.I):
        score += 0.3
        notes.append("quick_win_first")
    else:
        notes.append("quick_win_not_first")
    return min(1.0, score), notes


def score_replan(obj: dict | None) -> tuple[float, list[str]]:
    notes: list[str] = []
    if obj is None:
        return 0.0, ["invalid_json"]
    rec = obj.get("recommended_titles")
    defer = obj.get("defer_titles")
    if not isinstance(rec, list) or not isinstance(defer, list):
        return 0.1, ["bad_shape"]
    score = 0.4
    if 1 <= len(rec) <= 2:
        score += 0.3
    else:
        notes.append("recommend_count")
    if len(defer) >= 1:
        score += 0.3
    else:
        notes.append("no_deferrals")
    return min(1.0, score), notes


def score_chat(text: str) -> tuple[float, list[str]]:
    notes: list[str] = []
    cleaned = re.sub(r"(?s)<think>.*?</think>", "", text).strip()
    if not cleaned:
        return 0.0, ["empty"]
    score = 0.3
    sentences = [s for s in re.split(r"[.!?]\s+", cleaned) if s.strip()]
    if 1 <= len(sentences) <= 5:
        score += 0.2
    if re.search(r"\byou\b", cleaned, re.I):
        score += 0.2
    else:
        notes.append("not_second_person")
    if re.search(r"\b(open|write|set|put|stand|sit|pick|start|take)\b", cleaned, re.I):
        score += 0.3
        notes.append("has_starter_verb")
    else:
        notes.append("no_clear_starter")
    if "system" in cleaned.lower() or "<|" in cleaned:
        score -= 0.3
        notes.append("meta_leak")
    return max(0.0, min(1.0, score)), notes


CASES = [
    {
        "id": "breakdown_essay",
        "kind": "breakdown",
        "system": BREAKDOWN_SYSTEM,
        "first": "Open the essay prompt PDF",
        "user": (
            'Task: Write a 5-page history essay on the Silk Road for HIST 210, due Friday\n'
            'Draft plan: ["Open the essay prompt PDF", '
            '"Skim required sources list", "Draft a one-paragraph thesis", '
            '"Outline three body sections", "Write the introduction draft"]\n'
            "Improve this plan for this task, keeping the first action exactly."
        ),
        "grammar": BREAKDOWN_GRAMMAR,
        "temperature": 0.2,
        "n_predict": 512,
    },
    {
        "id": "breakdown_leak_trap",
        "kind": "breakdown",
        "system": BREAKDOWN_SYSTEM,
        "first": "Open the assignment PDF",
        "user": (
            'Task: Complete written language worksheet exercises 1-8\n'
            'Draft plan: ["Open the assignment PDF", '
            '"Read exercise 1 instructions", "Answer exercise 1", '
            '"Check answers against rubric", "Save the worksheet"]\n'
            "Improve this plan for this task, keeping the first action exactly."
        ),
        "grammar": BREAKDOWN_GRAMMAR,
        "temperature": 0.2,
        "n_predict": 512,
    },
    {
        "id": "braindump",
        "kind": "braindump",
        "system": BRAINDUMP_SYSTEM,
        "user": (
            "Parse brain dump:\n"
            "ugh I still need to email my TA about extension, finish chem lab report, "
            "buy binders, and also maybe clean my desk but idk, and study for calc midterm somehow"
        ),
        "grammar": BRAINDUMP_GRAMMAR,
        "temperature": 0.2,
        "n_predict": 256,
    },
    {
        "id": "triage",
        "kind": "triage",
        "system": TRIAGE_SYSTEM,
        "user": (
            "Order these tasks:\n"
            "- Draft 10-page research paper\n"
            "- Reply to TA email (5 min)\n"
            "- Review 2 lecture slides\n"
            "- Start group project outline"
        ),
        "grammar": TRIAGE_GRAMMAR,
        "temperature": 0.2,
        "n_predict": 256,
        "expected": {
            "Draft 10-page research paper",
            "Reply to TA email (5 min)",
            "Review 2 lecture slides",
            "Start group project outline",
        },
    },
    {
        "id": "replan",
        "kind": "replan",
        "system": REPLAN_SYSTEM,
        "user": (
            "I got derailed after lunch. Still open: laundry metaphor no — "
            "tasks: finish lab report, reply to advisor, start reading chapter 6, plan weekend trip."
        ),
        "grammar": REPLAN_GRAMMAR,
        "temperature": 0.2,
        "n_predict": 256,
    },
    {
        "id": "chat_paralysis",
        "kind": "chat",
        "system": CHAT_SYSTEM,
        "user": "I have been staring at my blank essay doc for an hour and cannot start.",
        "grammar": None,
        "temperature": 0.4,
        "n_predict": 160,
    },
]


def run_model(model_name: str, model_path: Path, *, jinja: bool, mode: str) -> list[CaseResult]:
    print(f"\n=== Starting {model_name} ({mode}) ===", flush=True)
    proc = start_server(model_path, jinja=jinja)
    results: list[CaseResult] = []
    try:
        wait_ready(PORT, timeout=240)
        print(f"{model_name} ready", flush=True)
        for case in CASES:
            print(f"  case {case['id']}...", flush=True)
            try:
                content, timings = chat_complete(
                    case["system"],
                    case["user"],
                    grammar=case.get("grammar"),
                    temperature=case["temperature"],
                    n_predict=case["n_predict"],
                    mode=mode,
                )
                obj = extract_json(content) if case["kind"] != "chat" else None
                if case["kind"] == "breakdown":
                    score, notes = score_breakdown(obj, case["first"], case["user"])
                    ok_json = obj is not None
                elif case["kind"] == "braindump":
                    score, notes = score_braindump(obj)
                    ok_json = obj is not None
                elif case["kind"] == "triage":
                    score, notes = score_triage(obj, case["expected"])
                    ok_json = obj is not None
                elif case["kind"] == "replan":
                    score, notes = score_replan(obj)
                    ok_json = obj is not None
                else:
                    score, notes = score_chat(content)
                    ok_json = bool(content.strip())
                results.append(
                    CaseResult(
                        model=model_name,
                        case_id=case["id"],
                        ok_json=ok_json,
                        score=score,
                        latency_ms=float(timings.get("latency_ms") or 0),
                        tokens_per_sec=float(timings.get("tokens_per_sec") or 0),
                        tokens_predicted=int(timings.get("completion_tokens") or 0),
                        notes=notes,
                        output=content[:1200],
                    )
                )
            except Exception as exc:  # noqa: BLE001
                results.append(
                    CaseResult(
                        model=model_name,
                        case_id=case["id"],
                        ok_json=False,
                        score=0.0,
                        latency_ms=0.0,
                        tokens_per_sec=0.0,
                        tokens_predicted=0,
                        notes=[f"error:{exc}"],
                        output="",
                    )
                )
    finally:
        stop_server(proc)
        time.sleep(2)
    return results


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    models = [
        (
            "minicpm5-q8",
            MODELS_DIR / "MiniCPM5-1B-Claude-Opus-Fable5-Thinking-Q8_0.gguf",
            False,
            "anchor-completion",
        ),
        (
            "lfm3-artemis-q4",
            MODELS_DIR / "LFM3-1.7B-Artemis-Q4_K_M.gguf",
            True,
            "chat",
        ),
    ]
    for _, path, _, _ in models:
        if not path.exists():
            print(f"missing model: {path}", file=sys.stderr)
            return 1
    if not LLAMA_SERVER.exists():
        print(f"missing llama-server: {LLAMA_SERVER}", file=sys.stderr)
        return 1

    all_results: list[CaseResult] = []
    for name, path, jinja, mode in models:
        all_results.extend(run_model(name, path, jinja=jinja, mode=mode))

    summary = {}
    for name, _, _, _ in models:
        subset = [r for r in all_results if r.model == name]
        summary[name] = {
            "mean_score": round(sum(r.score for r in subset) / max(len(subset), 1), 3),
            "json_ok": sum(1 for r in subset if r.ok_json),
            "cases": len(subset),
            "mean_latency_ms": round(sum(r.latency_ms for r in subset) / max(len(subset), 1), 1),
            "mean_tps": round(sum(r.tokens_per_sec for r in subset) / max(len(subset), 1), 2),
        }

    payload = {
        "summary": summary,
        "results": [asdict(r) for r in all_results],
        "method": {
            "prompts": "Anchor DesktopAiEngine Captain workflows",
            "context": 2048,
            "seed": 0,
            "llama_server": str(LLAMA_SERVER),
            "note": "Heuristic rubric for Anchor product fit, not HF tool-use panel.",
        },
    }
    out_json = OUT_DIR / "captain-model-bench.json"
    out_md = OUT_DIR / "captain-model-bench.md"
    out_json.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    lines = [
        "# Captain model bench: MiniCPM5 Q8 vs LFM3 Artemis Q4",
        "",
        "## Summary",
        "",
        "| Model | Mean score | JSON OK | Mean latency (ms) | Mean tok/s |",
        "|---|---:|---:|---:|---:|",
    ]
    for name, _, _, _ in models:
        s = summary[name]
        lines.append(
            f"| {name} | {s['mean_score']:.3f} | {s['json_ok']}/{s['cases']} | "
            f"{s['mean_latency_ms']:.0f} | {s['mean_tps']:.1f} |"
        )
    lines.extend(["", "## Per-case", ""])
    for case in CASES:
        lines.append(f"### {case['id']}")
        for name, _, _, _ in models:
            r = next(x for x in all_results if x.model == name and x.case_id == case["id"])
            lines.append(
                f"- **{name}**: score={r.score:.2f}, json={r.ok_json}, "
                f"{r.latency_ms:.0f} ms, {r.tokens_per_sec:.1f} t/s — {', '.join(r.notes) or 'ok'}"
            )
            preview = r.output.replace("\n", " ")[:220]
            lines.append(f"  - `{preview}`")
        lines.append("")
    winner = max(summary.items(), key=lambda kv: (kv[1]["mean_score"], -kv[1]["mean_latency_ms"]))[0]
    lines.extend(
        [
            "## Verdict",
            "",
            f"Higher product-fit score: **{winner}**.",
            "Scores use Anchor Captain prompts + JSON/GBNF where applicable; treat as a directional spike, not a full eval.",
            "",
        ]
    )
    out_md.write_text("\n".join(lines), encoding="utf-8")
    print("\n" + "\n".join(lines))
    print(f"\nWrote {out_json}")
    print(f"Wrote {out_md}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
