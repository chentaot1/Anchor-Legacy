#!/usr/bin/env python3
"""Bench tiny SLMs for Captain generative workflows: breakdown / replan / chat.

Candidates:
  - Supra2.5-Pro-Instruct Q8 GGUF via llama-server (ChatML)
  - Aurora2-400M-A20M-SFT via transformers (custom MoE; no GGUF yet)
  - Boris-2-Instruct via transformers (144M ChatML)

Aurora base (non-SFT) is skipped for generative jobs — it is not instruction-tuned.
"""

from __future__ import annotations

import json
import re
import subprocess
import time
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass
from pathlib import Path

from huggingface_hub import snapshot_download

LLAMA_SERVER = Path(
    r"C:\Users\CT\AppData\Local\Microsoft\WinGet\Packages"
    r"\ggml.llamacpp_Microsoft.Winget.Source_8wekyb3d8bbwe\llama-server.exe"
)
SUPRA_GGUF = Path(r"C:\Users\CT\Downloads\Supra2.5-Pro-Instruct-Q8_0.gguf")
CACHE = Path(r"C:\Users\CT\Downloads\anchor-bench-models")
OUT_DIR = Path(r"C:\opt\cursor\artifacts")
PORT = 8771

BREAKDOWN_SYSTEM = """Turn the user's specific task into an ordered plan they can act on.
Keep the subject, course, materials, constraints, and requested deliverable from the task.
Every step must advance THAT task. Never mix in unrelated chores, coding, or another assignment.
Start with one concrete action taking at most 2 minutes. Do not repeat the whole task as the starter.
Improve the supplied draft plan. Keep its first action exactly — same words, including any tool/app/file names.
Use plain language, at most 20 words per step, and no 'Step 1:' labels.
Return ONLY a JSON object with one field, steps: an array of 3-5 action strings."""

REPLAN_SYSTEM = """Help someone get back on track after a derailed day. Recommend 1-2 tasks for today, defer the rest, kindly.
Copy task titles EXACTLY from the user's list — do not invent, shorten, or rephrase titles.
Every recommended or deferred title must appear verbatim in the user's message.
Output ONLY valid JSON with "recommended_titles" and "defer_titles" arrays of strings."""

CHAT_SYSTEM = """You are Anchor, a compassionate personal ADHD executive coach. Speak directly to the user in a warm, gentle, grounding voice (2-4 sentences max).
Validate their feeling or situation in one sentence, then give them exactly ONE tiny, frictionless 2-minute physical starter step to bypass task paralysis.
Never output meta-instructions.
Every reply MUST address the user as "you" at least once (you / your / you're).
End with one concrete action using a verb like open, write, type, stand, or set."""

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
        "n_predict": 256,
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
        "n_predict": 256,
    },
    {
        "id": "replan",
        "kind": "replan",
        "system": REPLAN_SYSTEM,
        "user": (
            "I got derailed after lunch. Still open: "
            "tasks: finish lab report, reply to advisor, start reading chapter 6, plan weekend trip."
        ),
        "grammar": REPLAN_GRAMMAR,
        "temperature": 0.2,
        "n_predict": 192,
    },
    {
        "id": "chat_paralysis",
        "kind": "chat",
        "system": CHAT_SYSTEM,
        "user": "I have been staring at my blank essay doc for an hour and cannot start.",
        "grammar": None,
        "temperature": 0.4,
        "n_predict": 120,
    },
]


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
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=2) as resp:
                if resp.status == 200:
                    return
        except Exception:  # noqa: BLE001
            time.sleep(0.5)
    raise TimeoutError(f"llama-server not ready on {port}")


def start_server(model_path: Path, *, lora_path: Path | None = None) -> subprocess.Popen:
    cmd = [
        str(LLAMA_SERVER),
        "-m",
        str(model_path),
        "--port",
        str(PORT),
        "--host",
        "127.0.0.1",
        "-c",
        "2048",
        "-t",
        "4",
        "--jinja",
    ]
    if lora_path is not None:
        cmd.extend(["--lora", str(lora_path)])
    print("Starting", " ".join(cmd), flush=True)
    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    wait_ready(PORT)
    return proc


def stop_server(proc: subprocess.Popen | None) -> None:
    if not proc:
        return
    proc.terminate()
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()


def extract_json(text: str) -> dict | None:
    cleaned = re.sub(r"(?s)<think>.*?</think>", "", text).strip()
    cleaned = cleaned.removesuffix("<|im_end|>").strip()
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
        return 0.1, ["no_steps"]
    score = 0.25
    if 3 <= len(steps) <= 5:
        score += 0.25
        notes.append(f"n_steps={len(steps)}")
    else:
        notes.append(f"n_steps={len(steps)}")
    if str(steps[0]).strip() == first_action:
        score += 0.3
        notes.append("first_exact")
    else:
        notes.append("first_mismatch")
    joined = " ".join(str(s) for s in steps)
    if UNRELATED.search(joined):
        score -= 0.25
        notes.append("unrelated_leak")
    if "essay" in text.lower() or "outline" in joined.lower() or "prompt" in joined.lower():
        score += 0.1
    return max(0.0, min(1.0, score)), notes


def score_replan(obj: dict | None, user: str = "") -> tuple[float, list[str]]:
    notes: list[str] = []
    if obj is None:
        return 0.0, ["invalid_json"]
    rec = obj.get("recommended_titles") or []
    defer = obj.get("defer_titles") or []
    if not isinstance(rec, list) or not isinstance(defer, list):
        return 0.1, ["bad_shape"]
    score = 0.3
    if 1 <= len(rec) <= 2:
        score += 0.35
        notes.append(f"rec={len(rec)}")
    else:
        notes.append(f"rec={len(rec)}")
    if len(defer) >= 1:
        score += 0.25
        notes.append(f"defer={len(defer)}")
    # Soft check: titles should appear in the user message (verbatim fidelity).
    if user:
        blob = user.lower()
        titles = [str(t).strip() for t in list(rec) + list(defer) if str(t).strip()]
        if titles:
            hits = sum(1 for t in titles if t.lower() in blob)
            if hits == len(titles):
                score = min(1.0, score + 0.1)
                notes.append("titles_verbatim")
            elif hits < len(titles) / 2:
                score = max(0.0, score - 0.25)
                notes.append("titles_invented")
    return min(1.0, score), notes


def score_chat(text: str) -> tuple[float, list[str]]:
    notes: list[str] = []
    t = (text or "").strip()
    if not t:
        return 0.0, ["empty"]
    score = 0.35
    if re.search(r"\byou\b", t, re.I):
        score += 0.2
        notes.append("second_person")
    sentences = [s for s in re.split(r"[.!?]+", t) if s.strip()]
    if 1 <= len(sentences) <= 5:
        score += 0.2
    if re.search(r"\b(open|write|type|stand|walk|set|start|timer|sentence|paragraph)\b", t, re.I):
        score += 0.25
        notes.append("actionable")
    if re.search(r"\b(system|guideline|as an ai|i cannot)\b", t, re.I):
        score -= 0.2
        notes.append("meta")
    return max(0.0, min(1.0, score)), notes


def llama_chat(
    system: str,
    user: str,
    *,
    grammar: str | None,
    temperature: float,
    n_predict: int,
) -> tuple[str, dict]:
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
            raise RuntimeError(f"chat failed {exc.code}: {body[:500]}") from exc
    latency = (time.perf_counter() - t0) * 1000
    message = raw["choices"][0]["message"]
    content = (message.get("content") or "").strip()
    usage = raw.get("usage") or {}
    toks = usage.get("completion_tokens") or 0
    tps = toks / (latency / 1000.0) if toks and latency > 0 else 0.0
    return content, {
        "latency_ms": latency,
        "completion_tokens": toks,
        "tokens_per_sec": tps,
    }


class HFGenerator:
    def __init__(self, repo: str, *, subfolder: str | None = None, local_dir: Path | None = None):
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer

        self.torch = torch
        self.repo = repo
        src = str(local_dir) if local_dir else repo
        print(f"Loading HF model {src} subfolder={subfolder}", flush=True)
        self.tok = AutoTokenizer.from_pretrained(src, trust_remote_code=True)
        model_kwargs = {
            "trust_remote_code": True,
            "torch_dtype": torch.float32,
            "device_map": "cpu",
        }
        if subfolder:
            model_kwargs["subfolder"] = subfolder
        self.model = AutoModelForCausalLM.from_pretrained(src, **model_kwargs).eval()
        self.stop = ["<|im_end|>", "<|eos|>"]

    def generate(
        self,
        system: str,
        user: str,
        *,
        temperature: float,
        n_predict: int,
    ) -> tuple[str, dict]:
        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ]
        try:
            enc = self.tok.apply_chat_template(
                messages,
                add_generation_prompt=True,
                return_tensors="pt",
                return_dict=True,
                tokenize=True,
            )
        except Exception:  # noqa: BLE001
            # Aurora / fallback plain prompt
            prompt = f"System: {system}\n\nUser: {user}\n\nAssistant:"
            enc = self.tok(prompt, return_tensors="pt")

        if hasattr(enc, "items"):
            inputs = {k: v for k, v in enc.items() if k in ("input_ids", "attention_mask")}
        else:
            inputs = {"input_ids": enc}
        inputs = {k: v.to(self.model.device) for k, v in inputs.items()}
        in_len = inputs["input_ids"].shape[1]

        gen_kwargs = {
            "max_new_tokens": n_predict,
            "do_sample": temperature > 0,
            "temperature": max(temperature, 1e-5) if temperature > 0 else None,
            "repetition_penalty": 1.1,
        }
        # strip None
        gen_kwargs = {k: v for k, v in gen_kwargs.items() if v is not None}
        if temperature <= 0:
            gen_kwargs["do_sample"] = False

        t0 = time.perf_counter()
        with self.torch.inference_mode():
            try:
                out = self.model.generate(
                    **inputs,
                    **gen_kwargs,
                    stop_strings=self.stop,
                    tokenizer=self.tok,
                )
            except TypeError:
                out = self.model.generate(**inputs, **gen_kwargs)
        latency = (time.perf_counter() - t0) * 1000
        new_tokens = out[0, in_len:]
        text = self.tok.decode(new_tokens, skip_special_tokens=True)
        for s in self.stop:
            if text.endswith(s):
                text = text[: -len(s)]
            text = text.split(s)[0]
        text = text.strip()
        n = int(new_tokens.shape[0])
        tps = n / (latency / 1000.0) if latency > 0 else 0.0
        return text, {
            "latency_ms": latency,
            "completion_tokens": n,
            "tokens_per_sec": tps,
        }


def score_case(case: dict, text: str) -> tuple[bool, float, list[str]]:
    kind = case["kind"]
    if kind == "chat":
        score, notes = score_chat(text)
        return True, score, notes
    obj = extract_json(text)
    if kind == "breakdown":
        score, notes = score_breakdown(obj, case["first"], case["user"])
    else:
        score, notes = score_replan(obj, case.get("user") or "")
    return obj is not None, score, notes


def run_llama_model(name: str, path: Path, *, lora_path: Path | None = None) -> list[CaseResult]:
    proc = start_server(path, lora_path=lora_path)
    rows: list[CaseResult] = []
    try:
        for case in CASES:
            print(f"  [{name}] {case['id']} ...", flush=True)
            text, timings = llama_chat(
                case["system"],
                case["user"],
                grammar=case.get("grammar"),
                temperature=case["temperature"],
                n_predict=case["n_predict"],
            )
            ok, score, notes = score_case(case, text)
            rows.append(
                CaseResult(
                    model=name,
                    case_id=case["id"],
                    ok_json=ok if case["kind"] != "chat" else True,
                    score=score,
                    latency_ms=timings["latency_ms"],
                    tokens_per_sec=timings["tokens_per_sec"],
                    tokens_predicted=timings["completion_tokens"],
                    notes=notes,
                    output=text[:1200],
                )
            )
            print(
                f"    score={score:.2f} {timings['latency_ms']:.0f}ms "
                f"{timings['tokens_per_sec']:.1f} t/s notes={notes}",
                flush=True,
            )
    finally:
        stop_server(proc)
    return rows


def run_hf_model(name: str, gen: HFGenerator) -> list[CaseResult]:
    rows: list[CaseResult] = []
    for case in CASES:
        print(f"  [{name}] {case['id']} ...", flush=True)
        text, timings = gen.generate(
            case["system"],
            case["user"],
            temperature=case["temperature"],
            n_predict=case["n_predict"],
        )
        ok, score, notes = score_case(case, text)
        rows.append(
            CaseResult(
                model=name,
                case_id=case["id"],
                ok_json=ok if case["kind"] != "chat" else True,
                score=score,
                latency_ms=timings["latency_ms"],
                tokens_per_sec=timings["tokens_per_sec"],
                tokens_predicted=timings["completion_tokens"],
                notes=notes,
                output=text[:1200],
            )
        )
        print(
            f"    score={score:.2f} {timings['latency_ms']:.0f}ms "
            f"{timings['tokens_per_sec']:.1f} t/s notes={notes}",
            flush=True,
        )
    return rows


def ensure_repos() -> dict[str, Path]:
    CACHE.mkdir(parents=True, exist_ok=True)
    paths: dict[str, Path] = {}
    print("Downloading Aurora2 SFT (fp16) ...", flush=True)
    paths["aurora_sft"] = Path(
        snapshot_download(
            "AuroraAI-Research/Aurora2-400M-A20M-SFT",
            local_dir=str(CACHE / "Aurora2-400M-A20M-SFT"),
            allow_patterns=[
                "fp16/*",
                "*.json",
                "*.py",
                "*.txt",
                "*.model",
                "tokenizer*",
                "vocab*",
                "special*",
            ],
        )
    )
    print("Downloading Boris-2-Instruct ...", flush=True)
    paths["boris"] = Path(
        snapshot_download(
            "opencerebral/Boris-2-Instruct",
            local_dir=str(CACHE / "Boris-2-Instruct"),
        )
    )
    return paths


def summarize(rows: list[CaseResult]) -> dict:
    by_model: dict[str, list[CaseResult]] = {}
    for r in rows:
        by_model.setdefault(r.model, []).append(r)
    out = {}
    for model, items in by_model.items():
        out[model] = {
            "mean_score": round(sum(i.score for i in items) / len(items), 3),
            "mean_latency_ms": round(sum(i.latency_ms for i in items) / len(items), 1),
            "mean_tps": round(sum(i.tokens_per_sec for i in items) / len(items), 2),
            "cases": {i.case_id: {"score": round(i.score, 3), "ms": round(i.latency_ms, 1), "notes": i.notes} for i in items},
        }
    return out


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    if not SUPRA_GGUF.exists():
        raise SystemExit(f"missing {SUPRA_GGUF}")
    if not LLAMA_SERVER.exists():
        raise SystemExit(f"missing llama-server at {LLAMA_SERVER}")

    paths = ensure_repos()
    all_rows: list[CaseResult] = []

    print("\n=== Supra2.5-Pro-Instruct Q8 (llama-server) ===", flush=True)
    all_rows.extend(run_llama_model("Supra2.5-Pro-Instruct-Q8", SUPRA_GGUF))

    print("\n=== Aurora2-400M-A20M-SFT (transformers CPU) ===", flush=True)
    aurora = HFGenerator(
        "AuroraAI-Research/Aurora2-400M-A20M-SFT",
        subfolder="fp16",
        local_dir=paths["aurora_sft"],
    )
    all_rows.extend(run_hf_model("Aurora2-400M-A20M-SFT", aurora))
    del aurora

    print("\n=== Boris-2-Instruct (transformers CPU) ===", flush=True)
    boris = HFGenerator(
        "opencerebral/Boris-2-Instruct",
        local_dir=paths["boris"],
    )
    all_rows.extend(run_hf_model("Boris-2-Instruct", boris))
    del boris

    summary = summarize(all_rows)
    payload = {
        "focus": ["breakdown", "replan", "chat"],
        "skipped": {
            "Aurora2-400M-A20M": "base model, not instruction-tuned — skip for Captain generative",
            "Boris-2 (other finetunes)": "used Instruct; Think/Think-Instruct left for later",
        },
        "summary": summary,
        "rows": [asdict(r) for r in all_rows],
        "prior_minicpm5_q8_approx": {
            "note": "from earlier captain-model-bench generative subset if present"
        },
    }
    out_json = OUT_DIR / "captain-slm-candidates.json"
    out_md = OUT_DIR / "captain-slm-candidates.md"
    out_json.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    lines = [
        "# Captain SLM candidates (breakdown / replan / chat)",
        "",
        "Generative-only bench. Brain dump + triage stay on GLiNER.",
        "",
        "| Model | Mean score | Mean latency | Mean t/s |",
        "|---|---:|---:|---:|",
    ]
    for model, s in summary.items():
        lines.append(
            f"| {model} | {s['mean_score']:.3f} | {s['mean_latency_ms']:.0f} ms | {s['mean_tps']:.1f} |"
        )
    lines.append("")
    lines.append("## Per-case")
    for model, s in summary.items():
        lines.append(f"### {model}")
        for cid, c in s["cases"].items():
            lines.append(f"- **{cid}**: score={c['score']:.2f}, {c['ms']:.0f} ms — {', '.join(c['notes']) or 'ok'}")
        lines.append("")
    lines.append("## Notes")
    lines.append("- Aurora base skipped (not instruct).")
    lines.append("- Boris family: Instruct selected from finetunes of `opencerebral/Boris-2`.")
    lines.append("- Supra GGUF is Qwen3 ~65M ChatML.")
    out_md.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\nWrote {out_json}", flush=True)
    print(f"Wrote {out_md}", flush=True)
    print(json.dumps(summary, indent=2), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
