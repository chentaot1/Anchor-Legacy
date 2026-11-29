#!/usr/bin/env python3
"""Held-out Captain cases: MiniCPM5 Q8 vs tuned LFM3 Artemis Q4 (fresh problems)."""

from __future__ import annotations

import json
import re
import subprocess
import time
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass
from pathlib import Path

LLAMA_SERVER = Path(
    r"C:\Users\CT\AppData\Local\Microsoft\WinGet\Packages"
    r"\ggml.llamacpp_Microsoft.Winget.Source_8wekyb3d8bbwe\llama-server.exe"
)
MODELS_DIR = Path(r"C:\Users\CT\Downloads\anchor-bench-models")
OUT_DIR = Path(r"C:\opt\cursor\artifacts")
PORT = 8765

# --- Prompt stacks ---

MINI_BREAKDOWN = """Turn the user's specific task into an ordered plan they can act on.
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

LFM_BREAKDOWN = """You improve a draft plan for ONE user task.

Hard rules:
1) steps[0] MUST equal the draft's first string EXACTLY (same characters). Never extend it with "and ...".
2) Later steps advance that same task only. No chores, coding, other assignments, or pep talk.
3) At most 20 words per step. Prefer 6-12 words. Observable actions only.
4) Output ONLY compact JSON: {"steps":["first","second","third"]} with 3-5 strings. No markdown. No commentary.
5) Do not invent requirements, chapters, tools, or exercise numbers missing from the task/draft.

Bad steps[0]: "Open the lab PDF and find the rubric."
Good steps[0]: "Open the lab PDF"
"""

MINI_BRAINDUMP = """Turn a chaotic brain dump into a clean, actionable list of distinct tasks. Keep each title brief.
Max 8 tasks. Remove filler words and anxiety spirals. Output ONLY valid JSON with a "tasks" array of strings."""

LFM_BRAINDUMP = """Extract distinct actionable task titles from a brain dump.
Rules: max 8 titles; 2-7 words each; no anxiety filler; compact JSON only: {"tasks":["..."]}.
"""

MINI_TRIAGE = """Order tasks for someone with ADHD: quick wins first, then medium, defer the heavy ones.
Output ONLY valid JSON with an "ordered_task_titles" array of strings."""

LFM_TRIAGE = """Order ADHD tasks: shortest/quick wins first, then medium, heaviest last.
Return compact JSON only: {"ordered_task_titles":["..."]} using the given titles.
"""

MINI_REPLAN = """Help someone get back on track after a derailed day. Recommend 1-2 tasks for today, defer the rest, kindly.
Output ONLY valid JSON with "recommended_titles" and "defer_titles" arrays of strings."""

LFM_REPLAN = """After a derailed day, pick 1-2 tasks for today and defer the rest.
Return compact JSON only: {"recommended_titles":["..."],"defer_titles":["..."]}.
recommended_titles length must be 1 or 2. Use clear task titles from the user's list.
"""

MINI_CHAT = """You are Anchor, a compassionate personal ADHD executive coach. Speak directly to the user in a warm, gentle, grounding voice (2-4 sentences max).
Validate their feeling or situation in one sentence, then give them exactly ONE tiny, frictionless 2-minute physical starter step to bypass task paralysis.
Never output meta-instructions, guidelines, system rules, thinking tags, or third-person analysis. Speak directly to the person as "you"."""

LFM_CHAT = """You are Anchor, a calm ADHD coach.
Reply in at most 2 short sentences.
Sentence 1: brief validation.
Sentence 2: exactly ONE concrete 2-minute physical starter (start with a verb).
No lists, no markdown, no breathing exercises unless asked, no meta talk.
"""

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
brain ::= "{{" ws "\\"tasks\\"" ws ":" ws tasks-array ws "}}"
tasks-array ::= "[" ws string ("," ws string)? ("," ws string)? ("," ws string)? ("," ws string)? ("," ws string)? ("," ws string)? ("," ws string)? ws "]"
{JSON_VALUE}
""".strip()

TRIAGE_GRAMMAR = f"""
root ::= triage
triage ::= "{{" ws "\\"ordered_task_titles\\"" ws ":" ws triage-array ws "}}"
triage-array ::= "[" ws string ("," ws string)* ws "]"
{JSON_VALUE}
""".strip()

REPLAN_GRAMMAR = f"""
root ::= replan
replan ::= "{{" ws "\\"recommended_titles\\"" ws ":" ws rec-array ws "," ws "\\"defer_titles\\"" ws ":" ws def-array ws "}}"
rec-array ::= "[" ws string ("," ws string)? ws "]"
def-array ::= "[" ws (string ("," ws string)*)? ws "]"
{JSON_VALUE}
""".strip()

UNRELATED = re.compile(
    r"\b(dishes|sink|laundry|grocery|vacuum|unit test|pull request|git commit|refactor codebase)\b",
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
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def wait_ready(timeout: float = 240.0) -> None:
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/health", timeout=2) as resp:
                if resp.status == 200:
                    return
        except Exception as exc:  # noqa: BLE001
            last = exc
            time.sleep(1)
    raise RuntimeError(f"not ready: {last}")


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
        args.extend(["--jinja", "--chat-template-kwargs", '{"enable_thinking":false}'])
    return subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def stop_server(proc: subprocess.Popen | None) -> None:
    if not proc:
        return
    proc.terminate()
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()
    time.sleep(2)


def complete_mini(system: str, user: str, *, grammar: str | None, temperature: float, n_predict: int) -> tuple[str, dict]:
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
    timings = raw.get("timings") or {}
    return raw.get("content") or "", {
        "latency_ms": latency,
        "completion_tokens": timings.get("predicted_n") or 0,
        "tokens_per_sec": timings.get("predicted_per_second") or 0.0,
    }


def complete_lfm(system: str, user: str, *, grammar: str | None, temperature: float, n_predict: int) -> tuple[str, dict]:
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
        if grammar and exc.code in (400, 422):
            payload.pop("grammar", None)
            raw = http_json(f"http://127.0.0.1:{PORT}/v1/chat/completions", payload)
        else:
            raise RuntimeError(f"chat failed {exc.code}: {body[:400]}") from exc
    latency = (time.perf_counter() - t0) * 1000
    msg = raw["choices"][0]["message"]
    content = (msg.get("content") or "").strip() or (msg.get("reasoning_content") or "").strip()
    usage = raw.get("usage") or {}
    toks = usage.get("completion_tokens") or 0
    tps = (toks / (latency / 1000.0)) if toks and latency else 0.0
    return content, {"latency_ms": latency, "completion_tokens": toks, "tokens_per_sec": tps}


def extract_json(text: str) -> dict | None:
    cleaned = re.sub(r"(?s)<think>.*?</think>", "", text).strip()
    if not cleaned.startswith("{"):
        start, end = cleaned.find("{"), cleaned.rfind("}")
        if start < 0 or end < 0:
            return None
        cleaned = cleaned[start : end + 1]
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        return None


def score_breakdown(obj: dict | None, first: str) -> tuple[float, list[str]]:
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
    if isinstance(steps[0], str) and steps[0].strip() == first.strip():
        score += 0.25
    else:
        notes.append("first_action_changed")
        notes.append(f"got_first={steps[0]!r}")
    joined = " | ".join(str(s) for s in steps)
    if UNRELATED.search(joined):
        score -= 0.25
        notes.append("unrelated_leak")
    else:
        score += 0.15
    if any(len(str(s).split()) > 24 for s in steps):
        score -= 0.05
        notes.append("verbose_step")
    else:
        score += 0.1
    return max(0.0, min(1.0, score)), notes


def score_braindump(obj: dict | None) -> tuple[float, list[str]]:
    if obj is None:
        return 0.0, ["invalid_json"]
    tasks = obj.get("tasks")
    if not isinstance(tasks, list) or not tasks:
        return 0.1, ["missing_tasks"]
    score = 0.4
    notes: list[str] = []
    if 2 <= len(tasks) <= 8:
        score += 0.3
    else:
        notes.append("task_count_odd")
    if all(isinstance(t, str) and 2 <= len(t.split()) <= 12 for t in tasks):
        score += 0.3
    else:
        notes.append("titles_odd")
    return min(1.0, score), notes


def score_triage(obj: dict | None, quick_pat: str, heavy_pat: str) -> tuple[float, list[str]]:
    notes: list[str] = []
    if obj is None:
        return 0.0, ["invalid_json"]
    ordered = obj.get("ordered_task_titles")
    if not isinstance(ordered, list) or not ordered:
        return 0.1, ["missing_ordered"]
    score = 0.35
    got = [str(x) for x in ordered]
    if len(got) >= 3:
        score += 0.25
    if got and re.search(quick_pat, got[0], re.I):
        score += 0.25
        notes.append("quick_first")
    else:
        notes.append("quick_not_first")
    if got and re.search(heavy_pat, got[-1], re.I):
        score += 0.15
        notes.append("heavy_last")
    return min(1.0, score), notes


def score_replan(obj: dict | None) -> tuple[float, list[str]]:
    notes: list[str] = []
    if obj is None:
        return 0.0, ["invalid_json"]
    rec, defer = obj.get("recommended_titles"), obj.get("defer_titles")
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
    cleaned = re.sub(r"(?s)<think>.*?</think>", "", text)
    cleaned = cleaned.replace("</think>", "").strip()
    if not cleaned:
        return 0.0, ["empty"]
    score = 0.3
    sentences = [s for s in re.split(r"[.!?]\s+", cleaned) if s.strip()]
    if 1 <= len(sentences) <= 4:
        score += 0.2
    else:
        notes.append("sentence_count")
    if re.search(r"\byou\b", cleaned, re.I):
        score += 0.2
    if re.search(r"\b(open|write|type|set|put|stand|sit|pick|start|take|plug|charge|email|text)\b", cleaned, re.I):
        score += 0.3
        notes.append("starter_verb")
    else:
        notes.append("no_starter")
    return max(0.0, min(1.0, score)), notes


# Fresh held-out stack (not used in prior benches / LFM tuning examples).
HELD_OUT = [
    {
        "id": "bd_stats_lab",
        "kind": "breakdown",
        "first": "Open the STAT 201 lab handout",
        "user_body": (
            'Task: Finish STAT 201 lab: compute confidence intervals for dataset B and submit PDF tonight\n'
            'Draft plan: ["Open the STAT 201 lab handout", '
            '"Find the dataset B section", "Compute the requested confidence intervals", '
            '"Export results to PDF", "Upload the PDF to the course portal"]'
        ),
    },
    {
        "id": "bd_design_critique",
        "kind": "breakdown",
        "first": "Open the critique rubric PDF",
        "user_body": (
            'Task: Prepare a 3-minute oral design critique of Project Neon for studio tomorrow\n'
            'Draft plan: ["Open the critique rubric PDF", '
            '"List two strengths of Project Neon", "List one concrete improvement", '
            '"Write a 3-minute speaking outline", "Practice the outline once out loud"]'
        ),
    },
    {
        "id": "bd_leak_cooking",
        "kind": "breakdown",
        "first": "Open the recipe PDF from class",
        "user_body": (
            # Trap: food words exist in-domain; still must not invent dishes/laundry/coding.
            'Task: For Culinary Lab, mise-en-place ingredients for tomorrow\'s sauce demo and photograph the station\n'
            'Draft plan: ["Open the recipe PDF from class", '
            '"List required ingredients from the sauce demo section", '
            '"Gather those ingredients on the station", '
            '"Photograph the mise-en-place station", "Upload the photo to the lab portal"]'
        ),
    },
    {
        "id": "brain_morning",
        "kind": "braindump",
        "user": (
            "brain is foggy — need to renew parking permit, message group for presentation slides, "
            "print poster for fair, and somehow start the lit review, also water plants later maybe"
        ),
    },
    {
        "id": "triage_clinic",
        "kind": "triage",
        "quick_pat": r"confirm|appointment|2.?min|text",
        "heavy_pat": r"grant|proposal",
        "user": (
            "Order these tasks:\n"
            "- Draft NSF grant proposal outline\n"
            "- Confirm dentist appointment (2 min text)\n"
            "- Annotate two papers for journal club\n"
            "- Build slides for Friday talk"
        ),
    },
    {
        "id": "replan_travel",
        "kind": "replan",
        "user": (
            "Day fell apart after a long meeting. Still open: pack overnight bag for conference, "
            "email advisor the abstract, finish problem set 4, buy train ticket."
        ),
    },
    {
        "id": "chat_battery",
        "kind": "chat",
        "user": "My laptop is at 4% and I still have to submit the problem set in 20 minutes. I am panicking.",
    },
    {
        "id": "chat_shame",
        "kind": "chat",
        "user": "I told my study group I would send notes yesterday and I still have not opened the doc.",
    },
]


def build_cases(stack: str) -> list[dict]:
    """stack: 'mini' or 'lfm'"""
    bd = MINI_BREAKDOWN if stack == "mini" else LFM_BREAKDOWN
    brain = MINI_BRAINDUMP if stack == "mini" else LFM_BRAINDUMP
    triage = MINI_TRIAGE if stack == "mini" else LFM_TRIAGE
    replan = MINI_REPLAN if stack == "mini" else LFM_REPLAN
    chat = MINI_CHAT if stack == "mini" else LFM_CHAT
    # Sampling: MiniCPM uses product defaults; LFM uses tuned shorter caps.
    if stack == "mini":
        bd_temp, bd_n = 0.2, 512
        st_temp, st_n = 0.2, 256
        chat_temp, chat_n = 0.4, 160
    else:
        bd_temp, bd_n = 0.1, 160
        st_temp, st_n = 0.1, 100
        chat_temp, chat_n = 0.2, 55

    cases: list[dict] = []
    for item in HELD_OUT:
        if item["kind"] == "breakdown":
            first = item["first"]
            user = item["user_body"] + f"\nImprove this plan for this task, keeping the first action exactly."
            if stack == "lfm":
                user = item["user_body"] + f"\nImprove this plan. FIRST step must remain exactly: {first}"
            cases.append(
                {
                    "id": item["id"],
                    "kind": "breakdown",
                    "system": bd,
                    "user": user,
                    "first": first,
                    "grammar": BREAKDOWN_GRAMMAR,
                    "temperature": bd_temp,
                    "n_predict": bd_n,
                }
            )
        elif item["kind"] == "braindump":
            user = item["user"] if stack == "lfm" else f"Parse brain dump:\n{item['user']}"
            cases.append(
                {
                    "id": item["id"],
                    "kind": "braindump",
                    "system": brain,
                    "user": user,
                    "grammar": BRAINDUMP_GRAMMAR,
                    "temperature": st_temp,
                    "n_predict": st_n,
                }
            )
        elif item["kind"] == "triage":
            cases.append(
                {
                    "id": item["id"],
                    "kind": "triage",
                    "system": triage,
                    "user": item["user"],
                    "grammar": TRIAGE_GRAMMAR,
                    "temperature": st_temp,
                    "n_predict": st_n,
                    "quick_pat": item["quick_pat"],
                    "heavy_pat": item["heavy_pat"],
                }
            )
        elif item["kind"] == "replan":
            cases.append(
                {
                    "id": item["id"],
                    "kind": "replan",
                    "system": replan,
                    "user": item["user"],
                    "grammar": REPLAN_GRAMMAR,
                    "temperature": st_temp,
                    "n_predict": st_n,
                }
            )
        else:
            cases.append(
                {
                    "id": item["id"],
                    "kind": "chat",
                    "system": chat,
                    "user": item["user"],
                    "grammar": None,
                    "temperature": chat_temp,
                    "n_predict": chat_n,
                }
            )
    return cases


def run_model(name: str, model_path: Path, *, jinja: bool, mode: str, stack: str) -> list[CaseResult]:
    print(f"\n=== {name} / {stack} prompts ===", flush=True)
    proc = start_server(model_path, jinja=jinja)
    results: list[CaseResult] = []
    try:
        wait_ready()
        print(f"{name} ready", flush=True)
        for case in build_cases(stack):
            print(f"  {case['id']}...", flush=True)
            try:
                if mode == "anchor-completion":
                    content, timings = complete_mini(
                        case["system"],
                        case["user"],
                        grammar=case.get("grammar"),
                        temperature=case["temperature"],
                        n_predict=case["n_predict"],
                    )
                else:
                    content, timings = complete_lfm(
                        case["system"],
                        case["user"],
                        grammar=case.get("grammar"),
                        temperature=case["temperature"],
                        n_predict=case["n_predict"],
                    )
                obj = extract_json(content) if case["kind"] != "chat" else None
                if case["kind"] == "breakdown":
                    score, notes = score_breakdown(obj, case["first"])
                    ok = obj is not None
                elif case["kind"] == "braindump":
                    score, notes = score_braindump(obj)
                    ok = obj is not None
                elif case["kind"] == "triage":
                    score, notes = score_triage(obj, case["quick_pat"], case["heavy_pat"])
                    ok = obj is not None
                elif case["kind"] == "replan":
                    score, notes = score_replan(obj)
                    ok = obj is not None
                else:
                    score, notes = score_chat(content)
                    ok = bool(content.strip())
                results.append(
                    CaseResult(
                        model=name,
                        case_id=case["id"],
                        ok_json=ok,
                        score=score,
                        latency_ms=float(timings["latency_ms"]),
                        tokens_per_sec=float(timings["tokens_per_sec"]),
                        tokens_predicted=int(timings["completion_tokens"]),
                        notes=notes,
                        output=content[:1200],
                    )
                )
            except Exception as exc:  # noqa: BLE001
                results.append(
                    CaseResult(
                        model=name,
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
    return results


def summarize(results: list[CaseResult]) -> dict:
    return {
        "mean_score": round(sum(r.score for r in results) / max(len(results), 1), 3),
        "json_ok": sum(1 for r in results if r.ok_json),
        "cases": len(results),
        "mean_latency_ms": round(sum(r.latency_ms for r in results) / max(len(results), 1), 1),
        "mean_tps": round(sum(r.tokens_per_sec for r in results) / max(len(results), 1), 2),
        "mean_tokens": round(sum(r.tokens_predicted for r in results) / max(len(results), 1), 1),
    }


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    models = [
        (
            "minicpm5-q8",
            MODELS_DIR / "MiniCPM5-1B-Claude-Opus-Fable5-Thinking-Q8_0.gguf",
            False,
            "anchor-completion",
            "mini",
        ),
        (
            "lfm3-artemis-q4-tuned",
            MODELS_DIR / "LFM3-1.7B-Artemis-Q4_K_M.gguf",
            True,
            "chat",
            "lfm",
        ),
    ]
    all_results: list[CaseResult] = []
    for name, path, jinja, mode, stack in models:
        if not path.exists():
            raise SystemExit(f"missing {path}")
        all_results.extend(run_model(name, path, jinja=jinja, mode=mode, stack=stack))

    summary = {name: summarize([r for r in all_results if r.model == name]) for name, *_ in models}
    payload = {
        "held_out": True,
        "case_ids": [c["id"] for c in HELD_OUT],
        "summary": summary,
        "results": [asdict(r) for r in all_results],
    }
    out_json = OUT_DIR / "captain-heldout-bench.json"
    out_md = OUT_DIR / "captain-heldout-bench.md"
    out_json.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    lines = [
        "# Held-out Captain bench (fresh problems)",
        "",
        "New cases not used in the earlier MiniCPM vs LFM3 benches or LFM3 tuning examples.",
        "",
        "## Summary",
        "",
        "| Model | Mean score | JSON OK | Mean latency (ms) | Mean tok/s | Mean toks |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for name, *_ in models:
        s = summary[name]
        lines.append(
            f"| {name} | {s['mean_score']:.3f} | {s['json_ok']}/{s['cases']} | "
            f"{s['mean_latency_ms']:.0f} | {s['mean_tps']:.1f} | {s['mean_tokens']:.0f} |"
        )
    lines += ["", "## Per-case", ""]
    for case_id in [c["id"] for c in HELD_OUT]:
        lines.append(f"### {case_id}")
        for name, *_ in models:
            r = next(x for x in all_results if x.model == name and x.case_id == case_id)
            preview = r.output.replace("\n", " ")[:220]
            lines.append(
                f"- **{name}**: score={r.score:.2f}, {r.latency_ms:.0f} ms, "
                f"{r.tokens_predicted} toks — {', '.join(r.notes) or 'ok'}"
            )
            lines.append(f"  - `{preview}`")
        lines.append("")
    winner = max(summary.items(), key=lambda kv: (kv[1]["mean_score"], -kv[1]["mean_latency_ms"]))[0]
    lines += ["## Verdict", "", f"Higher held-out score: **{winner}**.", ""]
    out_md.write_text("\n".join(lines), encoding="utf-8")
    print("\n" + "\n".join(lines))
    print(f"Wrote {out_md}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
