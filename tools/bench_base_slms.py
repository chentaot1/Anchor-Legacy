#!/usr/bin/env python3
"""Bench base SLMs (KLM-1.6, GPT-X3-150M) on Captain generative cases via transformers CPU."""

from __future__ import annotations

import json
import sys
import time
from dataclasses import asdict
from pathlib import Path

import torch
from huggingface_hub import snapshot_download
from transformers import AutoModelForCausalLM, AutoTokenizer

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from bench_captain_slm_candidates import CASES, CaseResult, OUT_DIR, score_case  # noqa: E402

CACHE = Path(r"C:\Users\CT\Downloads\anchor-bench-models")

MODELS = [
    {
        "name": "KLM-1.6",
        "repo": "MinimaLabs/KLM-1.6",
        "trust_remote_code": True,
        "note": "base model (not instruct)",
    },
    {
        "name": "GPT-X3-150M",
        "repo": "AxiomicLabs/GPT-X3-150M",
        "trust_remote_code": True,
        "note": "base model (not instruct)",
    },
]


def ensure(repo: str) -> Path:
    dest = CACHE / repo.replace("/", "__")
    if (dest / "config.json").exists() and any(dest.glob("*.safetensors")):
        return dest
    print(f"Downloading {repo} ...", flush=True)
    snapshot_download(repo, local_dir=str(dest))
    return dest


def format_prompt(tok, system: str, user: str) -> dict:
    messages = [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ]
    try:
        enc = tok.apply_chat_template(
            messages,
            add_generation_prompt=True,
            return_tensors="pt",
            return_dict=True,
            tokenize=True,
        )
        return {k: v for k, v in enc.items() if k in ("input_ids", "attention_mask")}
    except Exception:  # noqa: BLE001
        # Base models: ChatML-ish completion prompt
        prompt = (
            f"<|im_start|>system\n{system}<|im_end|>\n"
            f"<|im_start|>user\n{user}<|im_end|>\n"
            f"<|im_start|>assistant\n"
        )
        return tok(prompt, return_tensors="pt")


def generate(tok, model, system: str, user: str, *, temperature: float, n_predict: int):
    inputs = format_prompt(tok, system, user)
    inputs = {k: v.to(model.device) for k, v in inputs.items()}
    in_len = inputs["input_ids"].shape[1]
    kwargs = {
        "max_new_tokens": n_predict,
        "do_sample": temperature > 0,
        "repetition_penalty": 1.1,
    }
    if temperature > 0:
        kwargs["temperature"] = max(temperature, 1e-5)
    else:
        kwargs["do_sample"] = False

    t0 = time.perf_counter()
    with torch.inference_mode():
        try:
            out = model.generate(
                **inputs,
                **kwargs,
                stop_strings=["<|im_end|>", "<|endoftext|>"],
                tokenizer=tok,
            )
        except TypeError:
            out = model.generate(**inputs, **kwargs)
    latency = (time.perf_counter() - t0) * 1000
    text = tok.decode(out[0, in_len:], skip_special_tokens=True)
    for s in ("<|im_end|>", "<|endoftext|>"):
        text = text.split(s)[0]
    text = text.strip()
    n = int(out.shape[1] - in_len)
    tps = n / (latency / 1000.0) if latency > 0 else 0.0
    return text, {"latency_ms": latency, "completion_tokens": n, "tokens_per_sec": tps}


def run_one(cfg: dict) -> list[CaseResult]:
    local = ensure(cfg["repo"])
    print(f"\n=== {cfg['name']} ({cfg['note']}) ===", flush=True)
    tok = AutoTokenizer.from_pretrained(str(local), trust_remote_code=cfg["trust_remote_code"])
    if tok.pad_token is None:
        tok.pad_token = tok.eos_token
    model = AutoModelForCausalLM.from_pretrained(
        str(local),
        trust_remote_code=cfg["trust_remote_code"],
        torch_dtype=torch.float32,
        device_map="cpu",
    ).eval()

    rows: list[CaseResult] = []
    for case in CASES:
        print(f"  [{cfg['name']}] {case['id']} ...", flush=True)
        text, timings = generate(
            tok,
            model,
            case["system"],
            case["user"],
            temperature=case["temperature"],
            n_predict=case["n_predict"],
        )
        ok, score, notes = score_case(case, text)
        rows.append(
            CaseResult(
                model=cfg["name"],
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
    del model
    return rows


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    all_rows: list[CaseResult] = []
    for cfg in MODELS:
        all_rows.extend(run_one(cfg))

    by_model: dict[str, list[CaseResult]] = {}
    for r in all_rows:
        by_model.setdefault(r.model, []).append(r)

    summary = {}
    for model, items in by_model.items():
        summary[model] = {
            "mean_score": round(sum(i.score for i in items) / len(items), 3),
            "mean_latency_ms": round(sum(i.latency_ms for i in items) / len(items), 1),
            "mean_tps": round(sum(i.tokens_per_sec for i in items) / len(items), 2),
            "cases": {
                i.case_id: {
                    "score": round(i.score, 3),
                    "ms": round(i.latency_ms, 1),
                    "notes": i.notes,
                }
                for i in items
            },
        }

    prior = {
        "Supra_Q8_untuned": {"mean_score": 0.625, "mean_latency_ms": 954, "mean_tps": 43.2},
        "Supra_LoRA": {"mean_score": 0.788, "note": "HF eval"},
        "Horizon_0.9B_Q4": {"mean_score": 0.188, "mean_latency_ms": 8955, "mean_tps": 6.1},
    }
    payload = {
        "note": "Both candidates are BASE models (not instruction-tuned).",
        "prior": prior,
        "summary": summary,
        "rows": [asdict(r) for r in all_rows],
    }
    out_json = OUT_DIR / "captain-base-slms-bench.json"
    out_md = OUT_DIR / "captain-base-slms-bench.md"
    out_json.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    lines = [
        "# Captain bench: KLM-1.6 + GPT-X3-150M (base models)",
        "",
        "Both are pretrained base LMs, not chat/instruct checkpoints.",
        "",
        "| Model | Mean score | Mean latency | Mean t/s |",
        "|---|---:|---:|---:|",
    ]
    for model, s in summary.items():
        lines.append(
            f"| **{model}** | **{s['mean_score']:.3f}** | {s['mean_latency_ms']:.0f} ms | {s['mean_tps']:.1f} |"
        )
    lines += [
        "| Supra Q8 untuned | 0.625 | 954 ms | 43.2 |",
        "| Supra LoRA | 0.788 | ~10737 ms | — |",
        "| Horizon 0.9B Q4 | 0.188 | 8955 ms | 6.1 |",
        "",
        "## Per-case",
    ]
    for model, s in summary.items():
        lines.append(f"### {model}")
        for cid, c in s["cases"].items():
            lines.append(
                f"- **{cid}**: score={c['score']:.2f}, {c['ms']:.0f} ms — {', '.join(c['notes']) or 'ok'}"
            )
        lines.append("")
    lines.append("## Outputs")
    for r in all_rows:
        snippet = (r.output or "").replace("\n", " / ")[:200]
        lines.append(f"- `{r.model}` / `{r.case_id}`: {snippet}")
    out_md.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2), flush=True)
    print(f"Wrote {out_md}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
