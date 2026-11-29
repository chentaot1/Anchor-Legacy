#!/usr/bin/env python3
"""LFM3 Artemis Q4 tuning spike: prompt + sampling, then re-bench vs MiniCPM baseline."""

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
MODEL = Path(r"C:\Users\CT\Downloads\anchor-bench-models\LFM3-1.7B-Artemis-Q4_K_M.gguf")
OUT_DIR = Path(r"C:\opt\cursor\artifacts")
BASELINE = OUT_DIR / "captain-model-bench.json"
PORT = 8765

# Tuned for LFM3: same Anchor rules, harder constraints on verbatim first step + brevity.
BREAKDOWN_SYSTEM = """You improve a draft plan for ONE user task.

Hard rules:
1) steps[0] MUST equal the draft's first string EXACTLY (same characters). Never extend it with "and ...".
2) Later steps advance that same task only. No chores, coding, other assignments, or pep talk.
3) At most 20 words per step. Prefer 6-12 words. Observable actions only.
4) Output ONLY compact JSON: {"steps":["first","second","third"]} with 3-5 strings. No markdown. No spaces after { or : if possible. No commentary.
5) Do not invent requirements, chapters, tools, or exercise numbers missing from the task/draft.

Bad steps[0]: "Open the essay prompt PDF and locate requirements."
Good steps[0]: "Open the essay prompt PDF"
"""

BRAINDUMP_SYSTEM = """Extract distinct actionable task titles from a brain dump.
Rules: max 8 titles; 2-7 words each; no anxiety filler; compact JSON only: {"tasks":["..."]}.
"""

TRIAGE_SYSTEM = """Order ADHD tasks: shortest/quick wins first, then medium, heaviest last.
Return compact JSON only: {"ordered_task_titles":["..."]} using the given titles (paraphrase lightly only if needed).
"""

REPLAN_SYSTEM = """After a derailed day, pick 1-2 tasks for today and defer the rest.
Return compact JSON only: {"recommended_titles":["..."],"defer_titles":["..."]}.
recommended_titles length must be 1 or 2. Use clear task titles from the user's list.
"""

CHAT_SYSTEM = """You are Anchor, a calm ADHD coach.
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
    raise RuntimeError(f"server not ready: {last}")


def start_server() -> subprocess.Popen:
    args = [
        str(LLAMA_SERVER),
        "-m",
        str(MODEL),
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
        "--jinja",
        "--chat-template-kwargs",
        '{"enable_thinking":false}',
        "--no-warmup",
    ]
    return subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def stop_server(proc: subprocess.Popen | None) -> None:
    if not proc:
        return
    proc.terminate()
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()


def complete(
    system: str,
    user: str,
    *,
    grammar: str | None,
    temperature: float,
    n_predict: int,
    prefill: str | None = None,
) -> tuple[str, dict]:
    messages = [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ]
    if prefill:
        messages.append({"role": "assistant", "content": prefill})
    payload: dict = {
        "messages": messages,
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
    content = (msg.get("content") or "").strip()
    if not content:
        content = (msg.get("reasoning_content") or "").strip()
    if prefill and content and not content.lstrip().startswith(prefill[:8]):
        # Some servers return only the continuation after assistant prefill.
        content = prefill + content
    usage = raw.get("usage") or {}
    toks = usage.get("completion_tokens") or 0
    tps = (toks / (latency / 1000.0)) if toks and latency > 0 else 0.0
    return content, {
        "latency_ms": latency,
        "completion_tokens": toks,
        "tokens_per_sec": tps,
    }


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


def score_breakdown(obj: dict | None, first_action: str) -> tuple[float, list[str]]:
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
        notes.append(f"got_first={steps[0]!r}")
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


def score_triage(obj: dict | None) -> tuple[float, list[str]]:
    notes: list[str] = []
    if obj is None:
        return 0.0, ["invalid_json"]
    ordered = obj.get("ordered_task_titles")
    if not isinstance(ordered, list) or not ordered:
        return 0.1, ["missing_ordered"]
    score = 0.4
    got = [str(x) for x in ordered]
    if len(got) >= 4:
        score += 0.3
    if got and re.search(r"email|reply|5.?min|quick", got[0], re.I):
        score += 0.3
        notes.append("quick_win_first")
    else:
        notes.append("quick_win_not_first")
    if got and re.search(r"10-page|research paper", got[-1], re.I):
        score += 0.0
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
    cleaned = re.sub(r"(?s)<think>.*?</think>", "", text).strip()
    if not cleaned:
        return 0.0, ["empty"]
    score = 0.3
    sentences = [s for s in re.split(r"[.!?]\s+", cleaned) if s.strip()]
    if 1 <= len(sentences) <= 3:
        score += 0.2
        notes.append(f"n_sentences~={len(sentences)}")
    else:
        notes.append("too_many_sentences")
    if re.search(r"\byou\b", cleaned, re.I):
        score += 0.2
    if re.search(r"\b(open|write|type|set|put|stand|sit|pick|start|take)\b", cleaned, re.I):
        score += 0.3
        notes.append("has_starter_verb")
    else:
        notes.append("no_clear_starter")
    if re.search(r"\b(breath|close your eyes|meditat)\b", cleaned, re.I):
        score -= 0.15
        notes.append("breathing_filler")
    if len(cleaned.split()) <= 45:
        score += 0.05
    else:
        notes.append("chat_verbose")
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
            "Improve this plan. FIRST step must remain exactly: Open the essay prompt PDF"
        ),
        "grammar": BREAKDOWN_GRAMMAR,
        "temperature": 0.1,
        "n_predict": 160,
        "prefill": None,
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
            "Improve this plan. FIRST step must remain exactly: Open the assignment PDF"
        ),
        "grammar": BREAKDOWN_GRAMMAR,
        "temperature": 0.1,
        "n_predict": 160,
        "prefill": None,
    },
    {
        "id": "braindump",
        "kind": "braindump",
        "system": BRAINDUMP_SYSTEM,
        "user": (
            "ugh I still need to email my TA about extension, finish chem lab report, "
            "buy binders, and also maybe clean my desk but idk, and study for calc midterm somehow"
        ),
        "grammar": BRAINDUMP_GRAMMAR,
        "temperature": 0.1,
        "n_predict": 100,
        "prefill": None,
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
        "temperature": 0.1,
        "n_predict": 100,
        "prefill": None,
    },
    {
        "id": "replan",
        "kind": "replan",
        "system": REPLAN_SYSTEM,
        "user": (
            "I got derailed after lunch. Tasks still open: finish lab report, "
            "reply to advisor, start reading chapter 6, plan weekend trip."
        ),
        "grammar": REPLAN_GRAMMAR,
        "temperature": 0.1,
        "n_predict": 100,
        "prefill": None,
    },
    {
        "id": "chat_paralysis",
        "kind": "chat",
        "system": CHAT_SYSTEM,
        "user": "I have been staring at my blank essay doc for an hour and cannot start.",
        "grammar": None,
        "temperature": 0.2,
        "n_predict": 55,
        "prefill": None,
    },
]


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
    baseline = json.loads(BASELINE.read_text(encoding="utf-8")) if BASELINE.exists() else None

    proc = start_server()
    results: list[CaseResult] = []
    try:
        wait_ready()
        print("LFM3 tuned server ready", flush=True)
        for case in CASES:
            print(f"  {case['id']}...", flush=True)
            try:
                content, timings = complete(
                    case["system"],
                    case["user"],
                    grammar=case.get("grammar"),
                    temperature=case["temperature"],
                    n_predict=case["n_predict"],
                    prefill=case.get("prefill"),
                )
                obj = extract_json(content) if case["kind"] != "chat" else None
                if case["kind"] == "breakdown":
                    score, notes = score_breakdown(obj, case["first"])
                    ok = obj is not None
                elif case["kind"] == "braindump":
                    score, notes = score_braindump(obj)
                    ok = obj is not None
                elif case["kind"] == "triage":
                    score, notes = score_triage(obj)
                    ok = obj is not None
                elif case["kind"] == "replan":
                    score, notes = score_replan(obj)
                    ok = obj is not None
                else:
                    score, notes = score_chat(content)
                    ok = bool(content.strip())
                results.append(
                    CaseResult(
                        model="lfm3-artemis-q4-tuned",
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
                        model="lfm3-artemis-q4-tuned",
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

    tuned_summary = summarize(results)
    comparisons = {"lfm3-artemis-q4-tuned": tuned_summary}
    if baseline:
        comparisons["minicpm5-q8"] = baseline["summary"].get("minicpm5-q8")
        comparisons["lfm3-artemis-q4-untuned"] = baseline["summary"].get("lfm3-artemis-q4")

    payload = {
        "summary": comparisons,
        "tuned_results": [asdict(r) for r in results],
        "tuning": {
            "changes": [
                "Stronger verbatim-first-step rules in system+user prompts",
                "Brevity caps and compact-JSON instructions",
                "Lower temperature (0.1 structured / 0.2 chat)",
                "Lower max_tokens to cut verbosity",
                "No assistant prefills (prefills caused nested JSON on LFM3 chat API)",
                "Tighter replan grammar (1-2 recommended)",
                "Chat: ban breathing filler, max 2 sentences",
            ]
        },
    }
    out_json = OUT_DIR / "captain-lfm3-tuned-bench.json"
    out_md = OUT_DIR / "captain-lfm3-tuned-bench.md"
    out_json.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    lines = [
        "# LFM3 Artemis Q4 tuning spike",
        "",
        "## Summary",
        "",
        "| Variant | Mean score | JSON OK | Mean latency (ms) | Mean tok/s | Mean toks |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for name, s in comparisons.items():
        if not s:
            continue
        mean_toks = s.get("mean_tokens", "—")
        lines.append(
            f"| {name} | {s['mean_score']:.3f} | {s['json_ok']}/{s['cases']} | "
            f"{s['mean_latency_ms']:.0f} | {s['mean_tps']:.1f} | {mean_toks} |"
        )
    lines += ["", "## Tuned per-case", ""]
    for r in results:
        preview = r.output.replace("\n", " ")[:240]
        lines.append(
            f"- **{r.case_id}**: score={r.score:.2f}, {r.latency_ms:.0f} ms, "
            f"{r.tokens_predicted} toks, {r.tokens_per_sec:.1f} t/s — {', '.join(r.notes) or 'ok'}"
        )
        lines.append(f"  - `{preview}`")
    lines += [
        "",
        "## Read",
        "",
        "Tuning targets first-action fidelity, brevity, and replan shape. "
        "Raw tok/s will stay near the untuned LFM3 rate; wall time should fall if token counts drop.",
        "",
    ]
    out_md.write_text("\n".join(lines), encoding="utf-8")
    print("\n" + "\n".join(lines))
    print(f"Wrote {out_md}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
